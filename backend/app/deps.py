from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session, joinedload

from app.auth.deps import get_current_user
from app.core.tenant_scope import deny_cross_tenant, user_belongs_to_company
from app.database.session import get_db
from app.models import Company
from app.models.campaign import Campaign
from app.models.product import Product
from app.models.prospect import Prospect
from app.models.user import User


def get_company(
    company_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Company:
    company = db.get(Company, company_id)
    if company is None or not user_belongs_to_company(user, company_id):
        raise HTTPException(status_code=404, detail="Empresa no encontrada")
    return company


def get_product(
    product_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Product:
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    deny_cross_tenant(
        user=user,
        resource_company_id=int(product.company_id),
        not_found_detail="Producto no encontrado",
    )
    return product


def get_campaign(
    campaign_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Campaign:
    campaign = db.get(Campaign, campaign_id, options=[joinedload(Campaign.product)])
    if campaign is None:
        raise HTTPException(status_code=404, detail="Campaña no encontrada")
    deny_cross_tenant(
        user=user,
        resource_company_id=int(campaign.company_id),
        not_found_detail="Campaña no encontrada",
    )
    from app.services.campaign_visibility import assert_campaign_access

    assert_campaign_access(user, campaign)
    return campaign


def get_prospect(
    prospect_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Prospect:
    prospect = db.get(Prospect, prospect_id)
    if prospect is None:
        raise HTTPException(status_code=404, detail="Prospecto no encontrado")
    deny_cross_tenant(
        user=user,
        resource_company_id=int(prospect.company_id),
        not_found_detail="Prospecto no encontrado",
    )
    return prospect
