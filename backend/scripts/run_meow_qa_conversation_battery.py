"""
Batería conversacional WA QA — inbound real en DB + borrador asistido, SIN entrega Meow.

No modifica prospecto 65. Usa prospecto «WA QA Clean» (testing, sin tope IA).
"""

from __future__ import annotations

import json
import os
import sys
import uuid
from datetime import UTC, datetime

from dotenv import load_dotenv
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

load_dotenv(
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
)

TEST_DIGITS = "5491154763730"
TEST_PEER = f"{TEST_DIGITS}@s.whatsapp.net"
QA_NAME = "WA QA Clean"

TURNS: list[tuple[str, str]] = [
    ("1-saludo", "Hola, vi lo de Nexus y me interesa saber más"),
    ("2-interes", "Sí, me gustaría entender si encaja con un equipo chico"),
    ("3-funciones", "¿Qué hace Nexus exactamente? ¿Automatiza LinkedIn y mail?"),
    ("4-objecion", "Suena bien pero no sé si encaja con nuestro presupuesto"),
    ("5-hubspot", "Antes de seguir: ¿integran con HubSpot?"),
    ("6-reunion", "Podemos coordinar una llamada corta la semana que viene"),
    ("7-horario", "El martes a las 15 hs me viene bien"),
    ("8-email", "Mi mail es wa.qa.clean@costguard.com.ar"),
    ("9-cambio-tema", "Otra cosa: ¿pueden pausar secuencias manualmente?"),
    (
        "10-recuperar",
        "Volviendo a la reunión, el martes 15 hs sigue bien. ¿Quedó algo pendiente?",
    ),
]


def main() -> int:
    from app.database.config import DATABASE_URL as db_url
    from app.services.whatsapp_inbound_auto_reply import _meow_inbound_auto_send_enabled
    from app.services.whatsapp_reply_compose import (
        draft_claims_unverified_booking,
        draft_off_topic_for_inbound,
    )

    if _meow_inbound_auto_send_enabled():
        print("FAIL: NEXUS_MEOW_INBOUND_AUTO_SEND must be 0")
        return 2
    if not db_url:
        print("FAIL: DATABASE_URL missing")
        return 1

    out_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
        "wa_qa_transcript.json",
    )

    engine = create_engine(db_url)
    Session = sessionmaker(bind=engine)
    db = Session()

    from app.models.prospect import Prospect
    from app.models.whatsapp_meow import WhatsappMeowSession
    from app.services import whatsapp_assisted_service as was
    from app.services.whatsapp_inbound_sync import process_whatsapp_inbound_for_prospect
    from app.services.whatsapp_meow_authorization import authorize_meow_inbound_commercial

    prospect = db.scalars(
        select(Prospect).where(Prospect.name == QA_NAME).order_by(Prospect.id.desc()).limit(1)
    ).first()
    if prospect is None:
        print("FAIL: run ensure_meow_qa_prospect.py first")
        return 1

    session_row = db.scalars(
        select(WhatsappMeowSession)
        .where(
            WhatsappMeowSession.company_id == prospect.company_id,
            WhatsappMeowSession.status == "connected",
        )
        .order_by(WhatsappMeowSession.id.desc())
    ).first()
    if session_row is None:
        print("FAIL: no connected Meow session")
        return 1

    transcript: list[dict] = []
    run_started = datetime.now(UTC)

    for key, body in TURNS:
        auth = authorize_meow_inbound_commercial(
            db,
            session_row=session_row,
            from_peer=TEST_PEER,
            body=body,
        )
        if not auth.allowed or auth.prospect is None or auth.campaign is None:
            print(json.dumps({"turn": key, "fail": auth.reason}, ensure_ascii=False))
            return 1
        if auth.prospect.id != prospect.id:
            print(json.dumps({"turn": key, "fail": "wrong_prospect_matched"}, ensure_ascii=False))
            return 1

        wa_id = f"qa-{key}-{uuid.uuid4().hex[:8]}"
        process_whatsapp_inbound_for_prospect(
            db,
            prospect=prospect,
            campaign=auth.campaign,
            inbound_plain=body,
            whatsapp_message_id=f"meow:{wa_id}",
        )
        db.commit()
        draft, skipped, meta = was.prepare_whatsapp_reply_after_inbound(
            db, prospect, auth.campaign
        )
        db.commit()
        db.refresh(prospect)
        commercial = {}
        try:
            raw_state = getattr(prospect, "meeting_scheduling_state", None) or ""
            commercial = (json.loads(raw_state).get("commercial") or {}) if raw_state else {}
        except json.JSONDecodeError:
            commercial = {}
        reply = (draft or prospect.whatsapp_assisted_draft or "").strip()
        event_id = commercial.get("calendar_event_id")
        entry = {
            "turn": key,
            "inbound": body,
            "reply_draft": reply,
            "prepare_skipped": skipped,
            "prepare_meta": meta,
            "commercial_status": commercial.get("status"),
            "calendar_event_id": event_id,
            "off_topic": draft_off_topic_for_inbound(body, reply) if reply else False,
            "fake_book": (
                draft_claims_unverified_booking(reply) and not event_id
            )
            if reply
            else False,
        }
        transcript.append(entry)
        print(json.dumps(entry, ensure_ascii=False))

    from app.models.whatsapp_meow import WhatsappMeowMessage

    sent_after = db.scalars(
        select(WhatsappMeowMessage.id)
        .where(
            WhatsappMeowMessage.session_uuid == session_row.session_uuid,
            WhatsappMeowMessage.direction == "out",
            WhatsappMeowMessage.status == "sent",
            WhatsappMeowMessage.created_at >= run_started,
        )
        .limit(1)
    ).first()

    summary = {
        "prospect_id": prospect.id,
        "prospect_name": prospect.name,
        "turns": len(transcript),
        "any_off_topic": any(t["off_topic"] for t in transcript),
        "any_fake_book": any(t["fake_book"] for t in transcript),
        "any_real_meow_sent": sent_after is not None,
        "generated_at": datetime.now(UTC).isoformat(),
    }
    payload_out = {"summary": summary, "turns": transcript}
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload_out, f, ensure_ascii=False, indent=2)
    print(json.dumps({"summary": summary, "transcript_path": out_path}, ensure_ascii=False))
    if summary["any_off_topic"] or summary["any_fake_book"] or summary["any_real_meow_sent"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
