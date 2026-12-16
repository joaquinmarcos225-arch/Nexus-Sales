"""Respuesta automática a inbound Gmail: borrador inmediato o envío programado según campaña."""

from __future__ import annotations

import json
import logging
import os
import re
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.campaign import Campaign
from app.models.enums import InboundReplyMode, ProspectStatus
from app.models.inbound_auto_reply_receipt import InboundAutoReplyReceipt
from app.models.outreach import OutreachMessage
from app.models.outreach_task import OutreachTask
from app.models.prospect import Prospect
from app.schemas.campaign_channels import coerce_allowed_channels
from app.services import conversation_intelligence as ci
from app.services import followup_engine
from app.services import multichannel_sequence as mseq
from app.models.company import Company
from app.services.ai_behavior_policy import (
    load_behavior_policy,
    resolve_booking_priority_from_signals,
    should_inject_calendar_link,
)
from app.services.ai_decision_log import record_ai_decision, signals_payload
from app.services.ai_instruction_context import campaign_education_blob
from app.services.gmail_drafts import create_draft_for_user, get_valid_gmail_connection
from app.services.gmail_send import send_email_for_user
from app.services.openai_service import (
    generate_gmail_draft_email,
    inbound_text_needs_substantive_answer,
)
from app.services.email_deliverability import deliverable_email_skip_reason
from app.services.outreach_simulation import make_message
from app.services.real_followup_gmail import (
    _gmail_style_campaign_ctx,
    count_campaign_real_email_outbounds_last_hour,
)

logger = logging.getLogger(__name__)

AUTO_REPLY_MARKER_PREFIX = "[auto-reply:gmail:"
TASK_KIND_INBOUND_AUTO_REPLY = "inbound_auto_reply"

_TERMINAL_AUTO_REPLY_OUTCOMES = frozenset(
    {
        "sent",
        "draft",
        "skipped_already",
        "skipped_existing_inbound",
        "skipped_no_inbound",
        "skipped_opt_out",
        "skipped_cap",
        # skipped_closed NO es terminal: un "no gracias" debe poder reintentar cierre cortés.
        # skipped_disabled NO es terminal: si se reactiva NEXUS_INBOUND_AUTO_REPLY, reintenta.
    }
)

# En curso: otro worker no debe volver a componer/enviar el mismo inbound.
_IN_FLIGHT_AUTO_REPLY_OUTCOMES = frozenset({"sending", "sent", "draft"})

# No ensuciar Actividad de Nexus con estados esperados / repetitivos.
_SILENT_ACTIVITY_OUTCOMES = frozenset(
    {
        "skipped_disabled",
        "skipped_existing_inbound",
        "skipped_already",
        "skipped_no_inbound",
        "skipped_closed",
    }
)

# Cada gmail_message_id inbound recibe su propia respuesta (conversación continua).
# No bloqueamos por estado previo del prospecto.


def inbound_auto_reply_enabled() -> bool:
    v = (os.getenv("NEXUS_INBOUND_AUTO_REPLY") or "1").strip().lower()
    return v not in ("0", "false", "no", "off")


def _truthy_env(name: str) -> bool:
    return (os.getenv(name) or "").strip().lower() in ("1", "true", "yes", "on")


def _auto_send_operations_allowed() -> bool:
    from app.services.operational_safety import auto_send_operations_allowed

    return auto_send_operations_allowed()


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _task_is_due(due_at: datetime, now: datetime | None = None) -> bool:
    ref = _as_utc(now or _utc_now())
    return _as_utc(due_at) <= ref


def _inbound_email_task_should_run(db: Session, task: OutreachTask, now: datetime | None = None) -> bool:
    """True si la tarea de auto-reply email debe ejecutarse (due o recuperación de snap viejo)."""
    ref = _as_utc(now or _utc_now())
    if _task_is_due(task.due_at, ref):
        return True
    meta = _parse_task_notes(task.notes)
    ch = str(meta.get("channel") or "email").strip().lower() or "email"
    if ch != "email" or task.campaign_id is None:
        return False
    campaign = db.get(Campaign, int(task.campaign_id))
    if campaign is None or _inbound_reply_delay_minutes(campaign) > 0:
        return False
    created = getattr(task, "created_at", None)
    if created is None:
        return False
    raw = created
    if getattr(raw, "tzinfo", None) is not None:
        raw = raw.astimezone(UTC).replace(tzinfo=None)
    ref_naive = ref.replace(tzinfo=None)
    age_sec = (ref_naive - raw).total_seconds()
    return age_sec >= 45


def _auto_send_env_snapshot() -> dict[str, Any]:
    return {
        "NEXUS_INBOUND_AUTO_REPLY": (os.getenv("NEXUS_INBOUND_AUTO_REPLY") or "1").strip(),
        "NEXUS_AUTO_SEND_ENABLED": (os.getenv("NEXUS_AUTO_SEND_ENABLED") or "").strip(),
        "auto_send_enabled": _truthy_env("NEXUS_AUTO_SEND_ENABLED"),
        "auto_send_operations_allowed": _auto_send_operations_allowed(),
        "hourly_cap": int(os.getenv("NEXUS_AUTO_SEND_HOURLY_CAP", "8")),
    }


def auto_reply_marker(inbound_gmail_message_id: str, *, mail_provider: str | None = None) -> str:
    mid = (inbound_gmail_message_id or "").strip()
    if (mail_provider or "").strip().lower() == "microsoft":
        return f"[auto-reply:microsoft:{mid}]"
    return f"{AUTO_REPLY_MARKER_PREFIX}{mid}]"


def auto_reply_marker_variants(inbound_gmail_message_id: str) -> tuple[str, ...]:
    """Gmail-style marker (legacy M365 rows) + marker explícito Microsoft."""
    mid = (inbound_gmail_message_id or "").strip()
    return (
        f"{AUTO_REPLY_MARKER_PREFIX}{mid}]",
        f"[auto-reply:microsoft:{mid}]",
    )


def _norm_gmail_mid(gmail_message_id: str | None) -> str:
    return (gmail_message_id or "").strip()


def _is_graph_message_id(mid: str | None) -> bool:
    m = (mid or "").strip()
    if not m or m.startswith("ms-"):
        return False
    return len(m) > 16


def resolve_microsoft_reply_message_id(
    db: Session, prospect_id: int, inbound_message_id: str
) -> str | None:
    """Graph exige ID de mensaje M365; el inbound pudo importarse vía Gmail sync por error."""
    mid = _norm_gmail_mid(inbound_message_id)
    if _is_graph_message_id(mid):
        return mid
    anchor = _get_inbound_row(db, prospect_id, mid)
    anchor_ts = getattr(anchor, "created_at", None)
    rows = db.scalars(
        select(OutreachMessage)
        .where(
            OutreachMessage.prospect_id == int(prospect_id),
            OutreachMessage.direction == "inbound",
            OutreachMessage.channel == "email",
        )
        .order_by(OutreachMessage.id.desc())
        .limit(20)
    ).all()
    best: str | None = None
    for row in rows:
        gid = (row.gmail_message_id or "").strip()
        if not _is_graph_message_id(gid):
            continue
        if anchor_ts is not None and row.created_at is not None:
            try:
                delta = abs((row.created_at - anchor_ts).total_seconds())
            except Exception:
                delta = 999999.0
            if delta <= 900:
                return gid
        if best is None:
            best = gid
    return best


def prospect_email_outbound_via_outlook(db: Session, prospect_id: int) -> bool:
    """Último mail Nexus saliente a esta persona fue por Outlook (no Gmail)."""
    return _last_outbound_email_provider(db, prospect_id) == "microsoft"


def _scheduling_inbound_exempt_from_ai_cap(body: str) -> bool:
    """Agenda / confirmación de horario no consume el tope anti-spam de réplicas IA."""
    from app.services.inbound_turn_orchestrator import (
        inbound_asks_for_available_hours,
        inbound_text_supports_scheduling_turn,
    )

    text = (body or "").strip()
    if not text:
        return False
    if inbound_asks_for_available_hours(text) or inbound_text_supports_scheduling_turn(text):
        return True
    if ci.inbound_has_explicit_meeting_slot(text):
        return True
    try:
        from app.services.meeting_slot_parser import parse_meeting_day_preference

        if parse_meeting_day_preference(text) is not None:
            return True
    except Exception:
        pass
    return False


def get_auto_reply_receipt(
    db: Session, prospect_id: int, inbound_gmail_message_id: str
) -> InboundAutoReplyReceipt | None:
    mid = _norm_gmail_mid(inbound_gmail_message_id)
    if not mid:
        return None
    return db.scalars(
        select(InboundAutoReplyReceipt).where(
            InboundAutoReplyReceipt.prospect_id == prospect_id,
            InboundAutoReplyReceipt.inbound_gmail_message_id == mid,
        )
    ).first()


def record_auto_reply_receipt(
    db: Session,
    *,
    company_id: int,
    campaign_id: int,
    prospect_id: int,
    inbound_gmail_message_id: str,
    outcome: str,
) -> None:
    """Idempotencia estricta por gmail_message_id del inbound (no por hilo)."""
    mid = _norm_gmail_mid(inbound_gmail_message_id)
    if not mid:
        return
    row = get_auto_reply_receipt(db, prospect_id, mid)
    if row is None:
        db.add(
            InboundAutoReplyReceipt(
                company_id=company_id,
                campaign_id=campaign_id,
                prospect_id=prospect_id,
                inbound_gmail_message_id=mid,
                outcome=outcome,
            )
        )
        db.flush()
        return
    prev = (row.outcome or "").strip()
    # skipped_* / failed pueden quedar atrás de un reintento exitoso (sent/draft).
    rank = {
        "skipped_closed": 0,
        "skipped": 0,
        "skipped_disabled": 0,
        "skipped_already": 0,
        "skipped_cap": 0,
        "scheduled": 1,
        "sending": 2,
        "failed": 2,
        "draft": 3,
        "sent": 4,
        "skipped_opt_out": 5,
    }
    # "sending" es efímero: siempre puede bajar a failed/skipped o subir a sent/draft.
    if prev == "sending" or rank.get(outcome, 0) >= rank.get(prev, 0):
        row.outcome = outcome


def auto_reply_is_finished(db: Session, prospect_id: int, inbound_gmail_message_id: str) -> bool:
    """True si el inbound ya tiene respuesta automática terminada o skip terminal."""
    mid = _norm_gmail_mid(inbound_gmail_message_id)
    if not mid:
        return False
    row = get_auto_reply_receipt(db, prospect_id, mid)
    if row is None:
        return _legacy_marker_auto_replied(db, prospect_id, mid)
    return (row.outcome or "").strip() in _TERMINAL_AUTO_REPLY_OUTCOMES


def _sending_receipt_is_fresh(row: InboundAutoReplyReceipt | None, *, max_age_sec: int = 180) -> bool:
    """True si «sending» es reciente (otro worker vivo). Stale = crash mid-flight → reintentar."""
    if row is None:
        return False
    stamp = getattr(row, "updated_at", None) or getattr(row, "created_at", None)
    if stamp is None:
        return False
    raw = stamp
    if getattr(raw, "tzinfo", None) is not None:
        raw = raw.astimezone(UTC).replace(tzinfo=None)
    age = (_utc_now().replace(tzinfo=None) - raw).total_seconds()
    return age <= max(30, int(max_age_sec))


def already_auto_replied(
    db: Session,
    prospect_id: int,
    inbound_gmail_message_id: str,
    *,
    executing_scheduled_task: bool = False,
) -> bool:
    """
    True si este inbound ya tiene respuesta automática terminada (sent/draft)
    o está en cola (scheduled + tarea pending) — salvo cuando el worker ejecuta esa tarea.
    """
    mid = _norm_gmail_mid(inbound_gmail_message_id)
    if not mid:
        return False
    row = get_auto_reply_receipt(db, prospect_id, mid)
    outcome = (row.outcome or "").strip() if row is not None else ""
    # sent/draft: jamás duplicar. «sending» fresco bloquea; stale (crash) deja reintentar.
    if outcome in ("sent", "draft"):
        return True
    if outcome == "failed":
        # Evita tormenta de reintentos / borradores; tras cooldown dejá reintentar (M365 reconectado).
        return _sending_receipt_is_fresh(row, max_age_sec=600)
    if outcome == "sending":
        if _sending_receipt_is_fresh(row):
            return True
        if executing_scheduled_task:
            return False
        return True
    if executing_scheduled_task:
        return auto_reply_is_finished(db, prospect_id, mid)
    if row is None:
        return _legacy_marker_auto_replied(db, prospect_id, mid)
    if outcome == "scheduled":
        return _has_pending_send_task(db, prospect_id, mid)
    return False


def claim_inbound_auto_reply_task(db: Session, task_id: int) -> bool:
    """Marca la task in_progress y commitea ya (anti race gmail tick ↔ inbound tick)."""
    from sqlalchemy import update

    from app.models.outreach_task import OutreachTask

    res = db.execute(
        update(OutreachTask)
        .where(
            OutreachTask.id == int(task_id),
            OutreachTask.status == "pending",
        )
        .values(status="in_progress")
    )
    db.commit()
    return int(getattr(res, "rowcount", 0) or 0) == 1


def _legacy_marker_auto_replied(db: Session, prospect_id: int, mid: str) -> bool:
    """Compatibilidad con registros previos al receipt (match exacto al inicio del mensaje)."""
    marker = auto_reply_marker(mid)
    rows = db.scalars(
        select(OutreachMessage).where(
            OutreachMessage.prospect_id == prospect_id,
            OutreachMessage.direction == "outbound",
        )
    ).all()
    prospect = db.get(Prospect, prospect_id)
    for row in rows:
        text = (row.message or "").strip()
        if not text.startswith(marker):
            continue
        if prospect is not None:
            record_auto_reply_receipt(
                db,
                company_id=int(prospect.company_id),
                campaign_id=int(row.campaign_id),
                prospect_id=prospect_id,
                inbound_gmail_message_id=mid,
                outcome="sent" if "[Gmail · respuesta automática" in text else "draft",
            )
        return True
    return False


