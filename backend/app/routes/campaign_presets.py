"""Presets reutilizables de configuración de campaña."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.database.session import get_db
from app.deps import get_company
from app.models.campaign import Campaign
from app.models.campaign_preset import CampaignPreset
from app.models.product import Product
from app.models.user import User
from app.services.campaign_presets import config_from_campaign, normalize_preset_config

router = APIRouter(tags=["campaign-presets"])


class CampaignPresetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    description: str | None = Field(default=None, max_length=500)
    config: dict = Field(default_factory=dict)
    source_campaign_id: int | None = Field(default=None, ge=1)


class CampaignPresetFromCampaign(BaseModel):
    name: str | None = Field(default=None, max_length=128)
    description: str | None = Field(default=None, max_length=500)


class CampaignPresetRead(BaseModel):
    id: int
    name: str
    description: str | None = None
    config: dict
    source_campaign_id: int | None = None
    created_by_user_id: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


def _serialize(row: CampaignPreset) -> CampaignPresetRead:
    return CampaignPresetRead(
        id=row.id,
        name=row.name,
        description=row.description,
        config=normalize_preset_config(row.config if isinstance(row.config, dict) else {}),
        source_campaign_id=row.source_campaign_id,
        created_by_user_id=row.created_by_user_id,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


@router.get(
    "/companies/{company_id}/campaign-presets",
    response_model=list[CampaignPresetRead],
)
def list_campaign_presets(
    company_id: int,
    db: Session = Depends(get_db),
    _company=Depends(get_company),
) -> list[CampaignPresetRead]:
    rows = db.scalars(
        select(CampaignPreset)
        .where(CampaignPreset.company_id == company_id)
        .order_by(CampaignPreset.created_at.desc())
    ).all()
    return [_serialize(r) for r in rows]


@router.post(
    "/companies/{company_id}/campaign-presets",
    response_model=CampaignPresetRead,
    status_code=201,
)
def create_campaign_preset(
    company_id: int,
    payload: CampaignPresetCreate,
    db: Session = Depends(get_db),
    _company=Depends(get_company),
    user: User = Depends(get_current_user),
) -> CampaignPresetRead:
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Nombre de preset requerido")

    config = normalize_preset_config(payload.config)
    source_id = payload.source_campaign_id
    if source_id:
        camp = db.get(Campaign, source_id)
        if camp is None or camp.company_id != company_id:
            raise HTTPException(status_code=404, detail="Campaña origen no encontrada")
        product = db.get(Product, camp.product_id) if camp.product_id else None
        config = normalize_preset_config(
            {
                **config_from_campaign(camp, product_name=product.name if product else None),
                **config,
            }
        )

    row = CampaignPreset(
        company_id=company_id,
        created_by_user_id=getattr(user, "id", None),
        name=name,
        description=(payload.description or "").strip() or None,
        config=config,
        source_campaign_id=source_id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _serialize(row)


@router.post(
    "/companies/{company_id}/campaigns/{campaign_id}/save-preset",
    response_model=CampaignPresetRead,
    status_code=201,
)
def save_campaign_as_preset(
    company_id: int,
    campaign_id: int,
    payload: CampaignPresetFromCampaign,
    db: Session = Depends(get_db),
    _company=Depends(get_company),
    user: User = Depends(get_current_user),
) -> CampaignPresetRead:
    camp = db.get(Campaign, campaign_id)
    if camp is None or camp.company_id != company_id:
        raise HTTPException(status_code=404, detail="Campaña no encontrada")
    product = db.get(Product, camp.product_id) if camp.product_id else None
    config = config_from_campaign(camp, product_name=product.name if product else None)
    name = (payload.name or "").strip() or f"Preset · {camp.name}"
    row = CampaignPreset(
        company_id=company_id,
        created_by_user_id=getattr(user, "id", None),
        name=name[:128],
        description=(payload.description or "").strip() or None,
        config=normalize_preset_config(config),
        source_campaign_id=camp.id,
        updated_at=datetime.now(UTC),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _serialize(row)


@router.delete(
    "/companies/{company_id}/campaign-presets/{preset_id}",
    status_code=204,
)
def delete_campaign_preset(
    company_id: int,
    preset_id: int,
    db: Session = Depends(get_db),
    _company=Depends(get_company),
) -> Response:
    row = db.get(CampaignPreset, preset_id)
    if row is None or row.company_id != company_id:
        raise HTTPException(status_code=404, detail="Preset no encontrado")
    db.delete(row)
    db.commit()
    return Response(status_code=204)
