"""Envío de email vía Microsoft Graph (Outlook)."""

from __future__ import annotations

import logging
import os
import urllib.parse
from typing import Any

import httpx
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.services.microsoft_mail_connection import (
    get_valid_microsoft_mail_connection,
    mark_microsoft_mail_reconnect_required,
)

GRAPH_SEND_MAIL = "https://graph.microsoft.com/v1.0/me/sendMail"
GRAPH_MESSAGES = "https://graph.microsoft.com/v1.0/me/messages"

logger = logging.getLogger(__name__)


def _ms_graph_html_thread_reply_enabled() -> bool:
    """Kill-switch en Railway: NEXUS_MS_GRAPH_REPLY_HTML=0 → /reply plano (rollback sin redeploy)."""
    raw = (os.getenv("NEXUS_MS_GRAPH_REPLY_HTML") or "1").strip().lower()
    return raw not in ("0", "false", "no", "off")


def _headers(access: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {access}", "Content-Type": "application/json"}


def _message_path(message_id: str) -> str:
    mid = (message_id or "").strip()
    if not mid:
        raise ValueError("message_id_required")
    return f"{GRAPH_MESSAGES}/{urllib.parse.quote(mid, safe='')}"


def _graph_message_payload(
    *,
    to_addr: str,
    subject: str,
    body: str,
    is_html: bool = False,
) -> dict[str, Any]:
    from app.services.outbound_text_normalize import email_plain_to_graph_html

    content = body or ""
    if is_html or "\n" in content:
        content_type = "HTML"
        content = email_plain_to_graph_html(content) if not is_html else content
    else:
        content_type = "Text"
    return {
        "subject": subject,
        "body": {"contentType": content_type, "content": content},
        "toRecipients": [{"emailAddress": {"address": to_addr}}],
    }


def _with_token_refresh(
    db: Session,
    *,
    company_id: int,
    user_id: int,
    do_post,
) -> httpx.Response:
    access, row = get_valid_microsoft_mail_connection(db, company_id=company_id, user_id=user_id)
    with httpx.Client(timeout=45.0) as client:
        res = do_post(client, access)
        if res.status_code in (401, 403):
            access, row = get_valid_microsoft_mail_connection(
                db, company_id=company_id, user_id=user_id, force_refresh=True
            )
            res = do_post(client, access)
        if res.status_code in (401, 403):
            mark_microsoft_mail_reconnect_required(db, company_id=company_id, user_id=user_id)
            raise HTTPException(
                status_code=401,
                detail=(
                    "Microsoft rechazó el envío (sesión vencida o falta permiso Mail.Send). "
                    "En Integraciones: desconectá Microsoft 365 y conectalo de nuevo aceptando todos los permisos."
                ),
            )
        res.raise_for_status()
    return res


def _graph_reply_message_patch(body: str, *, to_addr: str | None = None) -> dict[str, Any]:
    from app.services.outbound_text_normalize import email_plain_to_graph_html

    raw = body or ""
    msg_patch: dict[str, Any] = {
        "body": {
            "contentType": "HTML" if "\n" in raw else "Text",
            "content": email_plain_to_graph_html(raw) if "\n" in raw else raw,
        },
    }
    if to_addr and "@" in to_addr:
        msg_patch["toRecipients"] = [{"emailAddress": {"address": to_addr.strip()}}]
    return msg_patch


def send_reply_in_thread_for_user(
    db: Session,
    *,
    company_id: int,
    user_id: int,
    inbound_message_id: str,
    body: str,
    to_addr: str | None = None,
) -> dict[str, Any]:
    """
    Responde en el mismo hilo Graph.
    Usa createReply + send con cuerpo HTML: el endpoint /reply solo acepta `comment`
    en texto plano y Outlook colapsa todo en un párrafo.
    """
    if not _ms_graph_html_thread_reply_enabled():
        from app.services.outbound_text_normalize import outlook_reply_comment_from_plain

        path = _message_path(inbound_message_id)
        payload: dict[str, Any] = {"comment": outlook_reply_comment_from_plain(body)}
        if to_addr and "@" in to_addr:
            payload["message"] = {
                "toRecipients": [{"emailAddress": {"address": to_addr.strip()}}],
            }

        def do_post_legacy(client: httpx.Client, access: str) -> httpx.Response:
            return client.post(f"{path}/reply", headers=_headers(access), json=payload)

        _with_token_refresh(db, company_id=company_id, user_id=user_id, do_post=do_post_legacy)
        logger.warning(
            "[microsoft_graph_send] thread reply LEGACY /reply (NEXUS_MS_GRAPH_REPLY_HTML=0)"
        )
        _, row = get_valid_microsoft_mail_connection(db, company_id=company_id, user_id=user_id)
        return {
            "microsoft_message_id": "reply-sent",
            "gmail_message_id": "ms-reply-thread",
            "from_addr": (row.external_email or "").strip(),
            "outlook_web_link": "https://outlook.office.com/mail/",
            "in_thread": True,
        }

    path = _message_path(inbound_message_id)
    create_payload = {"message": _graph_reply_message_patch(body, to_addr=to_addr)}

    def do_create(client: httpx.Client, access: str) -> httpx.Response:
        return client.post(f"{path}/createReply", headers=_headers(access), json=create_payload)

    res = _with_token_refresh(db, company_id=company_id, user_id=user_id, do_post=do_create)
    draft_id = (res.json().get("id") or "").strip()
    if not draft_id:
        raise RuntimeError("Microsoft createReply no devolvió id de borrador")

    draft_path = _message_path(draft_id)
    patch_payload = _graph_reply_message_patch(body, to_addr=to_addr)

    def do_patch(client: httpx.Client, access: str) -> httpx.Response:
        return client.patch(draft_path, headers=_headers(access), json=patch_payload)

    _with_token_refresh(db, company_id=company_id, user_id=user_id, do_post=do_patch)

    def do_send(client: httpx.Client, access: str) -> httpx.Response:
        return client.post(f"{draft_path}/send", headers=_headers(access))

    _with_token_refresh(db, company_id=company_id, user_id=user_id, do_post=do_send)
    logger.info(
        "[microsoft_graph_send] thread reply sent via createReply+patch+send draft_id=%s html=%s",
        draft_id[:24],
        "\n" in (body or ""),
    )
    _, row = get_valid_microsoft_mail_connection(db, company_id=company_id, user_id=user_id)
    return {
        "microsoft_message_id": "reply-sent",
        "gmail_message_id": "ms-reply-thread",
        "from_addr": (row.external_email or "").strip(),
        "outlook_web_link": "https://outlook.office.com/mail/",
        "in_thread": True,
    }


def create_reply_draft_for_user(
    db: Session,
    *,
    company_id: int,
    user_id: int,
    inbound_message_id: str,
    body: str,
    to_addr: str | None = None,
    subject: str | None = None,
) -> dict[str, Any]:
    """Borrador de respuesta en el hilo del inbound."""
    path = _message_path(inbound_message_id)
    msg_patch = _graph_reply_message_patch(body, to_addr=to_addr)
    if subject and subject.strip():
        msg_patch["subject"] = subject.strip()
    create_payload = {"message": msg_patch}

    access, _row = get_valid_microsoft_mail_connection(db, company_id=company_id, user_id=user_id)

    def do_create(client: httpx.Client, access_token: str) -> httpx.Response:
        return client.post(f"{path}/createReply", headers=_headers(access_token), json=create_payload)

    res = _with_token_refresh(db, company_id=company_id, user_id=user_id, do_post=do_create)
    data = res.json()
    draft_id = (data.get("id") or "").strip() or None
    web_link = (data.get("webLink") or "").strip() or "https://outlook.office.com/mail/drafts"
    return {
        "draft_id": draft_id,
        "message_id": draft_id,
        "gmail_message_id": draft_id,
        "gmail_web_link": web_link,
        "microsoft_draft_id": draft_id,
        "in_thread": True,
    }


def send_email_for_user(
    db: Session,
    *,
    company_id: int,
    user_id: int,
    to_addr: str,
    subject: str,
    body: str,
    reply_to_message_id: str | None = None,
) -> dict[str, Any]:
    if (reply_to_message_id or "").strip():
        return send_reply_in_thread_for_user(
            db,
            company_id=company_id,
            user_id=user_id,
            inbound_message_id=reply_to_message_id.strip(),
            body=body,
            to_addr=to_addr,
        )
    payload = {
        "message": _graph_message_payload(to_addr=to_addr, subject=subject, body=body),
        "saveToSentItems": True,
    }

    def do_post(client: httpx.Client, access: str) -> httpx.Response:
        return client.post(GRAPH_SEND_MAIL, headers=_headers(access), json=payload)

    _with_token_refresh(db, company_id=company_id, user_id=user_id, do_post=do_post)
    _, row = get_valid_microsoft_mail_connection(db, company_id=company_id, user_id=user_id)
    from_addr = (row.external_email or "").strip()
    return {
        "microsoft_message_id": "sent",
        "gmail_message_id": "ms-sent",
        "from_addr": from_addr,
        "outlook_web_link": "https://outlook.office.com/mail/",
        "in_thread": False,
    }


def create_draft_for_user(
    db: Session,
    *,
    company_id: int,
    user_id: int,
    to_addr: str,
    subject: str,
    body: str,
    reply_to_message_id: str | None = None,
) -> dict[str, Any]:
    if (reply_to_message_id or "").strip():
        return create_reply_draft_for_user(
            db,
            company_id=company_id,
            user_id=user_id,
            inbound_message_id=reply_to_message_id.strip(),
            body=body,
            to_addr=to_addr,
            subject=subject,
        )
    access, row = get_valid_microsoft_mail_connection(db, company_id=company_id, user_id=user_id)
    msg = _graph_message_payload(to_addr=to_addr, subject=subject, body=body)
    with httpx.Client(timeout=45.0) as client:
        res = client.post(GRAPH_MESSAGES, headers=_headers(access), json=msg)
        res.raise_for_status()
        data = res.json()
    draft_id = (data.get("id") or "").strip() or None
    web_link = (data.get("webLink") or "").strip() or "https://outlook.office.com/mail/drafts"
    return {
        "draft_id": draft_id,
        "message_id": draft_id,
        "gmail_message_id": draft_id,
        "gmail_web_link": web_link,
        "microsoft_draft_id": draft_id,
        "in_thread": False,
    }