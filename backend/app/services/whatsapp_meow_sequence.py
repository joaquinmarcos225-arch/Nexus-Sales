"""Envío de toques de secuencia por WhatsApp nativo (Meow / whatsmeow)."""

from __future__ import annotations

import logging
import re
import time
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.campaign import Campaign
from app.models.enums import ProspectStatus
from app.models.outreach import OutreachMessage
from app.models.prospect import Prospect
from app.models.user import User
from app.models.whatsapp_dispatch import WhatsAppDispatch
from app.models.whatsapp_meow import WhatsappMeowSession
from app.services import followup_engine, pipeline_sync
from app.services.outreach_simulation import make_message
from app.services.whatsapp_assisted_service import prospect_whatsapp_digits
from app.services.whatsapp_commercial import (
    WhatsAppCommercialError,
    assert_can_send_whatsapp_meow,
)
from app.services.whatsapp_meow_service import send_text_message
from app.services.whatsapp_meow_service import _normalize_meow_peer

logger = logging.getLogger(__name__)

MEOW_OUTBOUND_NOTE = (
    "[WhatsApp · secuencia · enviado al dispositivo — entrega no confirmada por Meta]"
)

_WA_BUBBLE_SPLIT_RE = re.compile(r"\n\s*\n")
_WA_BUBBLE_MAX = 4
_WA_BUBBLE_GAP_SEC = 0.45
_WA_INTRO_SPLIT_RE = re.compile(
    r"^(Soy\s+[^.\n]{2,80}\.)\s+(?=\S)",
    re.I,
)
# Solo cortar afirmación si terminó la frase (punto/!): evita «Genial la» / «consulta…».
_WA_AFFIRM_HEAD_RE = re.compile(
    r"^¡?(Genial|Buen[ií]simo|Perfecto|Gracias|Dale|Joya|B[aá]rbaro|Listo)"
    r"(?:\s+[A-ZÁÉÍÓÚÑ][\wÁÉÍÓÚÑáéíóúñ]{1,24})?"
    r"[.!]\s+",
    re.I,
)
# Cola colgante: artículo/preposición → la frase sigue en la próxima burbuja.
_WA_DANGLING_TAIL_RE = re.compile(
    r"(?i)\b("
    r"el|la|los|las|un|una|unos|unas|de|del|al|en|con|por|para|"
    r"que|y|o|u|mi|tu|su|les|nos|me|te|se|lo|le|a"
    r")\s*$"
)


def _expand_whatsapp_human_bubble(part: str) -> list[str]:
    """Parte presentación e info, o afirmación + resto, si vinieron en el mismo bloque."""
    text = (part or "").strip()
    if not text:
        return []
    intro = _WA_INTRO_SPLIT_RE.match(text)
    if intro and len(text) > len(intro.group(1)) + 6:
        rest = text[intro.end() :].strip()
        return [intro.group(1).strip(), rest] if rest else [intro.group(1).strip()]
    affirm = _WA_AFFIRM_HEAD_RE.match(text)
    if affirm:
        head = text[: affirm.end()].strip()
        rest = text[affirm.end() :].strip()
        # No partir a mitad de oración (resto en minúscula = continúa la frase).
        if rest and rest[0].islower() and not rest.startswith(("¿", "¡")):
            return [text]
        if rest and len(rest) > 8:
            return [head, rest]
    return [text]


def _bubble_edge_is_broken(prev_s: str, nxt_s: str) -> bool:
    """True si hay que reunir: corte mid-phrase / cola colgante («Genial la»)."""
    if not prev_s or not nxt_s:
        return False
    if prev_s.endswith((".", "!", "?", "…", ":", ";")):
        return False
    dangling_m = _WA_DANGLING_TAIL_RE.search(prev_s)
    # Exigir minúsculas reales («la»), no stubs «A»/«B» del split de prueba.
    dangling = bool(dangling_m) and dangling_m.group(1).islower()
    continues_lower = nxt_s[0].islower() and not nxt_s.startswith(("¿", "¡"))
    if dangling or continues_lower:
        return True
    # Fragmento corto tipo «Genial la» sin artículo detectado; no tocar «Hola Mia,» ni «A».
    if prev_s.endswith(","):
        return False
    words = prev_s.split()
    if len(words) <= 3 and any(c.islower() for c in prev_s):
        return True
    return False


