"""Progreso de contacto: 0% hasta un envío real de la secuencia."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.models.campaign import Campaign
from app.models.company import Company
from app.models.enums import ProspectStatus, UserRole
from app.models.outreach import OutreachMessage
from app.models.product import Product
from app.models.prospect import Prospect
from app.models.user import User
from app.services.outreach_metrics import distinct_prospects_contacted_campaign


def _session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def _seed(db):
    company = Company(name="Acme", plan="starter", employee_count=5)
    db.add(company)
    db.flush()
    user = User(
        company_id=company.id,
        email="sdr@test.com",
        first_name="SDR",
        last_name="Test",
        name="SDR Test",
        role=UserRole.sdr.value,
        password_hash="x",
    )
    product = Product(company_id=company.id, name="Prod", description="d", is_active=True)
    db.add_all([user, product])
    db.flush()
    campaign = Campaign(
        company_id=company.id,
        seller_id=user.id,
        product_id=product.id,
        name="Camp",
        prospect_count=1,
        calendar_link="https://cal.example.com",
        timezone="America/Argentina/Buenos_Aires",
        available_hours="9-18",
        tone="profesional",
        estimated_meetings_min=1,
        estimated_meetings_max=3,
        estimated_cost_min=10,
        estimated_cost_max=30,
    )
    db.add(campaign)
    db.flush()
    prospect = Prospect(
        company_id=company.id,
        campaign_id=campaign.id,
        name="Nuevo Lead",
        email="lead@test.com",
        company_name="Test Co",
        role="CEO",
        status=ProspectStatus.imported.value,
        compatibility_score=80,
        interest_probability=50,
    )
    db.add(prospect)
    db.flush()
    return campaign, prospect


def _outbound(db, prospect, *, created_at, **kw):
    msg = OutreachMessage(
        prospect_id=prospect.id,
        campaign_id=prospect.campaign_id,
        sender_type=kw.get("sender_type", "ai"),
        message=kw.get("message", "Hola"),
        channel=kw.get("channel", "whatsapp"),
        direction="outbound",
        is_testing=kw.get("is_testing", False),
        gmail_message_id=kw.get("gmail_message_id"),
        whatsapp_message_id=kw.get("whatsapp_message_id"),
        linkedin_message_id=kw.get("linkedin_message_id"),
    )
    db.add(msg)
    db.flush()
    msg.created_at = created_at
    db.flush()
    return msg


def test_added_prospect_without_sequence_is_not_contacted():
    db = _session()
    campaign, prospect = _seed(db)
    leftover_at = datetime(2026, 11, 1, 12, 0, tzinfo=UTC)
    _outbound(
        db,
        prospect,
        created_at=leftover_at,
        whatsapp_message_id="wamid-old",
        message="[WhatsApp · leftover]",
    )
    assert prospect.sequence_started_at is None
    assert distinct_prospects_contacted_campaign(db, campaign.id) == 0


def test_started_sequence_without_real_send_is_not_contacted():
    db = _session()
    campaign, prospect = _seed(db)
    started = datetime(2026, 11, 2, 12, 0, tzinfo=UTC)
    prospect.sequence_started_at = started
    _outbound(
        db,
        prospect,
        created_at=started + timedelta(minutes=1),
        message="[Borrador Gmail · primer contacto automático]\nHola",
        channel="email",
        sender_type="system",
    )
    assert distinct_prospects_contacted_campaign(db, campaign.id) == 0


def test_subsecond_before_sequence_clock_still_counts_same_second():
    db = _session()
    campaign, prospect = _seed(db)
    started = datetime(2026, 11, 2, 12, 0, 0, 500000, tzinfo=UTC)
    prospect.sequence_started_at = started
    _outbound(
        db,
        prospect,
        created_at=datetime(2026, 11, 2, 12, 0, 0, 0, tzinfo=UTC),
        whatsapp_message_id="wamid-ms",
        message="[WhatsApp · secuencia Día 1]\nHola",
    )
    assert distinct_prospects_contacted_campaign(db, campaign.id) == 1


def test_linkedin_mark_sent_before_reanchored_clock_still_counts():
    """Primer LI confirmado segundos antes de sequence_started_at mal reanclado."""
    db = _session()
    campaign, prospect = _seed(db)
    started = datetime(2026, 11, 2, 12, 0, 5, tzinfo=UTC)
    prospect.sequence_started_at = started
    _outbound(
        db,
        prospect,
        created_at=datetime(2026, 11, 2, 12, 0, 0, tzinfo=UTC),
        message="[LinkedIn · enviado por SDR]\nHola",
        channel="linkedin",
        sender_type="user",
    )
    assert distinct_prospects_contacted_campaign(db, campaign.id) == 1


def test_real_send_after_sequence_start_counts():
    db = _session()
    campaign, prospect = _seed(db)
    started = datetime(2026, 11, 2, 12, 0, tzinfo=UTC)
    prospect.sequence_started_at = started
    _outbound(
        db,
        prospect,
        created_at=started - timedelta(hours=2),
        whatsapp_message_id="wamid-old",
        message="viejo",
    )
    assert distinct_prospects_contacted_campaign(db, campaign.id) == 0
    _outbound(
        db,
        prospect,
        created_at=started + timedelta(minutes=2),
        whatsapp_message_id="wamid-new",
        message="[WhatsApp · secuencia Día 1]\nHola",
    )
    assert distinct_prospects_contacted_campaign(db, campaign.id) == 1
