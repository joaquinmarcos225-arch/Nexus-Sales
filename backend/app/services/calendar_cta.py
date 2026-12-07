"""Pedido de reunión del primer toque con 2 horarios libres reales del Calendar conectado."""

from __future__ import annotations

import logging
import re
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.models.campaign import Campaign

logger = logging.getLogger(__name__)

_DAYS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
_CLOSING_RE = re.compile(
    r"^\s*(?i:saludos|un saludo|abrazo|un abrazo|gracias|muchas gracias|slds|atte|atentamente|cordialmente)\b"
)


def _slot_label(dt: datetime, tz: ZoneInfo) -> str:
    local = dt.astimezone(tz)
    return f"el {_DAYS[local.weekday()]} {local.day} a las {local.strftime('%H:%M')}"


# Mañana y media tarde: mejor que el primer 9:00 que suelte freeBusy.
_PREFERRED_HOURS = frozenset({10, 11, 12, 15, 16})


def _hour_rank(dt: datetime, tz: ZoneInfo) -> int:
    hour = dt.astimezone(tz).hour
    if hour in _PREFERRED_HOURS:
        return 0
    if 9 <= hour <= 17:
        return 1
    return 2


def pick_two_days(slots: list[datetime], tz: ZoneInfo) -> list[datetime]:
    """Un hueco bueno + otro día (si no hay otro día, el siguiente ≥2 h)."""
    if not slots:
        return []
    ranked = sorted(slots, key=lambda s: (_hour_rank(s, tz), s))
    first = ranked[0]
    day = first.astimezone(tz).date()
    other = next((s for s in ranked[1:] if s.astimezone(tz).date() != day), None)
    if other is None:
        other = next((s for s in ranked[1:] if abs((s - first).total_seconds()) >= 2 * 3600), None)
    return [first, other] if other else [first]


def pick_question_slots(slots: list[datetime], tz_name: str) -> list[datetime]:
    tz = ZoneInfo(tz_name)
    return sorted(pick_two_days(slots, tz))


def slots_question(slots: list[datetime], tz_name: str) -> str:
    tz = ZoneInfo(tz_name)
    picked = pick_question_slots(slots, tz_name)
    labels = [_slot_label(s, tz) for s in picked]
    when = " o ".join(labels)
    return f"¿Te queda bien {when} para una llamada breve?"


_MEETING_ASK_RE = re.compile(
    r"(?i)\b(si\s+quer[eé]s|te\s+parece|te\s+sirve|te\s+interesa|lo\s+vemos|hablamos|charlamos|coordinamos|"
    r"agendamos|una\s+(?:llamada|reuni[oó]n|charla|call|videollamada)|un\s+meet|\d+\s+minutos)\b"
)
_SMALL_TALK_RE = re.compile(r"(?i)¿\s*(c[oó]mo\s+(est[aá]s|and[aá]s|va|te\s+va)|qu[eé]\s+tal)\b[^?]*\?")


def _is_signature(line: str) -> bool:
    text = line.strip()
    return bool(text) and len(text.split()) <= 2 and not re.search(r"[.?!:]$", text)


def replace_meeting_question(body: str, question: str) -> str:
    """
    Cambia el cierre que pide la reunión por `question`. Nunca toca el saludo ni el «¿cómo estás?».
    Si el cierre no pide reunión, la pregunta va después, antes de la firma.
    """
    lines = (body or "").split("\n")
    closing = next((i for i, ln in enumerate(lines) if _CLOSING_RE.match(ln)), len(lines))
    content = [i for i in range(closing) if lines[i].strip() and not _is_signature(lines[i])]
    if len(content) >= 2:
        last = content[-1]
        line = lines[last]
        q_end = line.rfind("?")
        q_start = line.rfind("¿", 0, q_end) if q_end >= 0 else -1
        last_q = line[q_start : q_end + 1] if q_start >= 0 else ""
        if last_q and not _SMALL_TALK_RE.fullmatch(last_q.strip()):
            if q_start > 0 and line[:q_start].rstrip().endswith(","):
                lines[last] = line[:q_start] + "¿" + question[1:2].lower() + question[2:]
            else:
                lines[last] = question
            return "\n".join(lines)
        if _MEETING_ASK_RE.search(line) and not last_q:
            lines[last] = question
            return "\n".join(lines)
        insert_at = last + 1
    else:
        insert_at = closing
    head = "\n".join(lines[:insert_at]).rstrip()
    tail = "\n".join(lines[insert_at:]).strip("\n")
    out = f"{head}\n\n{question}" if head else question
    return f"{out}\n\n{tail}" if tail.strip() else out


def free_slots_for_campaign(db: Session, campaign: Campaign, *, count: int = 60) -> list[datetime]:
    from app.services.google_calendar_availability import find_available_slots
    from app.services.meeting_booking import resolve_campaign_calendar_user_id

    try:
        uid = resolve_campaign_calendar_user_id(db, campaign)
        if not uid:
            return []
        tz_name = (getattr(campaign, "timezone", None) or "America/Argentina/Buenos_Aires").strip()
        around = datetime.now(ZoneInfo(tz_name)) + timedelta(hours=24)
        return find_available_slots(
            db,
            company_id=int(campaign.company_id),
            seller_user_id=int(uid),
            around=around.astimezone(UTC),
            duration_minutes=30,
            count=count,
            timezone=tz_name,
            available_hours=getattr(campaign, "available_hours", None),
            same_day_only=False,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("calendar_cta_slots_failed campaign_id=%s err=%s", campaign.id, str(exc)[:200])
        return []


def with_calendar_slots(
    db: Session,
    *,
    campaign: Campaign,
    body: str,
    prospect: object | None = None,
) -> str:
    """Sin Calendar conectado (o sin huecos) el mensaje queda como estaba.

    Si hay prospecto, guarda los 2 horarios ofrecidos para que al elegir
    («el jueves», «el de las 10») el auto-reply agende y no invente otra cosa.
    """
    slots = free_slots_for_campaign(db, campaign)
    if not slots:
        return body
    tz_name = (getattr(campaign, "timezone", None) or "America/Argentina/Buenos_Aires").strip()
    picked = pick_question_slots(slots, tz_name)
    if not picked:
        return body
    if prospect is not None:
        try:
            from app.services.meeting_scheduling_extras import remember_offered_slots

            remember_offered_slots(prospect, picked)
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "calendar_cta remember_offered failed campaign_id=%s err=%s",
                getattr(campaign, "id", None),
                str(exc)[:160],
            )
    return replace_meeting_question(body, slots_question(slots, tz_name))
