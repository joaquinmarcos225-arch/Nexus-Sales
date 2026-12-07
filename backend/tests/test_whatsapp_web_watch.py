"""Lectura de WhatsApp Web desde la extensión de la Store: lista a vigilar + dedupe por ID real."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.models.campaign import Campaign
from app.models.company import Company
from app.models.enums import CampaignStatus, ProspectStatus, UserRole
from app.models.outreach import OutreachMessage
from app.models.product import Product
from app.models.prospect import Prospect
from app.models.user import User
from app.services.whatsapp_inbound_sync import process_whatsapp_inbound_for_prospect, register_whatsapp_inbound
from app.services.whatsapp_web_watch import phone_variants, whatsapp_watch_list

NOW = datetime(2026, 10, 2, 15, 0, tzinfo=UTC)


def _session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def _campaign(db):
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
        prospect_count=5,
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


def _prospect(db, campaign, name, phone):
    p = Prospect(
        company_id=campaign.company_id,
        campaign_id=campaign.id,
        name=name,
        company_name="Acme",
        compatibility_score=80,
        interest_probability=50,
        status=ProspectStatus.contacted.value,
        whatsapp=phone,
        sequence_started_at=NOW - timedelta(days=5),
    )
    db.add(p)
    db.flush()
    return p


def _outbound(db, p, at):
    db.add(
        OutreachMessage(
            prospect_id=p.id,
            campaign_id=p.campaign_id,
            sender_type="user",
            message="[WhatsApp · enviado por SDR]\nHola",
            channel="whatsapp",
            direction="outbound",
            created_at=at,
        )
    )
    db.flush()


def test_watch_lists_prospects_we_wrote_to_with_since():
    db = _session()
    c = _campaign(db)
    a = _prospect(db, c, "Ana", "+5491128942875")
    _prospect(db, c, "Sin envío", "+5491100000000")
    first = NOW - timedelta(days=2)
    _outbound(db, a, first)
    _outbound(db, a, NOW - timedelta(hours=1))

    watch = whatsapp_watch_list(db, c.company_id, now=NOW)
    assert [w["prospect_id"] for w in watch] == [a.id]
    assert "5491128942875" in watch[0]["phones"]
    assert watch[0]["since"] == int((first - timedelta(seconds=10)).timestamp())


def test_watch_skips_paused_campaign_and_finished_sequence():
    db = _session()
    c = _campaign(db)
    a = _prospect(db, c, "Ana", "+5491128942875")
    _outbound(db, a, NOW - timedelta(hours=1))
    c.status = CampaignStatus.paused.value
    db.flush()
    assert whatsapp_watch_list(db, c.company_id, now=NOW) == []
    c.status = CampaignStatus.running.value
    a.meeting_scheduling_state = '{"meeting_done_id": 3}'
    db.flush()
    assert whatsapp_watch_list(db, c.company_id, now=NOW) == []


def test_watch_ignores_old_conversations():
    db = _session()
    c = _campaign(db)
    a = _prospect(db, c, "Ana", "+5491128942875")
    _outbound(db, a, NOW - timedelta(days=45))
    assert whatsapp_watch_list(db, c.company_id, now=NOW) == []


def test_shared_phone_goes_to_most_recent_prospect():
    db = _session()
    c = _campaign(db)
    old = _prospect(db, c, "Viejo", "+5491128942875")
    new = _prospect(db, c, "Nuevo", "+54 9 11 2894-2875")
    _outbound(db, old, NOW - timedelta(days=3))
    _outbound(db, new, NOW - timedelta(hours=2))
    watch = whatsapp_watch_list(db, c.company_id, now=NOW)
    assert [w["prospect_id"] for w in watch] == [new.id]


def test_mexico_mobile_has_both_521_and_52():
    v = phone_variants(None, "+52 1 55 1234 5678")
    assert "5215512345678" in v or "525512345678" in v
    assert {"5215512345678", "525512345678"} <= set(v)


def _inbounds(db, p):
    return db.scalars(
        select(OutreachMessage).where(
            OutreachMessage.prospect_id == p.id, OutreachMessage.direction == "inbound"
        )
    ).all()


def test_repeated_same_text_with_new_meow_id_is_kept():
    db = _session()
    c = _campaign(db)
    p = _prospect(db, c, "Odille", "+5491158071674")
    assert process_whatsapp_inbound_for_prospect(
        db,
        prospect=p,
        campaign=c,
        inbound_plain="Sos una IA?",
        whatsapp_message_id="meow:AAA111",
    )
    assert process_whatsapp_inbound_for_prospect(
        db,
        prospect=p,
        campaign=c,
        inbound_plain="Sos una IA?",
        whatsapp_message_id="meow:BBB222",
    )
    assert len(_inbounds(db, p)) == 2


def test_repeated_short_reply_with_new_wa_id_is_kept():
    db = _session()
    c = _campaign(db)
    p = _prospect(db, c, "Ana", "+5491128942875")
    assert process_whatsapp_inbound_for_prospect(
        db, prospect=p, campaign=c, inbound_plain="Dale", whatsapp_message_id="wa-web:false_1@c.us_A"
    )
    assert not process_whatsapp_inbound_for_prospect(
        db, prospect=p, campaign=c, inbound_plain="Dale", whatsapp_message_id="wa-web:false_1@c.us_A"
    )
    assert process_whatsapp_inbound_for_prospect(
        db, prospect=p, campaign=c, inbound_plain="Dale", whatsapp_message_id="wa-web:false_1@c.us_B"
    )
    assert len(_inbounds(db, p)) == 2


def test_wa_web_id_skips_text_already_registered_by_old_reader():
    db = _session()
    c = _campaign(db)
    p = _prospect(db, c, "Ana", "+5491128942875")
    assert process_whatsapp_inbound_for_prospect(db, prospect=p, campaign=c, inbound_plain="Me interesa, contame")
    assert not process_whatsapp_inbound_for_prospect(
        db, prospect=p, campaign=c, inbound_plain="Me interesa, contame", whatsapp_message_id="wa-web:false_1@c.us_C"
    )


def test_wa_web_reply_quoting_our_message_is_not_an_echo():
    db = _session()
    c = _campaign(db)
    p = _prospect(db, c, "Ana", "+5491128942875")
    p.whatsapp_assisted_draft = "¿Tenés 15 minutos esta semana para una llamada?"
    db.flush()
    out = register_whatsapp_inbound(
        db,
        prospect=p,
        campaign=c,
        message="¿Tenés 15 minutos esta semana para una llamada? Sí, el martes",
        whatsapp_message_id="wa-web:false_1@c.us_D",
        prepare_reply_draft=False,
    )
    assert out["inserted"] is True
