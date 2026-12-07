"""Devuelve 1 crédito a Joaquín por arranque falso (WA Meow idempotencia)."""
from app.database.session import SessionLocal
from app.services.credits import get_user_available_credits, release_user_credits

COMPANY_ID = 1
USER_ID = 14


def main() -> None:
    db = SessionLocal()
    try:
        before = get_user_available_credits(db, COMPANY_ID, USER_ID)
        print("available_before", before)
        release_user_credits(
            db,
            COMPANY_ID,
            USER_ID,
            1,
            reason=(
                "secuencia individual no arrancó (devolución) · WhatsApp nativo sin envío confirmado"
            ),
            actor_user_id=USER_ID,
        )
        db.commit()
        after = get_user_available_credits(db, COMPANY_ID, USER_ID)
        print("available_after", after)
    finally:
        db.close()


if __name__ == "__main__":
    main()