def inbound_needs_auto_reply_retry(db: Session, prospect_id: int, inbound_gmail_message_id: str) -> bool:
    """Inbound ya importado pero sin envío/borrador terminado — reintentar."""
    mid = _norm_gmail_mid(inbound_gmail_message_id)
    if not mid:
        return False
    if auto_reply_is_finished(db, prospect_id, mid):
        return False
    rec = get_auto_reply_receipt(db, prospect_id, mid)
    if rec is not None:
        outcome = (rec.outcome or "").strip()
        if outcome == "scheduled":
            task = get_pending_send_task(db, prospect_id, mid)
            if task is None:
                return True
            if _inbound_email_task_should_run(db, task):
                return True
            return False
        if outcome == "failed":
            return False
        if outcome == "skipped_disabled":
            return True
        if outcome == "skipped_closed":
            # Antes se salteaba "no gracias"; permitir cierre cortés.
            return True
        return False
    return _get_inbound_row(db, prospect_id, mid) is not None


def try_execute_overdue_scheduled_reply(
    db: Session,
    *,
    campaign: Campaign,
    prospect: Prospect,
    inbound_gmail_message_id: str,
    inbound_plain: str | None = None,
) -> str | None:
    """Si hay tarea programada vencida, ejecutar envío ahora (no esperar solo al worker)."""
    mid = _norm_gmail_mid(inbound_gmail_message_id)
    if not mid or auto_reply_is_finished(db, prospect.id, mid):
        return None
    task = get_pending_send_task(db, prospect.id, mid)
    if task is None or not _inbound_email_task_should_run(db, task):
        return None
    logger.info(
        "[inbound_auto_reply] overdue_scheduled_execute task_id=%s prospect_id=%s inbound=%s",
        task.id,
        prospect.id,
        mid,
    )
    outcome = deliver_auto_reply_for_inbound(
        db,
        campaign=campaign,
        prospect=prospect,
        inbound_gmail_message_id=mid,
        inbound_plain=inbound_plain,
        force_immediate=True,
    )
    if outcome in ("sent", "draft"):
        task.status = "completed"
    elif outcome.startswith("skipped") or outcome.startswith("error"):
        task.status = "cancelled"
    else:
        task.status = "completed"
    log_auto_reply_outcome_to_activity(
        campaign,
        prospect,
        mid,
        outcome,
        detail="ejecutado al detectar tarea vencida",
        task_id=int(task.id),
    )
    return outcome


def _get_inbound_row(
    db: Session, prospect_id: int, inbound_gmail_message_id: str
) -> OutreachMessage | None:
    return db.scalars(
        select(OutreachMessage).where(
            OutreachMessage.prospect_id == prospect_id,
            OutreachMessage.gmail_message_id == inbound_gmail_message_id,
            OutreachMessage.direction == "inbound",
        )
    ).first()


def _inbound_reply_mode(campaign: Campaign) -> str:
    raw = (getattr(campaign, "inbound_reply_mode", None) or "").strip()
    if raw:
        return raw
    return InboundReplyMode.auto_send.value


def _inbound_reply_delay_minutes(campaign: Campaign) -> int:
    """Espera tras detectar inbound. 0 = al toque (sigue valiendo el horario de envío)."""
    raw = getattr(campaign, "inbound_reply_delay_minutes", None)
    if raw is None:
        return 0
    try:
        minutes = int(raw)
    except (TypeError, ValueError):
        return 0
    # 2 era el default viejo (“esperá 2 min”). Ya no es una opción; se trata como al toque.
    if minutes == 2:
        return 0
    return max(0, min(minutes, 15))


def _extract_plain_body(inbound_plain: str | None, inbound_row: OutreachMessage | None) -> str:
    from app.services.meeting_slot_parser import strip_email_reply_quotes

    body = (inbound_plain or (inbound_row.message if inbound_row else "") or "").strip()
    if "[Gmail · respuesta real]" in body:
        parts = body.split("\n\n", 1)
        body = parts[1].strip() if len(parts) > 1 else body
    return strip_email_reply_quotes(body) or body


def _whatsapp_skip_is_terminal(outcome: str) -> bool:
    """Solo cortar WA si pidieron baja o se llegó al tope de mensajes."""
    blob = (outcome or "").strip().lower()
    return (
        "opt-out" in blob
        or "lista negra" in blob
        or "tope de respuestas" in blob
        or blob.startswith("skipped_cap")
        or blob.startswith("skipped_opt_out")
        or blob.startswith("skipped_qa")
        or blob.startswith("skipped_stale")
        or blob.startswith("skipped_disabled")
        or blob.startswith("skipped_already")
    )


def should_force_draft_only(sig: ci.InboundSignals, body: str) -> bool:
    """Alta ambigüedad / bajo riesgo: no enviar automático; dejar borrador."""
    from app.services.inbound_turn_orchestrator import (
        inbound_asks_for_available_hours,
        inbound_text_supports_scheduling_turn,
    )

    if inbound_asks_for_available_hours(body) or inbound_text_supports_scheduling_turn(body):
        return False
    if sig.explicit_meeting_commitment or sig.prospect_wants_meeting:
        return False
    if sig.interest_level == "high":
        return False
    if sig.objection_type == "not_interested":
        return False
    if sig.asks_concrete_questions or inbound_text_needs_substantive_answer(body):
        return False
    # Día/franja sin hora («¿jueves?») es intención de agenda: no bajar a draft.
    try:
        from app.services.meeting_slot_parser import parse_meeting_day_preference

        if parse_meeting_day_preference(body) is not None:
            return False
    except Exception:
        pass
    if ci.inbound_has_explicit_meeting_slot(body):
        return False
    norm = (body or "").strip()
    if len(norm) < 10:
        return True
    if sig.interest_level == "low" and not sig.objection_type:
        return True
    if sig.is_brushoff and sig.interest_level != "high":
        return True
    return False


def _task_notes(
    gmail_message_id: str, *, channel: str = "email", planned: dict[str, Any] | None = None
) -> str:
    ch = (channel or "email").strip().lower() or "email"
    data: dict[str, Any] = {"inbound_gmail_message_id": gmail_message_id, "channel": ch, "v": 1}
    if planned:
        data["planned"] = planned
    return json.dumps(data)


def _allow_meeting_confirmation_despite_silence(
    silence: str | None, planned: dict[str, Any] | None
) -> bool:
    """True si hay que enviar el «te agendé» aunque el prospecto ya esté en meeting_booked."""
    return bool(
        silence in ("meeting_booked", "meeting_done")
        and isinstance(planned, dict)
        and planned.get("is_meeting_confirmation")
    )


def _planned_reply(db: Session, prospect_id: int, inbound_gmail_message_id: str) -> dict[str, Any] | None:
    """Respuesta ya decidida al programar (agenda/cancelación ya hechas): se envía tal cual.

    1) `get_pending_send_task` (pending) — path histórico / tests.
    2) También `in_progress`: el worker hace claim (pending→in_progress) antes de
       `deliver_auto_reply_for_inbound(force_immediate=True)`.
    """
    mid = _norm_gmail_mid(inbound_gmail_message_id)
    if not mid:
        return None

    task = get_pending_send_task(db, prospect_id, mid)
    if task is None:
        rows = db.scalars(
            select(OutreachTask).where(
                OutreachTask.prospect_id == int(prospect_id),
                OutreachTask.task_kind == TASK_KIND_INBOUND_AUTO_REPLY,
                OutreachTask.status.in_(("pending", "in_progress")),
            )
        ).all()
        for row in rows:
            meta = _parse_task_notes(row.notes)
            if meta.get("inbound_gmail_message_id") == mid:
                task = row
                break
    if task is None:
        return None
    planned = _parse_task_notes(task.notes).get("planned")
    if not isinstance(planned, dict) or not str(planned.get("body") or "").strip():
        return None
    return planned


def _parse_task_notes(notes: str | None) -> dict[str, Any]:
    if not notes:
        return {}
    try:
        data = json.loads(notes)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def cancel_superseded_pending_auto_reply_tasks(
    db: Session,
    *,
    prospect_id: int,
    keep_inbound_gmail_message_id: str,
    channel: str = "whatsapp",
) -> int:
    """Evita ráfagas: solo el inbound más reciente conserva task pendiente (mismo canal)."""
    keep_mid = _norm_gmail_mid(keep_inbound_gmail_message_id)
    ch = (channel or "email").strip().lower() or "email"
    rows = db.scalars(
        select(OutreachTask).where(
            OutreachTask.prospect_id == int(prospect_id),
            OutreachTask.task_kind == TASK_KIND_INBOUND_AUTO_REPLY,
            OutreachTask.status == "pending",
        )
    ).all()
    cancelled = 0
    for row in rows:
        meta = _parse_task_notes(row.notes)
        if (meta.get("channel") or "email").strip().lower() != ch:
            continue
        if meta.get("inbound_gmail_message_id") == keep_mid:
            continue
        row.status = "cancelled"
        cancelled += 1
    if cancelled:
        db.flush()
        logger.info(
            "[inbound_auto_reply] cancelled superseded pending tasks prospect_id=%s channel=%s count=%s keep=%s",
            prospect_id,
            ch,
            cancelled,
            keep_mid[:20],
        )
    return cancelled


def cancel_all_pending_inbound_auto_reply_tasks(
    db: Session,
    *,
    prospect_id: int,
    reason: str = "",
) -> int:
    """Pausa manual / reunión agendada: no debe quedar ningún auto-reply en cola."""
    rows = db.scalars(
        select(OutreachTask).where(
            OutreachTask.prospect_id == int(prospect_id),
            OutreachTask.task_kind == TASK_KIND_INBOUND_AUTO_REPLY,
            OutreachTask.status == "pending",
        )
    ).all()
    cancelled = 0
    for row in rows:
        row.status = "cancelled"
        cancelled += 1
    if cancelled:
        db.flush()
        logger.info(
            "[inbound_auto_reply] cancelled ALL pending tasks prospect_id=%s count=%s reason=%s",
            prospect_id,
            cancelled,
            reason or "stop",
        )
    return cancelled


def get_pending_send_task(
    db: Session, prospect_id: int, inbound_gmail_message_id: str
) -> OutreachTask | None:
    mid = _norm_gmail_mid(inbound_gmail_message_id)
    if not mid:
        return None
    rows = db.scalars(
        select(OutreachTask).where(
            OutreachTask.prospect_id == prospect_id,
            OutreachTask.task_kind == TASK_KIND_INBOUND_AUTO_REPLY,
            OutreachTask.status == "pending",
        )
    ).all()
    for row in rows:
        meta = _parse_task_notes(row.notes)
        if meta.get("inbound_gmail_message_id") == mid:
            return row
    return None


def _has_pending_send_task(db: Session, prospect_id: int, inbound_gmail_message_id: str) -> bool:
    return get_pending_send_task(db, prospect_id, inbound_gmail_message_id) is not None


def log_auto_reply_outcome_to_activity(
    campaign: Campaign,
    prospect: Prospect,
    inbound_gmail_message_id: str,
    outcome: str,
    *,
    detail: str = "",
    task_id: int | None = None,
    channel: str = "email",
) -> None:
    """Siempre visible en Actividad de Nexus — nunca dejar el flujo en silencio."""
    name = prospect.name or prospect.email or f"#{prospect.id}"
    mid_short = _norm_gmail_mid(inbound_gmail_message_id)[:14]
    tid = f"task #{task_id}" if task_id else ""
    extra = f" · {detail}" if detail else ""
    o = (outcome or "").strip()

    if o == "scheduled":
        msg = f"Envío automático programado{(' (' + tid + ')') if tid else ''}{extra} · {name}"
        kind = "outbound"
    elif o == "scheduled_duplicate":
        msg = f"Envío automático ya estaba programado ({tid or 'task pendiente'}) · {name}"
        kind = "info"
    elif o == "sent":
        if channel == "email":
            msg = f"Respuesta automática enviada por email · {name}"
        elif channel == "whatsapp":
            msg = f"Respuesta automática enviada por WhatsApp · {name}"
        else:
            msg = f"Respuesta automática enviada · {name}"
        kind = "outbound"
    elif o == "failed":
        msg = (
            f"No se pudo enviar la respuesta automática por email · {name}. "
            "Revisá Microsoft 365 en Integraciones (reconectar si hace falta)."
        )
        kind = "error"
    elif o == "draft":
        if channel == "whatsapp":
            msg = (
                f"Borrador en cola WhatsApp asistida (Meow no auto-envía salvo "
                f"NEXUS_MEOW_INBOUND_AUTO_SEND=1) · {name}"
            )
        elif channel == "email":
            msg = (
                f"Borrador automático en Outlook/Gmail (no llegó al prospecto; "
                f"revisá la bandeja de borradores) · {name}"
            )
        else:
            msg = f"Borrador automático creado · {name}"
        kind = "outbound"
    elif o == "skipped_already":
        msg = f"Auto-respuesta omitida (ya procesada){extra} · {name} · {mid_short}"
        kind = "info"
    elif o == "skipped_existing_inbound":
        msg = f"Auto-respuesta omitida (inbound ya registrado){extra} · {name}"
        kind = "info"
    elif o == "skipped_closed":
        msg = f"Auto-respuesta omitida (prospecto cerrado){extra} · {name}"
        kind = "info"
    elif o == "skipped_disabled":
        msg = f"Auto-respuesta deshabilitada (NEXUS_INBOUND_AUTO_REPLY){extra} · {name}"
        kind = "info"
    elif o == "skipped_no_inbound":
        msg = f"Auto-respuesta omitida (sin mensaje inbound en DB){extra} · {name}"
        kind = "info"
    elif o.startswith("error"):
        msg = f"Error en auto-respuesta: {o}{extra} · {name}"
        kind = "info"
    elif o.startswith("skipped"):
        msg = f"Auto-respuesta omitida: {o}{extra} · {name}"
        kind = "info"
    else:
        msg = f"Auto-respuesta: {o}{extra} · {name} · {mid_short}"
        kind = "info"

    mseq._append_log(campaign, msg, kind=kind, channel=channel)


