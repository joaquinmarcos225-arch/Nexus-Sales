"""Verificación en vivo de Outlook + Microsoft Calendar (Graph API)."""

from __future__ import annotations

import logging
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.connected_account import ConnectedAccount
from app.models.enums import IntegrationProvider, IntegrationStatus
from app.services import microsoft_oauth
from app.services.oauth_tokens import decrypt_secret, encrypt_secret

logger = logging.getLogger(__name__)

GRAPH_ME_URL = "https://graph.microsoft.com/v1.0/me"
GRAPH_CALENDAR_URL = "https://graph.microsoft.com/v1.0/me/calendar"

STATUS_NOT_CONNECTED = "not_connected"
STATUS_FUNCTIONAL = "functional"
STATUS_RECONNECT_REQUIRED = "reconnect_required"
STATUS_ERROR = "error"


def _get_row(
    db: Session, company_id: int, user_id: int, provider: IntegrationProvider
) -> ConnectedAccount | None:
    return db.scalars(
        select(ConnectedAccount).where(
            ConnectedAccount.company_id == company_id,
            ConnectedAccount.user_id == user_id,
            ConnectedAccount.provider == provider.value,
        )
    ).first()


def _has_tokens(row: ConnectedAccount | None) -> bool:
    if row is None:
        return False
    return bool(row.refresh_token_encrypted or row.access_token_encrypted)


def _row_snapshot(row: ConnectedAccount | None) -> dict[str, Any]:
    if row is None:
        return {
            "connected": False,
            "status": IntegrationStatus.not_connected.value,
            "external_email": None,
            "connected_at": None,
            "updated_at": None,
            "has_refresh_token": False,
        }
    try:
        st = IntegrationStatus(row.status)
    except ValueError:
        st = IntegrationStatus.error
    recoverable = _has_tokens(row)
    return {
        "connected": st == IntegrationStatus.connected or recoverable,
        "status": (
            IntegrationStatus.connected.value
            if recoverable and st != IntegrationStatus.connected
            else st.value
        ),
        "external_email": row.external_email,
        "connected_at": row.connected_at,
        "updated_at": row.updated_at,
        "has_refresh_token": bool(row.refresh_token_encrypted),
    }


def _base_payload(row: ConnectedAccount | None) -> dict[str, Any]:
    snap = _row_snapshot(row)
    return {
        **snap,
        "effective_status": STATUS_NOT_CONNECTED,
        "requires_reconnect": False,
        "api_reachable": False,
        "api_error": None,
        "http_status": None,
        "scopes_granted": list(microsoft_oauth.DEFAULT_SCOPES),
        "verification_summary": None,
    }


def _heal_rows_connected(db: Session, company_id: int, user_id: int) -> None:
    for prov in (IntegrationProvider.microsoft_mail, IntegrationProvider.microsoft_calendar):
        row = _get_row(db, company_id, user_id, prov)
        if row is not None and _has_tokens(row):
            row.status = IntegrationStatus.connected.value


def _resolve_access_token(db: Session, company_id: int, user_id: int) -> str | None:
    row = _get_row(db, company_id, user_id, IntegrationProvider.microsoft_mail)
    if row is None:
        row = _get_row(db, company_id, user_id, IntegrationProvider.microsoft_calendar)
    if row is None:
        return None
    access = None
    try:
        access = decrypt_secret(row.access_token_encrypted)
    except Exception:
        access = None
    refresh = None
    try:
        refresh = decrypt_secret(row.refresh_token_encrypted)
    except Exception:
        refresh = None
    if access:
        return access
    if not refresh:
        return None
    try:
        payload = microsoft_oauth.refresh_access_token(refresh)
    except Exception as exc:
        logger.warning(
            "microsoft token refresh failed company_id=%s user_id=%s: %s",
            company_id,
            user_id,
            exc,
        )
        return None
    new_access = payload.get("access_token")
    if not isinstance(new_access, str) or not new_access.strip():
        return None
    new_refresh = payload.get("refresh_token")
    enc = encrypt_secret(new_access)
    for prov in (IntegrationProvider.microsoft_mail, IntegrationProvider.microsoft_calendar):
        r = _get_row(db, company_id, user_id, prov)
        if r is None:
            continue
        r.access_token_encrypted = enc
        r.status = IntegrationStatus.connected.value
        if isinstance(new_refresh, str) and new_refresh.strip():
            r.refresh_token_encrypted = encrypt_secret(new_refresh)
    db.commit()
    return new_access


