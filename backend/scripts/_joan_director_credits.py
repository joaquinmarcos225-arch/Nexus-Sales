"""Joan.Garcia → Director + 20 créditos desde la cuenta de Joaquín (prod)."""

from __future__ import annotations

from sqlalchemy import func, select

from app.database.session import SessionLocal
from app.models.enums import UserRole
from app.models.seller_allocation import SellerCreditAllocation
from app.models.user import User
from app.services.credits import (
    allocate_to_seller,
    get_user_available_credits,
    get_wallet_totals,
    transfer_credits_between_users,
)

JOAN = "joan.garcia"
JOAQUIN_CANDIDATES = (
    "joaquin@costguard.com.ar",
    "joaquinmarcos225@gmail.com",
    "costguard65",
)
AMOUNT = 20


def _avail(db, company_id: int, user_id: int) -> int:
    row = db.scalars(
        select(SellerCreditAllocation).where(
            SellerCreditAllocation.company_id == company_id,
            SellerCreditAllocation.seller_id == user_id,
        )
    ).first()
    if row is None:
        return 0
    return int(row.allocated_balance) - int(row.used_balance)


def main() -> int:
    db = SessionLocal()
    try:
        joan = db.scalars(select(User).where(func.lower(User.email) == JOAN)).first()
        if joan is None:
            print("ERROR: no está Joan.Garcia")
            return 1
        joaquin = None
        for ident in JOAQUIN_CANDIDATES:
            joaquin = db.scalars(
                select(User).where(func.lower(User.email) == ident.lower())
            ).first()
            if joaquin is not None:
                break
        if joaquin is None:
            joaquin = db.scalars(
                select(User).where(
                    User.company_id == joan.company_id,
                    User.role.in_((UserRole.owner.value, UserRole.gerente.value)),
                    User.is_active.is_(True),
                ).order_by(User.id)
            ).first()
        if joaquin is None:
            print("ERROR: no encontré a Joaquín")
            return 1

        _, total, assigned, free = get_wallet_totals(db, joan.company_id)
        joaquin_personal = _avail(db, joaquin.company_id, joaquin.id)
        joan_personal = _avail(db, joan.company_id, joan.id)
        joaquin_ui = get_user_available_credits(db, joaquin.company_id, joaquin.id)
        print(
            f"wallet total={total} assigned={assigned} free={free}"
        )
        print(
            f"joaquin id={joaquin.id} {joaquin.email} role={joaquin.role} "
            f"personal={joaquin_personal} ui={joaquin_ui}"
        )
        print(
            f"joan id={joan.id} {joan.email} role={joan.role} personal={joan_personal}"
        )

        needed = max(0, AMOUNT - joan_personal)
        if needed > 0:
            if joaquin_personal >= needed:
                transfer_credits_between_users(
                    db,
                    int(joan.company_id),
                    int(joaquin.id),
                    int(joan.id),
                    needed,
                    actor=joaquin,
                )
                print(f"transfer {needed} joaquin personal → joan")
            elif free >= needed:
                allocate_to_seller(
                    db,
                    int(joan.company_id),
                    int(joan.id),
                    needed,
                    actor_user_id=int(joaquin.id),
                )
                print(f"allocate {needed} desde pool de Joaquín → joan")
            else:
                print(
                    f"ERROR: no hay {needed} créditos. "
                    f"joaquin personal={joaquin_personal} pool_free={free}"
                )
                return 1

        joan.role = UserRole.gerente.value
        db.commit()
        print(
            f"OK joan role={joan.role} personal={_avail(db, joan.company_id, joan.id)} "
            f"ui={get_user_available_credits(db, joan.company_id, joan.id)} "
            f"joaquin ui={get_user_available_credits(db, joaquin.company_id, joaquin.id)} "
            f"pool_free={get_wallet_totals(db, joan.company_id)[3]}"
        )
        return 0
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        print(f"ERROR: {exc}")
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