def schedule_inbound_auto_send(
    db: Session,
    *,
    campaign: Campaign,
    prospect: Prospect,
    inbound_gmail_message_id: str,
    channel: str = "email",
    ignore_send_window: bool = False,
    planned: dict[str, Any] | None = None,
) -> int | None:
    """Programa envío automático. Devuelve task_id o None si ya existía.

    `ignore_send_window`: la invitación de Calendar ya salió; el mail que la confirma va con ella.
    """
    if _has_pending_send_task(db, prospect.id, inbound_gmail_message_id):
        logger.info(
            "[inbound_auto_reply] schedule skipped: pending task already exists "
            "prospect_id=%s inbound=%s",
            prospect.id,
            inbound_gmail_message_id,
        )
        return None
    ch = (channel or "email").strip().lower() or "email"
    if ch == "whatsapp":
        from app.services.whatsapp_humanize import inbound_reply_delay_seconds

        delay_sec = min(180, max(0, inbound_reply_delay_seconds()))
        due = _utc_now() + timedelta(seconds=delay_sec)
        delay_label = f"{delay_sec} s"
    else:
        delay = _inbound_reply_delay_minutes(campaign)
        due = _utc_now() + timedelta(minutes=delay)
        delay_label = f"{delay} min"
        from app.services.prospect_timezone import prospect_timezone
        from app.services.send_window import snap_to_send_window

        if not ignore_send_window:
            due = snap_to_send_window(due, timezone=prospect_timezone(prospect, campaign))
    if ch == "whatsapp":
        cancel_superseded_pending_auto_reply_tasks(
            db,
            prospect_id=int(prospect.id),
            keep_inbound_gmail_message_id=inbound_gmail_message_id,
            channel=ch,
        )
    task = OutreachTask(
        company_id=campaign.company_id,
        campaign_id=campaign.id,
        prospect_id=prospect.id,
        task_kind=TASK_KIND_INBOUND_AUTO_REPLY,
        title=f"Enviar respuesta automática {ch} ({delay_label})",
        notes=_task_notes(inbound_gmail_message_id, channel=ch, planned=planned),
        due_at=due,
        status="pending",
    )
    db.add(task)
    db.flush()
    record_auto_reply_receipt(
        db,
        company_id=int(campaign.company_id),
        campaign_id=int(campaign.id),
        prospect_id=int(prospect.id),
        inbound_gmail_message_id=inbound_gmail_message_id,
        outcome="scheduled",
    )
    logger.info(
        "[inbound_auto_reply] scheduled task_id=%s prospect_id=%s campaign_id=%s "
        "mode=%s delay=%s due_at=%s inbound=%s",
        task.id,
        prospect.id,
        campaign.id,
        _inbound_reply_mode(campaign),
        delay_label,
        due.isoformat(),
        inbound_gmail_message_id,
    )
    mseq._append_log(
        campaign,
        f"Nexus programó envío automático en {delay_label} (task #{task.id}, vence {due.strftime('%H:%M')} UTC) · "
        f"{prospect.name or prospect.email}",
        kind="outbound",
        channel=ch,
    )
    return int(task.id)


def _append_worker_activity(
    campaign: Campaign,
    prospect: Prospect,
    *,
    task_id: int | None,
    outcome: str,
    inbound_gmail_message_id: str,
    detail: str = "",
    channel: str = "email",
) -> None:
    """Resultado visible en Actividad de Nexus tras ejecutar envío programado."""
    name = prospect.name or prospect.email or f"#{prospect.id}"
    tid = f"task #{task_id}" if task_id else "task —"
    extra = f" · {detail}" if detail else ""
    if outcome == "sent":
        msg = f"Nexus envió respuesta automática programada ({tid}) · {name}"
        kind = "outbound"
    elif outcome == "draft":
        msg = f"Nexus creó borrador tras envío programado ({tid}) · {name}"
        kind = "outbound"
    elif outcome.startswith("error"):
        msg = f"Error en envío automático programado ({tid}): {outcome}{extra} · {name}"
        kind = "info"
    else:
        msg = f"Envío automático programado ({tid}): {outcome}{extra} · {name} · inbound {inbound_gmail_message_id[:12]}…"
        kind = "info"
    mseq._append_log(campaign, msg, kind=kind, channel=channel)


def _classify_inbound(
    db: Session,
    *,
    campaign: Campaign,
    prospect: Prospect,
    body: str,
    history_payload: list[dict[str, str]],
) -> ci.InboundSignals:
    education = campaign_education_blob(db, campaign)
    from app.services.conversation_history import digest_from_payload

    digest = digest_from_payload(history_payload)
    from app.services.outreach_language import language_from_campaign_model

    return ci.classify_inbound_full(
        inbound_text=body,
        prior_interest=getattr(prospect, "interest_level", None),
        conversation_digest=digest,
        education=education,
        outreach_language=language_from_campaign_model(campaign),
    )


def _prospect_has_meeting(db: Session, prospect: Prospect) -> bool:
    from app.services.meeting_booking import (
        prospect_has_pending_meeting,
        prospect_has_verified_calendar_meeting,
    )

    try:
        return bool(
            prospect_has_verified_calendar_meeting(db, prospect.id)
            or prospect_has_pending_meeting(db, prospect)
        )
    except Exception:
        return False


_GREETING_RE = re.compile(
    r"^\s*(?:hola|buen[oa]s?(?:\s+d[ií]as|\s+tardes|\s+noches)?)\b[^,.!\n]*[,.!]?\s*", re.IGNORECASE
)
_RECONFIRM_RE = re.compile(
    r"\b(?:confirm\w*|nos\s+vemos|te\s+agend\w*|qued(?:amos|a)\s+(?:entonces|agendad\w*)|invitaci[oó]n"
    r"|te\s+(?:enviar[eé]|mando|env[ií]o)\s+(?:el\s+)?(?:enlace|link)"
    r"|(?:enviar[eé]|mando|env[ií]o)\s+(?:el\s+)?(?:enlace|link)\s+para\s+la\s+(?:llamada|reuni)"
    r"|quedo\s+(?:atent\w*|a\s+(?:tu\s+)?disposici[oó]n)|cualquier\s+(?:cosa|duda|consulta))\b",
    re.IGNORECASE,
)
_ACK_ONLY_RE = re.compile(
    r"^\s*(?:perfecto|genial|listo|dale|excelente|bárbaro|barbaro)"
    r"(?:\s*[,.]?\s*[A-Za-zÁÉÍÓÚáéíóúÑñ]+)?[.!]?\s*$",
    re.IGNORECASE,
)
_SIGNOFF_RE = re.compile(r"^(?:saludos|abrazo|un\s+abrazo|gracias|slds)\b", re.IGNORECASE)


def _answer_for_booking_reply(text: str | None) -> str:
    """Respuesta de la IA a la pregunta, sin saludo, firma ni otra confirmación de la reunión."""
    raw = _GREETING_RE.sub("", (text or "").strip(), count=1).strip()
    kept: list[str] = []
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        if _SIGNOFF_RE.match(line) or (len(line.split()) <= 2 and kept):
            break
        sentences = re.split(r"(?<=[.!?])\s+", line)
        line = " ".join(
            s for s in sentences if not _RECONFIRM_RE.search(s) and not _ACK_ONLY_RE.match(s)
        ).strip()
        if line and not _ACK_ONLY_RE.match(line):
            kept.append(line)
    out = " ".join(kept).strip()
    return out[:1].upper() + out[1:] if out else ""


def _merge_booking_and_answer(confirmation: str, answer: str) -> str:
    lines = confirmation.rstrip().splitlines()
    closing = ""
    if lines and re.match(r"^\s*nos\s+vemos", lines[-1], re.IGNORECASE):
        closing = lines.pop().strip()
    head = "\n".join(lines).rstrip()
    return f"{head}\n\n{answer}" + (f"\n\n{closing}" if closing else "")


def _generate_reply_content(
    db: Session,
    *,
    campaign: Campaign,
    prospect: Prospect,
    body: str,
    sig: ci.InboundSignals,
    history_payload: list[dict[str, str]],
    meeting_booked: bool = False,
) -> tuple[str, str, bool, bool]:
    education = campaign_education_blob(db, campaign, inbound_reply_channel="email", inbound_text=body)
    policy = load_behavior_policy(db, campaign.company_id)
    norm_in = ci.normalize_inbound_text_for_classification(body)
    response_class, _ = ci.classify_commercial_response(body, sig)
    reply_objective = ci.resolve_reply_objective(
        text=body,
        sig=sig,
        response_class=response_class,
    )
    booking_priority = resolve_booking_priority_from_signals(
        policy,
        inbound_text=norm_in or body,
        explicit_meeting_commitment=bool(sig.explicit_meeting_commitment),
        prospect_wants_meeting=bool(sig.prospect_wants_meeting),
        interest_level=sig.interest_level,
    )
    if reply_objective == "rechazo" or response_class in ("no_interesado", "contactar_mas_adelante"):
        booking_priority = False
    if ci.inbound_insists_info_before_meeting(norm_in or body):
        booking_priority = False
    if meeting_booked:
        booking_priority = False
    if ci.inbound_busy_postpone_not_scheduling(body):
        booking_priority = False
    timing_soft = (
        sig.objection_type != "not_interested"
        and ci.timing_deferral_should_apply(sig, inbound_text=body)
        and not booking_priority
    )

    campaign_ctx = _gmail_style_campaign_ctx(campaign)
    product_ctx = followup_engine._product_dict(campaign)
    to_addr = (prospect.email or "").strip()
    prospect_ctx = {
        "name": prospect.name,
        "company_name": prospect.company_name,
        "role": prospect.role or "",
        "industry": prospect.industry or "",
        "country": prospect.country or "",
        "email": to_addr,
    }
    summary = (getattr(prospect, "conversation_summary", None) or "").strip()
    if summary:
        prospect_ctx["conversation_summary"] = summary

    substantive = bool(
        sig.asks_concrete_questions
        or sig.objection_type in ("send_info", "other")
        or inbound_text_needs_substantive_answer(norm_in or body)
    )

    subject, reply_body = generate_gmail_draft_email(
        prospect=prospect_ctx,
        campaign=campaign_ctx,
        product=product_ctx,
        tone=campaign.tone,
        education=education,
        conversation_history=history_payload,
        last_prospect_inbound=norm_in or body,
        prospect_timing_soft=timing_soft,
        prospect_booking_priority=booking_priority,
        prospect_substantive_questions=substantive,
        ai_policy=policy,
        interest_level=sig.interest_level,
        prospect_wants_meeting=bool(sig.prospect_wants_meeting),
        explicit_meeting_commitment=bool(sig.explicit_meeting_commitment),
        reply_objective=reply_objective,
        response_class=response_class,
        meeting_already_booked=meeting_booked,
    )
    return subject, reply_body, timing_soft, booking_priority


def _apply_post_reply_pipeline(
    db: Session,
    *,
    campaign: Campaign,
    prospect: Prospect,
    sig: ci.InboundSignals,
    body: str,
    timing_soft: bool,
    booking_priority: bool,
) -> None:
    if mseq.prospect_in_meeting_priority(db, prospect):
        mseq.enforce_meeting_priority_over_sequence(db, prospect, campaign)
    elif sig.objection_type == "not_interested":
        mseq.mark_encajonado(prospect)
    elif timing_soft:
        resume = ci.infer_defer_resume_utc(
            inbound_text=body,
            defer_iso=sig.defer_resume_at_iso,
            now=datetime.now(UTC),
        )
        mseq.apply_prospect_timing_deferral(
            db,
            prospect,
            campaign,
            defer_resume_at=resume,
            inbound_snippet=body[:480],
        )
    else:
        norm_body = ci.normalize_inbound_text_for_classification(body)
        rb = bool(norm_body.strip()) and ci.inbound_wants_immediate_booking(norm_body)
        mseq.clear_postergado_state(
            db,
            prospect,
            campaign,
            reason="prioridad de agendamiento" if rb else "inbound reclasificado (sin postergación)",
        )
        mseq.promote_operational_group_after_prospect_reply(prospect)

    from app.services import pipeline_sync

    pipeline_sync.sync_pipeline_from_status(prospect)


def _anchor_reply_thread_id(
    db: Session,
    *,
    company_id: int,
    user_id: int,
    prospect: Prospect,
    inbound_gmail_message_id: str,
) -> str | None:
    """
    El reply debe ir al hilo del inbound que respondemos.
    Si solo usamos prospect.gmail_thread_id, un resolve viejo (Calendar, etc.)
    puede abrir otro hilo.
    """
    import httpx

    from app.services.gmail_threads import fetch_message_metadata

    stored = (prospect.gmail_thread_id or "").strip() or None
    mid = (inbound_gmail_message_id or "").strip()
    if not mid:
        return stored
    try:
        access, _row = get_valid_gmail_connection(db, company_id=company_id, user_id=user_id)
        with httpx.Client(timeout=30.0) as client:
            meta = fetch_message_metadata(client, access, mid)
        tid = ((meta or {}).get("threadId") or "").strip() or None
        if tid:
            if tid != stored:
                logger.info(
                    "[inbound_auto_reply] re-anchor thread prospect_id=%s from=%s to=%s via inbound mid",
                    getattr(prospect, "id", None),
                    (stored or "—")[:20],
                    tid[:20],
                )
                prospect.gmail_thread_id = tid
            return tid
    except Exception:
        logger.warning(
            "[inbound_auto_reply] thread resolve from inbound failed prospect_id=%s mid=%s",
            getattr(prospect, "id", None),
            mid[:24],
            exc_info=True,
        )
    return stored


