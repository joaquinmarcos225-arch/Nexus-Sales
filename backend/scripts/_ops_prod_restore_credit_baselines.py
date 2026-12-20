"""Restaura pools acordados y corta billing Stripe fantasma en ButtereX/Lanza/CostGuard.

Targets (pool total_balance):
  1 CostGuard 0   2 ButtereX 0   3 Lanza 0   4 Humand 0
  5 Uber 27       6 Contractia 10   7 CIE 30   8 Gun Dynasty 30

  NEXUS_APPLY=1 python scripts/_ops_prod_restore_credit_baselines.py
"""
from __future__ import annotations

import os
import sys

from sqlalchemy import select

from app.database.session import SessionLocal
from app.models.company import Company
from app.models.seller_allocation import SellerCreditAllocation
from app.services.credit_ledger import record_credit_ledger
from app.services.credits import ensure_wallet, get_wallet_totals

TARGET_POOL: dict[int, int] = {
    1: 0,
    2: 0,
    3: 0,
    4: 0,
    5: 27,
    6: 10,
    7: 30,
    8: 30,
}

REVOKE_STRIPE_FAKE = {1, 2, 3}
APPLY = os.getenv("NEXUS_APPLY", "0").strip().lower() in ("1", "true", "yes", "on")


def _set_pool(db, company_id: int, target: int, *, note: str) -> None:
    company = db.get(Company, company_id)
    if company is None:
        return
    _, total, assigned, _ = get_wallet_totals(db, company_id)
    target = max(int(target), int(assigned))
    delta = target - int(total)
    if delta == 0:
        return
    wallet = ensure_wallet(db, company)
    wallet.total_balance = target
    record_credit_ledger(
        db,
        company_id=company_id,
        kind="reconcile",
        amount=delta,
        note=note[:500],
        actor_user_id=None,
    )
    db.flush()


def main() -> int:
    db = SessionLocal()
    try:
        for cid, target in sorted(TARGET_POOL.items()):
            co = db.get(Company, cid)
            if co is None:
                print("missing_company", cid)
                continue
            try:
                _, total, assigned, unassigned = get_wallet_totals(db, cid)
            except Exception as exc:
                print("no_wallet", cid, exc)
                continue
            print(
                "before",
                cid,
                co.name[:20],
                f"pool={total}",
                f"assigned={assigned}",
                f"target={target}",
            )
        if not APPLY:
            print("dry_run=1 set NEXUS_APPLY=1")
            return 0
        note = "Ops restore baselines 2026-12-20 (post Stripe fantasma)"
        for cid, target in TARGET_POOL.items():
            _set_pool(db, cid, target, note=note)
        for cid in REVOKE_STRIPE_FAKE:
            co = db.get(Company, cid)
            if co is None:
                continue
            co.billing_status = "none"
            co.billing_provider = None
            co.stripe_subscription_id = None
            co.stripe_customer_id = None
            co.billing_period_end = None
            if cid == 1:
                co.plan = "custom"
            else:
                co.plan = "custom"
        db.flush()
        for cid in TARGET_POOL:
            co = db.get(Company, cid)
            if co is None:
                continue
            _, total, assigned, _ = get_wallet_totals(db, cid)
            print("after", cid, co.name[:20], f"pool={total}", f"assigned={assigned}", co.billing_status, co.billing_provider)
        db.commit()
        return 0
    except Exception as exc:
        db.rollback()
        print("error", type(exc).__name__, str(exc)[:400])
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())