"""READ-ONLY: wallets Nexus por empresa (prod via railway ssh)."""
from __future__ import annotations

from sqlalchemy import select

from app.database.session import SessionLocal
from app.models.company import Company
from app.models.seller_allocation import SellerCreditAllocation
from app.models.user import User
from app.services.credits import get_wallet_totals

db = SessionLocal()
try:
    companies = db.scalars(select(Company).order_by(Company.id)).all()
    grand_pool = 0
    grand_idle = 0
    print("id\tcompany\tplan\tpool\tassigned\tunassigned\tidle\tusers_sample")
    for co in companies:
        try:
            _, total, assigned, unassigned = get_wallet_totals(db, co.id)
        except Exception:
            print(f"{co.id}\t{co.name}\t{co.plan}\t(no wallet)")
            continue
        rows = db.scalars(
            select(SellerCreditAllocation).where(SellerCreditAllocation.company_id == co.id)
        ).all()
        personal_idle = sum(
            max(0, int(r.allocated_balance or 0) - int(r.used_balance or 0)) for r in rows
        )
        idle = int(unassigned) + int(personal_idle)
        grand_pool += total
        grand_idle += idle
        users = db.scalars(select(User).where(User.company_id == co.id).limit(3)).all()
        emails = ",".join((u.email or "")[:28] for u in users)
        print(
            f"{co.id}\t{co.name}\t{co.plan}\t{total}\t{assigned}\t{unassigned}\t{idle}\t{emails}"
        )
    print("TOTAL_POOL", grand_pool, "TOTAL_IDLE", grand_idle)
finally:
    db.close()