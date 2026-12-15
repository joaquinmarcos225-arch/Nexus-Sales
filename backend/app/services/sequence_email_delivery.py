"""Enruta toques de email de secuencia: Gmail (default) u Outlook si no hay Google."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.models.campaign import Campaign
from app.models.prospect import Prospect
from app.models.user import User
from app.services.gmail_drafts import get_valid_gmail_connection
from app.services.microsoft_mail_connection import user_has_microsoft_mail_connection
from app.services.sequence_touch_gmail import deliver_sequence_email_touch_via_gmail
from app.services.sequence_touch_microsoft import deliver_sequence_email_touch_via_microsoft


def _mail_candidate_user_ids(user: User, campaign: Campaign) -> list[int]:
    seller_id = int(campaign.seller_id or 0)
    out: list[int] = []
    for uid in (int(user.id), seller_id):
        if uid > 0 and uid not in out:
            out.append(uid)
    return out


def _prefer_gmail_for_sequence_mail(
    db: Session,
    *,
    company_id: int,
    candidate_user_ids: list[int],
) -> bool:
    """True si algún candidato tiene Gmail usable (comportamiento histórico Nexus)."""
    for uid in candidate_user_ids:
        try:
            get_valid_gmail_connection(db, company_id=company_id, user_id=uid)
            return True
        except Exception:
            continue
    return False


def _has_microsoft_for_sequence_mail(
    db: Session,
    *,
    company_id: int,
    candidate_user_ids: list[int],
) -> bool:
    for uid in candidate_user_ids:
        if user_has_microsoft_mail_connection(db, company_id=company_id, user_id=uid):
            return True
    return False


def deliver_sequence_email_touch(
    db: Session,
    *,
    user: User,
    campaign: Campaign,
    prospect: Prospect,
    day: int,
    subject: str,
    body: str,
) -> dict[str, Any]:
    """
    Gmail si está conectado (sin cambios para usuarios Google).
    Outlook solo si no hay Gmail usable en vendedor/actor (caso F1 / M365).
    """
    cid = int(campaign.company_id)
    candidates = _mail_candidate_user_ids(user, campaign)
    if _prefer_gmail_for_sequence_mail(db, company_id=cid, candidate_user_ids=candidates):
        return deliver_sequence_email_touch_via_gmail(
            db,
            user=user,
            campaign=campaign,
            prospect=prospect,
            day=day,
            subject=subject,
            body=body,
        )
    if _has_microsoft_for_sequence_mail(db, company_id=cid, candidate_user_ids=candidates):
        return deliver_sequence_email_touch_via_microsoft(
            db,
            user=user,
            campaign=campaign,
            prospect=prospect,
            day=day,
            subject=subject,
            body=body,
        )
    return deliver_sequence_email_touch_via_gmail(
        db,
        user=user,
        campaign=campaign,
        prospect=prospect,
        day=day,
        subject=subject,
        body=body,
    )