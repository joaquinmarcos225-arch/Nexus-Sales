"""Huecos de agenda: Google Calendar (default) u Outlook si no hay Google."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.services.gmail_drafts import get_valid_google_calendar_connection
from app.services.google_calendar_availability import find_available_slots as find_google_slots
from app.services.microsoft_mail_connection import user_has_microsoft_mail_connection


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
    from app.services.seller_calendar_provider import resolve_seller_calendar_provider

    provider = resolve_seller_calendar_provider(
        db, company_id=int(company_id), seller_user_id=int(seller_user_id)
    )
    if provider == "microsoft":
        from app.services.microsoft_calendar_availability import find_microsoft_available_slots

        return find_microsoft_available_slots(
            db,
            company_id=company_id,
            seller_user_id=seller_user_id,
            around=around,
            duration_minutes=duration_minutes,
            count=count,
            timezone=timezone,
            available_hours=available_hours,
            same_day_only=same_day_only,
        )
    get_valid_google_calendar_connection(db, company_id=company_id, user_id=seller_user_id)
    return find_google_slots(
        db,
        company_id=company_id,
        seller_user_id=seller_user_id,
        around=around,
        duration_minutes=duration_minutes,
        count=count,
        timezone=timezone,
        available_hours=available_hours,
        same_day_only=same_day_only,
    )