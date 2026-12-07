"""Funnel de conversión por canal y por paso de secuencia."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.sequence_playbook import (
    ALL_MILESTONE_DAYS,
    PLAYBOOK_DAYS,
    normalize_milestone_day,
    playbook_channel_for_day,
)
from app.models.enums import ProspectStatus
from app.models.outreach import OutreachMessage
from app.models.prospect import Prospect
from app.services import outreach_metrics as om

CHANNEL_ORDER = ("linkedin", "email", "whatsapp", "call")
CHANNEL_LABELS = {
    "linkedin": "LinkedIn",
    "email": "Email",
    "whatsapp": "WhatsApp",
    "call": "Llamadas",
}

_STATUSES_INTERESTED = frozenset(
    {
        ProspectStatus.interested.value,
        ProspectStatus.meeting_booked.value,
    }
)
_SENT_TOUCH_STATUSES = frozenset({"enviado", "respondido"})


def normalize_analytics_channel(raw: str | None) -> str:
    ch = (raw or "").strip().lower()
    if ch in ("li", "linkedin"):
        return "linkedin"
    if ch in ("wa", "whatsapp"):
        return "whatsapp"
    if ch in ("mail", "gmail", "email"):
        return "email"
    if ch == "call":
        return "call"
    return ch or "other"


def _rate(n: int, d: int) -> float:
    if d <= 0:
        return 0.0
    return round(min(1.0, n / d), 4)


def _empty_channel_row(channel: str) -> dict[str, Any]:
    return {
        "channel": channel,
        "label": CHANNEL_LABELS.get(channel, channel.title()),
        "messages_sent": 0,
        "prospects_contacted": 0,
        "inbound_messages": 0,
        "prospects_replied": 0,
        "prospects_interested": 0,
        "meetings": 0,
        "reply_rate": 0.0,
        "interest_rate": 0.0,
        "meeting_rate": 0.0,
    }


def _empty_step_row(day: int) -> dict[str, Any]:
    ch = playbook_channel_for_day(day) or "email"
    return {
        "day": int(day),
        "label": f"Día {day}",
        "channel": normalize_analytics_channel(ch),
        "channel_label": CHANNEL_LABELS.get(normalize_analytics_channel(ch), str(ch)),
        "touches_sent": 0,
        "prospects_replied": 0,
        "prospects_interested": 0,
        "meetings": 0,
        "reply_rate": 0.0,
        "interest_rate": 0.0,
        "meeting_rate": 0.0,
    }


def _empty_variant_row(*, variant_key: str, channel: str, structure_variant: str | None) -> dict[str, Any]:
    ch = normalize_analytics_channel(channel)
    return {
        "variant_key": variant_key,
        "label": variant_key,
        "channel": ch,
        "channel_label": CHANNEL_LABELS.get(ch, ch.title() if ch else "—"),
        "structure_variant": structure_variant,
        "touches_sent": 0,
        "prospects_replied": 0,
        "prospects_interested": 0,
        "meetings": 0,
        "reply_rate": 0.0,
        "interest_rate": 0.0,
        "meeting_rate": 0.0,
    }


def _variant_key_from_entry(entry: dict[str, Any]) -> str | None:
    bank = str(entry.get("bank_template_id") or "").strip()
    if bank:
        return bank
    struct = str(entry.get("structure_variant") or "").strip()
    if struct:
        return f"structure:{struct}"
    return None


def _sent_variant_touches_from_log(
    log: dict[str, dict[str, Any]],
) -> list[tuple[int, datetime | None, str, str | None, str]]:
    """(day, sent_at, variant_key, structure_variant, channel)."""
    out: list[tuple[int, datetime | None, str, str | None, str]] = []
    for key, entry in log.items():
        if not isinstance(entry, dict):
            continue
        try:
            day = normalize_milestone_day(int(key))
        except (TypeError, ValueError):
            continue
        status = str(entry.get("status") or "").strip().lower()
        sent_at = _parse_iso_dt(entry.get("sent_at"))
        if status not in _SENT_TOUCH_STATUSES and not sent_at:
            if not (
                entry.get("sdr_marked_sent")
                or entry.get("whatsapp_assisted_sent")
                or entry.get("gmail_message_id")
                or entry.get("whatsapp_message_id")
            ):
                continue
        # También contar generado+enviado asistido; para A/B preferimos enviados reales.
        if status not in _SENT_TOUCH_STATUSES and not (
            entry.get("sdr_marked_sent")
            or entry.get("whatsapp_assisted_sent")
            or entry.get("gmail_message_id")
        ):
            continue
        vkey = _variant_key_from_entry(entry)
        if not vkey:
            continue
        struct = str(entry.get("structure_variant") or "").strip() or None
        ch = normalize_analytics_channel(
            str(entry.get("channel") or playbook_channel_for_day(day) or "email")
        )
        out.append((day, sent_at, vkey, struct, ch))
    out.sort(key=lambda x: (x[0], x[1] or datetime.min.replace(tzinfo=UTC)))
    return out


def assemble_variant_funnel_rows(
    *,
    prospect_snapshots: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    sent: dict[str, int] = defaultdict(int)
    replied: dict[str, int] = defaultdict(int)
    interested: dict[str, int] = defaultdict(int)
    meetings: dict[str, int] = defaultdict(int)
    meta: dict[str, tuple[str | None, str]] = {}

    for snap in prospect_snapshots:
        raw_log = snap.get("touch_log")
        log = raw_log if isinstance(raw_log, dict) else _touch_log_dict(raw_log)
        touches = _sent_variant_touches_from_log(log)
        if not touches:
            continue
        seen: set[str] = set()
        for _day, _sent_at, vkey, struct, ch in touches:
            if vkey in seen:
                continue
            seen.add(vkey)
            sent[vkey] += 1
            meta[vkey] = (struct, ch)

        inbound_at = _parse_iso_dt(snap.get("last_inbound_at"))
        status = str(snap.get("status") or "").strip()
        has_reply = inbound_at is not None or status in (
            ProspectStatus.replied.value,
            ProspectStatus.interested.value,
            ProspectStatus.not_interested.value,
            ProspectStatus.meeting_booked.value,
        )
        if not has_reply:
            continue
        # Atribuir al último toque con variante antes del inbound.
        step_day = attribute_reply_to_step(
            [(d, sa) for d, sa, *_rest in touches],
            inbound_at=inbound_at,
        )
        if step_day is None:
            continue
        attributed: str | None = None
        for d, _sa, vkey, _struct, _ch in reversed(touches):
            if d == step_day:
                attributed = vkey
                break
        if attributed is None:
            attributed = touches[-1][2]
        replied[attributed] += 1
        if status in _STATUSES_INTERESTED:
            interested[attributed] += 1
        if status == ProspectStatus.meeting_booked.value:
            meetings[attributed] += 1

    keys = sorted(set(sent) | set(replied))
    rows: list[dict[str, Any]] = []
    for key in keys:
        struct, ch = meta.get(key, (None, "email"))
        row = _empty_variant_row(variant_key=key, channel=ch, structure_variant=struct)
        row["touches_sent"] = int(sent.get(key, 0))
        row["prospects_replied"] = int(replied.get(key, 0))
        row["prospects_interested"] = int(interested.get(key, 0))
        row["meetings"] = int(meetings.get(key, 0))
        base = row["touches_sent"]
        row["reply_rate"] = _rate(row["prospects_replied"], base)
        row["interest_rate"] = _rate(row["prospects_interested"], base)
        row["meeting_rate"] = _rate(row["meetings"], base)
        if row["touches_sent"] or row["prospects_replied"] or row["meetings"]:
            rows.append(row)
    rows.sort(key=lambda r: (-r["touches_sent"], -r["reply_rate"], r["variant_key"]))
    return rows


def build_variant_funnel(db: Session, company_id: int) -> list[dict[str, Any]]:
    rows = db.execute(
        select(
            Prospect.sequence_touch_log,
            Prospect.last_inbound_at,
            Prospect.status,
        )
        .where(
            Prospect.company_id == company_id,
            Prospect.sequence_touch_log.isnot(None),
            om.exclude_testing_commercial_prospects(),
        )
        .limit(5000)
    ).all()
    snapshots = [
        {
            "touch_log": log,
            "last_inbound_at": inbound,
            "status": status,
        }
        for log, inbound, status in rows
        if log
    ]
    return assemble_variant_funnel_rows(prospect_snapshots=snapshots)


def assemble_channel_funnel_rows(
    *,
    sent_by_channel: dict[str, int],
    contacted_by_channel: dict[str, int],
    inbound_by_channel: dict[str, int],
    replied_by_channel: dict[str, int],
    last_inbound_statuses: list[tuple[str, str]],
) -> list[dict[str, Any]]:
    interested: dict[str, int] = defaultdict(int)
    meetings: dict[str, int] = defaultdict(int)
    for channel, status in last_inbound_statuses:
        ch = normalize_analytics_channel(channel)
        st = (status or "").strip()
        if st in _STATUSES_INTERESTED:
            interested[ch] += 1
        if st == ProspectStatus.meeting_booked.value:
            meetings[ch] += 1

    seen = set(CHANNEL_ORDER)
    extras = sorted(
        {
            *sent_by_channel,
            *contacted_by_channel,
            *inbound_by_channel,
            *replied_by_channel,
            *interested,
            *meetings,
        }
        - seen
        - {"other", ""}
    )
    order = list(CHANNEL_ORDER) + extras
    rows: list[dict[str, Any]] = []
    for ch in order:
        row = _empty_channel_row(ch)
        row["messages_sent"] = int(sent_by_channel.get(ch, 0))
        row["prospects_contacted"] = int(contacted_by_channel.get(ch, 0))
        row["inbound_messages"] = int(inbound_by_channel.get(ch, 0))
        row["prospects_replied"] = int(replied_by_channel.get(ch, 0))
        row["prospects_interested"] = int(interested.get(ch, 0))
        row["meetings"] = int(meetings.get(ch, 0))
        contacted = row["prospects_contacted"]
        row["reply_rate"] = _rate(row["prospects_replied"], contacted)
        row["interest_rate"] = _rate(row["prospects_interested"], contacted)
        row["meeting_rate"] = _rate(row["meetings"], contacted)
        if (
            row["messages_sent"]
            or row["prospects_contacted"]
            or row["prospects_replied"]
            or row["meetings"]
        ):
            rows.append(row)
    return rows


def _parse_iso_dt(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        raw = str(value).strip()
        if not raw:
            return None
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _touch_log_dict(raw: str | None) -> dict[str, dict[str, Any]]:
    if not raw:
        return {}
    try:
        data = json.loads(str(raw))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _sent_touches_from_log(log: dict[str, dict[str, Any]]) -> list[tuple[int, datetime | None]]:
    """Lista (día, sent_at) de toques enviados, ordenada por día."""
    out: list[tuple[int, datetime | None]] = []
    for key, entry in log.items():
        if not isinstance(entry, dict):
            continue
        try:
            day = normalize_milestone_day(int(key))
        except (TypeError, ValueError):
            continue
        status = str(entry.get("status") or "").strip().lower()
        sent_at = _parse_iso_dt(entry.get("sent_at"))
        if status not in _SENT_TOUCH_STATUSES and not sent_at:
            if not (
                entry.get("sdr_marked_sent")
                or entry.get("whatsapp_assisted_sent")
                or entry.get("gmail_message_id")
                or entry.get("whatsapp_message_id")
            ):
                continue
        out.append((day, sent_at))
    out.sort(key=lambda x: (x[0], x[1] or datetime.min.replace(tzinfo=UTC)))
    return out


def attribute_reply_to_step(
    sent_touches: list[tuple[int, datetime | None]],
    *,
    inbound_at: datetime | None,
) -> int | None:
    """
    Atribuye la respuesta al último toque enviado antes del inbound.
    Si no hay timestamps, usa el último día enviado (más avanzado).
    """
    if not sent_touches:
        return None
    if inbound_at is None:
        return sent_touches[-1][0]
    inbound = inbound_at if inbound_at.tzinfo else inbound_at.replace(tzinfo=UTC)
    candidates: list[tuple[int, datetime | None]] = []
    for day, sent_at in sent_touches:
        if sent_at is None:
            candidates.append((day, sent_at))
            continue
        if sent_at <= inbound:
            candidates.append((day, sent_at))
    if not candidates:
        return None
    return max(candidates, key=lambda x: x[0])[0]


def assemble_sequence_step_funnel_rows(
    *,
    prospect_snapshots: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """
    prospect_snapshots: dicts con keys touch_log (raw/dict), last_inbound_at, status.
    """
    sent: dict[int, int] = defaultdict(int)
    replied: dict[int, int] = defaultdict(int)
    interested: dict[int, int] = defaultdict(int)
    meetings: dict[int, int] = defaultdict(int)

    for snap in prospect_snapshots:
        raw_log = snap.get("touch_log")
        log = raw_log if isinstance(raw_log, dict) else _touch_log_dict(raw_log)
        touches = _sent_touches_from_log(log)
        if not touches:
            continue
        seen_days: set[int] = set()
        for day, _ in touches:
            if day in seen_days:
                continue
            seen_days.add(day)
            sent[day] += 1

        inbound_at = _parse_iso_dt(snap.get("last_inbound_at"))
        status = str(snap.get("status") or "").strip()
        has_reply = inbound_at is not None or status in (
            ProspectStatus.replied.value,
            ProspectStatus.interested.value,
            ProspectStatus.not_interested.value,
            ProspectStatus.meeting_booked.value,
        )
        if not has_reply:
            continue
        step_day = attribute_reply_to_step(touches, inbound_at=inbound_at)
        if step_day is None:
            continue
        replied[step_day] += 1
        if status in _STATUSES_INTERESTED:
            interested[step_day] += 1
        if status == ProspectStatus.meeting_booked.value:
            meetings[step_day] += 1

    days = sorted(set(PLAYBOOK_DAYS) | set(ALL_MILESTONE_DAYS) | set(sent) | set(replied))
    rows: list[dict[str, Any]] = []
    for day in days:
        row = _empty_step_row(day)
        row["touches_sent"] = int(sent.get(day, 0))
        row["prospects_replied"] = int(replied.get(day, 0))
        row["prospects_interested"] = int(interested.get(day, 0))
        row["meetings"] = int(meetings.get(day, 0))
        base = row["touches_sent"]
        row["reply_rate"] = _rate(row["prospects_replied"], base)
        row["interest_rate"] = _rate(row["prospects_interested"], base)
        row["meeting_rate"] = _rate(row["meetings"], base)
        if row["touches_sent"] or row["prospects_replied"] or row["meetings"]:
            rows.append(row)
    return rows


def _real_outbound_filter():
    return or_(
        OutreachMessage.gmail_message_id.isnot(None),
        OutreachMessage.channel.in_(("linkedin", "whatsapp", "call")),
    )


def build_channel_funnel(db: Session, company_id: int) -> list[dict[str, Any]]:
    use_real = om.is_real_mode()
    outbound_where = [
        Prospect.company_id == company_id,
        OutreachMessage.direction == "outbound",
        om.exclude_testing_messages(),
    ]
    if use_real:
        outbound_where.append(_real_outbound_filter())

    sent_rows = db.execute(
        select(OutreachMessage.channel, func.count(OutreachMessage.id))
        .join(Prospect, OutreachMessage.prospect_id == Prospect.id)
        .where(*outbound_where)
        .group_by(OutreachMessage.channel)
    ).all()
    contacted_rows = db.execute(
        select(OutreachMessage.channel, func.count(func.distinct(OutreachMessage.prospect_id)))
        .join(Prospect, OutreachMessage.prospect_id == Prospect.id)
        .where(*outbound_where)
        .group_by(OutreachMessage.channel)
    ).all()

    inbound_where = [
        Prospect.company_id == company_id,
        OutreachMessage.direction == "inbound",
        OutreachMessage.sender_type == "prospect",
        om.exclude_testing_messages(),
    ]
    inbound_rows = db.execute(
        select(OutreachMessage.channel, func.count(OutreachMessage.id))
        .join(Prospect, OutreachMessage.prospect_id == Prospect.id)
        .where(*inbound_where)
        .group_by(OutreachMessage.channel)
    ).all()
    replied_rows = db.execute(
        select(OutreachMessage.channel, func.count(func.distinct(OutreachMessage.prospect_id)))
        .join(Prospect, OutreachMessage.prospect_id == Prospect.id)
        .where(*inbound_where)
        .group_by(OutreachMessage.channel)
    ).all()

    last_sub = (
        select(
            OutreachMessage.prospect_id.label("pid"),
            func.max(OutreachMessage.id).label("mid"),
        )
        .join(Prospect, OutreachMessage.prospect_id == Prospect.id)
        .where(*inbound_where)
        .group_by(OutreachMessage.prospect_id)
        .subquery()
    )
    last_status_rows = db.execute(
        select(OutreachMessage.channel, Prospect.status)
        .join(last_sub, OutreachMessage.id == last_sub.c.mid)
        .join(Prospect, Prospect.id == OutreachMessage.prospect_id)
        .where(Prospect.company_id == company_id)
    ).all()

    def _map(rows: list[tuple[Any, Any]]) -> dict[str, int]:
        out: dict[str, int] = defaultdict(int)
        for ch, n in rows:
            out[normalize_analytics_channel(str(ch or ""))] += int(n or 0)
        return dict(out)

    return assemble_channel_funnel_rows(
        sent_by_channel=_map(sent_rows),
        contacted_by_channel=_map(contacted_rows),
        inbound_by_channel=_map(inbound_rows),
        replied_by_channel=_map(replied_rows),
        last_inbound_statuses=[
            (normalize_analytics_channel(str(ch or "")), str(st or ""))
            for ch, st in last_status_rows
        ],
    )


def build_sequence_step_funnel(db: Session, company_id: int) -> list[dict[str, Any]]:
    rows = db.execute(
        select(
            Prospect.sequence_touch_log,
            Prospect.last_inbound_at,
            Prospect.status,
        )
        .where(
            Prospect.company_id == company_id,
            Prospect.sequence_touch_log.isnot(None),
            om.exclude_testing_commercial_prospects(),
        )
        .limit(5000)
    ).all()
    snapshots = [
        {
            "touch_log": log,
            "last_inbound_at": inbound,
            "status": status,
        }
        for log, inbound, status in rows
        if log
    ]
    return assemble_sequence_step_funnel_rows(prospect_snapshots=snapshots)