def _last_outbound_email_provider(db: Session, prospect_id: int) -> str:
    from app.models.outreach import OutreachMessage
    from sqlalchemy import select

    row = db.scalars(
        select(OutreachMessage)
        .where(
            OutreachMessage.prospect_id == int(prospect_id),
            OutreachMessage.channel == "email",
            OutreachMessage.direction == "outbound",
        )
        .order_by(OutreachMessage.id.desc())
    ).first()
    if row is None:
        return "gmail"
    text = row.message or ""
    if (
        "[Outlook enviado" in text
        or "[Borrador Outlook" in text
        or "[Outlook ·" in text
    ):
        return "microsoft"
    return "gmail"


def _microsoft_inbound_from_address(access: str, inbound_message_id: str) -> str | None:
    import urllib.parse

    mid = (inbound_message_id or "").strip()
    if not mid:
        return None
    url = f"https://graph.microsoft.com/v1.0/me/messages/{urllib.parse.quote(mid, safe='')}"
    import httpx

    with httpx.Client(timeout=30.0) as client:
        res = client.get(url, headers={"Authorization": f"Bearer {access}"})
        if res.status_code != 200:
            return None
        data = res.json()
    return (
        ((data.get("from") or {}).get("emailAddress") or {}).get("address") or ""
    ).strip() or None


def _gmail_inbound_from_address(
    db: Session, *, company_id: int, user_id: int, inbound_message_id: str
) -> str | None:
    import httpx

    from app.services.gmail_inbound_sync import parse_address_email
    from app.services.gmail_threads import fetch_message_metadata

    mid = (inbound_message_id or "").strip()
    if not mid:
        return None
    try:
        access, _row = get_valid_gmail_connection(db, company_id=company_id, user_id=user_id)
        with httpx.Client(timeout=30.0) as client:
            meta = fetch_message_metadata(client, access, mid)
    except Exception:
        return None
    if not meta:
        return None
    headers = (meta.get("payload") or {}).get("headers") or []
    for h in headers:
        if isinstance(h, dict) and (h.get("name") or "").lower() == "from":
            return parse_address_email(str(h.get("value") or "")) or None
    return None


def resolve_auto_reply_to_address(
    db: Session,
    *,
    company_id: int,
    user_id: int,
    mail_provider: str,
    inbound_message_id: str,
    prospect: Prospect,
) -> str:
    """Responder al remitente real del inbound (p. ej. Gmail personal), no solo a ficha CRM."""
    from app.services.gmail_inbound_sync import _norm_email

    fallback = (prospect.email or "").strip()
    inbound_from: str | None = None
    provider = (mail_provider or "").strip().lower()
    try:
        if provider == "microsoft":
            from app.services.microsoft_mail_connection import get_valid_microsoft_mail_connection

            access, _row = get_valid_microsoft_mail_connection(
                db, company_id=company_id, user_id=user_id
            )
            inbound_from = _microsoft_inbound_from_address(access, inbound_message_id)
        elif provider == "gmail":
            inbound_from = _gmail_inbound_from_address(
                db,
                company_id=company_id,
                user_id=user_id,
                inbound_message_id=inbound_message_id,
            )
    except Exception:
        logger.warning(
            "[inbound_auto_reply] inbound_from lookup failed prospect_id=%s",
            prospect.id,
            exc_info=True,
        )

    pick = fallback
    if inbound_from and "@" in inbound_from:
        skip = deliverable_email_skip_reason(inbound_from)
        if not skip:
            pick = inbound_from.strip()
        elif not fallback:
            pick = inbound_from.strip()
    elif provider == "microsoft" and not _is_graph_message_id(inbound_message_id):
        graph_mid = resolve_microsoft_reply_message_id(db, int(prospect.id), inbound_message_id)
        if graph_mid:
            try:
                from app.services.microsoft_mail_connection import (
                    get_valid_microsoft_mail_connection,
                )

                access, _row = get_valid_microsoft_mail_connection(
                    db, company_id=company_id, user_id=user_id
                )
                inbound_from = _microsoft_inbound_from_address(access, graph_mid)
                if inbound_from and "@" in inbound_from:
                    skip = deliverable_email_skip_reason(inbound_from)
                    if not skip:
                        pick = inbound_from.strip()
            except Exception:
                pass

    op_email = ""
    try:
        if provider == "microsoft":
            from app.services.microsoft_mail_connection import get_valid_microsoft_mail_connection

            _access, row = get_valid_microsoft_mail_connection(
                db, company_id=company_id, user_id=user_id
            )
            op_email = (row.external_email or "").strip()
        elif provider == "gmail":
            _access, row = get_valid_gmail_connection(db, company_id=company_id, user_id=user_id)
            op_email = (getattr(row, "external_email", None) or "").strip()
    except Exception:
        op_email = ""

    if op_email and _norm_email(pick) == _norm_email(op_email) and inbound_from:
        alt_skip = deliverable_email_skip_reason(inbound_from)
        if inbound_from and "@" in inbound_from and not alt_skip:
            logger.info(
                "[inbound_auto_reply] reply_to corrected from self-mailbox to inbound_from "
                "prospect_id=%s was=%s now=%s",
                prospect.id,
                pick,
                inbound_from,
            )
            pick = inbound_from.strip()

    return pick


def _resolve_inbound_mail_operator(
    db: Session,
    *,
    company_id: int,
    campaign: Campaign,
    prospect_id: int,
) -> tuple[str | None, int | None]:
    from app.models.user import User
    from app.services.manual_sequence_kickoff import (
        try_find_gmail_operator,
        try_find_microsoft_mail_operator,
    )

    preferred = db.get(User, int(campaign.seller_id)) if campaign.seller_id else None
    provider = _last_outbound_email_provider(db, prospect_id)
    ms_op = try_find_microsoft_mail_operator(db, company_id=company_id, preferred=preferred)
    gmail_op = try_find_gmail_operator(db, company_id=company_id, preferred=preferred)
    if provider == "microsoft" and ms_op is not None:
        return "microsoft", int(ms_op.id)
    if gmail_op is not None:
        return "gmail", int(gmail_op.id)
    if ms_op is not None:
        return "microsoft", int(ms_op.id)
    return None, None