def _merge_broken_bubble_edges(parts: list[str]) -> list[str]:
    """Reúne cortes rotos hasta estabilizar (Genial la + Consulta…)."""
    if len(parts) <= 1:
        return parts
    out: list[str] = [parts[0]]
    for nxt in parts[1:]:
        prev = out[-1]
        prev_s = prev.rstrip()
        nxt_s = (nxt or "").strip()
        if not nxt_s:
            continue
        if _bubble_edge_is_broken(prev_s, nxt_s):
            out[-1] = f"{prev_s} {nxt_s}".strip()
        else:
            out.append(nxt_s)
    # Segunda pasada por si quedaron cadenas de 3+ fragmentos.
    if len(out) > 1:
        stable: list[str] = [out[0]]
        for nxt in out[1:]:
            prev_s = stable[-1].rstrip()
            nxt_s = nxt.strip()
            if _bubble_edge_is_broken(prev_s, nxt_s):
                stable[-1] = f"{prev_s} {nxt_s}".strip()
            else:
                stable.append(nxt_s)
        return stable
    return out


def split_whatsapp_default_bubbles(text: str) -> list[str]:
    """Burbujas humanas: solo cortar en fin de frase; nunca mid-phrase."""
    raw = (text or "").strip()
    if not raw:
        return []
    parts = [p.strip() for p in _WA_BUBBLE_SPLIT_RE.split(raw) if p.strip()]
    expanded: list[str] = []
    for part in parts or [raw]:
        expanded.extend(_expand_whatsapp_human_bubble(part))
    expanded = _merge_broken_bubble_edges(expanded)
    if len(expanded) <= 1:
        return [raw] if len(expanded) == 0 else [expanded[0] if expanded else raw]
    deduped: list[str] = []
    for part in expanded:
        if deduped and deduped[-1] == part:
            continue
        deduped.append(part)
    expanded = deduped
    # Último cinturón: si alguna burbuja intermedia no cierra frase, reunir todo.
    expanded = _merge_broken_bubble_edges(expanded)
    if len(expanded) <= 1:
        return expanded or [raw]
    if len(expanded) > _WA_BUBBLE_MAX:
        expanded = [*expanded[: _WA_BUBBLE_MAX - 1], "\n\n".join(expanded[_WA_BUBBLE_MAX - 1 :])]
    return expanded


def _record_sequence_outbound_history(
    db: Session,
    *,
    prospect: Prospect,
    campaign: Campaign,
    text: str,
    whatsapp_message_id: str | None,
) -> OutreachMessage:
    wamid = (whatsapp_message_id or "").strip() or None
    if wamid:
        found = db.scalars(
            select(OutreachMessage).where(
                OutreachMessage.prospect_id == prospect.id,
                OutreachMessage.whatsapp_message_id == wamid,
            )
        ).first()
        if found is not None:
            return found
    hist_text = f"{MEOW_OUTBOUND_NOTE}\n{text}"
    msg = make_message(
        prospect_id=prospect.id,
        campaign_id=campaign.id,
        sender_type="user",
        message=hist_text,
        channel="whatsapp",
        direction="outbound",
        whatsapp_message_id=wamid,
    )
    db.add(msg)
    db.flush()
    return msg


def meow_sequence_touch_idempotency_key(
    prospect: Prospect, *, day: int, to_digits: str, campaign_id: int | None = None
) -> str:
    """Misma tanda = misma clave (no reenvía). Otra campaña / reinicio explícito = clave nueva."""
    from app.services.commercial_conversation_state import sequence_send_cycle

    digits = "".join(ch for ch in str(to_digits or "") if ch.isdigit())
    cid = int(campaign_id or getattr(prospect, "campaign_id", 0) or 0)
    cycle = sequence_send_cycle(prospect)
    return f"seq-{int(prospect.id)}-c{cid}-d{int(day)}-{digits}-n{cycle}"


def _digits_to_jid(digits: str) -> str:
    d = "".join(ch for ch in digits if ch.isdigit())
    return f"{d}@s.whatsapp.net"


