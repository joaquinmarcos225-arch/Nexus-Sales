"""Consulta de disponibilidad en Google Calendar."""

from __future__ import annotations

import logging
import urllib.parse
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy.orm import Session

from app.services.gmail_drafts import get_valid_google_calendar_connection

logger = logging.getLogger(__name__)

FREEBUSY_URL = "https://www.googleapis.com/calendar/v3/freeBusy"
CALENDAR_LIST_URL = "https://www.googleapis.com/calendar/v3/users/me/calendarList"
_SKIP_EVENT_TYPES = frozenset({"workinglocation"})
_EVENT_LIST_SKIP_ROLES = frozenset({"freebusyreader"})

# Cache corto: multi-ronda de agenda no debe pegarle a Google en cada mensaje.
_BUSY_CACHE_TTL_SEC = 90.0
_busy_cache: dict[tuple[int, int, str, str], tuple[float, list[tuple[datetime, datetime]]]] = {}


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _parse_busy_ranges(payload: dict) -> list[tuple[datetime, datetime]]:
    calendars = payload.get("calendars") or {}
    out: list[tuple[datetime, datetime]] = []
    errors: list[str] = []
    parsed_any = False
    for cal in calendars.values():
        if not isinstance(cal, dict):
            continue
        cal_errors = cal.get("errors") or []
        if cal_errors:
            for err in cal_errors:
                if isinstance(err, dict):
                    errors.append(str(err.get("reason") or err.get("domain") or err))
                else:
                    errors.append(str(err))
            continue
        parsed_any = True
        for block in cal.get("busy") or []:
            if not isinstance(block, dict):
                continue
            start_raw = block.get("start")
            end_raw = block.get("end")
            if not start_raw or not end_raw:
                continue
            try:
                start = datetime.fromisoformat(str(start_raw).replace("Z", "+00:00"))
                end = datetime.fromisoformat(str(end_raw).replace("Z", "+00:00"))
            except ValueError:
                continue
            out.append((_as_utc(start), _as_utc(end)))
    if not parsed_any and errors:
        raise RuntimeError("Google Calendar freeBusy error: " + "; ".join(errors[:3]))
    return out


def _calendar_id_for_freebusy(item: dict) -> str | None:
    """Incluye ocultos y desmarcados: el evento ocupado puede estar ahí."""
    if not isinstance(item, dict):
        return None
    cid = str(item.get("id") or "").strip()
    if not cid:
        return None
    low = cid.lower()
    if "#holiday@group.v.calendar.google.com" in low:
        return None
    if "#contacts@group.v.calendar.google.com" in low:
        return None
    return cid


def _list_calendar_items(access: str) -> list[dict]:
    """Todos los calendarios del token, incluidos ocultos."""
    try:
        with httpx.Client(timeout=20.0) as client:
            res = client.get(
                CALENDAR_LIST_URL,
                headers={"Authorization": f"Bearer {access}"},
                params={"maxResults": "50", "showHidden": "true"},
            )
            if res.status_code != 200:
                logger.warning("calendarList HTTP %s", res.status_code)
                return []
            data = res.json()
    except Exception as exc:  # noqa: BLE001
        logger.warning("calendarList for freeBusy failed: %s", str(exc)[:200])
        return []
    if not isinstance(data, dict):
        return []
    return [it for it in (data.get("items") or []) if isinstance(it, dict)]


def _ids_from_calendar_list(items: list[dict], *, for_events: bool = False) -> list[str]:
    ids = ["primary"]
    for item in items:
        if for_events:
            role = str(item.get("accessRole") or "").strip().lower()
            if role in _EVENT_LIST_SKIP_ROLES:
                continue
        cid = _calendar_id_for_freebusy(item)
        if cid and cid not in ids:
            ids.append(cid)
        if len(ids) >= 25:
            break
    return ids


def _freebusy_calendar_ids(access: str) -> list[str]:
    """Calendarios visibles (no solo primary): ahí está lo ocupado real."""
    return _ids_from_calendar_list(_list_calendar_items(access))


def _parse_event_dt(raw: str | None, *, all_day_end: bool, tz_name: str) -> datetime | None:
    if not raw or not isinstance(raw, str):
        return None
    s = raw.strip()
    if "T" not in s:
        try:
            day = date.fromisoformat(s)
        except ValueError:
            return None
        try:
            tz = ZoneInfo(tz_name)
        except Exception:
            tz = UTC
        if all_day_end:
            return datetime.combine(day, time.min, tzinfo=tz)
        return datetime.combine(day, time.min, tzinfo=tz)
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    return _as_utc(dt)


