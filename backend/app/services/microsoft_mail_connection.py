"""Conexión Outlook / Microsoft Graph para envío de mail (delegado)."""

from __future__ import annotations

import logging

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.connected_account import ConnectedAccount
from app.models.enums import IntegrationProvider, IntegrationStatus
from app.services import microsoft_oauth
from app.services.oauth_tokens import decrypt_secret, encrypt_secret

logger = logging.getLogger(__name__)

GRAPH_ME_URL = "https://graph.microsoft.com/v1.0/me"


def _get_mail_row(db: Session, company_id: int, user_id: int) -> ConnectedAccount | None:
    return db.scalars(
        select(ConnectedAccount).where(
            ConnectedAccount.company_id == company_id,
            ConnectedAccount.user_id == user_id,
            ConnectedAccount.provider == IntegrationProvider.microsoft_mail.value,
        )
    ).first()


def _row_usable(row: ConnectedAccount | None) -> bool:
    if row is None:
        return False
    return bool(row.refresh_token_encrypted or row.access_token_encrypted)


def user_has_microsoft_mail_connection(db: Session, *, company_id: int, user_id: int) -> bool:
    try:
        get_valid_microsoft_mail_connection(db, company_id=company_id, user_id=user_id)
        return True
    except (ValueError, RuntimeError):
        return False


def _probe_graph_token(access: str) -> bool:
    token = (access or "").strip()
    if not token:
        return False
    try:
        with httpx.Client(timeout=20.0) as client:
            res = client.get(
                GRAPH_ME_URL,
                headers={"Authorization": f"Bearer {token}"},
                params={"$select": "id"},
            )
            return res.status_code == 200
    except Exception:  # noqa: BLE001
        return False


def _persist_token_pair(
    db: Session,
    *,
    company_id: int,
    user_id: int,
    row: ConnectedAccount,
    access_token: str,
    refresh_token: str | None = None,
) -> None:
    row.access_token_encrypted = encrypt_secret(access_token)
    if refresh_token:
        row.refresh_token_encrypted = encrypt_secret(refresh_token)
    row.status = IntegrationStatus.connected.value
    cal = db.scalars(
        select(ConnectedAccount).where(
            ConnectedAccount.company_id == company_id,
            ConnectedAccount.user_id == user_id,
            ConnectedAccount.provider == IntegrationProvider.microsoft_calendar.value,
        )
    ).first()
    if cal is not None:
        cal.access_token_encrypted = row.access_token_encrypted
        if row.refresh_token_encrypted:
            cal.refresh_token_encrypted = row.refresh_token_encrypted
        cal.status = IntegrationStatus.connected.value
    db.commit()


def _refresh_microsoft_tokens(
    db: Session,
    *,
    company_id: int,
    user_id: int,
    row: ConnectedAccount,
) -> str:
    refresh_plain = (
        decrypt_secret(row.refresh_token_encrypted) if row.refresh_token_encrypted else None
    )
    if not refresh_plain:
        row.status = IntegrationStatus.error.value
        db.commit()
        raise ValueError(
            "No hay refresh token de Microsoft. Reconectá Microsoft 365 en Integraciones.",
        )
    try:
        payload = microsoft_oauth.refresh_access_token(refresh_plain)
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "microsoft oauth refresh failed company=%s user=%s: %s",
            company_id,
            user_id,
            exc,
        )
        row.status = IntegrationStatus.error.value
        db.commit()
        raise ValueError(
            "Microsoft 365 rechazó renovar la sesión. Desconectá y volvé a conectar en Integraciones."
        ) from exc
    new_access = payload.get("access_token")
    if not isinstance(new_access, str) or not new_access.strip():
        raise RuntimeError("Microsoft OAuth refresh no devolvió access_token.")
    new_refresh = payload.get("refresh_token")
    ref_out = new_refresh if isinstance(new_refresh, str) and new_refresh.strip() else None
    _persist_token_pair(
        db,
        company_id=company_id,
        user_id=user_id,
        row=row,
        access_token=new_access,
        refresh_token=ref_out,
    )
    return new_access


def get_valid_microsoft_mail_connection(
    db: Session,
    *,
    company_id: int,
    user_id: int,
    force_refresh: bool = False,
) -> tuple[str, ConnectedAccount]:
    """Access token vigente + fila microsoft_mail (renueva si venció)."""
    row = _get_mail_row(db, company_id, user_id)
    if not _row_usable(row):
        raise ValueError(
            "Microsoft 365 (Outlook) no está conectado. Conectalo en Integraciones.",
        )
    assert row is not None

    access = None if force_refresh else decrypt_secret(row.access_token_encrypted)
    if access and _probe_graph_token(access):
        return access, row

    return _refresh_microsoft_tokens(db, company_id=company_id, user_id=user_id, row=row), row


def mark_microsoft_mail_reconnect_required(
    db: Session,
    *,
    company_id: int,
    user_id: int,
) -> None:
    for prov in (IntegrationProvider.microsoft_mail, IntegrationProvider.microsoft_calendar):
        row = db.scalars(
            select(ConnectedAccount).where(
                ConnectedAccount.company_id == company_id,
                ConnectedAccount.user_id == user_id,
                ConnectedAccount.provider == prov.value,
            )
        ).first()
        if row is not None:
            row.status = IntegrationStatus.error.value
    db.commit()