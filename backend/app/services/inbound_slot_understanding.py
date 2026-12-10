"""
Interpretación del inbound de agenda: primero IA (sentido completo),
después parser determinista como fallback.

Calendar / freeBusy siguen siendo la única fuente de verdad de disponibilidad.
Esto solo decide QUÉ horario pidió el prospecto (o si pide los nuestros).
"""

from __future__ import annotations

import json
import logging
import re
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

logger = logging.getLogger(__name__)

_CACHE: ContextVar[dict[str, "InboundSlotUnderstanding"] | None] = ContextVar(
    "inbound_slot_understanding_cache", default=None
)


@dataclass(frozen=True)
class InboundSlotUnderstanding:
    slot: datetime | None
    asks_our_availability: bool
    confirms_offered_index: int | None
    confidence: float
    source: str  # ai | parser | none
    notes: str = ""


def _cache_key(text: str, timezone: str, offered: list[datetime]) -> str:
    offs = ",".join(s.astimezone(UTC).strftime("%Y%m%d%H%M") for s in offered[:6])
    return f"{timezone}|{offs}|{(text or '').strip().lower()[:240]}"


def clear_inbound_slot_understanding_cache() -> None:
    _CACHE.set(None)


def understand_inbound_slot(
    text: str | None,
    *,
    timezone: str,
    offered: list[datetime] | None = None,
    now: datetime | None = None,
) -> InboundSlotUnderstanding:
    """
    IA-first: lee la oración completa («a las 10am del jueves ¿tenés libre?»).
    Si OpenAI falla o confía poco → parse_meeting_slot.
    """
    raw = (text or "").strip()
    if not raw:
        return InboundSlotUnderstanding(
            slot=None,
            asks_our_availability=False,
            confirms_offered_index=None,
            confidence=0.0,
            source="none",
        )

    offered = list(offered or [])
    key = _cache_key(raw, timezone, offered)
    bag = _CACHE.get()
    if bag and key in bag:
        return bag[key]

    result = _understand_ai_first(raw, timezone=timezone, offered=offered, now=now)
    bag = dict(bag or {})
    bag[key] = result
    _CACHE.set(bag)
    return result


def _understand_ai_first(
    raw: str,
    *,
    timezone: str,
    offered: list[datetime],
    now: datetime | None,
) -> InboundSlotUnderstanding:
    from app.services.meeting_slot_parser import parse_meeting_slot
    from app.services.inbound_turn_orchestrator import inbound_asks_for_available_hours

    ai = _try_ai_understand(raw, timezone=timezone, offered=offered, now=now)
    if ai is not None and (ai.slot is not None or ai.asks_our_availability or ai.confirms_offered_index is not None):
        # Si la IA dio slot, listo. Si solo dijo asks_availability, igual devolver.
        if ai.confidence >= 0.55:
            return ai

    parsed = parse_meeting_slot(raw, timezone=timezone, now=now)
    asks = bool(ai.asks_our_availability) if ai is not None else inbound_asks_for_available_hours(raw)
    if parsed is not None:
        return InboundSlotUnderstanding(
            slot=parsed,
            asks_our_availability=asks,
            confirms_offered_index=None,
            confidence=0.7 if ai is None else max(0.7, ai.confidence),
            source="parser" if ai is None else "ai+parser",
            notes="fallback parse_meeting_slot" if ai is None else (ai.notes or ""),
        )
    if ai is not None:
        return ai
    return InboundSlotUnderstanding(
        slot=None,
        asks_our_availability=asks,
        confirms_offered_index=None,
        confidence=0.4 if asks else 0.0,
        source="none",
    )


