"""Elegir Google vs Outlook Calendar para free/busy y create event."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.services.gmail_drafts import get_valid_google_calendar_connection
from app.services.microsoft_mail_connection import (
    get_valid_microsoft_mail_connection,
    user_has_microsoft_mail_connection,
)


def resolve_seller_calendar_provider(
    db: Session, *, company_id: int, seller_user_id: int
) -> str:
    """microsoft | google — si hay ambos, priorizar M365 cuando el mail es Outlook personal."""
    has_ms = user_has_microsoft_mail_connection(
        db, company_id=int(company_id), user_id=int(seller_user_id)
    )
    has_go = False
    try:
        get_valid_google_calendar_connection(
            db, company_id=int(company_id), user_id=int(seller_user_id)
        )
        has_go = True
    except Exception:
        has_go = False
    if has_ms and not has_go:
        return "microsoft"
    if has_go and not has_ms:
        return "google"
    if has_ms and has_go:
        try:
            _, row = get_valid_microsoft_mail_connection(
                db, company_id=int(company_id), user_id=int(seller_user_id)
            )
            em = (row.external_email or "").lower()
            if any(x in em for x in ("@outlook.", "@hotmail.", "@live.", "@msn.")):
                return "microsoft"
        except Exception:
            pass
        return "google"
    return "google"