def _execute_delivery(
    db: Session,
    *,
    campaign: Campaign,
    prospect: Prospect,
    inbound_gmail_message_id: str,
    subject: str,
    reply_body: str,
    delivery: Literal["draft", "send"],
    timing_soft: bool,
    is_meeting_confirmation: bool = False,
) -> str:
    cid = int(campaign.company_id)
    thread_id = (prospect.gmail_thread_id or "").strip() or None
    from app.services.meeting_slot_parser import sanitize_email_body_for_send
    from app.services.outbound_text_normalize import (
        apply_email_thread_envelope,
        normalize_inbound_reply_body,
        resolve_email_thread_phase,
    )
    from app.services.linkedin_reply_compose import _seller_first_name

    reply_body = sanitize_email_body_for_send(reply_body)
    if not reply_body.strip():
        return "skipped"
    reply_body = normalize_inbound_reply_body(reply_body, channel="email")

    history_rows = followup_engine._messages_desc(db, prospect.id, prospect=prospect)
    phase = resolve_email_thread_phase(
        history_rows,
        is_meeting_confirmation=bool(is_meeting_confirmation),
    )
    seller = (getattr(campaign, "sender_name", None) or "").strip() or _seller_first_name(
        campaign, db=db
    )
    company_name = None
    if phase == "thread_start":
        from app.services.outreach_display_names import outreach_company_display

        co = getattr(campaign, "company", None)
        if co is not None:
            company_name = outreach_company_display(getattr(co, "name", None)) or None
    reply_body = apply_email_thread_envelope(
        reply_body,
        phase=phase,
        prospect_name=getattr(prospect, "name", None),
        seller_name=seller,
        company_name=company_name,
    )
    subject = (subject or "").strip() or "Re:"

    mail_provider, uid_opt = _resolve_inbound_mail_operator(
        db, company_id=cid, campaign=campaign, prospect_id=int(prospect.id)
    )
    if mail_provider is None or uid_opt is None:
        logger.warning(
            "[inbound_auto_reply] mail skipped: no gmail/outlook operator prospect_id=%s seller=%s",
            prospect.id,
            campaign.seller_id,
        )
        return "skipped"
    uid = int(uid_opt)
    to_addr = resolve_auto_reply_to_address(
        db,
        company_id=cid,
        user_id=uid,
        mail_provider=mail_provider,
        inbound_message_id=inbound_gmail_message_id,
        prospect=prospect,
    )
    if not to_addr or "@" not in to_addr:
        return "skipped"

    marker = auto_reply_marker(inbound_gmail_message_id, mail_provider=mail_provider)
    mid_norm = _norm_gmail_mid(inbound_gmail_message_id)
    if mid_norm and _has_outbound_auto_reply_for_inbound(db, int(prospect.id), mid_norm):
        record_auto_reply_receipt(
            db,
            company_id=cid,
            campaign_id=int(campaign.id),
            prospect_id=int(prospect.id),
            inbound_gmail_message_id=mid_norm,
            outcome="draft" if delivery == "draft" else "sent",
        )
        return "skipped_already"

    if mail_provider == "gmail":
        # Anclar al hilo del inbound (antes de draft/send).
        thread_id = _anchor_reply_thread_id(
            db,
            company_id=cid,
            user_id=uid,
            prospect=prospect,
            inbound_gmail_message_id=inbound_gmail_message_id,
        ) or thread_id

    if delivery == "send" and mail_provider == "microsoft":
        from app.services import outreach_metrics as om
        from app.services.microsoft_graph_send import send_email_for_user
        from app.services.operational_safety import assert_live_email_send_allowed

        if not om.is_real_mode():
            return "skipped"
        try:
            assert_live_email_send_allowed(db, company_id=cid)
        except HTTPException:
            return "skipped"
        skip = deliverable_email_skip_reason(to_addr)
        if skip:
            return "skipped"
        ms_reply_id = resolve_microsoft_reply_message_id(
            db, int(prospect.id), inbound_gmail_message_id
        )
        logger.info(
            "[inbound_auto_reply] sending outlook prospect_id=%s campaign_id=%s to=%s "
            "reply_anchor=%s",
            prospect.id,
            campaign.id,
            to_addr,
            (ms_reply_id or inbound_gmail_message_id)[:32],
        )
        try:
            out = send_email_for_user(
                db,
                company_id=cid,
                user_id=uid,
                to_addr=to_addr,
                subject=subject,
                body=reply_body,
                reply_to_message_id=ms_reply_id,
            )
            stamp = int(_utc_now().timestamp())
            gid = f"ms-reply-{prospect.id}-{stamp}-{inbound_gmail_message_id[:20]}"
            hist_text = (
                f"{marker}\n[Outlook · respuesta automática Nexus]\nAsunto: {subject}\n\n{reply_body}"
            )
            db.add(
                make_message(
                    prospect_id=prospect.id,
                    campaign_id=campaign.id,
                    sender_type="ai",
                    message=hist_text,
                    channel="email",
                    direction="outbound",
                    gmail_message_id=gid,
                )
            )
            followup_engine.record_ai_outbound(
                db,
                prospect,
                campaign_calendar_link=campaign.calendar_link or "",
                outbound_text=reply_body,
                closes_inbound_review=True,
            )
            if prospect.status not in (
                ProspectStatus.meeting_booked.value,
                ProspectStatus.not_interested.value,
            ):
                prospect.status = ProspectStatus.replied.value
            mseq._append_log(
                campaign,
                f"Nexus envió respuesta automática por Outlook · {prospect.name or prospect.email}",
                kind="outbound",
                channel="email",
            )
            record_auto_reply_receipt(
                db,
                company_id=cid,
                campaign_id=int(campaign.id),
                prospect_id=int(prospect.id),
                inbound_gmail_message_id=inbound_gmail_message_id,
                outcome="sent",
            )
            _maybe_schedule_followup(db, campaign, prospect, timing_soft=timing_soft)
            del out  # envío real vía Graph
            return "sent"
        except Exception as exc:
            logger.warning(
                "[inbound_auto_reply] outlook threaded send fail prospect_id=%s: %s",
                prospect.id,
                exc,
                exc_info=True,
            )
            if ms_reply_id:
                try:
                    send_email_for_user(
                        db,
                        company_id=cid,
                        user_id=uid,
                        to_addr=to_addr,
                        subject=subject,
                        body=reply_body,
                        reply_to_message_id=None,
                    )
                    stamp = int(_utc_now().timestamp())
                    gid = f"ms-reply-{prospect.id}-{stamp}-fallback"
                    hist_text = (
                        f"{marker}\n[Outlook · respuesta automática Nexus]\n"
                        f"Asunto: {subject}\n\n{reply_body}"
                    )
                    db.add(
                        make_message(
                            prospect_id=prospect.id,
                            campaign_id=campaign.id,
                            sender_type="ai",
                            message=hist_text,
                            channel="email",
                            direction="outbound",
                            gmail_message_id=gid,
                        )
                    )
                    followup_engine.record_ai_outbound(
                        db,
                        prospect,
                        campaign_calendar_link=campaign.calendar_link or "",
                        outbound_text=reply_body,
                        closes_inbound_review=True,
                    )
                    if prospect.status not in (
                        ProspectStatus.meeting_booked.value,
                        ProspectStatus.not_interested.value,
                    ):
                        prospect.status = ProspectStatus.replied.value
                    mseq._append_log(
                        campaign,
                        f"Nexus envió respuesta automática por Outlook · "
                        f"{prospect.name or prospect.email}",
                        kind="outbound",
                        channel="email",
                    )
                    record_auto_reply_receipt(
                        db,
                        company_id=cid,
                        campaign_id=int(campaign.id),
                        prospect_id=int(prospect.id),
                        inbound_gmail_message_id=inbound_gmail_message_id,
                        outcome="sent",
                    )
                    _maybe_schedule_followup(db, campaign, prospect, timing_soft=timing_soft)
                    return "sent"
                except Exception as exc2:
                    logger.exception(
                        "[inbound_auto_reply] outlook fallback send fail prospect_id=%s: %s",
                        prospect.id,
                        exc2,
                    )
            record_auto_reply_receipt(
                db,
                company_id=cid,
                campaign_id=int(campaign.id),
                prospect_id=int(prospect.id),
                inbound_gmail_message_id=inbound_gmail_message_id,
                outcome="failed",
            )
            mseq._append_log(
                campaign,
                f"Falló envío automático Outlook para {prospect.name or prospect.email} "
                f"(no se creó otro borrador; reintentá o revisá M365).",
                kind="error",
                channel="email",
            )
            return "failed"

    if delivery == "send" and mail_provider == "gmail":
        from app.services import outreach_metrics as om
        from app.services.operational_safety import assert_live_email_send_allowed

        if not om.is_real_mode():
            logger.warning(
                "[inbound_auto_reply] gmail send skipped: real_mode_required prospect_id=%s",
                prospect.id,
            )
            return "skipped"
        try:
            assert_live_email_send_allowed(db, company_id=cid)
        except HTTPException:
            logger.warning(
                "[inbound_auto_reply] gmail send blocked: global_stop prospect_id=%s",
                prospect.id,
            )
            return "skipped"
        skip = deliverable_email_skip_reason(to_addr)
        if skip:
            logger.warning(
                "[inbound_auto_reply] gmail send skipped: undeliverable email prospect_id=%s reason=%s",
                prospect.id,
                skip,
            )
            return "skipped"
        logger.info(
            "[inbound_auto_reply] sending email prospect_id=%s campaign_id=%s to=%s thread=%s",
            prospect.id,
            campaign.id,
            to_addr,
            thread_id or "—",
        )
        try:
            _, row = get_valid_gmail_connection(db, company_id=cid, user_id=uid)
            from_addr = (row.external_email or "").strip()
            if not from_addr:
                logger.warning(
                    "[inbound_auto_reply] gmail send skipped: no from_addr prospect_id=%s",
                    prospect.id,
                )
                return "skipped"
            out = send_email_for_user(
                db,
                company_id=cid,
                user_id=uid,
                from_addr=from_addr,
                to_addr=to_addr,
                subject=subject,
                body=reply_body,
                thread_id=thread_id,
            )
            gid = (out.get("gmail_message_id") or "").strip() or None
            if not gid:
                raise RuntimeError("Gmail send returned empty message id")
            tid = (out.get("thread_id") or "").strip() or None
            if tid:
                prospect.gmail_thread_id = tid
            logger.info(
                "[inbound_auto_reply] gmail send success prospect_id=%s gmail_message_id=%s",
                prospect.id,
                gid,
            )
        except Exception as exc:
            logger.exception(
                "[inbound_auto_reply] gmail send fail prospect_id=%s: %s — fallback to draft",
                prospect.id,
                exc,
            )
            mseq._append_log(
                campaign,
                f"Envío automático falló; Nexus crea borrador · {prospect.name or prospect.email}",
                kind="info",
                channel="email",
            )
            return _execute_delivery(
                db,
                campaign=campaign,
                prospect=prospect,
                inbound_gmail_message_id=inbound_gmail_message_id,
                subject=subject,
                reply_body=reply_body,
                delivery="draft",
                timing_soft=timing_soft,
                is_meeting_confirmation=bool(is_meeting_confirmation),
            )
        hist_text = f"{marker}\n[Gmail · respuesta automática Nexus]\nAsunto: {subject}\n\n{reply_body}"
        db.add(
            make_message(
                prospect_id=prospect.id,
                campaign_id=campaign.id,
                sender_type="ai",
                message=hist_text,
                channel="email",
                direction="outbound",
                gmail_message_id=gid,
            )
        )
        followup_engine.record_ai_outbound(
            db,
            prospect,
            campaign_calendar_link=campaign.calendar_link or "",
            outbound_text=reply_body,
            closes_inbound_review=True,
        )
        if prospect.status not in (
            ProspectStatus.meeting_booked.value,
            ProspectStatus.not_interested.value,
        ):
            prospect.status = ProspectStatus.replied.value
        mseq._append_log(
            campaign,
            f"Nexus envió respuesta automática por Gmail · {prospect.name or prospect.email}",
            kind="outbound",
            channel="email",
        )
        record_auto_reply_receipt(
            db,
            company_id=cid,
            campaign_id=int(campaign.id),
            prospect_id=int(prospect.id),
            inbound_gmail_message_id=inbound_gmail_message_id,
            outcome="sent",
        )
        try:
            from app.services.meeting_scheduling_extras import (
                finalize_meeting_after_confirmation_sent,
            )

            finalize_meeting_after_confirmation_sent(
                db,
                prospect=prospect,
                campaign=campaign,
                reply_body=reply_body,
            )
        except Exception:
            logger.debug("finalize meeting after confirmation email send failed", exc_info=True)
        _maybe_schedule_followup(db, campaign, prospect, timing_soft=timing_soft)
        return "sent"

    if mail_provider == "microsoft" and delivery != "draft":
        logger.error(
            "[inbound_auto_reply] outlook send path fell through without send/draft "
            "prospect_id=%s delivery=%s",
            prospect.id,
            delivery,
        )
        return "failed"

    if mail_provider == "microsoft" and delivery == "draft":
        from app.services.microsoft_graph_send import create_draft_for_user as ms_create_draft

        logger.info(
            "[inbound_auto_reply] creating outlook draft prospect_id=%s campaign_id=%s to=%s",
            prospect.id,
            campaign.id,
            to_addr,
        )
        draft_reply_id = resolve_microsoft_reply_message_id(
            db, int(prospect.id), inbound_gmail_message_id
        )
        try:
            ms_create_draft(
                db,
                company_id=cid,
                user_id=uid,
                to_addr=to_addr,
                subject=subject,
                body=reply_body,
                reply_to_message_id=draft_reply_id,
            )
        except Exception:
            ms_create_draft(
                db,
                company_id=cid,
                user_id=uid,
                to_addr=to_addr,
                subject=subject,
                body=reply_body,
                reply_to_message_id=None,
            )
        hist_text = (
            f"{marker}\n[Borrador Outlook · respuesta automática a inbound]\n"
            f"Asunto: {subject}\n\n{reply_body}"
        )
        db.add(
            make_message(
                prospect_id=prospect.id,
                campaign_id=campaign.id,
                sender_type="system",
                message=hist_text,
                channel="email",
                direction="outbound",
            )
        )
        followup_engine.record_ai_outbound(
            db,
            prospect,
            campaign_calendar_link=campaign.calendar_link or "",
            outbound_text=reply_body,
            closes_inbound_review=True,
        )
        if prospect.status in (
            ProspectStatus.imported.value,
            ProspectStatus.compatible.value,
            ProspectStatus.contacted.value,
        ):
            prospect.status = ProspectStatus.replied.value
        mseq._append_log(
            campaign,
            f"Borrador en Outlook (aún no llega al prospecto): enviá desde Borradores o reconectá M365 · "
            f"Para: {to_addr} · {prospect.name or prospect.email}",
            kind="info",
            channel="email",
        )
        record_auto_reply_receipt(
            db,
            company_id=cid,
            campaign_id=int(campaign.id),
            prospect_id=int(prospect.id),
            inbound_gmail_message_id=inbound_gmail_message_id,
            outcome="draft",
        )
        _maybe_schedule_followup(db, campaign, prospect, timing_soft=timing_soft)
        return "draft"

    logger.info(
        "[inbound_auto_reply] creating gmail draft prospect_id=%s campaign_id=%s to=%s",
        prospect.id,
        campaign.id,
        to_addr,
    )
    out = create_draft_for_user(
        db,
        company_id=cid,
        user_id=uid,
        to_addr=to_addr,
        subject=subject,
        body=reply_body,
        thread_id=thread_id,
    )
    tid = (out.get("thread_id") or "").strip()
    if tid and not thread_id:
        prospect.gmail_thread_id = tid
    hist_text = (
        f"{marker}\n[Borrador Gmail · respuesta automática a inbound]\nAsunto: {subject}\n\n{reply_body}"
    )
    db.add(
        make_message(
            prospect_id=prospect.id,
            campaign_id=campaign.id,
            sender_type="system",
            message=hist_text,
            channel="email",
            direction="outbound",
        )
    )
    followup_engine.record_ai_outbound(
        db,
        prospect,
        campaign_calendar_link=campaign.calendar_link or "",
        outbound_text=reply_body,
        closes_inbound_review=True,
    )
    if prospect.status in (
        ProspectStatus.imported.value,
        ProspectStatus.compatible.value,
        ProspectStatus.contacted.value,
    ):
        prospect.status = ProspectStatus.replied.value
    mseq._append_log(
        campaign,
        f"Nexus creó borrador automático tras respuesta · {prospect.name or prospect.email}",
        kind="outbound",
        channel="email",
    )
    record_auto_reply_receipt(
        db,
        company_id=cid,
        campaign_id=int(campaign.id),
        prospect_id=int(prospect.id),
        inbound_gmail_message_id=inbound_gmail_message_id,
        outcome="draft",
    )
    _maybe_schedule_followup(db, campaign, prospect, timing_soft=timing_soft)
    return "draft"


def deliver_auto_reply_for_inbound(
    db: Session,
    *,
    campaign: Campaign,
    prospect: Prospect,
    inbound_gmail_message_id: str,
    inbound_plain: str | None = None,
    force_immediate: bool = False,
    prior_prospect_status: str | None = None,
) -> str:
    """
    Tras inbound persistido: clasifica y borrador inmediato o programa envío.
    Devuelve: draft | sent | scheduled | skipped* 
    """
    mid = _norm_gmail_mid(inbound_gmail_message_id)

    def _skip(reason: str, detail: str = "") -> str:
        prev = get_auto_reply_receipt(db, prospect.id, mid)
        first_seen = prev is None
        if reason.startswith("skipped") or reason in _TERMINAL_AUTO_REPLY_OUTCOMES:
            record_auto_reply_receipt(
                db,
                company_id=int(campaign.company_id),
                campaign_id=int(campaign.id),
                prospect_id=int(prospect.id),
                inbound_gmail_message_id=mid,
                outcome=reason,
            )
        if first_seen and reason not in _SILENT_ACTIVITY_OUTCOMES:
            log_auto_reply_outcome_to_activity(
                campaign, prospect, mid, reason, detail=detail
            )
        return reason

    if not inbound_auto_reply_enabled():
        return _skip("skipped_disabled")

    # Botón «Iniciar secuencia»: sin start → no agent / no auto-reply.
    if getattr(prospect, "sequence_started_at", None) is None:
        return _skip("skipped", "secuencia no iniciada")

    from app.services.gmail_inbound_sync import prospect_has_email_outbound

    # Solo hilos Nexus (ya escribimos por mail a esta cuenta).
    if not prospect_has_email_outbound(db, int(prospect.id)):
        return _skip("skipped", "sin hilo Nexus (sin outbound email nuestro)")

    from app.services.meeting_scheduling_extras import auto_reply_silenced

    silence = auto_reply_silenced(prospect)
    # Confirmación de reunión ya planificada: no silenciar (el booking marca meeting_booked
    # antes de que el worker envíe el mail «Listo, te agendé…»).
    planned_for_silence = _planned_reply(db, prospect.id, mid) if force_immediate else None
    allow_meeting_confirmation = _allow_meeting_confirmation_despite_silence(
        silence, planned_for_silence
    )
    if silence and not allow_meeting_confirmation:
        labels = {
            "ai_paused": "IA pausada para prospecto",
            "manual_pause": "secuencia pausada por el SDR: no auto-contestar",
            "meeting_booked": (
                "reunión ya agendada: sacar foco — no leer, no agent, no contestar"
            ),
            "meeting_done": "reunión cerrada: sacar foco — no contestar",
        }
        detail = labels.get(silence, silence)
        if silence in ("meeting_booked", "meeting_done"):
            return _skip("skipped_closed", detail)
        record_ai_decision(
            db,
            company_id=campaign.company_id,
            campaign_id=campaign.id,
            prospect_id=prospect.id,
            event_type="inbound_skip",
            decision=f"silenced_{silence}",
            summary=f"No respondió: {detail}",
            payload={"inbound_gmail_message_id": mid},
        )
        return _skip("skipped", detail)

    from app.services import prospect_opt_out

    opt_body = _extract_plain_body(inbound_plain, _get_inbound_row(db, prospect.id, mid))
    if prospect_opt_out.should_suppress_inbound(prospect, opt_body):
        prospect_opt_out.apply_opt_out(
            db, campaign=campaign, prospect=prospect, channel="email", inbound_text=opt_body
        )
        return _skip("skipped_opt_out", "pidió la baja")

    campaign_paused = bool(getattr(campaign, "automation_paused", False))

    company = db.get(Company, campaign.company_id)
    if company and getattr(company, "global_automation_stop", False):
        record_ai_decision(
            db,
            company_id=campaign.company_id,
            campaign_id=campaign.id,
            prospect_id=prospect.id,
            event_type="inbound_skip",
            decision="skipped_global_stop",
            summary="No respondió: parada global de automatización activa",
            payload={"inbound_gmail_message_id": mid},
        )
        return _skip("skipped_disabled", "parada global")

    if getattr(prospect, "ai_paused", False):
        record_ai_decision(
            db,
            company_id=campaign.company_id,
            campaign_id=campaign.id,
            prospect_id=prospect.id,
            event_type="inbound_skip",
            decision="skipped_ai_paused",
            summary="No respondió: agente IA pausado para este prospecto",
            payload={"inbound_gmail_message_id": mid},
        )
        return _skip("skipped", "IA pausada para prospecto")

    if not campaign.seller_id:
        return _skip("skipped", "sin vendedor asignado")

    inbound_row = _get_inbound_row(db, prospect.id, mid)
    if inbound_row is None:
        return _skip("skipped_no_inbound")

    from app.services.inbound_reply_limits import cap_skip_detail, sequence_ai_reply_cap_reached

    body_for_cap = _extract_plain_body(inbound_plain, inbound_row)
    capped, ai_count, ai_cap = sequence_ai_reply_cap_reached(db, prospect)
    if capped and not _scheduling_inbound_exempt_from_ai_cap(body_for_cap):
        return _skip("skipped_cap", cap_skip_detail(prospect, ai_count, ai_cap))

    if already_auto_replied(
        db,
        prospect.id,
        mid,
        executing_scheduled_task=force_immediate,
    ):
        task = get_pending_send_task(db, prospect.id, mid)
        if task is not None:
            logger.info(
                "[inbound_auto_reply] scheduled_duplicate prospect_id=%s inbound=%s task_id=%s",
                prospect.id,
                mid,
                task.id,
            )
            return "scheduled_duplicate"
        logger.info(
            "[inbound_auto_reply] skipped_already prospect_id=%s inbound=%s force_immediate=%s",
            prospect.id,
            mid,
            force_immediate,
        )
        return _skip("skipped_already", "ya finalizado")

    mail_provider_early, uid_early = _resolve_inbound_mail_operator(
        db,
        company_id=int(campaign.company_id),
        campaign=campaign,
        prospect_id=int(prospect.id),
    )
    from app.services.meeting_scheduling_extras import outlook_inbound_booking_scope

    _outlook_booking = (mail_provider_early or "").strip().lower() == "microsoft"
    with outlook_inbound_booking_scope(enabled=_outlook_booking):
        return _deliver_auto_reply_after_operator_resolved(
            db,
            campaign=campaign,
            prospect=prospect,
            inbound_gmail_message_id=inbound_gmail_message_id,
            inbound_plain=inbound_plain,
            force_immediate=force_immediate,
            prior_prospect_status=prior_prospect_status,
            mid=mid,
            mail_provider_early=mail_provider_early,
            uid_early=uid_early,
            campaign_paused=campaign_paused,
            _skip=_skip,
        )