def _try_ai_understand(
    raw: str,
    *,
    timezone: str,
    offered: list[datetime],
    now: datetime | None,
) -> InboundSlotUnderstanding | None:
    from app.services.openai_service import MODEL_INBOUND, openai_configured, _raw_chat

    if not openai_configured():
        return None

    try:
        tz = ZoneInfo(timezone)
    except Exception:
        tz = ZoneInfo("America/Argentina/Buenos_Aires")
    ref = (now or datetime.now(UTC)).astimezone(tz)

    offered_lines: list[str] = []
    for i, slot in enumerate(offered[:6]):
        local = slot.astimezone(tz)
        offered_lines.append(
            f"{i}: {local.strftime('%A %Y-%m-%d %H:%M')} ({slot.astimezone(UTC).isoformat()})"
        )
    offered_block = "\n".join(offered_lines) if offered_lines else "(ninguno)"

    system = (
        "Sos el intérprete de agenda de Nexus. Leé el mensaje COMPLETO del prospecto.\n"
        "Respondé SOLO JSON válido, sin markdown.\n"
        "No inventes disponibilidad: solo qué pidió.\n"
        "Claves:\n"
        '- "slot_iso": string ISO8601 con offset del timezone dado, o null si no hay día+hora concretos.\n'
        '- "asks_our_availability": true si pregunta qué horarios TENEMOS libres / si X está libre.\n'
        '- "confirms_offered_index": int 0-based si elige uno de los ofrecidos (\"el jueves\", \"el segundo\", \"dale\" al primero), o null.\n'
        '- "confidence": 0..1\n'
        "Reglas:\n"
        "- «a las 10am del jueves tenés disponible?» → slot_iso = ese jueves 10:00 en el TZ, asks_our_availability=true, confirms_offered_index=null "
        "(aunque hayamos ofrecido jueves 09:00).\n"
        "- «el jueves» solo, con un jueves ofrecido → confirms_offered_index de ese, slot_iso de ese ofrecido.\n"
        "- «qué horarios tenés?» sin día/hora → slot_iso=null, asks_our_availability=true.\n"
        "- No uses un horario ofrecido si el mensaje pide OTRA hora explícita.\n"
    )
    user = (
        f"Timezone: {timezone}\n"
        f"Ahora local: {ref.isoformat()}\n"
        f"Horarios ya ofrecidos:\n{offered_block}\n\n"
        f"MENSAJE:\n{raw}"
    )
    try:
        raw_out = _raw_chat(
            system,
            user,
            temperature=0.0,
            max_output_tokens=220,
            model=MODEL_INBOUND,
        )
    except Exception:
        logger.debug("inbound_slot_understanding openai failed", exc_info=True)
        return None

    data = _parse_json_object(raw_out)
    if not data:
        return None

    asks = bool(data.get("asks_our_availability"))
    conf = data.get("confidence")
    try:
        confidence = float(conf) if conf is not None else 0.6
    except (TypeError, ValueError):
        confidence = 0.6
    confidence = max(0.0, min(1.0, confidence))

    offered_idx: int | None = None
    raw_idx = data.get("confirms_offered_index")
    if raw_idx is not None and offered:
        try:
            idx = int(raw_idx)
            if 0 <= idx < len(offered):
                offered_idx = idx
        except (TypeError, ValueError):
            offered_idx = None

    slot: datetime | None = None
    if offered_idx is not None and not data.get("slot_iso"):
        slot = offered[offered_idx]
    else:
        slot = _coerce_slot_iso(data.get("slot_iso"), timezone=timezone, now=ref)
        # Si pidió hora distinta al ofrecido, no forzar offered_idx.
        if slot is not None and offered_idx is not None:
            if abs((slot - offered[offered_idx]).total_seconds()) >= 60:
                offered_idx = None

    return InboundSlotUnderstanding(
        slot=slot,
        asks_our_availability=asks,
        confirms_offered_index=offered_idx,
        confidence=confidence,
        source="ai",
        notes="openai_slot_understanding",
    )


def _coerce_slot_iso(
    value: Any, *, timezone: str, now: datetime
) -> datetime | None:
    raw = (str(value) if value is not None else "").strip()
    if not raw or raw.lower() in {"null", "none"}:
        return None
    try:
        if raw.endswith("Z"):
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        else:
            dt = datetime.fromisoformat(raw)
    except ValueError:
        return None
    try:
        tz = ZoneInfo(timezone)
    except Exception:
        tz = ZoneInfo("America/Argentina/Buenos_Aires")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=tz)
    dt_utc = dt.astimezone(UTC)
    # Descartar pasado / demasiado pronto (misma idea que el parser).
    min_notice = now.astimezone(UTC) + timedelta(minutes=50)
    if dt_utc < min_notice:
        return None
    return dt_utc


def _parse_json_object(text: str) -> dict[str, Any] | None:
    raw = (text or "").strip()
    if not raw:
        return None
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.I)
        raw = re.sub(r"\s*```$", "", raw)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        start = raw.find("{")
        end = raw.rfind("}")
        if start < 0 or end <= start:
            return None
        try:
            data = json.loads(raw[start : end + 1])
        except json.JSONDecodeError:
            return None
    return data if isinstance(data, dict) else None