def seller_connected_meow_session(
    db: Session, *, company_id: int, seller_user_id: int
) -> WhatsappMeowSession | None:
    return db.scalars(
        select(WhatsappMeowSession)
        .where(
            WhatsappMeowSession.company_id == int(company_id),
            WhatsappMeowSession.user_id == int(seller_user_id),
            WhatsappMeowSession.status == "connected",
        )
        .order_by(WhatsappMeowSession.connected_at.desc().nullslast())
    ).first()


def company_connected_meow_session(
    db: Session, *, company_id: int
) -> WhatsappMeowSession | None:
    """Cualquier sesión Meow conectada de la empresa (fallback si el seller no tiene QR)."""
    return db.scalars(
        select(WhatsappMeowSession)
        .where(
            WhatsappMeowSession.company_id == int(company_id),
            WhatsappMeowSession.status == "connected",
        )
        .order_by(WhatsappMeowSession.connected_at.desc().nullslast())
    ).first()


def sequence_whatsapp_touch_uses_native_meow(
    db: Session,
    *,
    campaign: Campaign,
    day: int,
    channel: str,
    prospect: Prospect | None = None,
    user: User | None = None,
) -> bool:
    """True si hay sesión Meow conectada para operar este toque (prioridad sobre Gupshup/Cloud)."""
    _ = day
    if str(channel or "").strip().lower() != "whatsapp":
        return False
    company_id = int(campaign.company_id)
    candidate_ids: list[int] = []
    for raw in (
        campaign.seller_id,
        getattr(prospect, "owner_user_id", None) if prospect is not None else None,
        user.id if user is not None else None,
    ):
        sid = int(raw or 0)
        if sid > 0 and sid not in candidate_ids:
            candidate_ids.append(sid)
    if not candidate_ids:
        return company_connected_meow_session(db, company_id=company_id) is not None
    for sid in candidate_ids:
        if seller_connected_meow_session(db, company_id=company_id, seller_user_id=sid) is not None:
            return True
    return company_connected_meow_session(db, company_id=company_id) is not None


def resolve_meow_seller_for_sequence_touch(
    db: Session,
    *,
    campaign: Campaign,
    prospect: Prospect | None = None,
    user: User | None = None,
) -> tuple[int, WhatsappMeowSession] | None:
    """Vendedor + sesión Meow a usar (mismo orden que uses_native_meow)."""
    company_id = int(campaign.company_id)
    candidate_ids: list[int] = []
    for raw in (
        campaign.seller_id,
        getattr(prospect, "owner_user_id", None) if prospect is not None else None,
        user.id if user is not None else None,
    ):
        sid = int(raw or 0)
        if sid > 0 and sid not in candidate_ids:
            candidate_ids.append(sid)
    for sid in candidate_ids:
        row = seller_connected_meow_session(db, company_id=company_id, seller_user_id=sid)
        if row is not None:
            return sid, row
    row = company_connected_meow_session(db, company_id=company_id)
    if row is not None:
        return int(row.user_id), row
    return None


