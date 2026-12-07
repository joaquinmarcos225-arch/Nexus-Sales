"""Follow-up manual desde Pipeline (1 crédito)."""

from unittest.mock import patch

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.models.campaign import Campaign
from app.models.company import Company
from app.models.enums import ProspectStatus, UserRole
from app.models.product import Product
from app.models.prospect import Prospect
from app.models.seller_allocation import SellerCreditAllocation
from app.models.user import User
from app.services.credits import CreditError
from app.services.pipeline_followup import PipelineFollowupError, trigger_pipeline_followup


def _session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def _bundle(db):
    company = Company(name="Test Co", employee_count=10, plan="starter")
    db.add(company)
    db.flush()
    product = Product(
        company_id=company.id,
        name="Producto",
        description="Desc",
        value_proposition="VP",
        is_active=True,
    )
    sdr = User(
        company_id=company.id,
        email="sdr@test.com",
        first_name="S",
        last_name="D",
        name="SDR",
        role=UserRole.sdr.value,
        password_hash="x",
    )
    db.add_all([product, sdr])
    db.flush()
    campaign = Campaign(
        company_id=company.id,
        seller_id=sdr.id,
        product_id=product.id,
        name="Camp",
        prospect_count=5,
        calendar_link="",
        timezone="America/Argentina/Buenos_Aires",
        available_hours="9-18",
        tone="profesional",
        estimated_meetings_min=1,
        estimated_meetings_max=2,
        estimated_cost_min=1,
        estimated_cost_max=2,
        sender_name="SDR",
        post_sequence_followup_enabled=False,
    )
    prospect = Prospect(
        company_id=company.id,
        campaign_id=0,
        name="Ana Test",
        company_name="Acme",
        role="CEO",
        status=ProspectStatus.compatible.value,
        commercial_state="prospeccion",
        compatibility_score=0,
        interest_probability=0,
    )
    db.add(campaign)
    db.flush()
    prospect.campaign_id = campaign.id
    db.add(
        SellerCreditAllocation(
            company_id=company.id,
            seller_id=sdr.id,
            allocated_balance=5,
            used_balance=0,
        )
    )
    db.add(prospect)
    db.commit()
    db.refresh(campaign)
    db.refresh(prospect)
    return company, campaign, prospect, sdr


@patch("app.services.pipeline_followup._PIPELINE_MANUAL_FOLLOWUP_ENABLED", True)
@patch("app.services.pipeline_followup.om.is_outreach_simulation_disabled", return_value=False)
@patch("app.services.pipeline_followup.openai_service.generate_followup_message", return_value="Hola Ana")
def test_trigger_pipeline_followup_charges_credit_and_increments_count(mock_ai, _mock_sim):
    db = _session()
    _company, campaign, prospect, sdr = _bundle(db)
    row = db.scalars(
        select(SellerCreditAllocation).where(SellerCreditAllocation.seller_id == sdr.id)
    ).first()

    result = trigger_pipeline_followup(
        db,
        prospect=prospect,
        campaign=campaign,
        actor_user_id=sdr.id,
        education="ctx",
    )
    db.commit()
    db.refresh(row)
    db.refresh(prospect)

    assert result["ok"] is True
    assert result["credits_charged"] == 1
    assert row.used_balance == 1
    assert prospect.followup_count == 1
    mock_ai.assert_called_once()


@patch("app.services.pipeline_followup._PIPELINE_MANUAL_FOLLOWUP_ENABLED", True)
def test_trigger_pipeline_followup_rejects_postergado():
    db = _session()
    _company, campaign, prospect, sdr = _bundle(db)
    prospect.sequence_group = "postergado"
    db.commit()

    try:
        trigger_pipeline_followup(
            db,
            prospect=prospect,
            campaign=campaign,
            actor_user_id=sdr.id,
        )
        assert False, "expected PipelineFollowupError"
    except PipelineFollowupError as exc:
        assert "postergado" in str(exc).lower()


@patch("app.services.pipeline_followup._PIPELINE_MANUAL_FOLLOWUP_ENABLED", True)
@patch("app.services.pipeline_followup.om.is_outreach_simulation_disabled", return_value=False)
@patch("app.services.pipeline_followup.openai_service.generate_followup_message", return_value="Hola")
def test_trigger_pipeline_followup_insufficient_credits(_mock_ai, _mock_sim):
    db = _session()
    _company, campaign, prospect, sdr = _bundle(db)
    row = db.scalars(
        select(SellerCreditAllocation).where(SellerCreditAllocation.seller_id == sdr.id)
    ).first()
    row.used_balance = row.allocated_balance
    db.commit()

    try:
        trigger_pipeline_followup(
            db,
            prospect=prospect,
            campaign=campaign,
            actor_user_id=sdr.id,
        )
        assert False, "expected CreditError"
    except CreditError as exc:
        assert "insuficientes" in str(exc).lower()


def test_trigger_pipeline_followup_disabled_from_pipeline_view():
    db = _session()
    _company, campaign, prospect, sdr = _bundle(db)

    try:
        trigger_pipeline_followup(
            db,
            prospect=prospect,
            campaign=campaign,
            actor_user_id=sdr.id,
        )
        assert False, "expected PipelineFollowupError"
    except PipelineFollowupError as exc:
        assert "pipeline" in str(exc).lower()
