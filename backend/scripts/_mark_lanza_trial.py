"""Marca solo empresas de prueba (Lanza / Joan) como trial — no bloqueo por plan."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import or_, select

from app.database.session import SessionLocal
from app.models.company import Company
from app.models.user import User
from app.services.ops_agenda import company_skips_plan_payment_block, credits_block

# Nunca tocar CostGuard / ops por nombre ambiguo.
_SKIP_NAMES = ("costguard", "nexus support", "nexus ops")


def _is_opsish(name: str) -> bool:
    n = (name or "").strip().lower()
    return any(s in n for s in _SKIP_NAMES)


def main() -> int:
    db = SessionLocal()
    try:
        companies: list[Company] = list(
            db.scalars(select(Company).where(Company.name.ilike("%lanza%"))).all()
        )
        joan_users = list(
            db.scalars(
                select(User).where(
                    or_(
                        User.email.ilike("%joan%"),
                        User.name.ilike("%joan garcia%"),
                        User.first_name.ilike("joan"),
                    )
                )
            ).all()
        )
        for u in joan_users:
            co = db.get(Company, u.company_id) if u.company_id else None
            if co is None or _is_opsish(co.name):
                continue
            if co not in companies:
                companies.append(co)

        companies = [c for c in companies if not _is_opsish(c.name)]
        if not companies:
            print("ERROR no trial company found (Lanza / Joan fuera de CostGuard)")
            return 1

        for co in companies:
            co.billing_status = "trialing"
            if not (co.billing_provider or "").strip() or (co.billing_provider or "").lower() in {
                "none",
                "ops",
            }:
                co.billing_provider = "dev"
            db.flush()
            blocked = credits_block(db, co)
            print(
                f"company_id={co.id} name={co.name!r} status={co.billing_status} "
                f"provider={co.billing_provider} skip={company_skips_plan_payment_block(co)} "
                f"blocked={blocked}"
            )
        db.commit()
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