def _deliver_one_sequence_bubble(
    db: Session,
    *,
    campaign: Campaign,
    prospect: Prospect,
    session: WhatsappMeowSession,
    company: Any,
    to_digits: str,
    gate: dict[str, Any],
    bubble: str,
    idempotency_key: str,
) -> dict[str, Any]:
    from app.services.whatsapp_meow_service import _find_outbound_by_idempotency

    already = _find_outbound_by_idempotency(
        db, session_uuid=session.session_uuid, idempotency_key=idempotency_key
    )
    if already is not None and (already.status or "").strip().lower() == "sent":
        recorded = _record_sequence_outbound_history(
            db,
            prospect=prospect,
            campaign=campaign,
            text=bubble,
            whatsapp_message_id=already.whatsapp_msg_id or idempotency_key,
        )
        return {
            "message_id": recorded.id,
            "whatsapp_message_id": already.whatsapp_msg_id,
            "dispatch_id": 0,
            "reused": True,
        }

    meow_msg = send_text_message(
        db,
        row=session,
        to=_digits_to_jid(to_digits),
        body=bubble,
        idempotency_key=idempotency_key,
    )
    if meow_msg.status != "sent":
        raise HTTPException(
            status_code=502,
            detail=meow_msg.error or "WhatsApp nativo no confirmó el envío.",
        )
    expected_peer = _digits_to_jid(to_digits)
    if _normalize_meow_peer(meow_msg.peer) != _normalize_meow_peer(expected_peer):
        raise HTTPException(
            status_code=502,
            detail="WhatsApp nativo no confirmó el envío al número del prospecto.",
        )

    hist_text = f"{MEOW_OUTBOUND_NOTE}\n{bubble}"
    msg = make_message(
        prospect_id=prospect.id,
        campaign_id=campaign.id,
        sender_type="user",
        message=hist_text,
        channel="whatsapp",
        direction="outbound",
        whatsapp_message_id=meow_msg.whatsapp_msg_id or idempotency_key,
    )
    db.add(msg)
    db.flush()

    dispatch = WhatsAppDispatch(
        company_id=int(company.id),
        prospect_id=int(prospect.id),
        campaign_id=int(campaign.id),
        outreach_message_id=int(msg.id),
        destination_digits=to_digits,
        dest_country=str(gate.get("country") or "")[:2] or None,
        category="marketing",
        provider="meow",
        whatsapp_message_id=meow_msg.whatsapp_msg_id,
        submit_status="submitted",
        last_event="submitted",
        billed_units=0,
        reserved_units=1,
        estimated_cost_usd=float(gate.get("estimated_cost_usd") or 0),
        dry_run=False,
    )
    db.add(dispatch)
    db.flush()
    return {
        "message_id": msg.id,
        "whatsapp_message_id": meow_msg.whatsapp_msg_id,
        "dispatch_id": dispatch.id,
        "reused": False,
    }


def _deliver_sequence_whatsapp_bubbles(
    db: Session,
    *,
    campaign: Campaign,
    prospect: Prospect,
    day: int,
    session: WhatsappMeowSession,
    company: Any,
    to_digits: str,
    gate: dict[str, Any],
    full_text: str,
    bubbles: list[str],
) -> dict[str, Any]:
    base_key = meow_sequence_touch_idempotency_key(
        prospect, day=day, to_digits=to_digits, campaign_id=campaign.id
    )
    from app.services.whatsapp_humanize import (
        note_person_sent,
        pace_outbound_bubbles,
        wait_before_other_person,
    )
    from app.services.whatsapp_meow_service import set_chat_presence

    last: dict[str, Any] | None = None
    all_reused = True
    to_jid = _digits_to_jid(to_digits)
    wait_before_other_person(int(campaign.seller_id or 0), int(prospect.id))

    def _send_part(idx: int, bubble: str) -> dict[str, Any]:
        nonlocal all_reused
        part_key = f"{base_key}-p{idx + 1}"
        out = _deliver_one_sequence_bubble(
            db,
            campaign=campaign,
            prospect=prospect,
            session=session,
            company=company,
            to_digits=to_digits,
            gate=gate,
            bubble=bubble,
            idempotency_key=part_key,
        )
        if not out.get("reused"):
            all_reused = False
        return out

    last = pace_outbound_bubbles(
        bubbles,
        send_fn=_send_part,
        set_typing=lambda state: set_chat_presence(row=session, to=to_jid, state=state),
    )
    if last is not None and not all_reused:
        note_person_sent(int(campaign.seller_id or 0), int(prospect.id))

    followup_engine.record_ai_outbound(
        db,
        prospect,
        campaign_calendar_link=campaign.calendar_link or "",
        outbound_text=full_text,
    )
    if prospect.status in (
        ProspectStatus.imported.value,
        ProspectStatus.compatible.value,
        ProspectStatus.not_compatible.value,
    ):
        prospect.status = ProspectStatus.contacted.value
        pipeline_sync.sync_pipeline_from_status(prospect)
    if not (prospect.preferred_channel or "").strip():
        prospect.preferred_channel = "whatsapp"

    logger.info(
        "sequence_touch_whatsapp_meow_bubbles prospect_id=%s day=%s parts=%s reused=%s",
        prospect.id,
        day,
        len(bubbles),
        all_reused,
    )
    assert last is not None
    return {
        "message_id": last["message_id"],
        "whatsapp_message_id": last.get("whatsapp_message_id"),
        "dispatch_id": last.get("dispatch_id") or 0,
        "native_meow": True,
        "reused": all_reused,
        "bubble_count": len(bubbles),
    }


