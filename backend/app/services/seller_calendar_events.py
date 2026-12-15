"""Crear/borrar eventos de reunión: Google primero, Outlook si no hay Google."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.services.gmail_drafts import get_valid_google_calendar_connection
from app.services.microsoft_mail_connection import user_has_microsoft_mail_connection


def create_seller_calendar_event(
    db: Session,
    *,
    company_id: int,
    seller_user_id: int,
    title: str,
    description: str | None,
    start_at: datetime,
    duration_minutes: int = 30,
    attendee_email: str | None = None,
    attendee_name: str | None = None,
    timezone: str = "America/Argentina/Buenos_Aires",
    require_guest: bool = False,
    require_meet: bool = True,
) -> dict[str, Any]:
    """Misma forma de respuesta que google_calendar_create.create_calendar_event."""
    from app.services.seller_calendar_provider import resolve_seller_calendar_provider

    provider = resolve_seller_calendar_provider(
        db, company_id=int(company_id), seller_user_id=int(seller_user_id)
    )
    if provider == "microsoft":
        from app.services.microsoft_calendar_create import create_microsoft_calendar_event

        return create_microsoft_calendar_event(
            db,
            company_id=company_id,
            seller_user_id=seller_user_id,
            title=title,
            description=description,
            start_at=start_at,
            duration_minutes=duration_minutes,
            attendee_email=attendee_email,
            attendee_name=attendee_name,
            timezone=timezone,
            require_guest=require_guest,
            require_meet=require_meet,
        )
    get_valid_google_calendar_connection(db, company_id=company_id, user_id=seller_user_id)
    from app.services.google_calendar_create import create_calendar_event

    return create_calendar_event(
        db,
        company_id=company_id,
        seller_user_id=seller_user_id,
        title=title,
        description=description,
        start_at=start_at,
        duration_minutes=duration_minutes,
        attendee_email=attendee_email,
        attendee_name=attendee_name,
        timezone=timezone,
        require_guest=require_guest,
        require_meet=require_meet,
    )


def delete_seller_calendar_event(
    db: Session,
    *,
    company_id: int,
    seller_user_id: int,
    event_id: str,
) -> None:
    if not (event_id or "").strip():
        return
    try:
        get_valid_google_calendar_connection(db, company_id=company_id, user_id=seller_user_id)
        from app.services.google_calendar_create import delete_calendar_event

        delete_calendar_event(
            db,
            company_id=company_id,
            seller_user_id=seller_user_id,
            event_id=event_id,
        )
        return
    except Exception:
        pass
    if user_has_microsoft_mail_connection(db, company_id=company_id, user_id=seller_user_id):
        from app.services.microsoft_calendar_create import delete_microsoft_calendar_event

        delete_microsoft_calendar_event(
            db,
            company_id=company_id,
            seller_user_id=seller_user_id,
            event_id=event_id,
        )


def verify_seller_calendar_event(
    db: Session,
    *,
    company_id: int,
    seller_user_id: int,
    event_id: str,
    attendee_email: str | None = None,
) -> bool:
    """GET al proveedor (Google u Outlook): el evento existe y, si aplica, tiene invitado."""
    eid = (event_id or "").strip()
    if len(eid) < 12:
        return False
    guest = (attendee_email or "").strip().lower()
    try:
        get_valid_google_calendar_connection(db, company_id=company_id, user_id=seller_user_id)
        from app.services.gmail_drafts import get_valid_google_calendar_connection as _g
        from app.services.google_calendar_create import _event_url as google_event_url

        access, _row = _g(db, company_id=company_id, user_id=seller_user_id)
        import httpx

        with httpx.Client(timeout=30.0) as client:
            res = client.get(
                google_event_url(eid),
                headers={"Authorization": f"Bearer {access}"},
                params={"fields": "id,attendees"},
            )
        if res.status_code == 404:
            return False
        res.raise_for_status()
        data = res.json()
        if guest:
            attendees = data.get("attendees") or []
            for att in attendees:
                if not isinstance(att, dict):
                    continue
                em = ((att.get("email") or att.get("emailAddress") or "") or "").strip().lower()
                if em == guest:
                    return True
            return False
        return bool(data.get("id"))
    except Exception:
        pass
    if not user_has_microsoft_mail_connection(db, company_id=company_id, user_id=seller_user_id):
        return False
    from app.services.microsoft_calendar_create import fetch_microsoft_calendar_event

    data = fetch_microsoft_calendar_event(
        db, company_id=company_id, seller_user_id=seller_user_id, event_id=eid
    )
    if not data:
        return False
    if guest:
        for att in data.get("attendees") or []:
            if not isinstance(att, dict):
                continue
            em = (
                ((att.get("emailAddress") or {}).get("address") or "")
            ).strip().lower()
            if em == guest:
                return True
        return False
    return bool(data.get("id"))