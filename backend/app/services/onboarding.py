"""Alta de workspace (empresa + directora) sin depender del seed demo."""

from __future__ import annotations

import os

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.company import Company
from app.models.credit_wallet import CreditWallet
from app.models.enums import UserRole
from app.models.product import Product
from app.models.user import User
from app.services.credit_ledger import record_credit_ledger
from app.services.credit_plans import normalize_plan_key, plan_definition


class OnboardingError(Exception):
    pass


def workspace_signup_allowed() -> bool:
    return (os.getenv("NEXUS_ALLOW_WORKSPACE_SIGNUP") or "").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    )


def add_empty_wallet(db: Session, company: Company) -> CreditWallet:
    """Empresa nueva arranca sin créditos: se activan cuando Nexus registra el pago del plan."""
    wallet = CreditWallet(company_id=company.id, total_balance=0, plan_cycle_key=None, plan_last_credited_at=None)
    db.add(wallet)
    plan_def = plan_definition(company.plan)
    record_credit_ledger(
        db,
        company_id=company.id,
        kind="plan_seed",
        amount=0,
        note=f"Alta {plan_def.label}: sin créditos hasta que Nexus registre el pago del plan",
    )
    return wallet


def register_workspace(
    db: Session,
    *,
    company_name: str,
    employee_count: int,
    plan: str,
    first_name: str,
    last_name: str,
    email: str,
    password: str,
) -> tuple[Company, User]:
    if not workspace_signup_allowed():
        raise OnboardingError(
            "El registro de empresas está deshabilitado. Contactá a soporte Nexus."
        )
    return create_workspace(
        db,
        company_name=company_name,
        employee_count=employee_count,
        plan=plan,
        first_name=first_name,
        last_name=last_name,
        email=email,
        password=password,
    )


def create_workspace(
    db: Session,
    *,
    company_name: str,
    employee_count: int,
    plan: str,
    first_name: str,
    last_name: str,
    email: str,
    password: str,
) -> tuple[Company, User]:
    name = company_name.strip()
    if not name:
        raise OnboardingError("Nombre de empresa requerido")

    email_norm = email.strip().lower()
    existing_user = db.scalars(select(User).where(User.email == email_norm)).first()
    if existing_user:
        raise OnboardingError("Ya existe un usuario con ese email")

    plan_key = normalize_plan_key(plan)
    company = Company(name=name, employee_count=max(0, int(employee_count)), plan=plan_key)
    db.add(company)
    db.flush()

    add_empty_wallet(db, company)

    product = Product(
        company_id=company.id,
        name="Mi producto",
        description="Describí qué vende tu empresa en Productos.",
        value_proposition="Completá la propuesta de valor en Configuración → Productos.",
        target_notes="",
        is_active=True,
    )
    db.add(product)

    user = User(
        company_id=company.id,
        first_name=first_name.strip(),
        last_name=last_name.strip(),
        name=f"{first_name.strip()} {last_name.strip()}".strip(),
        email=email_norm,
        password_hash=hash_password(password),
        role=UserRole.owner.value,
        is_active=True,
    )
    db.add(user)
    db.flush()

    from app.services.manual_sequence_kickoff import ensure_individual_container_for_company

    ensure_individual_container_for_company(db, company_id=company.id)

    return company, user
