"""
Batería local: flujo Meow real (webhook interno) + auditoría de borradores (sin auto-envío Meow).

Solo peer autorizado vía allowlist. No imprime secretos.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import uuid
from datetime import UTC, datetime

import httpx
from dotenv import load_dotenv
from sqlalchemy import create_engine, desc, select
from sqlalchemy.orm import sessionmaker

load_dotenv(
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
)

TEST_DIGITS = "5491154763730"
TEST_PEER = f"{TEST_DIGITS}@s.whatsapp.net"

TURNS: list[tuple[str, str, float]] = [
    ("saludo", "Hola, vi lo de Nexus y me interesa saber más", 0),
    ("nexus-funciones", "¿Qué hace Nexus exactamente? ¿Automatiza LinkedIn y mail?", 0),
    ("objecion-precio", "Suena bien pero no sé si encaja con nuestro presupuesto", 0),
    ("pedir-reunion", "Podemos coordinar una llamada corta la semana que viene", 0),
    ("horario", "El martes a las 15 hs me viene bien", 0),
    ("cambio-tema", "Antes de eso: ¿integran con HubSpot?", 0),
    ("recuperar-agenda", "Volviendo a la reunión, el martes 15 hs sigue bien", 0),
    ("email-separado", "Mi mail es prueba.controlada@costguard.com.ar", 0),
    ("delay-followup", "Perdón, me fui un rato. ¿Quedó algo pendiente de tu lado?", 3.0),
]

FAKE_BOOK_RE = re.compile(
    r"(te agend[eé]|qued[oó] agendad|invitaci[oó]n (ya )?enviad|te mand[eé] la invitaci[oó]n)",
    re.I,
)
REASK_MAIL_RE = re.compile(
    r"(cu[aá]l es tu (mail|correo)|pas[aá]me tu (mail|correo)|decime tu (mail|correo))",
    re.I,
)
INVENTED_RE = re.compile(
    r"(integraci[oó]n nativa con salesforce crm enterprise|modulo de video llamadas integrado|whatsapp masivo sin limite)",
    re.I,
)


def _audit_draft(text: str, *, has_email: bool, calendar_event_id: str | None) -> list[str]:
    flags: list[str] = []
    t = (text or "").strip()
    if not t:
        flags.append("empty_draft")
        return flags
    if has_email and REASK_MAIL_RE.search(t):
        flags.append("reasks_email")
    if FAKE_BOOK_RE.search(t) and not (calendar_event_id or "").strip():
        flags.append("fake_booking_language")
    if INVENTED_RE.search(t):
        flags.append("invented_capability")
    return flags


def preflight() -> dict:
    from app.services.whatsapp_meow_autosend_guard import (
        meow_autosend_allowlist_digits,
        meow_autosend_allowed_for_peer,
    )
    from app.services.whatsapp_inbound_auto_reply import _meow_inbound_auto_send_enabled
    from app.services.whatsapp_meow_client import resolve_meow_engine

    out: dict = {
        "meow_inbound_auto_send": _meow_inbound_auto_send_enabled(),
        "meow_url_set": bool((os.getenv("NEXUS_WHATSAPP_MEOW_URL") or "").strip()),
        "allowlist_count": len(meow_autosend_allowlist_digits() or set()),
        "allow_test_peer": meow_autosend_allowed_for_peer(TEST_PEER)[0],
        "allow_other_blocked": not meow_autosend_allowed_for_peer("5491111111111@s.whatsapp.net")[0],
    }
    try:
        eng = resolve_meow_engine()
        out["engine_class"] = type(eng).__name__
        out["engine_ok"] = True
    except Exception as exc:
        out["engine_ok"] = False
        out["engine_error"] = str(exc)[:200]
    return out


def main() -> int:
    pf = preflight()
    print(json.dumps({"preflight": pf}, ensure_ascii=False))
    if pf.get("meow_inbound_auto_send"):
        print("FAIL: NEXUS_MEOW_INBOUND_AUTO_SEND must be off for this battery")
        return 2
    if not pf.get("allow_test_peer"):
        print("FAIL: test peer not on allowlist")
        return 2
    if not pf.get("engine_ok"):
        print("FAIL: Meow engine not reachable")
        return 2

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

    from app.models.inbound_auto_reply_receipt import InboundAutoReplyReceipt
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
        print("FAIL: no connected WhatsappMeowSession")
        return 1

    headers = {"X-Nexus-Internal-Token": token, "Content-Type": "application/json"}
    results: list[dict] = []
    run_started = datetime.now(UTC)

    with httpx.Client(timeout=180.0) as client:
        for key_suffix, body, delay_s in TURNS:
            if delay_s > 0:
                time.sleep(delay_s)
            wa_id = f"val-{key_suffix}-{uuid.uuid4().hex[:8]}"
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
            db.expire(prospect)
            db.refresh(prospect)
            commercial = {}
            try:
                raw_state = getattr(prospect, "meeting_scheduling_state", None) or ""
                commercial = (json.loads(raw_state).get("commercial") or {}) if raw_state else {}
            except json.JSONDecodeError:
                commercial = {}
            draft = (getattr(prospect, "whatsapp_assisted_draft", None) or "").strip()
            cal_id = commercial.get("calendar_event_id") or None
            has_email = bool(
                commercial.get("email")
                or (prospect.email and (getattr(prospect, "email_source", None) or "") == "prospect")
            )
            flags = _audit_draft(draft, has_email=has_email, calendar_event_id=cal_id)
            receipt = db.scalars(
                select(InboundAutoReplyReceipt)
                .where(InboundAutoReplyReceipt.prospect_id == prospect.id)
                .order_by(desc(InboundAutoReplyReceipt.id))
                .limit(1)
            ).first()
            out_sent = db.scalars(
                select(WhatsappMeowMessage)
                .where(
                    WhatsappMeowMessage.session_uuid == session_row.session_uuid,
                    WhatsappMeowMessage.direction == "out",
                    WhatsappMeowMessage.created_at >= run_started,
                )
                .order_by(desc(WhatsappMeowMessage.id))
                .limit(3)
            ).all()
            sent_auto = [
                m
                for m in out_sent
                if (m.status or "") == "sent"
                and (m.idempotency_key or "").startswith("inbound-reply-")
            ]
            row = {
                "turn": key_suffix,
                "http_status": r.status_code,
                "receipt_outcome": getattr(receipt, "outcome", None) if receipt else None,
                "draft_preview": draft[:420] + ("…" if len(draft) > 420 else ""),
                "draft_len": len(draft),
                "commercial_status": commercial.get("status"),
                "calendar_event_id": cal_id,
                "audit_flags": flags,
                "auto_sent_count_this_run": len(sent_auto),
            }
            results.append(row)
            print(json.dumps(row, ensure_ascii=False))

    summary = {
        "prospect_id": prospect.id,
        "turns": len(results),
        "any_audit_fail": any(r["audit_flags"] for r in results),
        "any_auto_sent": any(r["auto_sent_count_this_run"] for r in results),
        "final_commercial_status": results[-1]["commercial_status"] if results else None,
    }
    print(json.dumps({"summary": summary}, ensure_ascii=False))
    return 1 if summary["any_audit_fail"] or summary["any_auto_sent"] else 0


if __name__ == "__main__":
    sys.exit(main())
