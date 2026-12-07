"""Idempotencia de confirm_linkedin_sent (concurrencia + recuperación)."""

from __future__ import annotations

import json
import threading
from contextlib import contextmanager
from datetime import UTC, datetime
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.base import Base
from app.models.campaign import Campaign
from app.models.company import Company
from app.models.enums import CampaignStatus, UserRole
from app.models.product import Product
from app.models.outreach import OutreachMessage
from app.models.prospect import Prospect
from app.models.user import User
from app.services import linkedin_assisted_service as las
from app.services.prospect_sequence import TOUCH_ENVIADO, TOUCH_GENERADO, _touch_log


def _engine():
    return create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )


@contextmanager
def _patch_side_effects():
    with patch.object(las, "_update_group_for_prospect"), patch.object(
        las, "_log_activity"
    ), patch.object(las.followup_engine, "record_ai_outbound"), patch.object(
        las.followup_engine,
        "should_close_inbound_review_on_outbound",
        return_value=False,
    ):
        yield


def _seed(session) -> Prospect:
    company = Company(name="Co", employee_count=3, plan="starter")
    session.add(company)
    session.flush()
    user = User(
        company_id=company.id,
        email="sdr@test.com",
        first_name="A",
        last_name="B",
        name="A B",
        role=UserRole.sdr.value,
        password_hash="x",
    )
    session.add(user)
    session.flush()
    product = Product(
        company_id=company.id,
        name="Nexus",
        description="Outbound",
        value_proposition="Test",
        is_active=True,
    )
    session.add(product)
    session.flush()
    camp = Campaign(
        company_id=company.id,
        seller_id=user.id,
        product_id=product.id,
        name="Camp",
        prospect_count=1,
        calendar_link="",
        timezone="America/Argentina/Buenos_Aires",
        available_hours="9-18",
        tone="profesional",
        estimated_meetings_min=1,
        estimated_meetings_max=2,
        estimated_cost_min=1,
        estimated_cost_max=2,
        status=CampaignStatus.running.value,
        allowed_channels=["email", "linkedin", "whatsapp"],
    )
    session.add(camp)
    session.flush()
    started = datetime.now(UTC)
    log = {
        "4": {
            "status": TOUCH_GENERADO,
            "channel": "linkedin",
            "body": "Hola",
            "message_body": "Hola",
        }
    }
    p = Prospect(
        company_id=company.id,
        campaign_id=camp.id,
        name="Ada",
        company_name="Acme",
        email="ada@acme.com",
        linkedin_url="https://www.linkedin.com/in/ada-test/",
        status="imported",
        compatibility_score=50,
        interest_probability=50,
        linkedin_assisted_draft="Hola Ada, mensaje de prueba.",
        linkedin_assist_status="suggested",
        sequence_started_at=started,
        sequence_touch_log=json.dumps(log),
        sequence_fired_milestones="[]",
    )
    session.add(p)
    session.commit()
    session.refresh(p)
    return p


def test_confirm_normal_single_outbound_and_touch():
    engine = _engine()
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    p = _seed(db)
    with _patch_side_effects():
        las.confirm_linkedin_sent(db, p)
        db.commit()

    db2 = Session()
    count = db2.scalar(
        select(func.count())
        .select_from(OutreachMessage)
        .where(OutreachMessage.prospect_id == p.id)
    )
    assert count == 1
    msg = db2.scalars(select(OutreachMessage).where(OutreachMessage.prospect_id == p.id)).first()
    assert "enviado por SDR" in (msg.message or "")
    refreshed = db2.get(Prospect, p.id)
    assert _touch_log(refreshed)["4"]["status"] == TOUCH_ENVIADO
    db2.close()
    db.close()


def test_sequential_second_confirm_rejects():
    engine = _engine()
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    p = _seed(db)
    with _patch_side_effects():
        las.confirm_linkedin_sent(db, p)
        db.commit()
        p2 = db.get(Prospect, p.id)
        with pytest.raises(ValueError, match="confirmado|borrador"):
            las.confirm_linkedin_sent(db, p2)
    db.close()


def test_concurrent_confirms_one_outbound_one_touch(tmp_path):
    db_path = tmp_path / "mark_sent_concurrent.db"
    engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    p = _seed(db)
    prospect_id = p.id
    db.close()

    barrier = threading.Barrier(2, timeout=30)
    results: list[str] = []
    lock = threading.Lock()

    def worker():
        session = Session()
        try:
            row = session.get(Prospect, prospect_id)
            with _patch_side_effects():
                barrier.wait()
                las.confirm_linkedin_sent(session, row)
                session.commit()
            with lock:
                results.append("ok")
        except ValueError as exc:
            session.rollback()
            with lock:
                results.append(str(exc))
        except Exception as exc:
            session.rollback()
            with lock:
                results.append(type(exc).__name__)
        finally:
            session.close()

    t1 = threading.Thread(target=worker)
    t2 = threading.Thread(target=worker)
    t1.start()
    t2.start()
    t1.join(timeout=15)
    t2.join(timeout=15)

    assert len(results) == 2
    assert sum(1 for r in results if r == "ok") == 1
    assert sum(1 for r in results if r != "ok") == 1

    verify = Session()
    count = verify.scalar(
        select(func.count())
        .select_from(OutreachMessage)
        .where(OutreachMessage.prospect_id == prospect_id)
    )
    assert count == 1
    refreshed = verify.get(Prospect, prospect_id)
    assert _touch_log(refreshed)["4"]["status"] == TOUCH_ENVIADO
    fired = json.loads(refreshed.sequence_fired_milestones or "[]")
    assert fired.count(4) == 1
    verify.close()


def test_failure_mid_confirm_leaves_draft_and_no_outbound():
    engine = _engine()
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    p = _seed(db)
    with patch.object(las, "_update_group_for_prospect"), patch.object(
        las, "_log_activity"
    ), patch.object(
        las.followup_engine, "record_ai_outbound", side_effect=RuntimeError("simulated")
    ), patch.object(
        las.followup_engine,
        "should_close_inbound_review_on_outbound",
        return_value=False,
    ):
        with pytest.raises(RuntimeError, match="simulated"):
            las.confirm_linkedin_sent(db, p)
        db.rollback()

    refreshed = db.get(Prospect, p.id)
    assert (refreshed.linkedin_assisted_draft or "").strip()
    count = db.scalar(
        select(func.count())
        .select_from(OutreachMessage)
        .where(OutreachMessage.prospect_id == p.id)
    )
    assert count == 0
    db.close()
