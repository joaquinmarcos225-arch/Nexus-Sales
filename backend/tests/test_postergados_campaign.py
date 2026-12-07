from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.models.campaign import Campaign
from app.models.company import Company
from app.models.enums import UserRole
from app.models.outreach_task import OutreachTask
from app.models.prospect import Prospect
from app.models.user import User
from app.services import multichannel_sequence as mseq
from app.services import postergados_campaign as pgc


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


def _campaign(db, seller, name="Outbound Q4", product_id=1):
    c = Campaign(company_id=seller.company_id, seller_id=seller.id, product_id=product_id, name=name,
                 prospect_count=10, calendar_link="https://cal.example/joaquin", timezone="UTC",
                 available_hours="9-18", tone="profesional", estimated_meetings_min=0,
                 estimated_meetings_max=0, estimated_cost_min=0, estimated_cost_max=0,
                 prospects_found_total=0, status="running", ai_context="Contexto de la campaña")
    db.add(c)
    db.flush()
    return c


def _prospect(db, campaign, name, email):
    p = Prospect(company_id=campaign.company_id, campaign_id=campaign.id, name=name, company_name="Acme",
                 role="CEO", email=email, country="Argentina", status="replied",
                 compatibility_score=80, interest_probability=60,
                 sequence_started_at=datetime.now(UTC) - timedelta(days=5))
    db.add(p)
    db.flush()
    return p


def _setup(db):
    company = Company(name="Co", employee_count=5, plan="starter")
    db.add(company)
    db.flush()
    seller = User(company_id=company.id, email="joaquin@co.com", first_name="Joaquín", last_name="R",
                  name="Joaquín R", role=UserRole.sdr.value, password_hash="x")
    db.add(seller)
    db.flush()
    return seller


def _defer(db, p, campaign, days=30):
    mseq.apply_prospect_timing_deferral(
        db, p, campaign,
        defer_resume_at=datetime.now(UTC) + timedelta(days=days),
        inbound_snippet="escribime el mes que viene",
    )
    db.flush()


def test_deferral_moves_prospect_to_seller_postergados_campaign(db):
    seller = _setup(db)
    origin = _campaign(db, seller)
    other = _campaign(db, seller, name="Otra campaña")
    ana = _prospect(db, origin, "Ana Paz", "ana@acme.com")
    beto = _prospect(db, other, "Beto Gil", "beto@acme.com")

    _defer(db, ana, origin)
    _defer(db, beto, other)

    target = db.get(Campaign, ana.campaign_id)
    assert pgc.is_postergados_campaign(target)
    assert target.name == "Postergados — Joaquín"
    assert target.seller_id == seller.id and target.calendar_link == origin.calendar_link
    assert beto.campaign_id == target.id
    assert ana.origin_campaign_id == origin.id and beto.origin_campaign_id == other.id
    assert ana.sequence_group == mseq.SEQUENCE_GROUP_POSTERGADO and ana.sequence_paused
    task = db.scalars(select(OutreachTask).where(OutreachTask.prospect_id == ana.id)).one()
    assert task.task_kind == "deferred_sequence_resume" and task.campaign_id == target.id
    assert "pasó a «Postergados — Joaquín»" in origin.outreach_activity_log[-1]["message"]
    assert len(db.scalars(select(Campaign).where(Campaign.kind == "postergados")).all()) == 1


def test_second_product_gets_its_own_postergados_campaign(db):
    seller = _setup(db)
    a = _campaign(db, seller, product_id=1)
    b = _campaign(db, seller, name="Producto 2", product_id=2)
    p1 = _prospect(db, a, "Ana Paz", "ana@acme.com")
    p2 = _prospect(db, b, "Beto Gil", "beto@acme.com")
    _defer(db, p1, a)
    _defer(db, p2, b)
    assert p1.campaign_id != p2.campaign_id


def test_already_postergado_is_not_moved_again(db):
    seller = _setup(db)
    origin = _campaign(db, seller)
    ana = _prospect(db, origin, "Ana Paz", "ana@acme.com")
    _defer(db, ana, origin)
    target_id = ana.campaign_id
    _defer(db, ana, db.get(Campaign, target_id), days=60)
    assert ana.campaign_id == target_id and ana.origin_campaign_id == origin.id


