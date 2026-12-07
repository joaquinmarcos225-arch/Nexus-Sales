import logging
import time

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.database.session import get_db
from app.deps import get_company
from app.models import Company
from app.models.user import User
from app.schemas.company import CompanyCreate, CompanyRead
from app.services.credit_plans import normalize_plan_key

router = APIRouter(prefix="/companies", tags=["companies"])
_logger = logging.getLogger("nexus.http")


@router.get("", response_model=list[CompanyRead])
def list_companies(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[Company]:
    """Devuelve la empresa del usuario logueado (multi-tenant por sesión)."""
    t0 = time.perf_counter()
    company = db.get(Company, user.company_id)
    rows = [company] if company else []
    _logger.info(
        "[companies] list_companies user=%s elapsed_ms=%s",
        user.id,
        int((time.perf_counter() - t0) * 1000),
    )
    return rows


@router.post("", response_model=CompanyRead, status_code=201)
def create_company(
    payload: CompanyCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Company:
    from app.services.onboarding import add_empty_wallet
    from app.services.support import is_nexus_support_ops

    if not is_nexus_support_ops(user):
        raise HTTPException(status_code=403, detail="Solo el equipo de Nexus puede dar de alta empresas desde acá.")
    company = Company(name=payload.name, employee_count=payload.employee_count, plan=normalize_plan_key(payload.plan))
    db.add(company)
    db.flush()
    add_empty_wallet(db, company)
    db.commit()
    db.refresh(company)
    return company


@router.get("/{company_id}", response_model=CompanyRead)
def retrieve_company(
    company: Company = Depends(get_company),
) -> Company:
    return company
