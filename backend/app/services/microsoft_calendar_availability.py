"""Huecos libres vía Microsoft Graph (Outlook Calendar)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy.orm import Session

from app.services.google_calendar_availability import slot_is_free
from app.services.microsoft_mail_connection import get_valid_microsoft_mail_connection

GRAPH_CALENDAR_VIEW = "https://graph.microsoft.com/v1.0/me/calendarView"
GRAPH_GET_SCHEDULE = "https://graph.microsoft.com/v1.0/me/calendar/getSchedule"
_BUSY_STATUSES = frozenset({"busy", "tentative", "oof", "workingelsewhere", "unknown"})


def _graph_dt_to_utc(field: dict | None) -> datetime | None:
    """Graph suele devolver dateTime sin offset + timeZone aparte."""
    if not isinstance(field, dict):
        return None
    raw = (field.get("dateTime") or "").strip()
    if not raw:
        return None
    tz_name = (field.get("timeZone") or "UTC").strip()
    try:
        if raw.endswith("Z"):
            return datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(UTC)
        naive = datetime.fromisoformat(raw.split(".", 1)[0])
        if naive.tzinfo is not None:
            return naive.astimezone(UTC)
        return naive.replace(tzinfo=ZoneInfo(tz_name)).astimezone(UTC)
    except (ValueError, KeyError):
        return None


def _merge_busy_intervals(
    intervals: list[tuple[datetime, datetime]],
) -> list[tuple[datetime, datetime]]:
    if not intervals:
        return []
    ordered = sorted(intervals, key=lambda p: p[0])
    merged: list[tuple[datetime, datetime]] = [ordered[0]]
    for s, e in ordered[1:]:
        ls, le = merged[-1]
        if s <= le:
            merged[-1] = (ls, max(le, e))
        else:
            merged.append((s, e))
    return merged


def _busy_from_get_schedule(
    client: httpx.Client,
    *,
    access: str,
    schedule_email: str,
    time_min: datetime,
    time_max: datetime,
    busy_tz: str,
) -> list[tuple[datetime, datetime]]:
    """Misma vista de ocupado que usa Outlook (getSchedule)."""
    z = ZoneInfo(busy_tz)
    start_local = time_min.astimezone(z)
    end_local = time_max.astimezone(z)
    body = {
        "schedules": [schedule_email],
        "startTime": {
            "dateTime": start_local.strftime("%Y-%m-%dT%H:%M:%S"),
            "timeZone": busy_tz,
        },
        "endTime": {
            "dateTime": end_local.strftime("%Y-%m-%dT%H:%M:%S"),
            "timeZone": busy_tz,
        },
        "availabilityViewInterval": 15,
    }
    res = client.post(
        GRAPH_GET_SCHEDULE,
        headers={
            "Authorization": f"Bearer {access}",
            "Content-Type": "application/json",
            "Prefer": f'outlook.timezone="{busy_tz}"',
        },
        json=body,
    )
    res.raise_for_status()
    out: list[tuple[datetime, datetime]] = []
    for block in res.json().get("value") or []:
        if not isinstance(block, dict):
            continue
        for item in block.get("scheduleItems") or []:
            if not isinstance(item, dict):
                continue
            st = str(item.get("status") or "").lower()
            if st and st not in _BUSY_STATUSES:
                continue
            s = _graph_dt_to_utc(item.get("start") if isinstance(item.get("start"), dict) else None)
            e = _graph_dt_to_utc(item.get("end") if isinstance(item.get("end"), dict) else None)
            if s is None or e is None:
                continue
            out.append((s, e))
    return out


def fetch_microsoft_busy_intervals(
    db: Session,
    *,
    company_id: int,
    seller_user_id: int,
    time_min: datetime,
    time_max: datetime,
) -> list[tuple[datetime, datetime]]:
    access, row = get_valid_microsoft_mail_connection(db, company_id=company_id, user_id=seller_user_id)
    schedule_email = (row.external_email or "").strip()
    busy_tz = "America/Argentina/Buenos_Aires"
    params = {
        "startDateTime": time_min.astimezone(UTC).isoformat().replace("+00:00", "Z"),
        "endDateTime": time_max.astimezone(UTC).isoformat().replace("+00:00", "Z"),
        "$select": "start,end,showAs,isCancelled",
        "$top": "200",
    }
    headers = {
        "Authorization": f"Bearer {access}",
        "Prefer": f'outlook.timezone="{busy_tz}"',
    }
    busy: list[tuple[datetime, datetime]] = []
    with httpx.Client(timeout=30.0) as client:
        url: str | None = GRAPH_CALENDAR_VIEW
        page = 0
        while url and page < 20:
            page += 1
            res = client.get(url, headers=headers, params=params if url == GRAPH_CALENDAR_VIEW else None)
            res.raise_for_status()
            data = res.json()
            for ev in data.get("value") or []:
                if not isinstance(ev, dict):
                    continue
                if ev.get("isCancelled"):
                    continue
                show = str(ev.get("showAs") or "").lower()
                if show == "free":
                    continue
                s = _graph_dt_to_utc(ev.get("start") if isinstance(ev.get("start"), dict) else None)
                e = _graph_dt_to_utc(ev.get("end") if isinstance(ev.get("end"), dict) else None)
                if s is None or e is None:
                    continue
                busy.append((s, e))
            url = data.get("@odata.nextLink")
            params = None
        if schedule_email:
            try:
                busy.extend(
                    _busy_from_get_schedule(
                        client,
                        access=access,
                        schedule_email=schedule_email,
                        time_min=time_min,
                        time_max=time_max,
                        busy_tz=busy_tz,
                    )
                )
            except Exception:
                pass
    return _merge_busy_intervals(busy)


def find_microsoft_available_slots(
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
    from app.services.available_hours import candidate_hours, parse_available_hours

    tz = ZoneInfo(timezone)
    window = parse_available_hours(available_hours)
    hours = candidate_hours(window)
    anchor = around.astimezone(tz)
    now_local = datetime.now(tz).replace(second=0, microsecond=0)
    window_end = anchor + timedelta(days=14)
    busy = fetch_microsoft_busy_intervals(
        db,
        company_id=company_id,
        seller_user_id=seller_user_id,
        time_min=(anchor - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(UTC),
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