def test_resume_sends_recontact_then_short_reactivation(db, monkeypatch):
    seller = _setup(db)
    origin = _campaign(db, seller)
    ana = _prospect(db, origin, "Ana Paz", "ana@acme.com")
    _defer(db, ana, origin)
    target = db.get(Campaign, ana.campaign_id)
    task = db.scalars(select(OutreachTask).where(OutreachTask.prospect_id == ana.id)).one()
    task.due_at = datetime.now(UTC) - timedelta(minutes=1)
    db.flush()

    monkeypatch.setattr(
        "app.services.deferred_recontact.send_deferred_recontact", lambda db, **kw: "sent"
    )
    assert mseq.process_due_deferred_resume_tasks(db, target) == 1
    db.flush()
    assert ana.sequence_paused is True  # la secuencia original no se retoma
    assert ana.sequence_group == mseq.SEQUENCE_GROUP_FOLLOW_UPS
    step2 = db.scalars(
        select(OutreachTask).where(OutreachTask.task_kind == pgc.TASK_KIND_REACTIVATION)
    ).one()
    assert pgc._step_of(step2) == 2

    delivered = []
    monkeypatch.setattr(pgc, "_compose_touch", lambda db, **kw: f"toque {kw['step']}")
    monkeypatch.setattr(pgc, "_deliver", lambda db, **kw: delivered.append(kw["body"]) or "sent")
    step2.due_at = datetime.now(UTC) - timedelta(minutes=1)
    db.flush()
    assert pgc.process_due_reactivation_tasks(db, target) == 1
    db.flush()
    assert delivered == ["toque 2"] and step2.status == "done"
    step3 = db.scalars(
        select(OutreachTask).where(
            OutreachTask.task_kind == pgc.TASK_KIND_REACTIVATION, OutreachTask.status == "pending"
        )
    ).one()
    assert pgc._step_of(step3) == 3

    # Si responde, el último toque no sale.
    ana.last_inbound_at = datetime.now(UTC) + timedelta(seconds=5)
    step3.due_at = datetime.now(UTC) - timedelta(minutes=1)
    db.flush()
    assert pgc.process_due_reactivation_tasks(db, target) == 0
    assert step3.status == "cancelled" and delivered == ["toque 2"]


def test_postergados_campaign_is_never_finished_or_refilled(db):
    from app.services.campaign_completion import campaign_work_finished

    seller = _setup(db)
    origin = _campaign(db, seller)
    ana = _prospect(db, origin, "Ana Paz", "ana@acme.com")
    _defer(db, ana, origin)
    target = db.get(Campaign, ana.campaign_id)
    assert campaign_work_finished(db, target) == (False, "contenedor del sistema")
    assert pgc.is_system_container_campaign(target)
    assert int(target.prospect_count) == 0


def test_real_linkedin_reply_escribime_en_marzo_lands_in_postergados(db, monkeypatch):
    from app.services import linkedin_inbound_sync as lis

    monkeypatch.setattr("app.services.openai_service.openai_configured", lambda: False)
    monkeypatch.setattr("app.services.crm.sync.sync_inbound_reply", lambda *a, **kw: None)
    seller = _setup(db)
    origin = _campaign(db, seller)
    ana = _prospect(db, origin, "Ana Paz", "ana@acme.com")
    ana.status = "contacted"
    db.flush()

    assert lis.process_linkedin_inbound_for_prospect(
        db,
        prospect=ana,
        campaign=origin,
        inbound_plain="Hola! Ahora estamos a full, escribime en marzo y lo vemos.",
    )
    db.flush()

    target = db.get(Campaign, ana.campaign_id)
    assert pgc.is_postergados_campaign(target) and ana.origin_campaign_id == origin.id
    assert ana.sequence_group == mseq.SEQUENCE_GROUP_POSTERGADO and ana.defer_resume_at is not None
    assert ana.defer_resume_at.month == 3
