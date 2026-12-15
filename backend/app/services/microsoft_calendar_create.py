"""Crear y borrar eventos en Outlook Calendar vía Microsoft Graph."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.services.google_calendar_create import format_google_local_datetime, to_campaign_local
from app.services.microsoft_mail_connection import get_valid_microsoft_mail_connection

logger = logging.getLogger(__name__)

GRAPH_EVENTS = "https://graph.microsoft.com/v1.0/me/events"


def _norm_guest_email(raw: str | None) -> str | None:
    s = (raw or "").strip().lower()
    if s and "@" in s and " " not in s:
        return s
    return None


def _event_url(event_id: str) -> str:
    return f"{GRAPH_EVENTS}/{event_id}"


def create_microsoft_calendar_event(
    db: Session,
    *,
    company_id: int,
    seller_user_id: int,
    title: str,
    description: str | None,
    start_at,
    duration_minutes: int = 30,
    attendee_email: str | None = None,
    attendee_name: str | None = None,
    timezone: str = "America/Argentina/Buenos_Aires",
    require_guest: bool = False,
    require_meet: bool = True,
) -> dict[str, Any]:
    """
    Evento en calendario del usuario M365. Devuelve claves compatibles con Google:
    event_id, html_link, meet_link.
    """
    access, row = get_valid_microsoft_mail_connection(
        db, company_id=company_id, user_id=seller_user_id
    )
    tz_name = (timezone or "America/Argentina/Buenos_Aires").strip()
    start_local = to_campaign_local(start_at, tz_name)
    end_local = start_local + timedelta(minutes=max(15, min(int(duration_minutes), 240)))

    guest = _norm_guest_email(attendee_email)
    if require_guest and not guest:
        raise RuntimeError(
            "Calendar requiere el mail del prospecto en Invitados; no se recibió attendee_email."
        )

    attendees: list[dict[str, Any]] = []
    if guest:
        att: dict[str, Any] = {
            "emailAddress": {"address": guest},
            "type": "required",
        }
        name = (attendee_name or "").strip()
        if name:
            att["emailAddress"]["name"] = name[:80]
        attendees.append(att)
    host = _norm_guest_email(row.external_email)
    if host and host != guest:
        attendees.append(
            {
                "emailAddress": {"address": host},
                "type": "required",
            }
        )

    body: dict[str, Any] = {
        "subject": (title or "Reunión comercial").strip()[:255],
        "body": {
            "contentType": "Text",
            "content": (description or "Coordinada desde conversación Nexus.").strip()[:4000],
        },
        "start": {
            "dateTime": format_google_local_datetime(start_local),
            "timeZone": tz_name,
        },
        "end": {
            "dateTime": format_google_local_datetime(end_local),
            "timeZone": tz_name,
        },
    }
    if attendees:
        body["attendees"] = attendees
    if require_meet:
        body["isOnlineMeeting"] = True
        body["onlineMeetingProvider"] = "teamsForBusiness"

    headers = {"Authorization": f"Bearer {access}", "Content-Type": "application/json"}

    def _post_event(payload: dict[str, Any]) -> httpx.Response:
        with httpx.Client(timeout=45.0) as client:
            res = client.post(GRAPH_EVENTS, headers=headers, json=payload)
            if res.status_code == 401:
                nonlocal access
                access, _ = get_valid_microsoft_mail_connection(
                    db, company_id=company_id, user_id=seller_user_id
                )
                headers["Authorization"] = f"Bearer {access}"
                res = client.post(GRAPH_EVENTS, headers=headers, json=payload)
            return res

    res = _post_event(body)
    if res.status_code >= 400 and require_meet and body.get("isOnlineMeeting"):
        logger.warning(
            "microsoft_calendar_teams_failed status=%s retry_without_meet seller=%s",
            res.status_code,
            seller_user_id,
        )
        body_plain = {k: v for k, v in body.items() if k not in ("isOnlineMeeting", "onlineMeetingProvider")}
        res = _post_event(body_plain)
    res.raise_for_status()
    data = res.json()

    event_id = (data.get("id") or "").strip() or None
    html_link = (data.get("webLink") or "").strip() or None
    meet_link = None
    om = data.get("onlineMeeting") if isinstance(data.get("onlineMeeting"), dict) else {}
    meet_link = (om.get("joinUrl") or "").strip() or None
    if not meet_link:
        meet_link = html_link

    if not event_id:
        raise RuntimeError("Microsoft Graph no devolvió id de evento.")

    logger.info(
        "microsoft_calendar_event_created seller_user_id=%s event_id=%s guest=%s",
        seller_user_id,
        event_id[:24],
        bool(guest),
    )
    return {
        "event_id": event_id,
        "html_link": html_link,
        "meet_link": meet_link,
        "start": start_local.isoformat(),
        "end": end_local.isoformat(),
    }


def fetch_microsoft_calendar_event(
    db: Session,
    *,
    company_id: int,
    seller_user_id: int,
    event_id: str,
) -> dict[str, Any] | None:
    eid = (event_id or "").strip()
    if not eid:
        return None
    access, _ = get_valid_microsoft_mail_connection(
        db, company_id=company_id, user_id=seller_user_id
    )
    headers = {"Authorization": f"Bearer {access}"}
    with httpx.Client(timeout=30.0) as client:
        res = client.get(_event_url(eid), headers=headers)
        if res.status_code == 401:
            access, _ = get_valid_microsoft_mail_connection(
                db, company_id=company_id, user_id=seller_user_id
            )
            headers["Authorization"] = f"Bearer {access}"
            res = client.get(_event_url(eid), headers=headers)
        if res.status_code == 404:
            return None
        res.raise_for_status()
        data = res.json()
    return data if isinstance(data, dict) else None


def delete_microsoft_calendar_event(
    db: Session,
    *,
    company_id: int,
    seller_user_id: int,
    event_id: str,
) -> bool:
    eid = (event_id or "").strip()
    if not eid:
        return False
    access, _ = get_valid_microsoft_mail_connection(
        db, company_id=company_id, user_id=seller_user_id
    )
    headers = {"Authorization": f"Bearer {access}"}
    with httpx.Client(timeout=30.0) as client:
        res = client.delete(_event_url(eid), headers=headers)
        if res.status_code in (204, 404):
            return True
        if res.status_code == 401:
            access, _ = get_valid_microsoft_mail_connection(
                db, company_id=company_id, user_id=seller_user_id
            )
            headers["Authorization"] = f"Bearer {access}"
            res = client.delete(_event_url(eid), headers=headers)
            return res.status_code in (204, 404)
        logger.warning(
            "microsoft_calendar_delete_failed status=%s event_id=%s",
            res.status_code,
            eid[:24],
        )
    return False