def event_busy_range(ev: dict, *, fallback_tz: str = "America/Argentina/Buenos_Aires") -> tuple[datetime, datetime] | None:
    """Bloque ocupado de un evento. Nada = no bloquea (cancelado, oficina, rechazado)."""
    if not isinstance(ev, dict):
        return None
    if str(ev.get("status") or "").lower() == "cancelled":
        return None
    etype = str(ev.get("eventType") or "default").strip().lower()
    if etype in _SKIP_EVENT_TYPES:
        return None
    for att in ev.get("attendees") or []:
        if isinstance(att, dict) and att.get("self") and str(att.get("responseStatus") or "").lower() == "declined":
            return None
    start = ev.get("start") if isinstance(ev.get("start"), dict) else {}
    end = ev.get("end") if isinstance(ev.get("end"), dict) else {}
    tz_name = str(start.get("timeZone") or end.get("timeZone") or fallback_tz).strip() or fallback_tz
    if start.get("dateTime"):
        a = _parse_event_dt(str(start.get("dateTime")), all_day_end=False, tz_name=tz_name)
        b = _parse_event_dt(str(end.get("dateTime") or ""), all_day_end=False, tz_name=tz_name)
    elif start.get("date"):
        a = _parse_event_dt(str(start.get("date")), all_day_end=False, tz_name=tz_name)
        b = _parse_event_dt(str(end.get("date") or ""), all_day_end=True, tz_name=tz_name)
    else:
        return None
    if a is None or b is None or b <= a:
        return None
    return (_as_utc(a), _as_utc(b))


def _busy_from_events_list(
    access: str,
    calendar_ids: list[str],
    *,
    time_min: datetime,
    time_max: datetime,
) -> list[tuple[datetime, datetime]]:
    """events.list: lo que se ve en Calendar, no solo freeBusy (que a veces viene vacío)."""
    out: list[tuple[datetime, datetime]] = []
    t0 = _as_utc(time_min).strftime("%Y-%m-%dT%H:%M:%SZ")
    t1 = _as_utc(time_max).strftime("%Y-%m-%dT%H:%M:%SZ")
    with httpx.Client(timeout=30.0) as client:
        for cid in calendar_ids:
            enc = urllib.parse.quote(cid or "primary", safe="")
            url = f"https://www.googleapis.com/calendar/v3/calendars/{enc}/events"
            page_token: str | None = None
            pages = 0
            while pages < 4:
                pages += 1
                params: dict[str, str] = {
                    "timeMin": t0,
                    "timeMax": t1,
                    "singleEvents": "true",
                    "orderBy": "startTime",
                    "maxResults": "100",
                }
                if page_token:
                    params["pageToken"] = page_token
                try:
                    res = client.get(
                        url,
                        headers={"Authorization": f"Bearer {access}"},
                        params=params,
                    )
                except Exception as exc:  # noqa: BLE001
                    logger.warning("events.list failed calendar=%s err=%s", cid[:80], str(exc)[:160])
                    break
                if res.status_code in (401,):
                    raise RuntimeError("Google Calendar no autorizado (401). Reconectá Google.")
                if res.status_code in (403, 404):
                    break
                if res.status_code != 200:
                    logger.warning("events.list HTTP %s calendar=%s", res.status_code, cid[:80])
                    break
                try:
                    data = res.json()
                except Exception:
                    break
                if not isinstance(data, dict):
                    break
                for ev in data.get("items") or []:
                    block = event_busy_range(ev if isinstance(ev, dict) else {})
                    if block is not None:
                        out.append(block)
                page_token = str(data.get("nextPageToken") or "").strip() or None
                if not page_token:
                    break
    return out


def clear_busy_cache() -> None:
    """Tests / post-book: forzar relectura de Calendar."""
    _busy_cache.clear()


