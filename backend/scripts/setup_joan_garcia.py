"""Alta de Joan.Garcia (usuario de prueba, sin mail como login)."""

from __future__ import annotations

from sqlalchemy import func, select

from app.core.security import hash_password
from app.database.session import SessionLocal
from app.models.company import Company
from app.models.enums import UserRole
from app.models.user import User

LOGIN = "Joan.Garcia"
PASSWORD = "NexusJoan26"
FIRST = "Joan"
LAST = "Garcia"


def main() -> int:
    db = SessionLocal()
    try:
        company = db.scalars(select(Company).order_by(Company.id)).first()
        if company is None:
            print("ERROR: no hay empresa")
            return 1
        existing = db.scalars(
            select(User).where(func.lower(User.email) == LOGIN.lower())
        ).first()
        if existing is not None:
            existing.email = LOGIN
            existing.first_name = FIRST
            existing.last_name = LAST
            existing.name = f"{FIRST} {LAST}"
            existing.password_hash = hash_password(PASSWORD)
            existing.role = UserRole.gerente.value
            existing.is_active = True
            existing.deleted_at = None
            existing.company_id = company.id
            db.commit()
            print(f"OK actualizado id={existing.id} usuario={LOGIN} empresa={company.name}")
            return 0
        user = User(
            company_id=company.id,
            first_name=FIRST,
            last_name=LAST,
            name=f"{FIRST} {LAST}",
            email=LOGIN,
            password_hash=hash_password(PASSWORD),
            role=UserRole.gerente.value,
            is_active=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        print(f"OK creado id={user.id} usuario={LOGIN} empresa={company.id} {company.name}")
        return 0
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        print(f"ERROR: {exc}")
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
