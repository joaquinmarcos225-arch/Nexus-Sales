"""Reprocesa inbound Meow guardado que no llegó a Nexus (bug sequence_paused en auth)."""
from app.database.session import SessionLocal
from app.models.whatsapp_meow import WhatsappMeowMessage, WhatsappMeowSession
from app.schemas.whatsapp_meow import WhatsappMeowInboundEvent
from app.services.whatsapp_meow_inbound_bridge import process_meow_inbound_after_store

MEOW_INBOUND_ID = 22


def main() -> None:
    db = SessionLocal()
    try:
        row = db.get(WhatsappMeowMessage, MEOW_INBOUND_ID)
        if row is None or row.direction != "in":
            print("missing inbound row", MEOW_INBOUND_ID)
            return
        session_row = db.scalars(
            __import__("sqlalchemy", fromlist=["select"]).select(WhatsappMeowSession).where(
                WhatsappMeowSession.session_uuid == row.session_uuid
            )
        ).first()
        if session_row is None:
            print("no session")
            return
        payload = WhatsappMeowInboundEvent(
            session_id=row.session_uuid,
            company_id=int(row.company_id),
            user_id=int(row.user_id),
            **{"from": row.peer},
            body=row.body or "",
            whatsapp_msg_id=row.whatsapp_msg_id,
        )
        ok = process_meow_inbound_after_store(
            db,
            payload=payload,
            session_row=session_row,
            meow_row=row,
        )
        db.commit()
        print("processed", ok, "body=", (row.body or "")[:60])
    finally:
        db.close()


if __name__ == "__main__":
    main()
