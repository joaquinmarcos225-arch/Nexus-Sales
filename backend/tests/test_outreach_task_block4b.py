"""Bloque 4B: dedup cross-process, recuperación y cierre contextual de tareas."""

from __future__ import annotations

import concurrent.futures
import json
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.base import Base
from app.models.campaign import Campaign
from app.models.company import Company
from app.models.enums import ProspectStatus, UserRole
from app.models.outreach_task import OutreachTask
from app.models.product import Product
from app.models.prospect import Prospect
from app.models.user import User
from app.services import followup_engine
from app.services.outreach_task_enqueue import (
    enqueue_outreach_task,
    silent_reactivation_dedup_key,
)
from app.services.outreach_task_recovery import (
    reconcile_inbound_review_tasks,
)
from app.services.silent_reactivation import (
    TASK_KIND_SILENT_REACTIVATION,
    create_silent_reactivation_task,
)
from app.services.lead_sourcing.mvp_outreach_playbook import DEFAULT_MVP_PLAYBOOK

NOW = datetime(2026, 10, 31, 15, 0, tzinfo=UTC)


def _engine_with_dedup_index():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_outreach_tasks_pending_dedup "
                "ON outreach_tasks (company_id, prospect_id, task_kind, dedup_key) "
                "WHERE status = 'pending' AND dedup_key IS NOT NULL"
            )
        )
    return engine


@pytest.fixture
def db():
    engine = _engine_with_dedup_index()
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


def _setup(db):
    company = Company(name="Co", employee_count=5, plan="starter")
    db.add(company)
    db.flush()
    seller = User(
        company_id=company.id,
        email="s@t.com",
        first_name="S",
        last_name="D",
        name="SD",
        role=UserRole.sdr.value,
        password_hash="x",
    )
    product = Product(company_id=company.id, name="P", description="d", is_active=True)
    db.add_all([seller, product])
    db.flush()
    camp = Campaign(
        company_id=company.id,
        seller_id=seller.id,
        product_id=product.id,
        name="Camp",
        prospect_count=1,
        calendar_link="",
        timezone="UTC",
        available_hours="9-18",
        tone="pro",
        estimated_meetings_min=1,
        estimated_meetings_max=1,
        estimated_cost_min=1,
        estimated_cost_max=1,
        sender_name="SDR",
        status="running",
    )
    db.add(camp)
    db.flush()
    return company, camp


def _finished_touch_log(last_sent: datetime) -> str:
    log: dict[str, dict] = {}
    days = [s.day for s in DEFAULT_MVP_PLAYBOOK]
    for day in days[1:]:
        log[str(day)] = {"status": "omitido"}
    log[str(days[0])] = {
        "status": "enviado",
        "sent_at": last_sent.isoformat(),
        "message_body": "Hola",
    }
    return json.dumps(log)


def _eligible_prospect(db, company, camp) -> Prospect:
    sent = NOW - timedelta(days=40)
    p = Prospect(
        company_id=company.id,
        campaign_id=camp.id,
        name="Ana",
        company_name="Acme",
        role="CEO",
        email="a@acme.com",
        status=ProspectStatus.contacted.value,
        compatibility_score=80,
        interest_probability=50,
        sequence_started_at=sent - timedelta(days=2),
        sequence_touch_log=_finished_touch_log(sent),
        last_outbound_at=sent,
        next_touch_at=None,
    )
    db.add(p)
    db.flush()
    return p


def test_concurrent_silent_reactivation_single_pending():
    db_path = Path(tempfile.mkstemp(suffix="_4b_concurrent.db")[1])
    try:
        engine = create_engine(
            f"sqlite:///{db_path.as_posix()}",
            connect_args={"check_same_thread": False, "timeout": 30},
        )
        Base.metadata.create_all(engine)
        with engine.begin() as conn:
            conn.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS uq_outreach_tasks_pending_dedup "
                    "ON outreach_tasks (company_id, prospect_id, task_kind, dedup_key) "
                    "WHERE status = 'pending' AND dedup_key IS NOT NULL"
                )
            )
        SessionLocal = sessionmaker(bind=engine)
        db = SessionLocal()
        company, camp = _setup(db)
        p = _eligible_prospect(db, company, camp)
        db.commit()
        pid, cid = p.id, camp.id
        db.close()

        def _create():
            s = SessionLocal()
            try:
                prospect = s.get(Prospect, pid)
                campaign = s.get(Campaign, cid)
                task = create_silent_reactivation_task(
                    s, prospect=prospect, campaign=campaign, now=NOW
                )
                s.commit()
                return task.id if task else None
            finally:
                s.close()

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda _: _create(), range(2)))

        verify = SessionLocal()
        count = int(
            verify.scalar(
                select(func.count(OutreachTask.id)).where(
                    OutreachTask.prospect_id == pid,
                    OutreachTask.task_kind == TASK_KIND_SILENT_REACTIVATION,
                    OutreachTask.status == "pending",
                )
            )
            or 0
        )
        verify.close()
        assert count == 1
        engine.dispose()
    finally:
        try:
            db_path.unlink(missing_ok=True)
        except OSError:
            pass


