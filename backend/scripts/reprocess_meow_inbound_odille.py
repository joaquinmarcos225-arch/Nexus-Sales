"""Reprocesar inbound Meow que quedó en DB sin pasar a Nexus (p.ej. peer @lid)."""
from app.database.session import SessionLocal
from app.models.whatsapp_meow import WhatsappMeowMessage, WhatsappMeowSession
from app.schemas.whatsapp_meow import WhatsappMeowInboundEvent
from app.services.whatsapp_meow_inbound_bridge import process_meow_inbound_after_store
from sqlalchemy import select

MEOW_INBOUND_ID = 6


def main() -> None:
    db = SessionLocal()
    try:
        meow = db.get(WhatsappMeowMessage, MEOW_INBOUND_ID)
        if meow is None or meow.direction != "in":
            print("inbound not found")
            return
        session_row = db.scalars(
            select(WhatsappMeowSession).where(
                WhatsappMeowSession.session_uuid == meow.session_uuid
            )
        ).first()
        if session_row is None:
            print("session not found")
            return
        payload = WhatsappMeowInboundEvent(
            session_id=meow.session_uuid,
            company_id=int(meow.company_id),
            user_id=int(meow.user_id),
            **{"from": meow.peer},
            body=meow.body or "",
            whatsapp_msg_id=meow.whatsapp_msg_id or f"replay-{meow.id}",
        )
        ok = process_meow_inbound_after_store(
            db, payload=payload, session_row=session_row, meow_row=meow
        )
        db.commit()
        print("processed", ok)
    finally:
        db.close()


if __name__ == "__main__":
    main()
