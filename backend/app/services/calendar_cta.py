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


_MEETING_QUESTION_SPAN_RE = re.compile(
    r"(?:^|(?<=[.!?;:\n]))\s*"
    r"(?:¿[^¿\n?]{0,160}?\b(?:llamada|reuni[oó]n|charla|videollamada|call|meet|"
    r"coordin\w*|agend\w*|lo\s+vemos|hablamos|minutos?|rato|espacio)\b[^¿\n?]{0,80}\?"
    r"|(?:Si\s+quer[eé]s|Cuando\s+quieras)[^.\n?]{0,120}"
    r"(?:llamada|reuni[oó]n|charla|videollamada|call|coordin\w*|agend\w*|lo\s+vemos)[^.\n?]{0,80}[.?])",
    re.IGNORECASE,
)


def _strip_meeting_asks(text: str) -> str:
    """Saca pedidos de reunión (deja saludo «¿cómo estás?»)."""
    out = text or ""
    for _ in range(8):
        nxt = _MEETING_QUESTION_SPAN_RE.sub("", out)
        nxt = re.sub(r"[ \t]{2,}", " ", nxt)
        nxt = re.sub(r" +\n", "\n", nxt)
        nxt = re.sub(r"\n{3,}", "\n\n", nxt)
        nxt = re.sub(r"([.!?])\s*[.]", r"\1", nxt)
        if nxt == out:
            break
        out = nxt
    return out.strip()


def replace_meeting_question(body: str, question: str) -> str:
    """
    Deja UN solo pedido de reunión (= `question`).
    Nunca duplica CTA ni toca el «¿cómo estás?». Firma al final intacta.
    """
    q = (question or "").strip()
    if not q:
        return (body or "").strip()
    if not q.endswith("?"):
        q = f"{q}?"
    if not q.startswith("¿"):
        q = f"¿{q.lstrip('¿')}"

    raw = (body or "").replace("\r\n", "\n").strip()
    if not raw:
        return q

    lines = raw.split("\n")
    closing = next((i for i, ln in enumerate(lines) if _CLOSING_RE.match(ln)), len(lines))
    head = "\n".join(lines[:closing]).rstrip()
    tail = "\n".join(lines[closing:]).strip("\n")

    # Quitar todos los CTAs viejos del cuerpo (genéricos o con horarios).
    head = _strip_meeting_asks(head)
    # Por si quedó un CTA suelto en una línea.
    head_lines = []
    for ln in head.split("\n"):
        s = ln.strip()
        if not s:
            head_lines.append("")
            continue
        if _SMALL_TALK_RE.fullmatch(s):
            head_lines.append(s)
            continue
        if _MEETING_ASK_RE.search(s) and ("?" in s or s.lower().startswith("si quer")):
            # Línea que solo pedía reunión → descartar.
            only_ask = _MEETING_QUESTION_SPAN_RE.sub("", s).strip(" .,;")
            if len(only_ask.split()) < 4:
                continue
            s = only_ask
        head_lines.append(s)
    head = "\n".join(head_lines)
    head = re.sub(r"\n{3,}", "\n\n", head).strip()

    out = f"{head}\n\n{q}" if head else q
    if tail.strip():
        out = f"{out}\n\n{tail.strip()}"
    return out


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