def _deliver_auto_reply_after_operator_resolved(
    db: Session,
    *,
    campaign: Campaign,
    prospect: Prospect,
    inbound_gmail_message_id: str,
    inbound_plain: str | None,
    force_immediate: bool,
    prior_prospect_status: str | None,
    mid: str,
    mail_provider_early: str | None,
    uid_early: int | None,
    campaign_paused: bool,
    _skip,
) -> str:
    if mail_provider_early and uid_early:
        to_addr = resolve_auto_reply_to_address(
            db,
            company_id=int(campaign.company_id),
            user_id=int(uid_early),
            mail_provider=mail_provider_early,
            inbound_message_id=mid,
            prospect=prospect,
        )
    else:
        to_addr = (prospect.email or "").strip()
    if not to_addr or "@" not in to_addr:
        return _skip("skipped", "email inválido")

    allowed = coerce_allowed_channels(getattr(campaign, "allowed_channels", None))
    if allowed and "email" not in allowed:
        return _skip("skipped", "canal email no permitido en campaña")

    inbound_row = _get_inbound_row(db, prospect.id, mid)
    if inbound_row is None:
        return _skip("skipped_no_inbound")
    body = _extract_plain_body(inbound_plain, inbound_row)
    if len(body) < 2:
        return _skip("skipped", "cuerpo inbound vacío")

    # Invitaciones Google Calendar / Meet: no son el prospecto escribiendo.
    if ci.looks_like_calendar_system_email(body):
        return _skip(
            "skipped",
            "invitación / update de Google Calendar (no contestar)",
        )

    planned = _planned_reply(db, prospect.id, mid) if force_immediate else None
    if planned is not None:
        still_auto = (
            not campaign_paused
            and _inbound_reply_mode(campaign) == InboundReplyMode.auto_send.value
            and _auto_send_operations_allowed()
        )
        outcome = _execute_delivery(
            db,
            campaign=campaign,
            prospect=prospect,
            inbound_gmail_message_id=inbound_gmail_message_id,
            subject=str(planned.get("subject") or "Re:"),
            reply_body=str(planned["body"]),
            delivery="send" if still_auto else "draft",
            timing_soft=bool(planned.get("timing_soft")),
            is_meeting_confirmation=bool(planned.get("is_meeting_confirmation")),
        )
        if not still_auto and outcome in ("sent", "draft"):
            log_auto_reply_outcome_to_activity(campaign, prospect, mid, outcome)
        return outcome

    history_rows = followup_engine._messages_desc(db, prospect.id, prospect=prospect)
    history_payload = followup_engine._payload(history_rows)

    sig = _classify_inbound(
        db, campaign=campaign, prospect=prospect, body=body, history_payload=history_payload
    )
    interest = (sig.interest_level or prospect.interest_level or "low").lower()
    objection = sig.objection_type or prospect.objection_type or "none"

    mseq._append_log(
        campaign,
        f"Nexus clasificó respuesta · {prospect.name or prospect.email}: "
        f"interés {interest}, objeción {objection}",
        kind="inbound",
        channel="email",
    )
    record_ai_decision(
        db,
        company_id=campaign.company_id,
        campaign_id=campaign.id,
        prospect_id=prospect.id,
        event_type="inbound_classify",
        decision=f"interest_{interest}",
        summary=(
            f"Clasificó inbound: interés {interest}, objeción {objection}"
            + (" · pide reunión" if sig.prospect_wants_meeting else "")
            + (" · preguntas concretas" if sig.asks_concrete_questions else "")
        ),
        payload={
            "signals": signals_payload(sig),
            "inbound_snippet": body[:500],
        },
        confidence=0.82 if sig.interest_level in ("high", "medium") else 0.65,
    )

    followup_engine.apply_inbound_signals(
        db,
        prospect,
        objection_type=sig.objection_type,
        interest_level=sig.interest_level,
    )
    prospect.status = ci.prospect_status_from_inbound_signals(prospect.status, sig)

    response_class, _ = ci.classify_commercial_response(body, sig)
    reply_objective = ci.resolve_reply_objective(
        text=body,
        sig=sig,
        response_class=response_class,
    )
    explicit_slot = ci.inbound_has_explicit_meeting_slot(body)
    policy = load_behavior_policy(db, campaign.company_id)
    norm_in = ci.normalize_inbound_text_for_classification(body)
    booking_priority = resolve_booking_priority_from_signals(
        policy,
        inbound_text=norm_in or body,
        explicit_meeting_commitment=bool(sig.explicit_meeting_commitment),
        prospect_wants_meeting=bool(sig.prospect_wants_meeting),
        interest_level=sig.interest_level,
    )
    if reply_objective == "rechazo" or response_class in ("no_interesado", "contactar_mas_adelante"):
        booking_priority = False
    if ci.inbound_insists_info_before_meeting(norm_in or body):
        booking_priority = False
    if _prospect_has_meeting(db, prospect):
        booking_priority = False
    if ci.inbound_busy_postpone_not_scheduling(body):
        booking_priority = False
    timing_soft = (
        sig.objection_type != "not_interested"
        and ci.timing_deferral_should_apply(sig, inbound_text=body)
        and not booking_priority
    )
    if explicit_slot:
        timing_soft = False
        booking_priority = True

    # Nexus Brain: orquestador + especialistas (Research / Writer / Booker / Policy).
    from app.services.inbound_turn_orchestrator import (
        inbound_asks_for_available_hours,
        resolve_inbound_scheduling_reply,
    )
    from app.services.nexus_brain import run_inbound_brain_turn
    from app.services.nexus_brain.contract import BrainTurnResult
    from app.services.openai_service import inbound_text_needs_substantive_answer

    pure_scheduling_ask = (
        inbound_asks_for_available_hours(body)
        and not inbound_text_needs_substantive_answer(body)
        and not bool(sig.asks_concrete_questions)
        and reply_objective not in ("rechazo",)
    )
    brain: BrainTurnResult | None = None
    if pure_scheduling_ask:
        sched = resolve_inbound_scheduling_reply(
            db,
            campaign=campaign,
            prospect=prospect,
            inbound_text=body,
            reply_objective=reply_objective or "agendar",
            sig=sig,
            channel="email",
        )
        if sched.action in (
            "offer_hours",
            "alternatives",
            "ask_slot",
            "ask_email",
            "calendar_link",
        ) and (sched.reply_body or "").strip():
            brain = BrainTurnResult(
                action=sched.action,  # type: ignore[arg-type]
                reply_body=str(sched.reply_body).strip(),
                meeting_booking=sched.meeting_booking,
                reply_objective=str(sched.reply_objective or "agendar"),
                response_class=str(sched.response_class or "interesado"),
                used_agent=False,
                notes=f"scheduling_short_circuit|{sched.notes or ''}",
                channel="email",
            )
    if brain is None:
        brain = run_inbound_brain_turn(
            db,
            campaign=campaign,
            prospect=prospect,
            inbound_text=body,
            channel="email",
            sig=sig,
            reply_objective=reply_objective,
            testing=False,
        )
    if (
        brain.action == "normal_reply"
        and pure_scheduling_ask
        and (brain.reply_body or "").strip()
    ):
        sched_fix = resolve_inbound_scheduling_reply(
            db,
            campaign=campaign,
            prospect=prospect,
            inbound_text=body,
            reply_objective=reply_objective or "agendar",
            sig=sig,
            channel="email",
        )
        if sched_fix.action in (
            "offer_hours",
            "alternatives",
            "ask_slot",
            "ask_email",
            "calendar_link",
        ) and (sched_fix.reply_body or "").strip():
            from dataclasses import replace

            brain = replace(
                brain,
                action=sched_fix.action,  # type: ignore[arg-type]
                reply_body=str(sched_fix.reply_body).strip(),
                meeting_booking=sched_fix.meeting_booking,
                reply_objective=str(sched_fix.reply_objective or "agendar"),
                response_class=str(sched_fix.response_class or "interesado"),
                notes=f"{brain.notes}|scheduling_override",
            )
    record_ai_decision(
        db,
        company_id=campaign.company_id,
        campaign_id=campaign.id,
        prospect_id=prospect.id,
        event_type="brain_turn",
        decision=f"brain_{brain.action}",
        summary=(
            f"Brain {'agente' if brain.used_agent else 'especialistas'} · "
            f"{brain.action} · {brain.notes or '—'}"
        ),
        payload={
            "used_agent": brain.used_agent,
            "action": brain.action,
            "channel": "email",
            "trace": brain.agent_trace[-12:],
        },
        confidence=0.8 if brain.used_agent else 0.7,
    )
    if brain.action == "skip_autoresponder" or (
        brain.should_skip and brain.action in ("skip", "skip_autoresponder")
    ):
        return _skip("skipped", brain.skip_reason or "autoresponder")
    if brain.action == "escalate":
        return _skip("skipped", brain.skip_reason or "brain_escalate")

    subject = (brain.subject or "Re:").strip() or "Re:"
    from app.services.meeting_slot_parser import sanitize_email_body_for_send

    reply_body = sanitize_email_body_for_send(brain.reply_body or "")
    if not reply_body:
        return _skip("skipped", brain.skip_reason or "brain_empty_reply")

    from app.services.meeting_booking import booking_has_verified_calendar_event

    meeting_booking_early = brain.meeting_booking if isinstance(brain.meeting_booking, dict) else None
    if brain.action == "booked" and not booking_has_verified_calendar_event(meeting_booking_early):
        failed = (meeting_booking_early or {}).get("booking_failed_reply") or (
            (meeting_booking_early or {}).get("alternatives_reply")
        )
        if failed:
            reply_body = sanitize_email_body_for_send(str(failed))
            from dataclasses import replace

            brain = replace(
                brain,
                action="alternatives"
                if (meeting_booking_early or {}).get("alternatives_reply")
                else "booking_failed",
                meeting_booking=meeting_booking_early,
            )
        else:
            from app.services.outbound_text_normalize import strip_unverified_meeting_claims

            reply_body = strip_unverified_meeting_claims(reply_body)
            if not reply_body:
                return _skip("skipped", "booked_without_calendar_event")
            from dataclasses import replace

            brain = replace(brain, action="normal_reply", meeting_booking=None)

    # Hard limit: sin Calendar real no se manda «quedamos / te enviaré el link / pitch post-confirm».
    if brain.action != "booked":
        from app.services.outbound_text_normalize import strip_unverified_meeting_claims

        cleaned = strip_unverified_meeting_claims(reply_body)
        if cleaned != reply_body:
            reply_body = cleaned
            if not reply_body:
                return _skip("skipped", "unverified_booking_claims_stripped")
    # Alternativas / horas / link / ask_slot: mezclar SOLO si hay pregunta de producto real.
    # «¿qué horarios el martes?» no es pregunta de producto → no alargar con pitch.
    from app.services.inbound_turn_orchestrator import inbound_asks_for_available_hours

    scheduling_offer = brain.action in (
        "offer_hours",
        "alternatives",
        "calendar_link",
        "ask_slot",
    )
    booked_with_slot = explicit_slot and brain.action == "booked"
    hours_only = inbound_asks_for_available_hours(norm_in or body) and not inbound_text_needs_substantive_answer(
        norm_in or body
    )
    # Agenda pura (¿tenés libre el jueves 10am? / booked / alternativas):
    # NUNCA mezclar pitch de producto ni un segundo párrafo inventado por el LLM.
    # Regresión Eduardo: «te agendé 09:00» + «jueves 10 no disponible» + VP Contractia.
    if (
        hours_only
        or brain.action in ("booked", "alternatives", "offer_hours")
        or (explicit_slot and brain.action in ("booked", "alternatives", "ask_email"))
    ):
        wants_side_answer = False
    else:
        wants_side_answer = bool(sig.asks_concrete_questions) or (
            booked_with_slot
            and inbound_text_needs_substantive_answer(norm_in or body)
        )
    substantive_inbound = inbound_text_needs_substantive_answer(norm_in or body)
    # Si Booker solo pidió slot/mail pero el prospecto pidió info, regenerar respuesta sustantiva.
    if brain.action in ("ask_slot", "ask_email") and (wants_side_answer or substantive_inbound):
        _, answer, _, _ = _generate_reply_content(
            db,
            campaign=campaign,
            prospect=prospect,
            body=body,
            sig=sig,
            history_payload=history_payload,
            meeting_booked=False,
        )
        answer = _answer_for_booking_reply(answer)
        if answer and len(answer.strip()) > 40:
            reply_body = answer.strip()
    elif (booked_with_slot or scheduling_offer) and reply_body and wants_side_answer:
        _, answer, _, _ = _generate_reply_content(
            db,
            campaign=campaign,
            prospect=prospect,
            body=body,
            sig=sig,
            history_payload=history_payload,
            meeting_booked=(brain.action == "booked"),
        )
        answer = _answer_for_booking_reply(answer)
        if answer and brain.action == "booked":
            reply_body = _merge_booking_and_answer(reply_body, answer)
        elif answer and sig.asks_concrete_questions and not hours_only:
            head, sep, rest = reply_body.partition("\n\n")
            reply_body = f"{head}\n\n{answer}\n\n{rest}" if sep else f"{answer}\n\n{reply_body}"
    meeting_booking = brain.meeting_booking
    reply_objective = brain.reply_objective or reply_objective

    cal_url = (campaign.calendar_link or "").strip()
    inject_cal, cal_mandatory = should_inject_calendar_link(
        policy,
        calendar_url=cal_url,
        inbound_text=body,
        timing_soft=timing_soft,
        booking_priority=booking_priority or brain.action in (
            "booked",
            "alternatives",
            "offer_hours",
            "calendar_link",
        ),
        interest_level=sig.interest_level,
        prospect_wants_meeting=bool(sig.prospect_wants_meeting),
        explicit_meeting_commitment=bool(sig.explicit_meeting_commitment),
        substantive_questions=bool(
            sig.asks_concrete_questions or sig.objection_type in ("send_info", "other")
        ),
    )
    record_ai_decision(
        db,
        company_id=campaign.company_id,
        campaign_id=campaign.id,
        prospect_id=prospect.id,
        event_type="inbound_schedule_decision",
        decision=brain.action,
        summary=(
            f"Decisión de agenda (Brain): {brain.action}"
            + (f" · {brain.notes}" if brain.notes else "")
        ),
        payload={
            "action": brain.action,
            "reply_objective": reply_objective,
            "response_class": brain.response_class,
            "used_agent": brain.used_agent,
            "meeting_booking": bool(meeting_booking),
        },
    )
    record_ai_decision(
        db,
        company_id=campaign.company_id,
        campaign_id=campaign.id,
        prospect_id=prospect.id,
        event_type="inbound_compose",
        decision="calendar_link_yes" if inject_cal else "calendar_link_no",
        summary=(
            "Incluirá link de agenda en la respuesta"
            if inject_cal and cal_mandatory
            else (
                "Puede sugerir agenda al cierre"
                if inject_cal
                else "Sin link de calendario (valor primero / sin intención de agenda)"
            )
        ),
        payload={
            "booking_priority": booking_priority,
            "timing_soft": timing_soft,
            "calendar_mandatory": cal_mandatory,
            "policy_calendar_link": policy.calendar_link,
        },
    )
    _apply_post_reply_pipeline(
        db,
        campaign=campaign,
        prospect=prospect,
        sig=sig,
        body=body,
        timing_soft=timing_soft,
        booking_priority=booking_priority,
    )

    mode = _inbound_reply_mode(campaign)
    want_auto_send = (
        not campaign_paused
        and mode == InboundReplyMode.auto_send.value
        and _auto_send_operations_allowed()
    )
    if campaign_paused:
        mseq._append_log(
            campaign,
            f"Campaña pausada: la respuesta a {prospect.name or prospect.email} quedó como borrador "
            "para que la revises (no se envía sola).",
            kind="info",
            channel="email",
        )
    booking_confirmed = bool(meeting_booking and meeting_booking.get("confirmation_reply"))
    scheduling_auto_send_ok = pure_scheduling_ask or brain.action in (
        "offer_hours",
        "alternatives",
        "ask_slot",
        "ask_email",
        "calendar_link",
        "booked",
        "booking_failed",
    )
    force_draft = should_force_draft_only(sig, body) or not want_auto_send
    if booking_confirmed and want_auto_send:
        force_draft = False
    if want_auto_send and scheduling_auto_send_ok:
        force_draft = False
    hourly_cap = int(os.getenv("NEXUS_AUTO_SEND_HOURLY_CAP", "8"))
    at_hourly_cap = count_campaign_real_email_outbounds_last_hour(db, campaign.id) >= hourly_cap

    logger.info(
        "[inbound_auto_reply] deliver decision prospect_id=%s campaign_id=%s mode=%s "
        "want_auto_send=%s force_immediate=%s force_draft=%s at_hourly_cap=%s env=%s",
        prospect.id,
        campaign.id,
        mode,
        want_auto_send,
        force_immediate,
        force_draft,
        at_hourly_cap,
        _auto_send_env_snapshot(),
    )

    if at_hourly_cap and want_auto_send and not force_draft and not scheduling_auto_send_ok:
        mseq._append_log(
            campaign,
            f"Tope horario: borrador en lugar de envío automático · {prospect.name or prospect.email}",
            kind="info",
            channel="email",
        )
        force_draft = True

    record_ai_decision(
        db,
        company_id=campaign.company_id,
        campaign_id=campaign.id,
        prospect_id=prospect.id,
        event_type="inbound_deliver",
        decision="pending_route",
        summary=(
            f"Ruta: mode={mode}, auto_send={want_auto_send}, draft_forzado={force_draft}, "
            f"cap_horario={at_hourly_cap}"
        ),
        payload={
            "mode": mode,
            "want_auto_send": want_auto_send,
            "force_draft": force_draft,
            "force_immediate": force_immediate,
            "at_hourly_cap": at_hourly_cap,
        },
    )

    cap_blocks_immediate = at_hourly_cap and not scheduling_auto_send_ok
    if want_auto_send and not force_draft and not force_immediate and not cap_blocks_immediate:
        # Sin delay configurado: enviar en el mismo tick (no depender del worker programado).
        if _inbound_reply_delay_minutes(campaign) == 0:
            return _execute_delivery(
                db,
                campaign=campaign,
                prospect=prospect,
                inbound_gmail_message_id=inbound_gmail_message_id,
                subject=subject,
                reply_body=reply_body,
                delivery="send",
                timing_soft=timing_soft,
                is_meeting_confirmation=bool(booking_confirmed),
            )

        # Conversación viva: no empujar al lunes por send window (el cold outbound sí lo respeta).
        # Si el prospecto responde un sábado, contestamos; el delay humano de campaña sigue valiendo.
        task_id = schedule_inbound_auto_send(
            db,
            campaign=campaign,
            prospect=prospect,
            inbound_gmail_message_id=mid,
            ignore_send_window=True,
            planned={
                "subject": subject,
                "body": reply_body,
                "timing_soft": bool(timing_soft),
                "is_meeting_confirmation": bool(booking_confirmed),
            },
        )
        if task_id is not None:
            return "scheduled"
        pending = get_pending_send_task(db, prospect.id, mid)
        log_auto_reply_outcome_to_activity(
            campaign,
            prospect,
            mid,
            "scheduled_duplicate",
            task_id=int(pending.id) if pending else None,
        )
        return "scheduled_duplicate"

    if want_auto_send and not force_draft and force_immediate:
        return _execute_delivery(
            db,
            campaign=campaign,
            prospect=prospect,
            inbound_gmail_message_id=inbound_gmail_message_id,
            subject=subject,
            reply_body=reply_body,
            delivery="send",
            timing_soft=timing_soft,
            is_meeting_confirmation=bool(booking_confirmed),
        )

    delivery: Literal["draft", "send"] = "send" if want_auto_send and not force_draft else "draft"
    outcome = _execute_delivery(
        db,
        campaign=campaign,
        prospect=prospect,
        inbound_gmail_message_id=inbound_gmail_message_id,
        subject=subject,
        reply_body=reply_body,
        delivery=delivery,
        timing_soft=timing_soft,
        is_meeting_confirmation=bool(booking_confirmed),
    )
    logger.info(
        "inbound auto-reply prospect_id=%s inbound=%s delivery=%s outcome=%s",
        prospect.id,
        mid,
        delivery,
        outcome,
    )
    if outcome in ("sent", "draft", "failed"):
        log_auto_reply_outcome_to_activity(campaign, prospect, mid, outcome)
    return outcome


