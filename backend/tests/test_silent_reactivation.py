"""Bloque 2: cola de revisión para prospectos enfriados (silent_reactivation_review)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.models.campaign import Campaign
from app.models.company import Company
from app.models.enums import ProspectStatus, UserRole
from app.models.meeting import Meeting
from app.models.outreach_task import OutreachTask
from app.models.product import Product
from app.models.prospect import Prospect
from app.models.user import User
from app.services import multichannel_sequence as mseq
from app.services import postergados_campaign as pgc
from app.services.lead_sourcing.mvp_outreach_playbook import DEFAULT_MVP_PLAYBOOK
from app.services.prospect_opt_out import OPT_OUT_OBJECTION
from app.services.silent_reactivation import (
    TASK_KIND_SILENT_REACTIVATION,
    create_silent_reactivation_task,
    eligibility_reason,
    last_real_outbound_at,
    scan_and_enqueue_silent_reactivations,
)

NOW = datetime(2026, 10, 31, 15, 0, tzinfo=UTC)


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


def _setup(db):
    company = Company(name="Co", employee_count=5, plan="starter")
    db.add(company)
    db.flush()
    seller = User(
        company_id=company.id,
        email="sdr@co.com",
        first_name="SDR",
        last_name="T",
        name="SDR T",
        role=UserRole.sdr.value,
        password_hash="x",
    )
    product = Product(company_id=company.id, name="P", description="d", is_active=True)
    db.add_all([seller, product])
    db.flush()
    return company, seller, product


def _campaign(db, seller, product, **kw):
    c = Campaign(
        company_id=seller.company_id,
        seller_id=seller.id,
        product_id=product.id,
        name=kw.pop("name", "Outbound"),
        prospect_count=10,
        calendar_link="https://cal.example/j",
        timezone="UTC",
        available_hours="9-18",
        tone="profesional",
        estimated_meetings_min=0,
        estimated_meetings_max=0,
        estimated_cost_min=0,
        estimated_cost_max=0,
        prospects_found_total=0,
        status="running",
        ai_context="ctx",
        **kw,
    )
    db.add(c)
    db.flush()
    return c


def _finished_touch_log(last_sent: datetime) -> str:
    log: dict[str, dict] = {}
    days = [s.day for s in DEFAULT_MVP_PLAYBOOK]
    for day in days[1:]:
        log[str(day)] = {"status": "omitido"}
    log[str(days[0])] = {
        "status": "enviado",
        "sent_at": last_sent.isoformat(),
        "message_body": "Hola día 1",
        "body": "Hola día 1",
        "gmail_draft_id": "draft-1",
    }
    return json.dumps(log)


def _eligible_prospect(db, campaign, *, last_sent: datetime | None = None, **kw) -> Prospect:
    sent = last_sent or (NOW - timedelta(days=40))
    started = sent - timedelta(days=2)
    p = Prospect(
        company_id=campaign.company_id,
        campaign_id=campaign.id,
        name=kw.pop("name", "Ana Paz"),
        company_name="Acme",
        role="CEO",
        email=kw.pop("email", "ana@acme.com"),
        country="Argentina",
        status=kw.pop("status", ProspectStatus.contacted.value),
        compatibility_score=80,
        interest_probability=50,
        sequence_started_at=started,
        sequence_touch_log=_finished_touch_log(sent),
        sequence_playbook_draft=json.dumps([{"day": 1, "body": "Hola día 1"}]),
        last_outbound_at=kw.pop("last_outbound_at", sent),
        next_touch_at=kw.pop("next_touch_at", None),
        **kw,
    )
    db.add(p)
    db.flush()
    return p


def test_last_real_outbound_prefers_touch_log():
    sent = NOW - timedelta(days=45)
    p = Prospect(
        id=1,
        company_id=1,
        campaign_id=1,
        name="X",
        sequence_touch_log=_finished_touch_log(sent),
        last_outbound_at=NOW - timedelta(days=5),
    )
    assert last_real_outbound_at(p) == sent


def test_eligible_creates_task(db):
    _, seller, product = _setup(db)
    camp = _campaign(db, seller, product)
    p = _eligible_prospect(db, camp)
    assert eligibility_reason(db, p, camp, now=NOW) is None
    task = create_silent_reactivation_task(db, prospect=p, campaign=camp, now=NOW)
    assert task is not None
    assert task.task_kind == TASK_KIND_SILENT_REACTIVATION
    assert task.status == "pending"


def test_no_outbound_does_not_create(db):
    _, seller, product = _setup(db)
    camp = _campaign(db, seller, product)
    p = _eligible_prospect(db, camp, last_sent=NOW - timedelta(days=40))
    p.last_outbound_at = None
    p.sequence_touch_log = json.dumps({})
    db.flush()
    assert eligibility_reason(db, p, camp, now=NOW) == "sin_outbound"
    assert create_silent_reactivation_task(db, prospect=p, campaign=camp, now=NOW) is None


def test_inbound_after_outbound_excluded(db):
    _, seller, product = _setup(db)
    camp = _campaign(db, seller, product)
    sent = NOW - timedelta(days=40)
    p = _eligible_prospect(db, camp, last_sent=sent)
    p.last_inbound_at = sent + timedelta(days=1)
    db.flush()
    assert eligibility_reason(db, p, camp, now=NOW) == "inbound_tras_outbound"


def test_inbound_before_outbound_but_recent_still_after_outbound_ts(db):
    """Inbound más reciente que el último envío excluye aunque ambos sean antiguos."""
    _, seller, product = _setup(db)
    camp = _campaign(db, seller, product)
    sent = NOW - timedelta(days=40)
    p = _eligible_prospect(db, camp, last_sent=sent)
    p.last_inbound_at = sent + timedelta(days=2)
    db.flush()
    assert eligibility_reason(db, p, camp, now=NOW) == "inbound_tras_outbound"


def test_opt_out_excluded(db):
    _, seller, product = _setup(db)
    camp = _campaign(db, seller, product)
    p = _eligible_prospect(db, camp)
    p.objection_type = OPT_OUT_OBJECTION
    db.flush()
    assert eligibility_reason(db, p, camp, now=NOW) == "opt_out"


def test_meeting_pending_excluded(db):
    _, seller, product = _setup(db)
    camp = _campaign(db, seller, product)
    p = _eligible_prospect(db, camp)
    p.meeting_suggestion_pending = True
    db.flush()
    assert eligibility_reason(db, p, camp, now=NOW) == "meeting_suggestion"


def test_scheduled_meeting_excluded(db):
    _, seller, product = _setup(db)
    camp = _campaign(db, seller, product)
    p = _eligible_prospect(db, camp)
    db.add(
        Meeting(
            company_id=camp.company_id,
            campaign_id=camp.id,
            prospect_id=p.id,
            title="Demo",
            scheduled_for=NOW + timedelta(days=2),
            meeting_status="pending",
        )
    )
    db.flush()
    assert eligibility_reason(db, p, camp, now=NOW) == "meeting"


def test_postergado_future_excluded(db):
    _, seller, product = _setup(db)
    camp = _campaign(db, seller, product)
    p = _eligible_prospect(db, camp)
    mseq.apply_prospect_timing_deferral(
        db,
        p,
        camp,
        defer_resume_at=NOW + timedelta(days=30),
        inbound_snippet="escribime en diciembre",
    )
    db.flush()
    target = db.get(Campaign, p.campaign_id)
    assert pgc.is_postergados_campaign(target)
    assert eligibility_reason(db, p, target, now=NOW) == "postergados_campaign"


def test_active_sequence_next_touch_excluded(db):
    _, seller, product = _setup(db)
    camp = _campaign(db, seller, product)
    p = _eligible_prospect(db, camp, next_touch_at=NOW + timedelta(days=2))
    assert eligibility_reason(db, p, camp, now=NOW) == "secuencia_activa"


def test_pending_followup_excluded(db):
    _, seller, product = _setup(db)
    camp = _campaign(db, seller, product)
    p = _eligible_prospect(db, camp)
    db.add(
        OutreachTask(
            company_id=camp.company_id,
            campaign_id=camp.id,
            prospect_id=p.id,
            task_kind="scheduled_followup",
            title="FU",
            due_at=NOW + timedelta(days=1),
            status="pending",
        )
    )
    db.flush()
    assert eligibility_reason(db, p, camp, now=NOW) == "tarea_pendiente"


def test_pending_reactivation_touch_excluded(db):
    _, seller, product = _setup(db)
    camp = _campaign(db, seller, product)
    p = _eligible_prospect(db, camp)
    db.add(
        OutreachTask(
            company_id=camp.company_id,
            campaign_id=camp.id,
            prospect_id=p.id,
            task_kind="reactivation_touch",
            title="Reactivación",
            due_at=NOW + timedelta(days=1),
            status="pending",
        )
    )
    db.flush()
    assert eligibility_reason(db, p, camp, now=NOW) == "tarea_pendiente"


def test_second_scan_does_not_duplicate(db):
    _, seller, product = _setup(db)
    camp = _campaign(db, seller, product)
    _eligible_prospect(db, camp)
    r1 = scan_and_enqueue_silent_reactivations(db, company_id=camp.company_id)
    r2 = scan_and_enqueue_silent_reactivations(db, company_id=camp.company_id)
    assert r1["created"] == 1
    assert r2["created"] == 0
    tasks = db.scalars(
        select(OutreachTask).where(OutreachTask.task_kind == TASK_KIND_SILENT_REACTIVATION)
    ).all()
    assert len(tasks) == 1


def test_cooldown_allows_reentry_after_90_days(db):
    _, seller, product = _setup(db)
    camp = _campaign(db, seller, product)
    p = _eligible_prospect(db, camp)
    old_task = OutreachTask(
        company_id=camp.company_id,
        campaign_id=camp.id,
        prospect_id=p.id,
        task_kind=TASK_KIND_SILENT_REACTIVATION,
        title="Anterior",
        due_at=NOW - timedelta(days=100),
        status="done",
        created_at=NOW - timedelta(days=100),
        updated_at=NOW - timedelta(days=100),
    )
    db.add(old_task)
    db.flush()
    assert eligibility_reason(db, p, camp, now=NOW) is None
    task = create_silent_reactivation_task(db, prospect=p, campaign=camp, now=NOW)
    assert task is not None


def test_scan_does_not_send_or_mutate_sequence(db):
    _, seller, product = _setup(db)
    camp = _campaign(db, seller, product)
    p = _eligible_prospect(db, camp)
    snap = {
        "sequence_touch_log": p.sequence_touch_log,
        "sequence_paused": p.sequence_paused,
        "next_touch_at": p.next_touch_at,
        "sequence_group": p.sequence_group,
        "status": p.status,
    }
    scan_and_enqueue_silent_reactivations(db, company_id=camp.company_id)
    db.refresh(p)
    assert p.sequence_touch_log == snap["sequence_touch_log"]
    assert p.sequence_paused == snap["sequence_paused"]
    assert p.next_touch_at == snap["next_touch_at"]
    assert p.sequence_group == snap["sequence_group"]
    assert p.status == snap["status"]


def test_outreach_tasks_route_filters_by_task_kind(db):
    from app.routes.outreach_tasks import list_outreach_tasks

    company, seller, product = _setup(db)
    camp = _campaign(db, seller, product)
    p = _eligible_prospect(db, camp)
    db.add(
        OutreachTask(
            company_id=company.id,
            campaign_id=camp.id,
            prospect_id=p.id,
            task_kind=TASK_KIND_SILENT_REACTIVATION,
            title="Enfriado",
            due_at=NOW,
            status="pending",
        )
    )
    db.add(
        OutreachTask(
            company_id=company.id,
            campaign_id=camp.id,
            prospect_id=p.id,
            task_kind="scheduled_followup",
            title="FU",
            due_at=NOW,
            status="pending",
        )
    )
    db.commit()

    rows = list_outreach_tasks(
        company.id,
        db=db,
        _company=company,
        status="pending",
        campaign_id=None,
        limit=10,
        task_kind=TASK_KIND_SILENT_REACTIVATION,
    )
    assert len(rows) == 1
    assert rows[0].task_kind == TASK_KIND_SILENT_REACTIVATION
    assert rows[0].action_label == "Prospecto enfriado"
