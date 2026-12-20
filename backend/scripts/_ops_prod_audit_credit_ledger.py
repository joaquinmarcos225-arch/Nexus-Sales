"""READ-ONLY: historial credit_ledger por empresa (prod)."""
from __future__ import annotations

from sqlalchemy import select

from app.database.session import SessionLocal
from app.models.company import Company
from app.models.credit_ledger import CreditLedgerEntry
from app.models.credit_wallet import CreditWallet
from app.models.user import User
from app.models.billing_ops_cycle import BillingOpsCycle

db = SessionLocal()
try:
    companies = {c.id: c for c in db.scalars(select(Company)).all()}
    print("=== WALLETS ===")
    for w in db.scalars(select(CreditWallet).order_by(CreditWallet.company_id)).all():
        c = companies.get(w.company_id)
        print(
            w.company_id,
            c.name if c else "?",
            f"total={int(w.total_balance or 0)}",
            f"cycle={w.plan_cycle_key}",
            f"credited_at={w.plan_last_credited_at}",
        )
    print("\n=== BILLING_OPS_CYCLES (credits_granted) ===")
    cycles = db.scalars(
        select(BillingOpsCycle).order_by(BillingOpsCycle.company_id, BillingOpsCycle.id)
    ).all()
    for cy in cycles[-40:]:
        c = companies.get(cy.company_id)
        if cy.credits_granted or cy.paid or int(cy.credits_to_grant or 0) > 0:
            print(
                cy.id,
                cy.company_id,
                (c.name if c else "?")[:20],
                cy.cycle_key,
                cy.plan_key,
                f"to_grant={cy.credits_to_grant}",
                f"paid={cy.paid}",
                f"granted={cy.credits_granted}",
                f"amount={cy.credits_granted_amount}",
                f"at={cy.credits_granted_at}",
                f"by={cy.credits_granted_by}",
            )
    print("\n=== LEDGER (last 80 rows, amount != 0) ===")
    rows = db.scalars(
        select(CreditLedgerEntry)
        .order_by(CreditLedgerEntry.id.desc())
        .limit(120)
    ).all()
    for e in reversed(rows):
        if int(e.amount or 0) == 0 and e.kind not in ("plan_expiry",):
            continue
        c = companies.get(e.company_id)
        actor = db.get(User, e.actor_user_id) if e.actor_user_id else None
        print(
            e.id,
            str(e.created_at)[:19],
            e.company_id,
            (c.name if c else "?")[:16],
            e.kind,
            e.amount,
            (e.note or "")[:100].replace("\n", " "),
            f"actor={actor.email if actor else e.actor_user_id}",
        )
    print("\n=== LEDGER big top-ups (+100) all time ===")
    big = db.scalars(
        select(CreditLedgerEntry)
        .where(CreditLedgerEntry.amount >= 100)
        .order_by(CreditLedgerEntry.id.asc())
    ).all()
    for e in big:
        c = companies.get(e.company_id)
        actor = db.get(User, e.actor_user_id) if e.actor_user_id else None
        print(
            e.id,
            str(e.created_at)[:19],
            e.company_id,
            (c.name if c else "?")[:16],
            e.kind,
            e.amount,
            (e.note or "")[:120],
            f"actor={actor.email if actor else e.actor_user_id}",
        )
finally:
    db.close()