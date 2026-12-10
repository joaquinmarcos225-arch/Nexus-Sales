"""CIE trial: alta workspace + mover 30 créditos desde joaquin@costguard.com.ar.

Dry-run por defecto. Prod: DATABASE_URL de Railway + NEXUS_CIE_APPLY=1.

Genera contraseña si CIE_OWNER_PASSWORD no está definida (solo al aplicar).
"""

from __future__ import annotations

import os
import secrets
import string
import sys

from sqlalchemy import select

from app.database.session import SessionLocal
from app.models.user import User
from app.services import ops_agenda as oa
from app.services.billing_ops import set_company_plan
from app.services.credits import (
    CreditError,
    consume_user_credits,
    get_user_available_credits,
    get_wallet_totals,
    top_up_company,
)
from app.services.onboarding import OnboardingError, create_workspace

APPLY = os.getenv("NEXUS_CIE_APPLY", "0").strip() in ("1", "true", "yes", "on")
COMPANY_NAME = "CIE"
OWNER_EMAIL = "sviveros@cie.com.mx"
JOAQUIN_EMAIL = "joaquin@costguard.com.ar"
CREDITS = 30
TRANSFER_NOTE = "Trial CIE: transferencia desde créditos Joaquín (CostGuard prod)"


def _gen_password() -> str:
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(14)) + "a1"


def main() -> int:
    db = SessionLocal()
    try:
        existing = db.scalars(select(User).where(User.email == OWNER_EMAIL.lower())).first()
        if existing:
            print(f"exists owner email={OWNER_EMAIL} company_id={existing.company_id} user_id={existing.id}")
            cie_user = existing
            company_id = int(existing.company_id)
        else:
            cie_user = None
            company_id = None

        joaquin = db.scalars(select(User).where(User.email == JOAQUIN_EMAIL)).first()
        if joaquin is None:
            print(f"error=joaquin_not_found {JOAQUIN_EMAIL}")
            return 1
        j_avail = get_user_available_credits(db, joaquin.company_id, joaquin.id)
        print(f"inspect joaquin available={j_avail} need={CREDITS}")

        if not APPLY:
            print(
                f"dry_run=1 would_create_company={not existing} transfer={CREDITS} "
                "apply_with NEXUS_CIE_APPLY=1"
            )
            return 0

        if j_avail < CREDITS:
            print(f"error=joaquin_insufficient available={j_avail}")
            return 1

        password = (os.getenv("CIE_OWNER_PASSWORD") or "").strip() or _gen_password()

        if cie_user is None:
            company, director = create_workspace(
                db,
                company_name=COMPANY_NAME,
                employee_count=0,
                plan="custom",
                first_name="Pendiente",
                last_name="CIE",
                email=OWNER_EMAIL,
                password=password,
            )
            set_company_plan(db, company.id, "custom", custom_credits=CREDITS)
            oa.update_profile(
                db,
                company.id,
                {
                    "billing_day": 15,
                    "contact_name": director.name,
                    "contact_email": director.email,
                    "contact_phone": None,
                },
            )
            cie_user = director
            company_id = int(company.id)
        else:
            password = "(cuenta ya existía — contraseña no cambiada)"

        consume_user_credits(
            db,
            joaquin.company_id,
            joaquin.id,
            CREDITS,
            reason=TRANSFER_NOTE,
            actor_user_id=joaquin.id,
        )
        top_up_company(
            db,
            company_id,
            CREDITS,
            actor_user_id=joaquin.id,
            note=TRANSFER_NOTE,
        )
        db.commit()

        _, c_total, _, c_free = get_wallet_totals(db, company_id)
        j_avail2 = get_user_available_credits(db, joaquin.company_id, joaquin.id)
        print(f"ok company_id={company_id} owner_id={cie_user.id} owner_email={OWNER_EMAIL}")
        print(f"cie_pool_total={c_total} cie_pool_unassigned={c_free} joaquin_available_after={j_avail2}")
        print(f"login_password={password}")
        return 0
    except (OnboardingError, CreditError) as e:
        db.rollback()
        print(f"error={type(e).__name__} {e}")
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())