def _has_outbound_auto_reply_for_inbound(db: Session, prospect_id: int, mid: str) -> bool:
    markers = auto_reply_marker_variants(mid)
    rows = db.scalars(
        select(OutreachMessage)
        .where(
            OutreachMessage.prospect_id == int(prospect_id),
            OutreachMessage.direction == "outbound",
            OutreachMessage.channel == "email",
        )
        .order_by(OutreachMessage.id.desc())
        .limit(48)
    ).all()
    return any(any(m in (row.message or "") for m in markers) for row in rows)


def recover_stuck_inbound_auto_replies(db: Session, *, limit: int = 16) -> dict[str, Any]:
    """Reintenta inbounds con receipt terminal erróneo y sin outbound de auto-respuesta."""
    rows = db.scalars(
        select(InboundAutoReplyReceipt)
        .where(
            InboundAutoReplyReceipt.outcome.in_(
                ("skipped_already", "scheduled", "skipped_cap")
            )
        )
        .order_by(InboundAutoReplyReceipt.updated_at.desc())
        .limit(max(8, limit * 4))
    ).all()
    retried = sent = drafted = skipped = 0
    for rec in rows:
        if retried >= limit:
            break
        mid = _norm_gmail_mid(rec.inbound_gmail_message_id)
        if not mid:
            continue
        prior_out = (rec.outcome or "").strip()
        if prior_out in ("sent", "draft"):
            continue
        if prior_out == "skipped_cap":
            prospect_row = db.get(Prospect, int(rec.prospect_id))
            inbound_row = _get_inbound_row(db, int(rec.prospect_id), mid)
            if prospect_row is None or inbound_row is None:
                continue
            body_rec = _extract_plain_body(None, inbound_row)
            if not _scheduling_inbound_exempt_from_ai_cap(body_rec):
                continue
        # Ya hay fila outbound con marker (draft/sent): no duplicar borrador en Outlook/Gmail.
        if _has_outbound_auto_reply_for_inbound(db, int(rec.prospect_id), mid):
            continue
        prospect = db.get(Prospect, int(rec.prospect_id))
        campaign = db.get(Campaign, int(rec.campaign_id))
        if prospect is None or campaign is None:
            continue
        if get_pending_send_task(db, int(prospect.id), mid) is not None:
            continue
        logger.info(
            "[inbound_auto_reply] recover_stuck prospect_id=%s inbound=%s prior_outcome=%s",
            prospect.id,
            mid[:32],
            prior_out,
        )
        rec.outcome = "failed"
        db.flush()
        retried += 1
        out = deliver_auto_reply_for_inbound(
            db,
            campaign=campaign,
            prospect=prospect,
            inbound_gmail_message_id=mid,
            force_immediate=True,
        )
        if out == "sent":
            sent += 1
        elif out == "draft":
            drafted += 1
        else:
            skipped += 1
            rec.outcome = f"recover_{(out or 'skipped')}"[:64]
    return {"retried": retried, "sent": sent, "drafted": drafted, "skipped": skipped}


def count_inbound_auto_reply_tasks(db: Session) -> dict[str, int]:
    """Conteos para debug del worker."""
    pending_all = int(
        db.scalar(
            select(func.count(OutreachTask.id)).where(
                OutreachTask.task_kind == TASK_KIND_INBOUND_AUTO_REPLY,
                OutreachTask.status == "pending",
            )
        )
        or 0
    )
    now = _utc_now()
    pending_due = 0
    pending_future = 0
    for row in db.scalars(
        select(OutreachTask)
        .where(
            OutreachTask.task_kind == TASK_KIND_INBOUND_AUTO_REPLY,
            OutreachTask.status == "pending",
        )
        .limit(200)
    ).all():
        if _task_is_due(row.due_at, now):
            pending_due += 1
        else:
            pending_future += 1
    return {
        "pending_all": pending_all,
        "pending_due": pending_due,
        "pending_future": pending_future,
    }


