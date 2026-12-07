"""Cobra a Joan los créditos de la búsqueda ya hecha (campaña 12 / Lanza)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import select

from app.database.session import SessionLocal
from app.models.campaign import Campaign
from app.models.seller_allocation import SellerCreditAllocation
from app.models.user import User
from app.services.credits import (
    ensure_campaign_search_credits_charged,
    get_user_available_credits,
)


def main() -> int:
    db = SessionLocal()
    try:
        joan = db.scalars(select(User).where(User.email.ilike("%joan%"))).first()
        if joan is None:
            print("ERROR no joan")
            return 1
        camps = list(
            db.scalars(
                select(Campaign).where(
                    Campaign.company_id == joan.company_id,
                    Campaign.seller_id == joan.id,
                )
            ).all()
        )
        total_charged = 0
        for c in camps:
            if "individual" in (c.name or "").lower():
                continue
            n = ensure_campaign_search_credits_charged(db, c)
            print(f"campaign_id={c.id} name={c.name!r} charged={n}")
            total_charged += n
        db.commit()
        alloc = db.scalars(
            select(SellerCreditAllocation).where(
                SellerCreditAllocation.company_id == joan.company_id,
                SellerCreditAllocation.seller_id == joan.id,
            )
        ).first()
        avail = get_user_available_credits(db, joan.company_id, joan.id)
        print(
            {
                "total_charged": total_charged,
                "available": avail,
                "allocated": int(alloc.allocated_balance) if alloc else None,
                "used": int(alloc.used_balance) if alloc else None,
            }
        )
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
