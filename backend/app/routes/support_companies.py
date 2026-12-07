"""Nexus Support · empresas, agenda de cobros/recargas y pagos de Nexus."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.database.session import get_db
from app.models.company import Company
from app.models.ops_agenda import OpsPayment
from app.models.user import User
from app.services import ops_agenda as oa
from app.services.billing_ops import set_company_plan
from app.services.credit_plans import normalize_plan_key
from app.services.onboarding import OnboardingError, create_workspace
from app.services.support import is_nexus_support_ops
from app.services.user_offboarding import delete_account

router = APIRouter(prefix="/support/ops", tags=["support"])


class WhatsAppCommercialPatch(BaseModel):
    packet_units: int | None = Field(default=None, ge=0, le=2_000_000)
    unique_24h_limit: int | None = Field(default=None, ge=1, le=10_000_000)
    approved_destinations: list[str] | None = None
    spend_cap_usd: float | None = Field(default=None, ge=0)
    auto_paused: bool | None = None


class ProfilePatch(BaseModel):
    billing_day: int | None = Field(default=None, ge=1, le=28)
    contact_name: str | None = Field(default=None, max_length=120)
    contact_email: str | None = Field(default=None, max_length=255)
    contact_phone: str | None = Field(default=None, max_length=40)
    notes: str | None = Field(default=None, max_length=4000)


class NewCompanyBody(BaseModel):
    company_name: str = Field(min_length=1, max_length=255)
    plan: str = Field(default="custom", max_length=64)
    custom_credits: int | None = Field(default=None, ge=1, le=2_000_000)
    billing_day: int = Field(ge=1, le=28)
    first_name: str = Field(min_length=1, max_length=120)
    last_name: str = Field(default="", max_length=120)
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)
    phone: str | None = Field(default=None, max_length=40)


class PaymentBody(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    amount_usd: float | None = Field(default=None, ge=0)
    frequency: str = Field(default="monthly", pattern="^(monthly|yearly|once)$")
    next_due: date | None = None
    notes: str | None = Field(default=None, max_length=512)


def _require_ops(user: User) -> None:
    if not is_nexus_support_ops(user):
        raise HTTPException(status_code=403, detail="Solo el equipo Nexus Support puede ver esto.")


def _company(db: Session, company_id: int) -> Company:
    company = db.get(Company, company_id)
    if company is None:
        raise HTTPException(status_code=404, detail="Empresa no encontrada")
    return company


def _payment(db: Session, payment_id: int) -> OpsPayment:
    row = db.get(OpsPayment, payment_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Pago no encontrado")
    return row


@router.get("/agenda")
def get_agenda(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    _require_ops(user)
    out = oa.agenda(db)
    db.commit()
    return out


@router.get("/companies/{company_id}")
def get_company(
    company_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict:
    _require_ops(user)
    out = oa.company_detail(db, _company(db, company_id))
    db.commit()
    return out


@router.post("/companies", status_code=201)
def create_client_company(
    body: NewCompanyBody, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict:
    _require_ops(user)
    plan = normalize_plan_key(body.plan)
    if plan == "custom" and not body.custom_credits:
        raise HTTPException(status_code=400, detail="Con plan a medida indicá cuántos créditos por mes.")
    try:
        company, director = create_workspace(
            db,
            company_name=body.company_name,
            employee_count=0,
            plan=plan,
            first_name=body.first_name,
            last_name=body.last_name,
            email=str(body.email),
            password=body.password,
        )
    except OnboardingError as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e)) from e
    set_company_plan(db, company.id, plan, custom_credits=body.custom_credits if plan == "custom" else None)
    oa.update_profile(
        db,
        company.id,
        {
            "billing_day": body.billing_day,
            "contact_name": director.name,
            "contact_email": director.email,
            "contact_phone": body.phone,
        },
    )
    db.commit()
    return oa.company_detail(db, company)


@router.patch("/companies/{company_id}/profile")
def patch_company_profile(
    company_id: int,
    body: ProfilePatch,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    _require_ops(user)
    company = _company(db, company_id)
    oa.update_profile(db, company.id, body.model_dump(exclude_unset=True))
    db.commit()
    return oa.company_detail(db, company)


@router.patch("/companies/{company_id}/whatsapp")
def patch_company_whatsapp(
    company_id: int,
    body: WhatsAppCommercialPatch,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    """Asigna a mano el paquete WA, destinos y topes. Sin cobro automático."""
    _require_ops(user)
    company = _company(db, company_id)
    from app.services.whatsapp_commercial import save_commercial, snapshot

    updates = body.model_dump(exclude_unset=True)
    save_commercial(company, **updates)
    db.commit()
    db.refresh(company)
    return {"ok": True, "whatsapp": snapshot(db, company)}


@router.delete("/users/{user_id}")
def delete_user_account(
    user_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict:
    _require_ops(user)
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Cuenta no encontrada")
    result = delete_account(db, actor=user, user=target)
    return {"ok": True, **result}


@router.get("/payments")
def get_payments(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    _require_ops(user)
    rows = oa.list_payments(db)
    db.commit()
    return {"items": [oa.serialize_payment(p) for p in rows]}


@router.post("/payments")
def create_payment(
    body: PaymentBody, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict:
    _require_ops(user)
    row = OpsPayment(**body.model_dump(), active=True)
    db.add(row)
    db.commit()
    return oa.serialize_payment(row)


@router.patch("/payments/{payment_id}")
def update_payment(
    payment_id: int,
    body: PaymentBody,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    _require_ops(user)
    row = _payment(db, payment_id)
    for key, value in body.model_dump().items():
        setattr(row, key, value)
    db.commit()
    return oa.serialize_payment(row)


@router.post("/payments/{payment_id}/paid")
def pay_payment(
    payment_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict:
    _require_ops(user)
    row = oa.mark_payment_paid(db, _payment(db, payment_id))
    db.commit()
    return oa.serialize_payment(row)


@router.delete("/payments/{payment_id}")
def delete_payment(
    payment_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict:
    _require_ops(user)
    row = _payment(db, payment_id)
    row.active = False
    db.commit()
    return {"ok": True}
