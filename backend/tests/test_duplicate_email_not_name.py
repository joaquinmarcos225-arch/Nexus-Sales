"""Con email distinto no reutilizar prospecto por mismo nombre+empresa."""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.models.campaign import Campaign
from app.models.company import Company
from app.models.enums import ProspectStatus, UserRole
from app.models.product import Product
from app.models.prospect import Prospect
from app.models.user import User
from app.services.prospect_ingestion import find_duplicate_in_campaign


def _session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def test_different_email_does_not_match_name_company():
    db = _session()
    co = Company(name="Co", employee_count=5, plan="starter")
    db.add(co)
    db.flush()
    user = User(
        company_id=co.id,
        email="sdr@test.com",
        first_name="S",
        last_name="T",
        name="S T",
        role=UserRole.sdr.value,
        password_hash="x",
    )
    product = Product(company_id=co.id, name="P", description="d", is_active=True)
    db.add_all([user, product])
    db.flush()
    camp = Campaign(
        company_id=co.id,
        seller_id=user.id,
        product_id=product.id,
        name="Ind",
        prospect_count=10,
        calendar_link="https://cal.test",
        timezone="America/Argentina/Buenos_Aires",
        available_hours="9-18",
        tone="profesional",
        estimated_meetings_min=1,
        estimated_meetings_max=2,
        estimated_cost_min=1,
        estimated_cost_max=2,
    )
    db.add(camp)
    db.flush()
    existing = Prospect(
        company_id=co.id,
        campaign_id=camp.id,
        name="Joaquin Fernandez",
        company_name="Costguard",
        role="CTO",
        email="joaquinmarcos225@gmail.com",
        status=ProspectStatus.meeting_booked.value,
        compatibility_score=80,
        interest_probability=50,
    )
    db.add(existing)
    db.flush()

    hit = find_duplicate_in_campaign(
        db,
        campaign_id=camp.id,
        linkedin_url=None,
        name="Joaquin Fernandez",
        company_name="Costguard",
        email="fernandezjoaquinjose@gmail.com",
    )
    assert hit is None

    same_mail = find_duplicate_in_campaign(
        db,
        campaign_id=camp.id,
        linkedin_url=None,
        name="Otro Nombre",
        company_name="Otra",
        email="joaquinmarcos225@gmail.com",
    )
    assert same_mail is not None and same_mail.id == existing.id
