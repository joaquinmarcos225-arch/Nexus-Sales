"""Cierre de la secuencia según la confirmación de la reunión agendada.

- El prospecto acepta la invitación de Calendar → la secuencia termina en ese momento.
- Si no la aceptó, 1 hora antes se le escribe por el canal de la charla para confirmar;
  si contesta que sí, termina ahí.
- Al llegar el horario de la reunión, la secuencia termina igual.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.campaign import Campaign
from app.models.meeting import Meeting
from app.models.outreach import OutreachMessage
from app.models.prospect import Prospect
from app.services import meeting_scheduling_extras as extras

logger = logging.getLogger(__name__)

CONFIRM_LEAD = timedelta(hours=1)
LOOKAHEAD = timedelta(days=21)


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def sequence_done_for(prospect: Prospect, meeting_id: int) -> bool:
    return extras._state(prospect).get("meeting_done_id") == int(meeting_id)


def confirm_ping_pending(prospect: Prospect, meeting_id: int) -> bool:
    data = extras._state(prospect)
    return data.get("confirm_ping_id") == int(meeting_id) and data.get("meeting_done_id") != int(meeting_id)


def finish_sequence_for_meeting(
    db: Session, prospect: Prospect, campaign: Campaign, meeting: Meeting, *, reason: str
) -> bool:
    if sequence_done_for(prospect, meeting.id):
        return False
    from app.models.enums import MeetingStatus, PipelineStage
    from app.services import followup_engine
    from app.services import multichannel_sequence as mseq
    from app.services.prospect_sequence import _clear_assisted_live_queue

    followup_engine.cancel_pending_followup_tasks(db, prospect.id)
    try:
        followup_engine.cancel_deferred_resume_tasks(db, prospect.id)
    except Exception:  # noqa: BLE001
        pass

    # Sale de bandejas WA/LI y de buckets activos de campaña (reuniones/secuencia).
    _clear_assisted_live_queue(prospect, "whatsapp")
    _clear_assisted_live_queue(prospect, "linkedin")
    mseq.mark_encajonado(prospect)

    data = extras._state(prospect)
    data["meeting_done_id"] = int(meeting.id)
    extras._save(prospect, data)

    # Queda en pipeline comercial (no se borra ni se pierde la etapa).
    closed = {PipelineStage.cerrado_ganado.value, PipelineStage.cerrado_perdido.value}
    stage = (getattr(prospect, "pipeline_stage", None) or "").strip()
    if stage not in closed and stage in {
        "",
        PipelineStage.nuevo.value,
        PipelineStage.contactado.value,
        PipelineStage.respondio.value,
        PipelineStage.interesado.value,
        PipelineStage.reunion_agendada.value,
    }:
        prospect.pipeline_stage = PipelineStage.reunion_agendada.value

    if "horario" in reason:
        if meeting.meeting_status != MeetingStatus.canceled.value:
            meeting.meeting_status = MeetingStatus.completed.value
    elif meeting.meeting_status == MeetingStatus.pending.value:
        meeting.meeting_status = MeetingStatus.confirmed.value

    mseq._append_log(
        campaign,
        f"Secuencia de {prospect.name or prospect.id} terminada: {reason} "
        f"(sale de campaña activa; queda en pipeline).",
        kind="sequence",
    )
    return True


def conversation_channel(db: Session, prospect: Prospect) -> str:
    ch = db.scalar(
        select(OutreachMessage.channel)
        .where(OutreachMessage.prospect_id == prospect.id, OutreachMessage.direction == "inbound")
        .order_by(OutreachMessage.created_at.desc(), OutreachMessage.id.desc())
        .limit(1)
    )
    ch = (ch or "").strip().lower()
    if ch in ("whatsapp", "linkedin", "email"):
        return ch
    if "mail" in ch or (not ch and (prospect.email or "").strip()):
        return "email"
    return ch or "email"


def _local_time(meeting: Meeting, campaign: Campaign) -> str:
    tz = (getattr(campaign, "timezone", None) or meeting.timezone or "America/Argentina/Buenos_Aires").strip()
    return _as_utc(meeting.scheduled_for).astimezone(ZoneInfo(tz)).strftime("%H:%M")


def inbound_confirms_meeting(text: str | None) -> bool:
    """«Sí, seguimos», «confirmado», «ahí estaré», «nos vemos»: confirma la reunión del aviso."""
    import re

    from app.services.conversation_intelligence import fold_accents

    if extras.inbound_confirms_email(text):
        return True
    folded = fold_accents((text or "").strip().lower())
    if not folded or len(folded) > 120 or extras.inbound_cancels_meeting(text):
        return False
    return bool(
        re.search(
            r"\b(segu\w*\s+en\s+pie|confirm\w*|ahi\s+estar\w*|ahi\s+nos\s+vemos|nos\s+vemos|"
            r"de\s+una|obvio|por\s+supuesto|todo\s+bien|si\s+si|^si\b|^dale\b|^ok\b|^perfecto\b)",
            folded,
        )
    )


def build_confirm_ping(prospect: Prospect, meeting: Meeting, campaign: Campaign) -> str:
    import hashlib

    from app.services.meeting_booking import _first_name

    first = _first_name(prospect.name)
    hora = _local_time(meeting, campaign)
    options = (
        f"Hola {first}, paso por acá a consultarte si seguimos en pie para hoy a las {hora}.",
        f"Hola {first}, ¿cómo va? Te escribo para confirmar que hoy a las {hora} seguimos con la reunión.",
        f"{first}, paso a confirmar lo de hoy a las {hora}. ¿Seguimos en pie?",
        f"Hola {first}, ¿todo bien para hoy a las {hora}? Paso por acá para confirmarlo.",
        f"Hola {first}, te escribo cortito para confirmar la reunión de hoy a las {hora}. ¿Seguimos?",
    )
    idx = int(hashlib.sha256(f"{meeting.id}|{prospect.id}".encode()).hexdigest()[:8], 16) % len(options)
    return options[idx]


def build_confirmed_reply(prospect: Prospect, meeting: Meeting, campaign: Campaign) -> str:
    from app.services.meeting_booking import _first_name

    return f"Genial {_first_name(prospect.name)}, nos vemos a las {_local_time(meeting, campaign)}."


def _send_ping(db: Session, prospect: Prospect, campaign: Campaign, meeting: Meeting) -> str:
    text = build_confirm_ping(prospect, meeting, campaign)
    channel = conversation_channel(db, prospect)
    if channel == "whatsapp":
        from app.services import whatsapp_assisted_service as was

        was.mark_draft_suggested(db, prospect, campaign, text, log_event=True)
        return "whatsapp_draft"
    if channel == "linkedin":
        from app.services import linkedin_assisted_service as las

        las.mark_draft_suggested(db, prospect, campaign, text, log_event=True)
        return "linkedin_draft"
    from app.services.inbound_auto_reply import _execute_delivery

    return _execute_delivery(
        db,
        campaign=campaign,
        prospect=prospect,
        inbound_gmail_message_id=f"meeting-confirm-{meeting.id}",
        subject="Re: reunión",
        reply_body=text,
        delivery="send",
        timing_soft=False,
    )


def _attendee_status(db: Session, campaign: Campaign, prospect: Prospect, meeting: Meeting) -> str | None:
    from app.services.google_calendar_create import get_attendee_response
    from app.services.meeting_booking import resolve_campaign_calendar_user_id

    email = (prospect.email or "").strip()
    uid = resolve_campaign_calendar_user_id(db, campaign) or campaign.seller_id
    if not email or not uid or not meeting.google_calendar_event_id:
        return None
    try:
        return get_attendee_response(
            db,
            company_id=int(campaign.company_id),
            seller_user_id=int(uid),
            event_id=str(meeting.google_calendar_event_id),
            attendee_email=email,
        )
    except Exception as exc:
        logger.warning("meeting_confirm attendee_status_failed meeting_id=%s err=%s", meeting.id, str(exc)[:200])
        return None


def process_meeting(db: Session, meeting: Meeting, *, now: datetime) -> str:
    prospect = db.get(Prospect, meeting.prospect_id)
    campaign = db.get(Campaign, meeting.campaign_id)
    if prospect is None or campaign is None or sequence_done_for(prospect, meeting.id):
        return "skip"
    # Sin secuencia iniciada Nexus no cierra ni pisa el prospecto.
    if getattr(prospect, "sequence_started_at", None) is None:
        return "skip_no_sequence"
    # Reuniones inventadas por sync viejo (attendee) no mandan la secuencia.
    method = (getattr(meeting, "creation_method", None) or "").strip()
    if method == "calendar_sync":
        return "skip_calendar_sync_ghost"
    start = _as_utc(meeting.scheduled_for)
    if start <= now:
        finish_sequence_for_meeting(db, prospect, campaign, meeting, reason="llegó el horario de la reunión")
        return "finished_time"
    # Aceptación Calendar solo aplica si hay evento de Google.
    if (getattr(meeting, "google_calendar_event_id", None) or "").strip():
        if _attendee_status(db, campaign, prospect, meeting) == "accepted":
            finish_sequence_for_meeting(
                db, prospect, campaign, meeting, reason="aceptó la invitación de Calendar"
            )
            return "finished_accepted"
    data = extras._state(prospect)
    if now >= start - CONFIRM_LEAD and data.get("confirm_ping_id") != int(meeting.id):
        outcome = _send_ping(db, prospect, campaign, meeting)
        data = extras._state(prospect)
        data["confirm_ping_id"] = int(meeting.id)
        extras._save(prospect, data)
        return f"pinged_{outcome}"
    return "waiting"


def run_meeting_confirmations(db: Session, *, now: datetime | None = None) -> dict[str, Any]:
    from app.models.enums import MeetingStatus

    now = now or datetime.now(UTC)
    # Incluye reuniones solo-WhatsApp (sin Google Calendar). Lookback amplio para
    # no dejar colgados prospectos si el job estuvo caído unos días.
    rows = db.scalars(
        select(Meeting).where(
            Meeting.meeting_status != MeetingStatus.canceled.value,
            Meeting.scheduled_for >= now - timedelta(days=30),
            Meeting.scheduled_for <= now + LOOKAHEAD,
        )
    ).all()
    out: dict[str, int] = {}
    for meeting in rows:
        try:
            res = process_meeting(db, meeting, now=now)
            db.commit()
        except Exception:
            db.rollback()
            logger.exception("meeting_confirm failed meeting_id=%s", meeting.id)
            res = "error"
        out[res] = out.get(res, 0) + 1
    return out
