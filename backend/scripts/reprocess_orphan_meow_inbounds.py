"""Reprocesa inbounds Meow sin fila en outreach (p. ej. tras bug sequence_paused)."""
from sqlalchemy import func, select

from app.database.session import SessionLocal
from app.models.outreach import OutreachMessage
from app.models.prospect import Prospect
from app.models.whatsapp_meow import WhatsappMeowMessage, WhatsappMeowSession
from app.schemas.whatsapp_meow import WhatsappMeowInboundEvent
from app.services.whatsapp_meow_inbound_bridge import process_meow_inbound_after_store
from app.services.whatsapp_inbound_sync import _wa_dedup_id

PROSPECT_ID = 65


def main() -> None:
    db = SessionLocal()
    try:
        prospect = db.get(Prospect, PROSPECT_ID)
        if prospect is None:
            print("prospect missing")
            return
        rows = db.scalars(
            select(WhatsappMeowMessage)
            .where(
                WhatsappMeowMessage.direction == "in",
                WhatsappMeowMessage.company_id == int(prospect.company_id),
            )
            .order_by(WhatsappMeowMessage.id.asc())
        ).all()
        done = 0
        for row in rows:
            wa_id = f"meow:{row.whatsapp_msg_id or row.id}"
            dedup = _wa_dedup_id(
                prospect_id=int(PROSPECT_ID),
                text=(row.body or "").strip(),
                external_id=wa_id,
            )
            exists = db.scalar(
                select(func.count(OutreachMessage.id)).where(
                    OutreachMessage.prospect_id == PROSPECT_ID,
                    OutreachMessage.whatsapp_message_id == dedup,
                )
            )
            if int(exists or 0) > 0:
                continue
            session_row = db.scalars(
                select(WhatsappMeowSession).where(
                    WhatsappMeowSession.session_uuid == row.session_uuid
                )
            ).first()
            if session_row is None:
                continue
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
            print("reprocessed meow_id", row.id, "ok", ok, "body", (row.body or "")[:50])
            done += 1
        print("total", done)
    finally:
        db.close()


if __name__ == "__main__":
    main()
