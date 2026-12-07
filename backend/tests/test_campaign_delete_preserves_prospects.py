"""Borrar campaña: contactos en Base de prospectos; campaña sale del listado."""

from sqlalchemy import func, select

from app.models.campaign import Campaign
from app.models.prospect import Prospect
from app.routes.campaigns import delete_campaign, list_company_campaigns
from app.services.campaign_delete import relocate_prospects_when_campaign_deleted
from app.services.prospect_base_campaign import PROSPECT_BASE_NAME


def test_prospect_base_container_hidden_from_campaign_list():
    from tests.test_explorar import _session, _setup as base

    from app.models.company import Company
    from app.models.product import Product
    from app.models.user import User
    from app.services.prospect_base_campaign import get_or_create_prospect_base_container

    db = _session()
    company_id, user_id = base(db)
    user = db.get(User, user_id)
    company = db.get(Company, company_id)
    product = Product(company_id=company_id, name="P", description="x", is_active=True)
    db.add(product)
    db.flush()
    get_or_create_prospect_base_container(
        db, company_id=company_id, product=product, operator=user
    )
    db.commit()
    out = list_company_campaigns(company_id=company_id, db=db, _company=company, user=user)
    names = {c.name for c in out}
    assert PROSPECT_BASE_NAME not in names


def test_relocate_prospects_on_campaign_delete():
    from tests.test_explorar import _session, _setup as base

    db = _session()
    company_id, user_id = base(db, credits=5)
    from app.models.product import Product

    product = Product(company_id=company_id, name="Prod", description="x", is_active=True)
    db.add(product)
    db.flush()
    camp = Campaign(
        company_id=company_id,
        seller_id=user_id,
        product_id=product.id,
        name="Campaña borrable",
        prospect_count=3,
        status="ready",
        calendar_link="https://calendar.google.com/",
        timezone="America/Argentina/Buenos_Aires",
        available_hours="Lun-Vie 09:00-18:00",
        tone="profesional",
        estimated_meetings_min=0,
        estimated_meetings_max=0,
        estimated_cost_min=0,
        estimated_cost_max=0,
        estimated_avg_cost_per_meeting=0.0,
    )
    db.add(camp)
    db.flush()
    p = Prospect(
        company_id=company_id,
        campaign_id=camp.id,
        name="Test Contact",
        company_name="Acme",
        status="nuevo",
        compatibility_score=80,
        interest_probability=50,
    )
    db.add(p)
    db.commit()

    n = relocate_prospects_when_campaign_deleted(db, camp)
    assert n == 1
    db.refresh(p)
    assert p.campaign_id != camp.id
    container = db.scalars(
        select(Campaign).where(
            Campaign.company_id == company_id,
            Campaign.name == PROSPECT_BASE_NAME,
        )
    ).one()
    assert p.campaign_id == container.id
    assert p.origin_campaign_id == camp.id
    assert p.sequence_paused is True

    delete_campaign(db=db, campaign=camp)
    assert db.get(Prospect, p.id) is not None
    alive = db.scalar(
        select(func.count()).select_from(Prospect).where(Prospect.company_id == company_id)
    )
    assert int(alive or 0) >= 1
    assert db.get(Campaign, camp.id) is None


def test_whatsapp_dispatch_does_not_block_campaign_delete():
    from tests.test_explorar import _session, _setup as base

    from app.models.product import Product
    from app.models.whatsapp_dispatch import WhatsAppDispatch

    db = _session()
    company_id, user_id = base(db, credits=5)
    product = Product(company_id=company_id, name="Prod2", description="x", is_active=True)
    db.add(product)
    db.flush()
    camp = Campaign(
        company_id=company_id,
        seller_id=user_id,
        product_id=product.id,
        name="WA campaña",
        prospect_count=1,
        status="ready",
        calendar_link="https://calendar.google.com/",
        timezone="America/Argentina/Buenos_Aires",
        available_hours="Lun-Vie 09:00-18:00",
        tone="profesional",
        estimated_meetings_min=0,
        estimated_meetings_max=0,
        estimated_cost_min=0,
        estimated_cost_max=0,
        estimated_avg_cost_per_meeting=0.0,
    )
    db.add(camp)
    db.flush()
    p = Prospect(
        company_id=company_id,
        campaign_id=camp.id,
        name="WA Contact",
        company_name="Acme",
        status="contacted",
        compatibility_score=80,
        interest_probability=50,
    )
    db.add(p)
    db.flush()
    db.add(
        WhatsAppDispatch(
            company_id=company_id,
            prospect_id=p.id,
            campaign_id=camp.id,
            destination_digits="5491112345678",
        )
    )
    db.commit()
    cid = int(camp.id)

    delete_campaign(db=db, campaign=camp)
    db.commit()

    assert db.get(Campaign, cid) is None
    assert db.get(Prospect, p.id) is not None
    disp = db.scalars(select(WhatsAppDispatch).where(WhatsAppDispatch.prospect_id == p.id)).first()
    assert disp is not None
    assert int(disp.campaign_id) != cid