def deliver_sequence_whatsapp_touch_native(
    db: Session,
    *,
    user: User,
    campaign: Campaign,
    prospect: Prospect,
    day: int,
    body: str,
) -> dict[str, Any]:
    """Envía toque de secuencia por el número Meow conectado del vendedor."""
    resolved = resolve_meow_seller_for_sequence_touch(
        db, campaign=campaign, prospect=prospect, user=user
    )
    if resolved is None:
        raise HTTPException(
            status_code=409,
            detail="No hay número WhatsApp conectado para este vendedor. Conectalo en Integraciones.",
        )
    seller_id, session = resolved
    if int(campaign.seller_id or 0) != seller_id:
        campaign.seller_id = seller_id
        db.flush()

    if int(user.id) != seller_id and int(prospect.owner_user_id or 0) != int(user.id):
        raise HTTPException(
            status_code=403,
            detail="Solo el vendedor de la campaña puede enviar WhatsApp nativo de la secuencia.",
        )

    from app.services import prospect_opt_out

    if prospect_opt_out.is_suppressed(prospect):
        raise HTTPException(status_code=409, detail="Prospecto en lista negra / opt-out; no se envía WhatsApp.")

    from app.services import daily_send_limits as dsl
    from app.services.whatsapp_meow_commercial_isolation import first_nexus_whatsapp_outbound_at

    seller_id = int(campaign.seller_id or 0)
    # Frío = primer WA a este prospecto (no el índice de día del playbook).
    is_cold = first_nexus_whatsapp_outbound_at(db, int(prospect.id)) is None
    if seller_id and is_cold:
        if dsl.whatsapp_monthly_cap_reached(db, seller_id):
            raise HTTPException(
                status_code=429,
                detail=(
                    f"Tope mensual de WhatsApp alcanzado ({dsl.monthly_whatsapp_unanswered_limit()} "
                    "mensajes a personas que todavía no respondieron). Se retoma el mes que viene "
                    "o cuando respondan."
                ),
            )
        if not dsl.can_send(db, seller_id, dsl.KIND_WHATSAPP, cold=True):
            raise HTTPException(
                status_code=429,
                detail=(
                    "Tope de contacto en frío WhatsApp (45 personas/día). "
                    "Las charlas que ya respondieron no cuentan. Se retoma mañana."
                ),
            )
    elif seller_id and dsl.remaining_whatsapp_followups(db, seller_id) <= 0:
        raise HTTPException(
            status_code=429,
            detail="Tope de follow-ups WhatsApp (200/día). Se retoma mañana.",
        )

    to_digits = prospect_whatsapp_digits(prospect)
    if not to_digits:
        raise HTTPException(status_code=400, detail="Prospecto sin teléfono WhatsApp.")

    from app.services.whatsapp_humanize import prepare_outbound_text, perform_send_ritual, pacing_enabled
    from app.services.whatsapp_meow_service import set_chat_presence

    text = prepare_outbound_text((body or "").strip(), prospect=prospect, cold=True)
    if not text:
        raise HTTPException(status_code=400, detail="Mensaje vacío.")

    from app.models.company import Company

    company = db.get(Company, campaign.company_id)
    if company is None:
        raise HTTPException(status_code=404, detail="Empresa no encontrada.")

    try:
        gate = assert_can_send_whatsapp_meow(db, company, digits=to_digits)
    except WhatsAppCommercialError as exc:
        raise HTTPException(status_code=exc.http_status, detail=exc.detail) from exc

    bubbles = split_whatsapp_default_bubbles(text)
    if len(bubbles) > 1:
        return _deliver_sequence_whatsapp_bubbles(
            db,
            campaign=campaign,
            prospect=prospect,
            day=day,
            session=session,
            company=company,
            to_digits=to_digits,
            gate=gate,
            full_text=text,
            bubbles=bubbles,
        )

    idempotency_key = meow_sequence_touch_idempotency_key(
        prospect, day=day, to_digits=to_digits, campaign_id=campaign.id
    )
    from app.services.whatsapp_meow_service import _find_outbound_by_idempotency

    already = _find_outbound_by_idempotency(
        db, session_uuid=session.session_uuid, idempotency_key=idempotency_key
    )
    reuse = None
    if already is not None and (already.status or "").strip().lower() == "sent":
        reuse = already
    if reuse is not None:
        logger.info(
            "sequence_touch_whatsapp_meow reuse prospect_id=%s day=%s wa_msg_id=%s",
            prospect.id,
            day,
            (reuse.whatsapp_msg_id or "")[:24],
        )
        recorded = _record_sequence_outbound_history(
            db,
            prospect=prospect,
            campaign=campaign,
            text=text,
            whatsapp_message_id=reuse.whatsapp_msg_id or idempotency_key,
        )
        return {
            "message_id": recorded.id,
            "whatsapp_message_id": reuse.whatsapp_msg_id,
            "dispatch_id": 0,
            "native_meow": True,
            "reused": True,
        }

    to_jid = _digits_to_jid(to_digits)
    from app.services.whatsapp_humanize import note_person_sent, wait_before_other_person

    wait_before_other_person(int(campaign.seller_id or 0), int(prospect.id))
    if pacing_enabled():
        perform_send_ritual(
            text,
            set_typing=lambda state: set_chat_presence(row=session, to=to_jid, state=state),
        )
    meow_msg = send_text_message(
        db,
        row=session,
        to=to_jid,
        body=text,
        idempotency_key=idempotency_key,
    )
    if meow_msg.status != "sent":
        raise HTTPException(
            status_code=502,
            detail=meow_msg.error or "WhatsApp nativo no confirmó el envío.",
        )
    expected_peer = _digits_to_jid(to_digits)
    if _normalize_meow_peer(meow_msg.peer) != _normalize_meow_peer(expected_peer):
        raise HTTPException(
            status_code=502,
            detail="WhatsApp nativo no confirmó el envío al número del prospecto.",
        )

    hist_text = f"{MEOW_OUTBOUND_NOTE}\n{text}"
    msg = make_message(
        prospect_id=prospect.id,
        campaign_id=campaign.id,
        sender_type="user",
        message=hist_text,
        channel="whatsapp",
        direction="outbound",
        whatsapp_message_id=meow_msg.whatsapp_msg_id or idempotency_key,
    )
    db.add(msg)
    db.flush()
    note_person_sent(int(campaign.seller_id or 0), int(prospect.id))

    dispatch = WhatsAppDispatch(
        company_id=int(company.id),
        prospect_id=int(prospect.id),
        campaign_id=int(campaign.id),
        outreach_message_id=int(msg.id),
        destination_digits=to_digits,
        dest_country=str(gate.get("country") or "")[:2] or None,
        category="marketing",
        provider="meow",
        whatsapp_message_id=meow_msg.whatsapp_msg_id,
        submit_status="submitted",
        last_event="submitted",
        billed_units=0,
        reserved_units=1,
        estimated_cost_usd=float(gate.get("estimated_cost_usd") or 0),
        dry_run=False,
    )
    db.add(dispatch)
    db.flush()

    followup_engine.record_ai_outbound(
        db,
        prospect,
        campaign_calendar_link=campaign.calendar_link or "",
        outbound_text=text,
    )
    if prospect.status in (
        ProspectStatus.imported.value,
        ProspectStatus.compatible.value,
        ProspectStatus.not_compatible.value,
    ):
        prospect.status = ProspectStatus.contacted.value
        pipeline_sync.sync_pipeline_from_status(prospect)
    if not (prospect.preferred_channel or "").strip():
        prospect.preferred_channel = "whatsapp"

    logger.info(
        "sequence_touch_whatsapp_meow prospect_id=%s day=%s wa_msg_id=%s",
        prospect.id,
        day,
        (meow_msg.whatsapp_msg_id or "")[:24],
    )
    return {
        "message_id": msg.id,
        "whatsapp_message_id": meow_msg.whatsapp_msg_id,
        "dispatch_id": dispatch.id,
        "native_meow": True,
    }
