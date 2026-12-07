"""Bloque 4: curación de tareas y cierre de review obsoletas."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.models.campaign import Campaign
from app.models.company import Company
from app.models.enums import ProspectStatus, UserRole
from app.models.outreach_task import OutreachTask
from app.models.product import Product
from app.models.prospect import Prospect
from app.models.user import User
from app.services import followup_engine
from app.services.outreach_task_kinds import (
    CAMPAIGN_OPERATIONAL_TASK_KINDS,
    COMPANY_OPERATIONAL_TASK_KINDS,
    count_pending_operational_tasks,
)
from app.services.recommended_actions import load_curated_tasks


def _session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def _bundle(db):
    company = Company(name="Co", employee_count=5, plan="starter")
    db.add(company)
    db.flush()
    product = Product(
        company_id=company.id,
        name="P",
        description="d",
        value_proposition="v",
        is_active=True,
    )
    sdr = User(
        company_id=company.id,
        email="s@t.com",
        first_name="S",
        last_name="D",
        name="SDR",
        role=UserRole.sdr.value,
        password_hash="x",
    )
    db.add_all([product, sdr])
    db.flush()
    camp = Campaign(
        company_id=company.id,
        seller_id=sdr.id,
        product_id=product.id,
        name="Camp",
        prospect_count=1,
        calendar_link="",
        timezone="UTC",
        available_hours="9-18",
        tone="profesional",
        estimated_meetings_min=1,
        estimated_meetings_max=2,
        estimated_cost_min=1,
        estimated_cost_max=2,
        sender_name="SDR",
    )
    prospect = Prospect(
        company_id=company.id,
        campaign_id=0,
        name="Ana",
        company_name="Acme",
        role="CEO",
        status=ProspectStatus.replied.value,
        commercial_state="prospeccion",
        compatibility_score=0,
        interest_probability=0,
        interest_level="high",
    )
    db.add(camp)
    db.flush()
    prospect.campaign_id = camp.id
    db.add(prospect)
    db.commit()
    db.refresh(camp)
    db.refresh(prospect)
    return company, camp, prospect


def _add_task(db, *, company, camp, prospect, kind, due_at, title="t"):
    t = OutreachTask(
        company_id=company.id,
        campaign_id=camp.id,
        prospect_id=prospect.id,
        task_kind=kind,
        title=title,
        due_at=due_at,
        status="pending",
    )
    db.add(t)
    db.flush()
    return t


def test_curated_includes_hot_lead_beyond_rest_pool():
    db = _session()
    company, camp, prospect = _bundle(db)
    now = datetime.now(UTC)
    for i in range(210):
        p = Prospect(
            company_id=company.id,
            campaign_id=camp.id,
            name=f"P{i}",
            company_name="X",
            role="R",
            status=ProspectStatus.contacted.value,
            commercial_state="prospeccion",
            compatibility_score=0,
            interest_probability=0,
        )
        db.add(p)
        db.flush()
        _add_task(
            db,
            company=company,
            camp=camp,
            prospect=p,
            kind="scheduled_followup",
            due_at=now + timedelta(hours=i),
            title=f"fu {i}",
        )
    hot_prospect = Prospect(
        company_id=company.id,
        campaign_id=camp.id,
        name="Hot",
        company_name="HotCo",
        role="CEO",
        status=ProspectStatus.replied.value,
        commercial_state="prospeccion",
        compatibility_score=0,
        interest_probability=0,
        interest_level="high",
    )
    db.add(hot_prospect)
    db.flush()
    _add_task(
        db,
        company=company,
        camp=camp,
        prospect=hot_prospect,
        kind="hot_lead",
        due_at=now + timedelta(days=90),
        title="Prospecto caliente",
    )
    db.commit()

    curated = load_curated_tasks(db, company_id=company.id, campaign_id=None, limit=5)
    kinds = {t.task_kind for t, *_ in curated}
    assert "hot_lead" in kinds


def test_record_ai_outbound_closes_review_not_followup():
    db = _session()
    company, camp, prospect = _bundle(db)
    now = datetime.now(UTC)
    review = _add_task(
        db,
        company=company,
        camp=camp,
        prospect=prospect,
        kind="review_inbound",
        due_at=now,
    )
    hot = _add_task(
        db,
        company=company,
        camp=camp,
        prospect=prospect,
        kind="hot_lead",
        due_at=now,
    )
    follow = _add_task(
        db,
        company=company,
        camp=camp,
        prospect=prospect,
        kind="scheduled_followup",
        due_at=now + timedelta(days=30),
    )
    db.commit()

    followup_engine.record_ai_outbound(
        db,
        prospect,
        campaign_calendar_link="",
        outbound_text="Hola, gracias por tu respuesta.",
        closes_inbound_review=True,
    )
    db.commit()
    db.refresh(review)
    db.refresh(hot)
    db.refresh(follow)

    assert review.status == "done"
    assert hot.status == "done"
    assert follow.status == "pending"


def test_operational_task_counts_exclude_internal_hints():
    db = _session()
    company, camp, prospect = _bundle(db)
    now = datetime.now(UTC)
    _add_task(
        db,
        company=company,
        camp=camp,
        prospect=prospect,
        kind="sequence_sdr_hint",
        due_at=now,
    )
    _add_task(
        db,
        company=company,
        camp=camp,
        prospect=prospect,
        kind="review_inbound",
        due_at=now,
    )
    db.commit()

    assert count_pending_operational_tasks(db, company_id=company.id) == 1
    assert (
        count_pending_operational_tasks(
            db,
            company_id=company.id,
            campaign_id=camp.id,
            kinds=CAMPAIGN_OPERATIONAL_TASK_KINDS,
        )
        == 1
    )
    silent = _add_task(
        db,
        company=company,
        camp=camp,
        prospect=prospect,
        kind="silent_reactivation_review",
        due_at=now,
    )
    db.commit()
    assert count_pending_operational_tasks(db, company_id=company.id) == 2
    assert silent.task_kind in COMPANY_OPERATIONAL_TASK_KINDS