def verify_microsoft_integrations(
    db: Session,
    *,
    company_id: int,
    user_id: int,
    deep: bool = True,
) -> dict[str, Any]:
    del deep  # mail + calendar light check por ahora
    mail_row = _get_row(db, company_id, user_id, IntegrationProvider.microsoft_mail)
    cal_row = _get_row(db, company_id, user_id, IntegrationProvider.microsoft_calendar)
    mail_out = _base_payload(mail_row)
    cal_out = {
        **_base_payload(cal_row),
        "can_read_availability": False,
        "can_create_events": False,
        "create_event_verified": False,
    }

    if not _has_tokens(mail_row) and not _has_tokens(cal_row):
        return {
            "oauth_configured": microsoft_oauth.oauth_is_configured(),
            "microsoft_mail": mail_out,
            "microsoft_calendar": cal_out,
        }

    token = _resolve_access_token(db, company_id, user_id)
    if not token:
        for out in (mail_out, cal_out):
            out["requires_reconnect"] = True
            out["effective_status"] = STATUS_RECONNECT_REQUIRED
        return {
            "oauth_configured": microsoft_oauth.oauth_is_configured(),
            "microsoft_mail": mail_out,
            "microsoft_calendar": cal_out,
        }

    headers = {"Authorization": f"Bearer {token}"}
    http_status: int | None = None
    api_error: str | None = None
    email: str | None = None
    mail_ok = False
    cal_ok = False
    try:
        with httpx.Client(timeout=25.0) as client:
            me = client.get(
                GRAPH_ME_URL,
                headers=headers,
                params={"$select": "mail,userPrincipalName"},
            )
            http_status = me.status_code
            if me.status_code == 200:
                mail_ok = True
                body = me.json()
                email = (body.get("mail") or body.get("userPrincipalName") or "").strip() or None
            else:
                api_error = me.text[:300]
            if mail_ok:
                cal = client.get(GRAPH_CALENDAR_URL, headers=headers)
                if cal.status_code == 200:
                    cal_ok = True
                    cal_out["can_read_availability"] = True
                    cal_out["can_create_events"] = True
                elif not api_error:
                    api_error = cal.text[:300]
                    http_status = cal.status_code
    except Exception as exc:
        api_error = str(exc)

    for out in (mail_out, cal_out):
        out["api_reachable"] = mail_ok
        out["http_status"] = http_status
        out["api_error"] = api_error
        if email:
            out["external_email"] = email
        if mail_ok:
            out["effective_status"] = STATUS_FUNCTIONAL
            out["requires_reconnect"] = False
        elif http_status == 401:
            out["effective_status"] = STATUS_RECONNECT_REQUIRED
            out["requires_reconnect"] = True
        else:
            out["effective_status"] = STATUS_ERROR
            out["requires_reconnect"] = True

    if cal_ok:
        cal_out["api_reachable"] = True
        cal_out["effective_status"] = STATUS_FUNCTIONAL
        cal_out["requires_reconnect"] = False
        cal_out["verification_summary"] = "Calendar accesible vía Graph."
    elif mail_ok:
        cal_out["api_reachable"] = False
        cal_out["effective_status"] = STATUS_ERROR

    _heal_rows_connected(db, company_id, user_id)
    if email:
        for prov in (IntegrationProvider.microsoft_mail, IntegrationProvider.microsoft_calendar):
            row = _get_row(db, company_id, user_id, prov)
            if row is not None:
                row.external_email = email
    try:
        db.commit()
    except Exception:
        db.rollback()

    mail_out["verification_summary"] = (
        "Outlook accesible vía Graph." if mail_ok else mail_out.get("api_error")
    )
    return {
        "oauth_configured": microsoft_oauth.oauth_is_configured(),
        "microsoft_mail": mail_out,
        "microsoft_calendar": cal_out,
    }