def test_enqueue_idempotent_retry(db):
    company, camp = _setup(db)
    p = _eligible_prospect(db, company, camp)
    key = silent_reactivation_dedup_key(period_key="2026-09-01")
    r1 = enqueue_outreach_task(
        db,
        company_id=company.id,
        campaign_id=camp.id,
        prospect_id=p.id,
        task_kind=TASK_KIND_SILENT_REACTIVATION,
        title="t",
        notes="n",
        due_at=NOW,
        dedup_key=key,
    )
    r2 = enqueue_outreach_task(
        db,
        company_id=company.id,
        campaign_id=camp.id,
        prospect_id=p.id,
        task_kind=TASK_KIND_SILENT_REACTIVATION,
        title="t",
        notes="n",
        due_at=NOW,
        dedup_key=key,
    )
    assert r1.created is True
    assert r2.duplicate is True
    assert r1.task is not None and r2.task is not None
    assert r1.task.id == r2.task.id


def test_transient_reconcile_retries_then_succeeds(db, monkeypatch):
    company, camp = _setup(db)
    inbound_at = NOW - timedelta(hours=2)
    p = Prospect(
        company_id=company.id,
        campaign_id=camp.id,
        name="Bob",
        company_name="X",
        role="CEO",
        status=ProspectStatus.replied.value,
        compatibility_score=0,
        interest_probability=0,
        last_inbound_at=inbound_at,
        last_outbound_at=inbound_at - timedelta(days=1),
    )
    db.add(p)
    db.commit()
    calls = {"n": 0}
    real_create = followup_engine.create_review_inbound_task

    from sqlalchemy.exc import OperationalError

    def flaky(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise OperationalError("stmt", {}, Exception("database is locked"))
        return real_create(*args, **kwargs)

    monkeypatch.setattr(followup_engine, "create_review_inbound_task", flaky)
    stats = reconcile_inbound_review_tasks(db, company_id=company.id)
    assert stats["review_created"] == 1
    assert calls["n"] >= 2


def test_permanent_reconcile_error_stops(db, monkeypatch):
    company, camp = _setup(db)
    inbound_at = NOW - timedelta(hours=2)
    p = Prospect(
        company_id=company.id,
        campaign_id=camp.id,
        name="Bob",
        company_name="X",
        role="CEO",
        status=ProspectStatus.replied.value,
        compatibility_score=0,
        interest_probability=0,
        last_inbound_at=inbound_at,
        last_outbound_at=inbound_at - timedelta(days=1),
    )
    db.add(p)
    db.commit()

    def boom(*args, **kwargs):
        raise ValueError("permanent icp mismatch")

    monkeypatch.setattr(followup_engine, "create_review_inbound_task", boom)
    stats = reconcile_inbound_review_tasks(db, company_id=company.id)
    assert stats["review_created"] == 0
    assert stats["permanent_errors"] == 1

    company, camp = _setup(db)
    p = _eligible_prospect(db, company, camp)
    key = silent_reactivation_dedup_key(period_key="2026-09-01")
    r1 = enqueue_outreach_task(
        db,
        company_id=company.id,
        campaign_id=camp.id,
        prospect_id=p.id,
        task_kind=TASK_KIND_SILENT_REACTIVATION,
        title="t",
        notes="n",
        due_at=NOW,
        dedup_key=key,
    )
    r2 = enqueue_outreach_task(
        db,
        company_id=company.id,
        campaign_id=camp.id,
        prospect_id=p.id,
        task_kind=TASK_KIND_SILENT_REACTIVATION,
        title="t",
        notes="n",
        due_at=NOW,
        dedup_key=key,
    )
    assert r1.created is True
    assert r2.duplicate is True
    assert r1.task is not None and r2.task is not None
    assert r1.task.id == r2.task.id


def test_silent_reactivation_after_cooldown_new_pending(db):
    company, camp = _setup(db)
    p = _eligible_prospect(db, company, camp)
    t1 = create_silent_reactivation_task(db, prospect=p, campaign=camp, now=NOW)
    assert t1 is not None
    t1.status = "done"
    t1.created_at = NOW - timedelta(days=91)
    db.flush()
    later = NOW + timedelta(days=91)
    t2 = create_silent_reactivation_task(db, prospect=p, campaign=camp, now=later)
    assert t2 is not None
    assert t2.id != t1.id


def test_reconcile_creates_missing_review_inbound(db):
    company, camp = _setup(db)
    inbound_at = NOW - timedelta(hours=2)
    p = Prospect(
        company_id=company.id,
        campaign_id=camp.id,
        name="Bob",
        company_name="X",
        role="CEO",
        status=ProspectStatus.replied.value,
        compatibility_score=0,
        interest_probability=0,
        last_inbound_at=inbound_at,
        last_outbound_at=inbound_at - timedelta(days=1),
    )
    db.add(p)
    db.commit()
    stats = reconcile_inbound_review_tasks(db, company_id=company.id)
    assert stats["review_created"] == 1
    pending = db.scalars(
        select(OutreachTask).where(
            OutreachTask.prospect_id == p.id,
            OutreachTask.task_kind == "review_inbound",
            OutreachTask.status == "pending",
        )
    ).all()
    assert len(pending) == 1


def test_reconcile_skips_permanent_ineligible(db):
    company, camp = _setup(db)
    p = Prospect(
        company_id=company.id,
        campaign_id=camp.id,
        name="Bob",
        company_name="X",
        role="CEO",
        status=ProspectStatus.not_interested.value,
        compatibility_score=0,
        interest_probability=0,
        last_inbound_at=NOW,
        last_outbound_at=None,
    )
    db.add(p)
    db.commit()
    stats = reconcile_inbound_review_tasks(db, company_id=company.id)
    assert stats["review_created"] == 0


def test_done_review_not_reopened_by_reconcile(db):
    company, camp = _setup(db)
    inbound_at = NOW - timedelta(hours=1)
    p = Prospect(
        company_id=company.id,
        campaign_id=camp.id,
        name="Bob",
        company_name="X",
        role="CEO",
        status=ProspectStatus.replied.value,
        compatibility_score=0,
        interest_probability=0,
        last_inbound_at=inbound_at,
        last_outbound_at=inbound_at - timedelta(days=2),
    )
    db.add(p)
    db.flush()
    done = OutreachTask(
        company_id=company.id,
        campaign_id=camp.id,
        prospect_id=p.id,
        task_kind="review_inbound",
        title="done",
        due_at=NOW,
        status="done",
        dedup_key="review_inbound:open",
    )
    db.add(done)
    db.commit()
    stats = reconcile_inbound_review_tasks(db, company_id=company.id)
    assert stats["review_created"] == 1
    pending = db.scalars(
        select(OutreachTask).where(
            OutreachTask.prospect_id == p.id,
            OutreachTask.task_kind == "review_inbound",
            OutreachTask.status == "pending",
        )
    ).all()
    assert len(pending) == 1


def test_sequence_outbound_does_not_close_review(db):
    company, camp = _setup(db)
    inbound_at = NOW - timedelta(hours=3)
    p = Prospect(
        company_id=company.id,
        campaign_id=camp.id,
        name="Bob",
        company_name="X",
        role="CEO",
        status=ProspectStatus.replied.value,
        compatibility_score=0,
        interest_probability=0,
        last_inbound_at=inbound_at,
        last_outbound_at=inbound_at - timedelta(days=5),
        outreach_touch_count=2,
    )
    db.add(p)
    db.flush()
    review = OutreachTask(
        company_id=company.id,
        campaign_id=camp.id,
        prospect_id=p.id,
        task_kind="review_inbound",
        title="r",
        notes=json.dumps({"inbound_at": inbound_at.isoformat()}),
        due_at=NOW,
        status="pending",
        dedup_key="review_inbound:open",
    )
    db.add(review)
    db.commit()
    followup_engine.record_ai_outbound(
        db,
        p,
        campaign_calendar_link="",
        outbound_text="Seguimiento automático de secuencia.",
        closes_inbound_review=False,
    )
    db.commit()
    db.refresh(review)
    assert review.status == "pending"


def test_inbound_reply_outbound_closes_review(db):
    company, camp = _setup(db)
    inbound_at = NOW - timedelta(hours=1)
    p = Prospect(
        company_id=company.id,
        campaign_id=camp.id,
        name="Bob",
        company_name="X",
        role="CEO",
        status=ProspectStatus.replied.value,
        compatibility_score=0,
        interest_probability=0,
        last_inbound_at=inbound_at,
        last_outbound_at=inbound_at - timedelta(days=2),
    )
    db.add(p)
    db.flush()
    review = OutreachTask(
        company_id=company.id,
        campaign_id=camp.id,
        prospect_id=p.id,
        task_kind="review_inbound",
        title="r",
        notes=json.dumps({"inbound_at": inbound_at.isoformat()}),
        due_at=NOW,
        status="pending",
        dedup_key="review_inbound:open",
    )
    db.add(review)
    db.commit()
    followup_engine.record_ai_outbound(
        db,
        p,
        campaign_calendar_link="",
        outbound_text="Gracias por tu mail, te respondo.",
        closes_inbound_review=True,
    )
    db.commit()
    db.refresh(review)
    assert review.status == "done"


def test_close_skips_review_for_different_inbound_wave(db):
    company, camp = _setup(db)
    old_inbound = NOW - timedelta(days=2)
    new_inbound = NOW - timedelta(hours=1)
    p = Prospect(
        company_id=company.id,
        campaign_id=camp.id,
        name="Bob",
        company_name="X",
        role="CEO",
        status=ProspectStatus.replied.value,
        compatibility_score=0,
        interest_probability=0,
        last_inbound_at=new_inbound,
        last_outbound_at=old_inbound,
    )
    db.add(p)
    db.flush()
    review_old = OutreachTask(
        company_id=company.id,
        campaign_id=camp.id,
        prospect_id=p.id,
        task_kind="review_inbound",
        title="old",
        notes=json.dumps({"inbound_at": old_inbound.isoformat()}),
        due_at=NOW,
        status="pending",
        dedup_key="review_inbound:open",
    )
    db.add(review_old)
    db.commit()
    followup_engine.record_ai_outbound(
        db,
        p,
        campaign_calendar_link="",
        outbound_text="Respuesta al mensaje nuevo.",
        closes_inbound_review=True,
    )
    db.commit()
    db.refresh(review_old)
    assert review_old.status == "pending"


def test_dedup_tenant_isolation(db):
    c1, camp1 = _setup(db)
    seller = db.scalars(select(User).where(User.company_id == c1.id)).first()
    product = db.scalars(select(Product).where(Product.company_id == c1.id)).first()
    c2 = Company(name="Other", employee_count=1, plan="starter")
    db.add(c2)
    db.flush()
    camp2 = Campaign(
        company_id=c2.id,
        seller_id=seller.id,
        product_id=product.id,
        name="C2",
        prospect_count=1,
        calendar_link="",
        timezone="UTC",
        available_hours="9",
        tone="pro",
        estimated_meetings_min=1,
        estimated_meetings_max=1,
        estimated_cost_min=1,
        estimated_cost_max=1,
        sender_name="X",
    )
    db.add(camp2)
    db.flush()
    p1 = _eligible_prospect(db, c1, camp1)
    p2 = Prospect(
        company_id=c2.id,
        campaign_id=camp2.id,
        name="Ana2",
        company_name="Acme",
        role="CEO",
        email="b@acme.com",
        status=ProspectStatus.contacted.value,
        compatibility_score=80,
        interest_probability=50,
        sequence_touch_log=p1.sequence_touch_log,
        last_outbound_at=p1.last_outbound_at,
        next_touch_at=None,
    )
    db.add(p2)
    db.flush()
    key = silent_reactivation_dedup_key(period_key="2026-09-21")
    enqueue_outreach_task(
        db,
        company_id=c1.id,
        campaign_id=camp1.id,
        prospect_id=p1.id,
        task_kind=TASK_KIND_SILENT_REACTIVATION,
        title="t",
        notes="",
        due_at=NOW,
        dedup_key=key,
    )
    r2 = enqueue_outreach_task(
        db,
        company_id=c2.id,
        campaign_id=camp2.id,
        prospect_id=p2.id,
        task_kind=TASK_KIND_SILENT_REACTIVATION,
        title="t",
        notes="",
        due_at=NOW,
        dedup_key=key,
    )
    assert r2.created is True