def process_due_inbound_auto_reply_tasks(
    db: Session,
    *,
    channels: set[str] | None = None,
    campaign_id: int | None = None,
    force_due: bool = False,
) -> dict[str, Any]:
    """Ejecuta envíos programados cuyo delay ya venció.

    `channels`: si se pasa, solo esos canales (el worker WA usa {'whatsapp'}).
    `force_due`: sync manual — ejecutar pendientes aunque due_at sea futuro (horario laboral).
    """
    now = _utc_now()
    env = _auto_send_env_snapshot()
    counts = count_inbound_auto_reply_tasks(db)
    log = logger.debug if counts.get("pending_due", 0) == 0 else logger.info

    log(
        "[inbound_auto_reply] tick process_due started now=%s env=%s counts=%s",
        now.isoformat(),
        env,
        counts,
    )

    stmt = (
        select(OutreachTask)
        .where(
            OutreachTask.task_kind == TASK_KIND_INBOUND_AUTO_REPLY,
            OutreachTask.status == "pending",
        )
        .order_by(OutreachTask.due_at.asc())
        .limit(80)
    )
    if campaign_id is not None:
        stmt = stmt.where(OutreachTask.campaign_id == int(campaign_id))
    pending_rows = db.scalars(stmt).all()
    if force_due:
        rows = list(pending_rows)[:40]
    else:
        rows = [r for r in pending_rows if _inbound_email_task_should_run(db, r, now)][:40]

    log(
        "[inbound_auto_reply] pending_tasks_found total_pending=%s due_now=%s future=%s",
        counts["pending_all"],
        len(rows),
        counts["pending_future"],
    )

    processed = sent = drafted = skipped = errors = 0
    task_log: list[dict[str, Any]] = []

    for task in rows:
        meta = _parse_task_notes(task.notes)
        gid = str(meta.get("inbound_gmail_message_id") or "").strip()
        due_utc = _as_utc(task.due_at).isoformat()
        delay_ok = _task_is_due(task.due_at, now)

        if not gid or task.prospect_id is None:
            logger.warning(
                "[inbound_auto_reply] task cancelled invalid task_id=%s gid=%s prospect_id=%s",
                task.id,
                gid or "—",
                task.prospect_id,
            )
            task.status = "cancelled"
            skipped += 1
            task_log.append({"task_id": task.id, "outcome": "cancelled_invalid"})
            continue

        prospect = db.get(Prospect, task.prospect_id)
        campaign = db.get(Campaign, task.campaign_id)
        if prospect is None or campaign is None:
            logger.warning(
                "[inbound_auto_reply] task cancelled missing entities task_id=%s",
                task.id,
            )
            task.status = "cancelled"
            skipped += 1
            task_log.append({"task_id": task.id, "outcome": "cancelled_missing"})
            continue

        db.refresh(campaign)
        camp_mode = _inbound_reply_mode(campaign)
        logger.info(
            "[inbound_auto_reply] executing task_id=%s prospect_id=%s campaign_id=%s "
            "campaign_mode=%s due_at=%s delay_ok=%s inbound=%s",
            task.id,
            prospect.id,
            campaign.id,
            camp_mode,
            due_utc,
            delay_ok,
            gid,
        )

        try:
            from app.services.meeting_scheduling_extras import auto_reply_silenced

            silence = auto_reply_silenced(prospect)
        except Exception:
            silence = None
        planned_meta = meta.get("planned") if isinstance(meta.get("planned"), dict) else {}
        allow_meeting_confirmation = _allow_meeting_confirmation_despite_silence(
            silence, planned_meta
        )
        if silence and not allow_meeting_confirmation:
            logger.info(
                "[inbound_auto_reply] task cancelled silenced=%s task_id=%s prospect_id=%s",
                silence,
                task.id,
                prospect.id,
            )
            task.status = "cancelled"
            skipped += 1
            task_log.append({"task_id": task.id, "outcome": f"silenced_{silence}"})
            continue
        if allow_meeting_confirmation:
            logger.info(
                "[inbound_auto_reply] allowing meeting confirmation despite silence=%s "
                "task_id=%s prospect_id=%s",
                silence,
                task.id,
                prospect.id,
            )

        if auto_reply_is_finished(db, prospect.id, gid):
            logger.info(
                "[inbound_auto_reply] task done (receipt sent/draft) task_id=%s prospect_id=%s",
                task.id,
                prospect.id,
            )
            task.status = "completed"
            skipped += 1
            task_log.append({"task_id": task.id, "outcome": "already_finished"})
            continue

        receipt = get_auto_reply_receipt(db, prospect.id, gid)
        overdue_sec = int((now - _as_utc(task.due_at)).total_seconds())
        logger.info(
            "[inbound_auto_reply] picked_by_worker task_id=%s prospect_id=%s due_at=%s "
            "overdue_sec=%s receipt_outcome=%s inbound=%s",
            task.id,
            prospect.id,
            due_utc,
            max(0, overdue_sec),
            (receipt.outcome if receipt else None),
            gid,
        )

        # Claim atómico + commit: gmail tick y inbound tick no pueden correr la misma task.
        if not claim_inbound_auto_reply_task(db, int(task.id)):
            logger.info(
                "[inbound_auto_reply] claim lost task_id=%s (otra corrida ya la tomó)",
                task.id,
            )
            skipped += 1
            task_log.append({"task_id": task.id, "outcome": "claim_lost"})
            continue
        db.refresh(task)

        channel = str(meta.get("channel") or "email").strip().lower()
        if channels and channel not in channels:
            task.status = "pending"
            db.commit()
            continue
        if channel == "whatsapp":
            from app.services.inbound_reply_limits import leftover_qa_inbound_id, leftover_qa_whatsapp_prospect

            inbound_row = db.scalars(
                select(OutreachMessage)
                .where(
                    OutreachMessage.prospect_id == int(prospect.id),
                    OutreachMessage.direction == "inbound",
                    OutreachMessage.whatsapp_message_id == gid,
                )
                .order_by(OutreachMessage.id.desc())
            ).first()
            created = getattr(inbound_row, "created_at", None) if inbound_row is not None else None
            stale = False
            if created is not None:
                from app.services.inbound_reply_limits import whatsapp_recover_max_age_seconds

                raw = created
                if getattr(raw, "tzinfo", None) is not None:
                    raw = raw.astimezone(UTC).replace(tzinfo=None)
                stale = (now.replace(tzinfo=None) - raw).total_seconds() > whatsapp_recover_max_age_seconds()
            from app.services.whatsapp_assisted_service import prospect_whatsapp_digits
            from app.services.whatsapp_humanize import prospect_is_composing

            digits = prospect_whatsapp_digits(prospect) or ""
            if prospect_is_composing(digits):
                task.status = "pending"
                task.due_at = now + timedelta(seconds=8)
                db.commit()
                skipped += 1
                task_log.append({"task_id": task.id, "outcome": "deferred_composing"})
                continue
            # Crash mid-flight: receipt «sending»/failed no debe morir por stale.
            receipt_outcome = (receipt.outcome or "").strip() if receipt is not None else ""
            recovering_crash = receipt_outcome in ("sending", "failed")
            if leftover_qa_whatsapp_prospect(prospect) or leftover_qa_inbound_id(gid):
                logger.warning(
                    "[inbound_auto_reply] wa leftover cancelled task_id=%s prospect_id=%s stale=%s qa=%s",
                    task.id,
                    prospect.id,
                    stale,
                    True,
                )
                task.status = "cancelled"
                skipped += 1
                task_log.append({"task_id": task.id, "outcome": "cancelled_qa_or_stale"})
                continue
            if stale and not recovering_crash:
                logger.warning(
                    "[inbound_auto_reply] wa leftover cancelled task_id=%s prospect_id=%s stale=%s qa=%s",
                    task.id,
                    prospect.id,
                    True,
                    False,
                )
                task.status = "cancelled"
                skipped += 1
                task_log.append({"task_id": task.id, "outcome": "cancelled_qa_or_stale"})
                continue
        try:
            if channel == "whatsapp":
                from app.services.whatsapp_inbound_auto_reply import (
                    deliver_whatsapp_auto_reply_for_inbound,
                    load_whatsapp_inbound_plain,
                    load_whatsapp_inbound_window,
                )
                from app.services.whatsapp_meow_sequence import seller_connected_meow_session

                meow_row = seller_connected_meow_session(
                    db,
                    company_id=int(campaign.company_id),
                    seller_user_id=int(campaign.seller_id or 0),
                )
                outcome = deliver_whatsapp_auto_reply_for_inbound(
                    db,
                    campaign=campaign,
                    prospect=prospect,
                    inbound_id=gid,
                    inbound_plain=load_whatsapp_inbound_window(
                        db, prospect_id=int(prospect.id)
                    )
                    or load_whatsapp_inbound_plain(
                        db, prospect_id=int(prospect.id), inbound_id=gid
                    ),
                    force_immediate=True,
                    allow_meta_send=meow_row is None,
                    allow_meow_send=meow_row is not None,
                    meow_session_row=meow_row,
                )
                if outcome == "deferred_composing":
                    task.status = "pending"
                    task.due_at = now + timedelta(seconds=8)
                    skipped += 1
                    task_log.append({"task_id": task.id, "outcome": "deferred_composing"})
                    continue
            else:
                outcome = deliver_auto_reply_for_inbound(
                    db,
                    campaign=campaign,
                    prospect=prospect,
                    inbound_gmail_message_id=gid,
                    force_immediate=True,
                )
            processed += 1
            logger.info(
                "[inbound_auto_reply] worker finished task_id=%s outcome=%s",
                task.id,
                outcome,
            )

            if outcome == "sent":
                sent += 1
                task.status = "completed"
                _append_worker_activity(
                    campaign, prospect, task_id=task.id, outcome=outcome, inbound_gmail_message_id=gid, channel=channel
                )
            elif outcome == "draft":
                drafted += 1
                task.status = "completed"
                _append_worker_activity(
                    campaign, prospect, task_id=task.id, outcome=outcome, inbound_gmail_message_id=gid, channel=channel
                )
            elif outcome.startswith("skipped"):
                skipped += 1
                terminal_wa = channel == "whatsapp" and _whatsapp_skip_is_terminal(outcome)
                if channel == "whatsapp" and not terminal_wa:
                    task.status = "pending"
                    task.due_at = now
                    logger.warning(
                        "[inbound_auto_reply] wa skip kept pending task_id=%s outcome=%s",
                        task.id,
                        outcome,
                    )
                    _append_worker_activity(
                        campaign,
                        prospect,
                        task_id=task.id,
                        outcome=f"{outcome} (reintenta)",
                        inbound_gmail_message_id=gid,
                        channel=channel,
                    )
                else:
                    task.status = "cancelled"
                    record_auto_reply_receipt(
                        db,
                        company_id=int(campaign.company_id),
                        campaign_id=int(campaign.id),
                        prospect_id=int(prospect.id),
                        inbound_gmail_message_id=gid,
                        outcome="failed",
                    )
                    _append_worker_activity(
                        campaign,
                        prospect,
                        task_id=task.id,
                        outcome=outcome,
                        inbound_gmail_message_id=gid,
                        channel=channel,
                    )
            else:
                task.status = "completed"
                _append_worker_activity(
                    campaign, prospect, task_id=task.id, outcome=outcome, inbound_gmail_message_id=gid, channel=channel
                )
            task_log.append({"task_id": task.id, "outcome": outcome})
        except Exception as exc:
            errors += 1
            task.status = "pending"
            record_auto_reply_receipt(
                db,
                company_id=int(campaign.company_id),
                campaign_id=int(campaign.id),
                prospect_id=int(prospect.id),
                inbound_gmail_message_id=gid,
                outcome="failed",
            )
            logger.exception(
                "[inbound_auto_reply] task error task_id=%s prospect_id=%s: %s",
                task.id,
                task.prospect_id,
                exc,
            )
            _append_worker_activity(
                campaign,
                prospect,
                task_id=task.id,
                outcome=f"error:{type(exc).__name__}",
                inbound_gmail_message_id=gid,
                detail=str(exc)[:200],
                channel=channel,
            )
            task_log.append({"task_id": task.id, "outcome": f"error:{type(exc).__name__}"})

    result = {
        "now": now.isoformat(),
        "env": env,
        **counts,
        "due_tasks": len(rows),
        "processed": processed,
        "sent": sent,
        "drafted": drafted,
        "skipped": skipped,
        "errors": errors,
        "task_log": task_log[:24],
    }
    log("[inbound_auto_reply] tick process_due finished %s", result)
    return result


def _maybe_schedule_followup(
    db: Session,
    campaign: Campaign,
    prospect: Prospect,
    *,
    timing_soft: bool,
) -> None:
    if timing_soft:
        return
    if prospect.status in (
        ProspectStatus.not_interested.value,
        ProspectStatus.meeting_booked.value,
    ):
        return
    followup_engine.schedule_followup_task(
        db,
        company_id=campaign.company_id,
        campaign_id=campaign.id,
        prospect_id=prospect.id,
        campaign=campaign,
        title="Seguimiento tras respuesta automática",
    )


def ensure_auto_reply_for_gmail_message(
    db: Session,
    *,
    campaign: Campaign,
    prospect: Prospect,
    gmail_message_id: str,
    inbound_plain: str | None = None,
    prior_prospect_status: str | None = None,
) -> str:
    return deliver_auto_reply_for_inbound(
        db,
        campaign=campaign,
        prospect=prospect,
        inbound_gmail_message_id=gmail_message_id,
        inbound_plain=inbound_plain,
        prior_prospect_status=prior_prospect_status,
    )
