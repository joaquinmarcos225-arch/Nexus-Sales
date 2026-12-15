"""Intervalos ocupados: Google Calendar (default) u Outlook si no hay Google."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.services.gmail_drafts import get_valid_google_calendar_connection
from app.services.google_calendar_availability import fetch_busy_intervals as fetch_google_busy
from app.services.microsoft_mail_connection import user_has_microsoft_mail_connection


def fetch_busy_intervals(
    db: Session,
    *,
    company_id: int,
    seller_user_id: int,
    time_min: datetime,
    time_max: datetime,
) -> list[tuple[datetime, datetime]]:
    from app.services.seller_calendar_provider import resolve_seller_calendar_provider

    provider = resolve_seller_calendar_provider(
        db, company_id=int(company_id), seller_user_id=int(seller_user_id)
    )
    if provider == "microsoft":
        from app.services.microsoft_calendar_availability import fetch_microsoft_busy_intervals

        return fetch_microsoft_busy_intervals(
            db,
            company_id=company_id,
            seller_user_id=seller_user_id,
            time_min=time_min,
            time_max=time_max,
        )
    return fetch_google_busy(
        db,
        company_id=company_id,
        seller_user_id=seller_user_id,
        time_min=time_min,
        time_max=time_max,
    )