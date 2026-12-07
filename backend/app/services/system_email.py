"""Email transaccional de Nexus (SMTP o Gmail Ops). Olvidé contraseña, etc."""

from __future__ import annotations

import logging
import os
import smtplib
from email.message import EmailMessage
from typing import TYPE_CHECKING, Any

from sqlalchemy import func, select

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


def smtp_configured() -> bool:
    host = (os.getenv("NEXUS_SMTP_HOST") or "").strip()
    user = (os.getenv("NEXUS_SMTP_USER") or "").strip()
    password = (os.getenv("NEXUS_SMTP_PASSWORD") or "").strip()
    return bool(host and user and password)


def _from_header() -> str:
    raw = (os.getenv("NEXUS_SMTP_FROM") or "").strip()
    if raw:
        return raw
    user = (os.getenv("NEXUS_SMTP_USER") or "").strip()
    return f"Nexus Sales <{user}>" if user else "Nexus Sales <noreply@localhost>"


def _ops_email_candidates() -> list[str]:
    raw = (os.getenv("NEXUS_SUPPORT_OPS_EMAILS") or "").strip()
    out: list[str] = []
    for part in raw.split(","):
        em = part.strip().lower()
        if em and "@" in em and em not in out:
            out.append(em)
    # Remitente explícito opcional (solo email, no user id).
    forced = (os.getenv("NEXUS_SYSTEM_EMAIL_FROM") or "").strip().lower()
    if forced and "@" in forced and forced not in out:
        out.insert(0, forced)
    return out


def resolve_system_gmail_sender(db: Session) -> tuple[int, int, str] | None:
    """(company_id, user_id, from_addr) de un Ops con Gmail conectado."""
    from app.models.connected_account import ConnectedAccount
    from app.models.enums import IntegrationProvider
    from app.models.user import User

    def _usable(row: ConnectedAccount | None, user: User) -> tuple[int, int, str] | None:
        if row is None:
            return None
        if not (row.refresh_token_encrypted or row.access_token_encrypted):
            return None
        from_addr = (row.external_email or user.email or "").strip()
        if not from_addr:
            return None
        return int(user.company_id), int(user.id), from_addr

    def _gmail_row(company_id: int, user_id: int) -> ConnectedAccount | None:
        return db.scalars(
            select(ConnectedAccount).where(
                ConnectedAccount.company_id == int(company_id),
                ConnectedAccount.user_id == int(user_id),
                ConnectedAccount.provider == IntegrationProvider.gmail.value,
            )
        ).first()

    uid_raw = (os.getenv("NEXUS_SYSTEM_EMAIL_USER_ID") or "").strip()
    if uid_raw.isdigit():
        user = db.get(User, int(uid_raw))
        if user is not None and user.is_active:
            hit = _usable(_gmail_row(int(user.company_id), int(user.id)), user)
            if hit is not None:
                return hit

    for email in _ops_email_candidates():
        user = db.scalars(select(User).where(func.lower(User.email) == email)).first()
        if user is None or not user.is_active:
            continue
        hit = _usable(_gmail_row(int(user.company_id), int(user.id)), user)
        if hit is not None:
            return hit
    return None


def _send_via_smtp(*, to: str, subject: str, text_body: str) -> bool:
    if not smtp_configured():
        return False
    host = (os.getenv("NEXUS_SMTP_HOST") or "").strip()
    port = int((os.getenv("NEXUS_SMTP_PORT") or "587").strip() or "587")
    user = (os.getenv("NEXUS_SMTP_USER") or "").strip()
    password = (os.getenv("NEXUS_SMTP_PASSWORD") or "").strip()
    use_tls = (os.getenv("NEXUS_SMTP_TLS") or "1").strip().lower() in ("1", "true", "yes", "on")

    msg = EmailMessage()
    msg["From"] = _from_header()
    msg["To"] = to.strip()
    msg["Subject"] = subject
    msg.set_content(text_body)

    try:
        with smtplib.SMTP(host, port, timeout=20) as smtp:
            smtp.ehlo()
            if use_tls:
                smtp.starttls()
                smtp.ehlo()
            smtp.login(user, password)
            smtp.send_message(msg)
        logger.info("[system-email] SMTP enviado a %s (%s)", to, subject)
        return True
    except Exception:
        logger.exception("[system-email] SMTP fallo enviando a %s", to)
        return False


def _send_via_ops_gmail(
    db: Session,
    *,
    to: str,
    subject: str,
    text_body: str,
) -> bool:
    sender = resolve_system_gmail_sender(db)
    if sender is None:
        logger.warning("[system-email] sin Gmail Ops conectado para enviar a %s", to)
        return False
    company_id, user_id, from_addr = sender
    try:
        from app.services.gmail_send import send_email_for_user

        send_email_for_user(
            db,
            company_id=company_id,
            user_id=user_id,
            from_addr=from_addr,
            to_addr=to.strip(),
            subject=subject,
            body=text_body,
        )
        logger.info(
            "[system-email] Gmail Ops enviado a %s (%s) via user=%s",
            to,
            subject,
            user_id,
        )
        return True
    except Exception:
        logger.exception("[system-email] Gmail Ops fallo enviando a %s", to)
        return False


def send_system_email(
    *,
    to: str,
    subject: str,
    text_body: str,
    db: Session | None = None,
) -> bool:
    """Envía un mail plano. SMTP primero; si no hay, Gmail del Ops con OAuth."""
    if _send_via_smtp(to=to, subject=subject, text_body=text_body):
        return True
    if db is not None:
        return _send_via_ops_gmail(db, to=to, subject=subject, text_body=text_body)
    logger.warning("[system-email] SMTP no configurado; no se envió a %s (%s)", to, subject)
    return False


def send_password_reset_code(
    *,
    to: str,
    code: str,
    name: str | None = None,
    db: Any | None = None,
) -> bool:
    greeting = (name or "").strip() or "Hola"
    body = (
        f"{greeting},\n\n"
        f"Tu código para cambiar la contraseña de Nexus Sales es:\n\n"
        f"    {code}\n\n"
        f"Vence en 15 minutos. Si no pediste este cambio, ignorá este mail.\n\n"
        f"— Nexus Sales\n"
    )
    return send_system_email(
        to=to,
        subject="Código para cambiar tu contraseña — Nexus Sales",
        text_body=body,
        db=db,
    )