def fetch_busy_intervals(
    db: Session,
    *,
    company_id: int,
    seller_user_id: int,
    time_min: datetime,
    time_max: datetime,
) -> list[tuple[datetime, datetime]]:
    import time as _time

    tmin = _as_utc(time_min).strftime("%Y-%m-%dT%H:%M:%SZ")
    tmax = _as_utc(time_max).strftime("%Y-%m-%dT%H:%M:%SZ")
    cache_key = (int(company_id), int(seller_user_id), tmin, tmax)
    hit = _busy_cache.get(cache_key)
    if hit is not None:
        ts, cached = hit
        if (_time.monotonic() - ts) < _BUSY_CACHE_TTL_SEC:
            return list(cached)

    access, _ = get_valid_google_calendar_connection(db, company_id=company_id, user_id=seller_user_id)
    items = _list_calendar_items(access)
    cal_ids = _ids_from_calendar_list(items)
    event_ids = _ids_from_calendar_list(items, for_events=True)
    body = {
        "timeMin": tmin,
        "timeMax": tmax,
        "items": [{"id": cid} for cid in cal_ids],
    }
    with httpx.Client(timeout=30.0) as client:
        res = client.post(
            FREEBUSY_URL,
            headers={"Authorization": f"Bearer {access}"},
            json=body,
        )
        if res.status_code == 401:
            raise RuntimeError("Google Calendar no autorizado (401). Reconectá Google.")
        res.raise_for_status()
        data = res.json()
    busy = _parse_busy_ranges(data if isinstance(data, dict) else {})
    event_busy = _busy_from_events_list(
        access,
        event_ids,
        time_min=time_min,
        time_max=time_max,
    )
    busy.extend(event_busy)
    logger.info(
        "calendar_busy user_id=%s calendars=%s freebusy_blocks=%s event_blocks=%s window=%s..%s",
        seller_user_id,
        len(cal_ids),
        len(busy) - len(event_busy),
        len(event_busy),
        body["timeMin"],
        body["timeMax"],
    )
    _busy_cache[cache_key] = (_time.monotonic(), list(busy))
    return busy


def slot_is_free(
    busy: list[tuple[datetime, datetime]],
    *,
    start: datetime,
    end: datetime,
) -> bool:
    s = _as_utc(start)
    e = _as_utc(end)
    for b_start, b_end in busy:
        if s < b_end and e > b_start:
            return False
    return True


def find_available_slots(
    db: Session,
    *,
    company_id: int,
    seller_user_id: int,
    around: datetime,
    duration_minutes: int = 30,
    count: int = 3,
    timezone: str = "America/Argentina/Buenos_Aires",
    available_hours: str | None = None,
    same_day_only: bool = False,
) -> list[datetime]:
    """Busca huecos libres cerca de `around`. Por defecto prioriza el mismo día pedido."""
    from app.services.available_hours import candidate_hours, parse_available_hours

    tz = ZoneInfo(timezone)
    window = parse_available_hours(available_hours)
    hours = candidate_hours(window)
    anchor = around.astimezone(tz)
    now_local = datetime.now(tz).replace(second=0, microsecond=0)
    window_start = (anchor - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    window_end = anchor + timedelta(days=14)
    busy = fetch_busy_intervals(
        db,
        company_id=company_id,
        seller_user_id=seller_user_id,
        time_min=window_start.astimezone(UTC),
        time_max=window_end.astimezone(UTC),
    )

    around_utc = around.astimezone(UTC)
    min_start = now_local + timedelta(hours=1)

    def _collect_day(day_local: datetime) -> list[datetime]:
        if day_local.weekday() not in window.weekdays:
            return []
        found: list[datetime] = []
        day_base = day_local.replace(hour=0, minute=0, second=0, microsecond=0)
        for hour in hours:
            for minute in (0, 30):
                if hour >= window.end_hour:
                    break
                slot_local = day_base.replace(hour=hour, minute=minute)
                if slot_local < min_start:
                    continue
                slot_utc = slot_local.astimezone(UTC)
                if abs((slot_utc - around_utc).total_seconds()) < 60:
                    continue
                end_utc = slot_utc + timedelta(minutes=duration_minutes)
                if slot_is_free(busy, start=slot_utc, end=end_utc):
                    found.append(slot_utc)
        found.sort(key=lambda x: abs((x - around_utc).total_seconds()))
        return found

    results: list[datetime] = []
    same_day = _collect_day(anchor.replace(hour=0, minute=0, second=0, microsecond=0))
    for slot in same_day:
        if slot not in results:
            results.append(slot)
        if len(results) >= count:
            return results[:count]

    if same_day_only:
        return results[:count]

    day = anchor.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
    while len(results) < count and day < window_end:
        for slot in _collect_day(day):
            if slot not in results:
                results.append(slot)
            if len(results) >= count:
                break
        day += timedelta(days=1)

    return results[:count]


def format_day_label(dt: datetime, timezone: str) -> str:
    local = dt.astimezone(ZoneInfo(timezone))
    days = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
    return days[local.weekday()]


def format_slot_local(dt: datetime, timezone: str) -> str:
    local = dt.astimezone(ZoneInfo(timezone))
    days = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
    name = days[local.weekday()]
    return f"{name.capitalize()} {local.strftime('%H:%M')}"
