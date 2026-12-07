"""
Prueba controlada Meow (local): inbounds sintéticos vía webhook interno + verificación DB.

Solo usar con NEXUS_MEOW_AUTOSEND_ALLOW_DIGITS=5491154763730 y sesión Meow conectada.
No imprime secretos.
"""

from __future__ import annotations

import json
import os
import sys
import uuid
from datetime import UTC, datetime

import httpx
from dotenv import load_dotenv
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

load_dotenv(
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
)

TEST_DIGITS = "5491154763730"
TEST_PEER = f"{TEST_DIGITS}@s.whatsapp.net"

TURNS = [
    ("ctrl-1", "Sí, me interesa conocer más"),
    ("ctrl-2", "¿Cómo funciona Nexus?"),
    ("ctrl-3", "Me interesa, podríamos hablar la semana que viene"),
    ("ctrl-4", "El martes a las 15 hs"),
    ("ctrl-5", "Mi email es prueba.controlada@costguard.com.ar"),
]


def main() -> int:
    from app.database.config import DATABASE_URL as db_url

    if not db_url:
        print("FAIL: DATABASE_URL missing")
        return 1
    token = (os.getenv("NEXUS_WHATSAPP_INTERNAL_TOKEN") or "").strip()
    if not token:
        print("FAIL: NEXUS_WHATSAPP_INTERNAL_TOKEN missing")
        return 1
    api_base = (os.getenv("NEXUS_CONTROLLED_TEST_API") or "http://127.0.0.1:8002").rstrip("/")

    engine = create_engine(db_url)
    Session = sessionmaker(bind=engine)
    db = Session()

    from app.models.prospect import Prospect
    from app.models.whatsapp_meow import WhatsappMeowMessage, WhatsappMeowSession

    prospects = db.scalars(select(Prospect).limit(500)).all()
    prospect = None
    for p in prospects:
        for field in (p.whatsapp, p.phone):
            raw = "".join(ch for ch in (field or "") if ch.isdigit())
            if raw.endswith(TEST_DIGITS) or raw == TEST_DIGITS:
                prospect = p
                break
        if prospect:
            break
    if prospect is None:
        print(f"FAIL: no prospect with phone ending {TEST_DIGITS[-4:]}")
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
        print("FAIL: no connected WhatsappMeowSession for prospect company")
        return 1

    print(
        json.dumps(
            {
                "prospect_id": prospect.id,
                "campaign_id": prospect.campaign_id,
                "session_uuid": session_row.session_uuid[:8] + "…",
                "session_status": session_row.status,
                "sequence_started": bool(getattr(prospect, "sequence_started_at", None)),
            },
            ensure_ascii=False,
        )
    )

    headers = {"X-Nexus-Internal-Token": token, "Content-Type": "application/json"}
    results: list[dict] = []

    with httpx.Client(timeout=120.0) as client:
        for key_suffix, body in TURNS:
            wa_id = f"controlled-{key_suffix}-{uuid.uuid4().hex[:8]}"
            payload = {
                "session_id": session_row.session_uuid,
                "company_id": int(session_row.company_id),
                "user_id": int(session_row.user_id),
                "from": TEST_PEER,
                "body": body,
                "whatsapp_msg_id": wa_id,
                "timestamp": datetime.now(UTC).isoformat(),
            }
            r = client.post(
                f"{api_base}/internal/whatsapp/meow/events",
                headers=headers,
                json=payload,
            )
            state_raw = getattr(prospect, "meeting_scheduling_state", None) or ""
            commercial = {}
            try:
                commercial = (json.loads(state_raw).get("commercial") or {}) if state_raw else {}
            except json.JSONDecodeError:
                commercial = {}
            out_row = db.scalars(
                select(WhatsappMeowMessage)
                .where(
                    WhatsappMeowMessage.whatsapp_msg_id == wa_id,
                    WhatsappMeowMessage.direction == "in",
                )
                .limit(1)
            ).first()
            out_sent = db.scalars(
                select(WhatsappMeowMessage)
                .where(
                    WhatsappMeowMessage.session_uuid == session_row.session_uuid,
                    WhatsappMeowMessage.direction == "out",
                    WhatsappMeowMessage.idempotency_key.like(f"inbound-reply-{prospect.id}-%"),
                )
                .order_by(WhatsappMeowMessage.id.desc())
                .limit(1)
            ).first()
            db.expire(prospect)
            db.refresh(prospect)
            results.append(
                {
                    "turn": key_suffix,
                    "http_status": r.status_code,
                    "inbound_stored": out_row is not None,
                    "last_out_status": (out_sent.status if out_sent else None),
                    "commercial_status": commercial.get("status"),
                    "has_slot": bool(commercial.get("slot_at")),
                    "has_email": bool(commercial.get("email") or prospect.email),
                }
            )
            print(json.dumps(results[-1], ensure_ascii=False))

    sent_count = db.scalar(
        select(WhatsappMeowMessage.id)
        .where(
            WhatsappMeowMessage.session_uuid == session_row.session_uuid,
            WhatsappMeowMessage.direction == "out",
            WhatsappMeowMessage.status == "sent",
            WhatsappMeowMessage.created_at >= datetime.now(UTC).replace(hour=0, minute=0, second=0),
        )
        .limit(100)
    )
    print(json.dumps({"real_sends_today_session": sent_count is not None, "turns": len(results)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
