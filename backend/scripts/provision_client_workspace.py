"""Alta de empresa cliente + owner (plan custom). Dry-run por defecto.

Uso (desde backend/, con DATABASE_URL de prod en el entorno):

  set COMPANY_NAME=Promotora F1 ...
  set OWNER_EMAIL=sdr@cliente.com
  set OWNER_PASSWORD=...
  set CUSTOM_CREDITS=150
  python scripts/provision_client_workspace.py

  set NEXUS_PROVISION_APPLY=1
  python scripts/provision_client_workspace.py
"""

from __future__ import annotations

import os
import sys

from sqlalchemy import select

from app.database.session import SessionLocal
from app.models.user import User
from app.services import ops_agenda as oa
from app.services.billing_ops import set_company_plan
from app.services.onboarding import OnboardingError, create_workspace

APPLY = os.getenv("NEXUS_PROVISION_APPLY", "0").strip() in ("1", "true", "yes", "on")


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name) or default).strip()


def main() -> int:
    company_name = _env("COMPANY_NAME")
    email = _env("OWNER_EMAIL").lower()
    password = _env("OWNER_PASSWORD")
    first = _env("OWNER_FIRST_NAME", "Owner")
    last = _env("OWNER_LAST_NAME", "")
    try:
        credits = int(_env("CUSTOM_CREDITS", "150"))
    except ValueError:
        print("error=invalid CUSTOM_CREDITS")
        return 1
    try:
        billing_day = int(_env("BILLING_DAY", "15"))
    except ValueError:
        billing_day = 15

    if not company_name or not email:
        print("error=need COMPANY_NAME and OWNER_EMAIL")
        return 1

    db = SessionLocal()
    try:
        existing = db.scalars(select(User).where(User.email == email)).first()
        if existing:
            print(f"exists email={email} company_id={existing.company_id} user_id={existing.id}")
            return 0

        if not password:
            print("dry_run=1 reason=set OWNER_PASSWORD to preview apply")
            print(
                f"would_create company={company_name!r} owner={email!r} credits={credits} billing_day={billing_day}"
            )
            return 0

        if not APPLY:
            print(
                f"dry_run=1 would_create company={company_name!r} owner={email!r} credits={credits} "
                "apply_with NEXUS_PROVISION_APPLY=1"
            )
            return 0

        company, director = create_workspace(
            db,
            company_name=company_name,
            employee_count=0,
            plan="custom",
            first_name=first,
            last_name=last,
            email=email,
            password=password,
        )
        set_company_plan(db, company.id, "custom", custom_credits=credits)
        oa.update_profile(
            db,
            company.id,
            {
                "billing_day": billing_day,
                "contact_name": director.name,
                "contact_email": director.email,
                "contact_phone": _env("OWNER_PHONE") or None,
            },
        )
        db.commit()
        print(f"ok company_id={company.id} user_id={director.id} email={email} credits_cycle={credits}")
        return 0
    except OnboardingError as e:
        db.rollback()
        print(f"error=onboarding {e}")
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())