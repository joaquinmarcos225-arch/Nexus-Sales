"""Pausa automática de campañas que terminaron todo su trabajo."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.models.campaign import Campaign
from app.models.company import Company
from app.models.enums import CampaignStatus, ProspectStatus, UserRole
from app.models.outreach_task import OutreachTask
from app.models.product import Product
from app.models.prospect import Prospect
from app.models.user import User
from app.services.campaign_completion import campaign_work_finished

NOW = datetime(2026, 10, 1, 12, 0, tzinfo=UTC)


def _session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def _campaign(db, *, prospect_count=2):
    company = Company(name="Co", employee_count=5, plan="starter")
    db.add(company)
    db.flush()
    user = User(
        company_id=company.id,
        email="sdr@test.com",
        first_name="SDR",
        last_name="T",
        name="SDR T",
        role=UserRole.sdr.value,
        password_hash="x",
    )
    product = Product(company_id=company.id, name="P", description="d", is_active=True)
    db.add_all([user, product])
    db.flush()
    campaign = Campaign(
        company_id=company.id,
        seller_id=user.id,
        product_id=product.id,
        name="Camp",
        prospect_count=prospect_count,
        calendar_link="https://cal.test",
        timezone="America/Argentina/Buenos_Aires",
        available_hours="9-18",
        tone="profesional",
        estimated_meetings_min=1,
        estimated_meetings_max=2,
        estimated_cost_min=1,
        estimated_cost_max=2,
        status=CampaignStatus.running.value,
    )
    db.add(campaign)
    db.flush()
    return campaign


def _prospect(db, campaign, name, **kw):
    p = Prospect(
        company_id=campaign.company_id,
        campaign_id=campaign.id,
        name=name,
        company_name="Acme",
        compatibility_score=80,
        interest_probability=50,
        status=kw.pop("status", ProspectStatus.contacted.value),
        **kw,
    )
    db.add(p)
    db.flush()
    return p


def test_finished_after_all_sequences_complete_and_grace():
    db = _session()
    c = _campaign(db)
    done_at = NOW - timedelta(days=10)
    _prospect(db, c, "A", sequence_started_at=done_at, sequence_completed_at=done_at, last_outbound_at=done_at)
    _prospect(db, c, "B", status=ProspectStatus.meeting_booked.value, last_inbound_at=done_at)
    assert campaign_work_finished(db, c, now=NOW)[0] is True


def test_not_finished_while_sequence_running():
    db = _session()
    c = _campaign(db)
    started = NOW - timedelta(days=10)
    _prospect(db, c, "A", sequence_started_at=started, next_touch_at=NOW + timedelta(days=2))
    _prospect(db, c, "B", status=ProspectStatus.not_interested.value)
    finished, reason = campaign_work_finished(db, c, now=NOW)
    assert finished is False
    assert "curso" in reason


def test_not_finished_within_grace_window():
    db = _session()
    c = _campaign(db, prospect_count=1)
    recent = NOW - timedelta(days=1)
    _prospect(db, c, "A", sequence_started_at=recent, sequence_completed_at=recent, last_outbound_at=recent)
    assert campaign_work_finished(db, c, now=NOW)[0] is False


def test_not_finished_with_pending_task_or_quota():
    db = _session()
    c = _campaign(db, prospect_count=1)
    old = NOW - timedelta(days=10)
    p = _prospect(db, c, "A", sequence_started_at=old, sequence_completed_at=old)
    db.add(
        OutreachTask(
            company_id=c.company_id,
            campaign_id=c.id,
            prospect_id=p.id,
            task_kind="scheduled_followup",
            title="Follow-up",
            due_at=NOW + timedelta(days=20),
            status="pending",
        )
    )
    db.flush()
    assert campaign_work_finished(db, c, now=NOW)[0] is False

    c2 = _campaign(db, prospect_count=5)
    _prospect(db, c2, "B", sequence_started_at=old, sequence_completed_at=old)
    assert campaign_work_finished(db, c2, now=NOW)[0] is False


def test_not_finished_with_manual_send_pending():
    db = _session()
    c = _campaign(db, prospect_count=1)
    old = NOW - timedelta(days=10)
    _prospect(
        db,
        c,
        "A",
        sequence_started_at=old,
        sequence_completed_at=old,
        whatsapp_assist_status="prepared",
        whatsapp_assisted_draft="Hola!",
    )
    assert campaign_work_finished(db, c, now=NOW)[0] is False


def test_weeks_old_pending_touches_expire_without_farewell_task():
    import json

    from app.services.prospect_sequence import compute_next_touch, expire_stale_overdue_touches

    db = _session()
    c = _campaign(db, prospect_count=1)
    start = datetime.now(UTC) - timedelta(days=40)
    p = _prospect(
        db,
        c,
        "A",
        sequence_started_at=start,
        last_outbound_at=start,
        sequence_touch_log=json.dumps({"1": {"status": "omitido", "skipped_at": start.isoformat()}}),
    )
    p.next_touch_at, _ = compute_next_touch(p, c)
    omitted = expire_stale_overdue_touches(db, prospect=p, campaign=c)
    assert omitted and omitted[0] > 1
    assert p.sequence_completed_at is not None
    assert all(e.get("skip_reason") == "vencido_sin_enviar" for d, e in json.loads(p.sequence_touch_log).items() if d != "1")
    db.flush()
    assert db.query(OutreachTask).count() == 0


def test_recent_overdue_touch_is_not_expired():
    import json

    from app.services.prospect_sequence import compute_next_touch, expire_stale_overdue_touches

    db = _session()
    c = _campaign(db, prospect_count=1)
    start = datetime.now(UTC) - timedelta(days=5)
    p = _prospect(
        db,
        c,
        "A",
        sequence_started_at=start,
        sequence_touch_log=json.dumps({"1": {"status": "enviado", "sent_at": start.isoformat()}}),
    )
    p.next_touch_at, _ = compute_next_touch(p, c)
    assert expire_stale_overdue_touches(db, prospect=p, campaign=c) == []


def test_grace_uses_touch_log_sent_at_when_last_outbound_missing():
    import json

    db = _session()
    c = _campaign(db, prospect_count=1)
    sent = NOW - timedelta(days=2)
    _prospect(
        db,
        c,
        "A",
        sequence_started_at=NOW - timedelta(days=20),
        sequence_completed_at=NOW - timedelta(hours=1),
        sequence_touch_log=json.dumps({"7": {"status": "enviado", "sent_at": sent.isoformat()}}),
    )
    assert campaign_work_finished(db, c, now=NOW)[0] is False
    assert campaign_work_finished(db, c, now=NOW + timedelta(days=4))[0] is True


def test_leftover_assist_label_without_draft_does_not_block():
    db = _session()
    c = _campaign(db, prospect_count=1)
    old = NOW - timedelta(days=10)
    _prospect(db, c, "A", sequence_started_at=old, sequence_completed_at=old, linkedin_assist_status="suggested")
    assert campaign_work_finished(db, c, now=NOW)[0] is True


def test_stale_human_task_does_not_block():
    db = _session()
    c = _campaign(db, prospect_count=1)
    old = NOW - timedelta(days=30)
    p = _prospect(db, c, "A", sequence_started_at=old, sequence_completed_at=old, last_outbound_at=old)
    db.add(
        OutreachTask(
            company_id=c.company_id,
            campaign_id=c.id,
            prospect_id=p.id,
            task_kind="review_inbound",
            title="Revisar respuesta del prospecto",
            due_at=old,
            status="pending",
        )
    )
    db.flush()
    assert campaign_work_finished(db, c, now=NOW)[0] is True


def test_grace_counts_from_last_real_message_not_from_expiry():
    db = _session()
    c = _campaign(db, prospect_count=1)
    _prospect(
        db,
        c,
        "A",
        sequence_started_at=NOW - timedelta(days=40),
        last_outbound_at=NOW - timedelta(days=20),
        sequence_completed_at=NOW - timedelta(hours=1),
    )
    assert campaign_work_finished(db, c, now=NOW)[0] is True
