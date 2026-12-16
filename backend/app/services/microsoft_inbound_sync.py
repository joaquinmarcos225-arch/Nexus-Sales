"""Sincronizar respuestas de Outlook → OutreachMessage inbound (espejo liviano de Gmail)."""

from __future__ import annotations

import logging
import re
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.campaign import Campaign
from app.models.enums import ProspectStatus
from app.models.outreach import OutreachMessage
from app.models.prospect import Prospect
from app.models.user import User
from app.services import multichannel_sequence as mseq
from app.services.gmail_automation_flags import gmail_automation_enabled, log_gmail_automation_skipped
from app.services.gmail_inbound_sync import (
    _handle_inbound_message,
    _inbound_prospect_sort_key,
    _norm_email,
    gmail_inbound_scan_skip_reason,
    prospect_has_outbound_touch,
)
from app.services.gmail_api_quota import inbound_prospects_per_campaign
from app.services.inbound_auto_reply import inbound_auto_reply_enabled, process_due_inbound_auto_reply_tasks
from app.services.meeting_scheduling_extras import should_ignore_inbound_after_meeting
from app.services.microsoft_mail_connection import get_valid_microsoft_mail_connection

logger = logging.getLogger(__name__)

GRAPH_MESSAGES = "https://graph.microsoft.com/v1.0/me/messages"
_MS_SELECT = (
    "id,subject,body,bodyPreview,from,receivedDateTime,isDraft,conversationId"
)


def _is_graph_message_id(mid: str | None) -> bool:
    m = (mid or "").strip()
    if not m or m.startswith("ms-"):
        return False
    return len(m) > 16


def _sequence_started(prospect: Prospect) -> datetime | None:
    started = getattr(prospect, "sequence_started_at", None)
    if started is None:
        return None
    if isinstance(started, datetime) and started.tzinfo is None:
        return started.replace(tzinfo=UTC)
    return started


def _parse_graph_datetime(raw: str | None) -> datetime | None:
    if not raw:
        return None
    text = str(raw).strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _conversation_matches(active_id: str | None, message_cid: str | None) -> bool:
    """Graph conversationId puede superar VARCHAR(64): matchear por prefijo estable."""
    active = (active_id or "").strip()
    msg = (message_cid or "").strip()
    if not active:
        return True
    if not msg:
        return False
    if msg == active:
        return True
    short = min(len(active), len(msg), 64)
    if short >= 24 and active[:short] == msg[:short]:
        return True
    return False


def _count_email_inbound_since(db: Session, prospect_id: int, since: datetime | None) -> int:
    stmt = select(func.count(OutreachMessage.id)).where(
        OutreachMessage.prospect_id == int(prospect_id),
        OutreachMessage.direction == "inbound",
        OutreachMessage.sender_type == "prospect",
        OutreachMessage.channel == "email",
    )
    if since is not None:
        stmt = stmt.where(OutreachMessage.created_at >= since)
    return int(db.scalar(stmt) or 0)


def _latest_outbound_graph_message_id(
    db: Session, prospect_id: int, since: datetime | None
) -> str | None:
    rows = db.scalars(
        select(OutreachMessage)
        .where(
            OutreachMessage.prospect_id == int(prospect_id),
            OutreachMessage.direction == "outbound",
            OutreachMessage.channel == "email",
        )
        .order_by(OutreachMessage.id.desc())
        .limit(24)
    ).all()
    since_utc = _as_utc(since)
    for row in rows:
        created = _as_utc(row.created_at)
        if since_utc is not None and created is not None and created < since_utc:
            continue
        mid = (row.gmail_message_id or "").strip()
        if _is_graph_message_id(mid):
            return mid
    return None


def _graph_get_conversation_id(
    client: httpx.Client, access: str, message_id: str
) -> str | None:
    mid = (message_id or "").strip()
    if not mid:
        return None
    headers = {"Authorization": f"Bearer {access}"}
    res = client.get(
        f"{GRAPH_MESSAGES}/{mid}",
        headers=headers,
        params={"$select": "conversationId"},
    )
    if res.status_code != 200:
        return None
    cid = (res.json().get("conversationId") or "").strip()
    return cid or None


def _fetch_latest_sent_conversation_id(
    client: httpx.Client,
    access: str,
    *,
    prospect_email: str,
    since: datetime | None,
) -> str | None:
    """Hilo Nexus activo = último envío nuestro al prospecto (como Gmail to:prospect)."""
    pe = _norm_email(prospect_email)
    if not pe:
        return None
    headers = {"Authorization": f"Bearer {access}"}
    res = client.get(
        "https://graph.microsoft.com/v1.0/me/mailFolders/sentItems/messages",
        headers=headers,
        params={
            "$top": "30",
            "$orderby": "sentDateTime desc",
            "$select": "id,conversationId,sentDateTime,toRecipients",
        },
    )
    if res.status_code != 200:
        return None
    slack = timedelta(minutes=3)
    since_utc = _as_utc(since)
    for item in res.json().get("value") or []:
        if not isinstance(item, dict):
            continue
        sent_at = _parse_graph_datetime(item.get("sentDateTime"))
        if since_utc is not None and sent_at is not None and sent_at < since_utc - slack:
            continue
        recips = item.get("toRecipients") or []
        targets = {
            _norm_email(((r.get("emailAddress") or {}).get("address") or ""))
            for r in recips
            if isinstance(r, dict)
        }
        if pe not in targets:
            continue
        cid = (item.get("conversationId") or "").strip()
        if cid:
            return cid
    return None


def resolve_active_outlook_conversation_id(
    db: Session,
    client: httpx.Client,
    access: str,
    *,
    prospect: Prospect,
    user_email: str,
) -> str | None:
    """Hilo activo = último mail NUESTRO al prospecto (Sent Items), no conversationId truncado en DB."""
    since = _sequence_started(prospect)

    cid = _fetch_latest_sent_conversation_id(
        client, access, prospect_email=prospect.email or "", since=since
    )
    if not cid:
        outbound_mid = _latest_outbound_graph_message_id(db, prospect.id, since)
        if outbound_mid:
            cid = _graph_get_conversation_id(client, access, outbound_mid)

    if cid:
        stored = (prospect.gmail_thread_id or "").strip()
        if not _conversation_matches(stored, cid):
            prospect.gmail_thread_id = cid[:64]
            db.flush()
        return cid

    stored = (prospect.gmail_thread_id or "").strip()
    return stored or None


def _filter_inbound_for_active_sequence(
    db: Session,
    *,
    prospect: Prospect,
    messages: list[dict[str, Any]],
    conversation_id: str | None,
    trace: list[str],
) -> list[dict[str, Any]]:
    """Solo la secuencia/hilo activo (no reimportar respuestas de corridas anteriores)."""
    since = _as_utc(_sequence_started(prospect))
    slack = timedelta(minutes=2)
    out: list[dict[str, Any]] = []
    for item in messages:
        received = _parse_graph_datetime(item.get("receivedDateTime"))
        if since is not None and received is not None and received < since - slack:
            continue
        if conversation_id:
            cid = (item.get("conversationId") or "").strip()
            if cid and not _conversation_matches(conversation_id, cid):
                continue
        out.append(item)

    if since is not None and not conversation_id and not out and messages:
        trace.append(
            f"ms_scope_empty prospect={prospect.id}: sin conversationId del día 1 actual"
        )

    if conversation_id and not out and messages:
        fallback: list[dict[str, Any]] = []
        for item in messages:
            received = _parse_graph_datetime(item.get("receivedDateTime"))
            if since is not None and received is not None and received < since - slack:
                continue
            fallback.append(item)
        if fallback:
            latest_fb = max(
                fallback,
                key=lambda m: _parse_graph_datetime(m.get("receivedDateTime"))
                or datetime.min.replace(tzinfo=UTC),
            )
            out = [latest_fb]
            trace.append(
                f"ms_scope_conv_fallback prospect={prospect.id} "
                f"conv={conversation_id[:16]}… (inbound fuera del conversationId activo)"
            )

    if out:
        latest = max(
            out,
            key=lambda m: _parse_graph_datetime(m.get("receivedDateTime"))
            or datetime.min.replace(tzinfo=UTC),
        )
        if len(out) > 1:
            trace.append(
                f"ms_scope_latest_only prospect={prospect.id} "
                f"candidates={len(out)} of={len(messages)}"
            )
        out = [latest]

    if conversation_id:
        trace.append(
            f"ms_scope_conv prospect={prospect.id} conv={conversation_id[:16]}… kept={len(out)}"
        )
    elif since is not None:
        trace.append(f"ms_scope_since prospect={prospect.id} kept={len(out)}")
    return out


def _html_to_plain(html: str) -> str:
    if not html:
        return ""
    t = re.sub(r"(?is)<script.*?>.*?</script>", " ", html)
    t = re.sub(r"(?is)<style.*?>.*?</style>", " ", t)
    t = re.sub(r"(?i)<br\s*/?>", "\n", t)
    t = re.sub(r"(?i)</p>", "\n", t)
    t = re.sub(r"(?i)</div>", "\n", t)
    t = re.sub(r"<[^>]+>", " ", t)
    t = re.sub(r"[ \t]+\n", "\n", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    t = re.sub(r"[ \t]{2,}", " ", t)
    return t.strip()


def _message_plain_and_subject(item: dict[str, Any]) -> tuple[str, str]:
    subject = (item.get("subject") or "").strip()
    body_obj = item.get("body") if isinstance(item.get("body"), dict) else {}
    content = (body_obj.get("content") or "").strip()
    ctype = (body_obj.get("contentType") or "Text").lower()
    if ctype == "html":
        plain = _html_to_plain(content)
    else:
        plain = content
    preview = (item.get("bodyPreview") or "").strip()
    if len(plain) < 2 and preview:
        plain = preview
    return plain, subject


def _prospect_email_poisoned(email: str | None, user_email: str | None) -> bool:
    pe = _norm_email(email)
    ue = _norm_email(user_email)
    if not pe:
        return False
    if ue and pe == ue:
        return True
    if "accountprotection.microsoft.com" in pe:
        return True
    if pe.startswith("account-security-noreply@"):
        return True
    if "noreply@" in pe or "no-reply@" in pe:
        return True
    return False


def _is_microsoft_account_noise(item: dict[str, Any]) -> bool:
    """Avisos de seguridad Microsoft (no son el prospecto)."""
    from_addr = (
        (((item.get("from") or {}).get("emailAddress") or {}).get("address") or "")).lower()
    subject = (item.get("subject") or "").lower()
    if "accountprotection.microsoft.com" in from_addr:
        return True
    if from_addr.startswith("account-security-noreply@"):
        return True
    if "nuevo inicio de sesión" in subject or "new sign-in" in subject:
        return True
    if "aplicaciones conectadas" in subject or "connected apps" in subject:
        return True
    return False


def _message_from_prospect(item: dict[str, Any], *, prospect_email: str) -> bool:
    pe = _norm_email(prospect_email)
    if not pe or item.get("isDraft"):
        return False
    from_addr = (
        ((item.get("from") or {}).get("emailAddress") or {}).get("address") or ""
    ).strip()
    return _norm_email(from_addr) == pe


def _fetch_inbox_replies_from_others(
    client: httpx.Client,
    access: str,
    *,
    user_email: str,
    limit: int = 12,
) -> list[dict[str, Any]]:
    """Inbox reciente donde el remitente no es el buzón (tester respondió desde Gmail personal)."""
    ue = _norm_email(user_email)
    if not ue:
        return []
    headers = {"Authorization": f"Bearer {access}"}
    select = _MS_SELECT
    res = client.get(
        "https://graph.microsoft.com/v1.0/me/mailFolders/inbox/messages",
        headers=headers,
        params={"$top": "40", "$orderby": "receivedDateTime desc", "$select": select},
    )
    if res.status_code != 200:
        return []
    out: list[dict[str, Any]] = []
    for item in res.json().get("value") or []:
        if not isinstance(item, dict) or item.get("isDraft"):
            continue
        from_addr = _norm_email(
            (((item.get("from") or {}).get("emailAddress") or {}).get("address") or "")
        )
        if not from_addr or from_addr == ue:
            continue
        out.append(item)
        if len(out) >= limit:
            break
    return out


def _fetch_inbound_from_prospect(
    client: httpx.Client,
    access: str,
    *,
    user_email: str,
    prospect_email: str,
) -> list[dict[str, Any]]:
    """Mensajes recientes del prospecto hacia el buzón Outlook."""
    pe = _norm_email(prospect_email)
    ue = _norm_email(user_email)
    if not pe:
        return []
    if ue and pe == ue:
        return _fetch_inbox_replies_from_others(client, access, user_email=ue)
    headers = {"Authorization": f"Bearer {access}"}
    select = _MS_SELECT
    out: list[dict[str, Any]] = []

    def _collect_from_response(data: dict[str, Any]) -> None:
        for item in data.get("value") or []:
            if isinstance(item, dict) and _message_from_prospect(item, prospect_email=pe):
                out.append(item)

    # outlook.com / M365: leer bandeja de entrada reciente y filtrar por remitente (más fiable que $search).
    inbox_url = "https://graph.microsoft.com/v1.0/me/mailFolders/inbox/messages"
    res = client.get(
        inbox_url,
        headers=headers,
        params={
            "$top": "40",
            "$orderby": "receivedDateTime desc",
            "$select": select,
        },
    )
    if res.status_code == 200:
        _collect_from_response(res.json())
        if out:
            return out[:12]

    # Fallback: $filter OData en /me/messages
    safe_pe = pe.replace("'", "''")
    res = client.get(
        GRAPH_MESSAGES,
        headers=headers,
        params={
            "$filter": f"from/emailAddress/address eq '{safe_pe}'",
            "$top": "12",
            "$orderby": "receivedDateTime desc",
            "$select": select,
        },
    )
    if res.status_code == 401:
        return out
    if res.status_code == 200:
        _collect_from_response(res.json())
        if out:
            return out[:12]

    # Último recurso: búsqueda KQL (algunos tenants).
    headers_kql = {**headers, "ConsistencyLevel": "eventual"}
    res = client.get(
        GRAPH_MESSAGES,
        headers=headers_kql,
        params={
            "$search": f'"from:{pe}"',
            "$top": "12",
            "$select": select,
        },
    )
    if res.status_code == 200:
        _collect_from_response(res.json())
        return out[:12]
    if res.status_code == 401:
        return out
    res.raise_for_status()
    return out[:12]


def _repair_prospect_email_if_poisoned(
    db: Session,
    *,
    prospect: Prospect,
    user_email: str,
    access: str,
) -> str:
    """Si un aviso Microsoft pisó la ficha, volver al remitente real del hilo Nexus."""
    current = (prospect.email or "").strip()
    if not _prospect_email_poisoned(current, user_email):
        return current
    from app.models.outreach import OutreachMessage
    from app.services.inbound_auto_reply import _microsoft_inbound_from_address

    rows = db.scalars(
        select(OutreachMessage)
        .where(
            OutreachMessage.prospect_id == prospect.id,
            OutreachMessage.direction == "inbound",
        )
        .order_by(OutreachMessage.id.desc())
        .limit(24)
    ).all()
    for row in rows:
        text = row.message or ""
        if "accountprotection" in text.lower() or "nuevas aplicaciones conectadas" in text.lower():
            continue
        mid = (row.gmail_message_id or "").strip()
        if not mid:
            continue
        frm = _microsoft_inbound_from_address(access, mid)
        if not frm or _prospect_email_poisoned(frm, user_email):
            continue
        from app.services.email_deliverability import deliverable_email_skip_reason

        if deliverable_email_skip_reason(frm):
            continue
        prospect.email = frm.strip()
        return frm.strip()
    return current


def sync_campaign_microsoft_inbound(
    db: Session,
    *,
    company_id: int,
    user_id: int,
    campaign_id: int,
    allow_manual: bool = False,
    allow_company_outlook_operator: bool = False,
) -> dict[str, Any]:
    """
    Lee inbox Outlook del operador M365 y registra respuestas de prospectos.
    No corre si la empresa ya usa Gmail para el mismo tick (Gmail tiene prioridad).
    """
    if not allow_manual and not gmail_automation_enabled():
        log_gmail_automation_skipped(
            f"sync_campaign_microsoft_inbound campaign_id={campaign_id}"
        )
        return {"skipped": True, "reason": "gmail_automation_disabled"}

    logger.info(
        "microsoft inbound sync started campaign_id=%s company_id=%s user_id=%s",
        campaign_id,
        company_id,
        user_id,
    )

    campaign = db.scalars(
        select(Campaign)
        .where(Campaign.id == campaign_id, Campaign.company_id == company_id)
        .options(selectinload(Campaign.product))
    ).first()
    if campaign is None:
        raise ValueError("Campaña no encontrada")

    if int(campaign.seller_id) != int(user_id):
        if not allow_company_outlook_operator:
            raise ValueError("Solo el vendedor asignado puede sincronizar su Outlook.")
        get_valid_microsoft_mail_connection(db, company_id=company_id, user_id=user_id)

    mseq.reconcile_meeting_vs_postergado_for_campaign(db, campaign)

    access, row = get_valid_microsoft_mail_connection(db, company_id=company_id, user_id=user_id)
    user_email = _norm_email(row.external_email)
    if not user_email:
        raise ValueError("No hay email de la cuenta Microsoft conectada; reconectá M365.")

    if db.get(User, int(user_id)) is None:
        raise ValueError("Vendedor no encontrado")

    prospects = db.scalars(
        select(Prospect).where(
            Prospect.campaign_id == campaign_id,
            Prospect.company_id == company_id,
        )
    ).all()

    imported = 0
    skipped = 0
    errors: list[str] = []
    examined = 0
    replies_detected = 0
    prospects_matched = 0
    auto_drafts = 0
    auto_sent = 0
    trace: list[str] = []

    prospects_with_email = []
    for p in prospects:
        if not _norm_email(p.email):
            continue
        if should_ignore_inbound_after_meeting(p):
            skipped += 1
            trace.append(f"scan_skip_meeting_booked prospect={p.id}")
            continue
        gate = gmail_inbound_scan_skip_reason(db, p)
        if gate:
            skipped += 1
            trace.append(f"scan_skip prospect={p.id}: {gate}")
            continue
        prospects_with_email.append(p)
    prospects_with_email.sort(key=_inbound_prospect_sort_key)
    to_scan = prospects_with_email[: inbound_prospects_per_campaign()]

    contacted_statuses = {
        ProspectStatus.contacted.value,
        ProspectStatus.replied.value,
        ProspectStatus.interested.value,
        ProspectStatus.meeting_booked.value,
    }

    with httpx.Client(timeout=45.0) as client:
        for prospect in to_scan:
            _repair_prospect_email_if_poisoned(
                db, prospect=prospect, user_email=user_email, access=access
            )
            pe = (prospect.email or "").strip()
            pe_norm = _norm_email(pe)
            status = (prospect.status or "").strip()
            has_touch = prospect_has_outbound_touch(db, prospect.id)
            if not has_touch and status not in contacted_statuses:
                trace.append(f"search_skip prospect={prospect.id}: sin outbound previo")
                skipped += 1
                continue
            try:
                messages = _fetch_inbound_from_prospect(
                    client, access, user_email=user_email, prospect_email=pe
                )
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code == 401:
                    access, row = get_valid_microsoft_mail_connection(
                        db,
                        company_id=company_id,
                        user_id=user_id,
                        force_refresh=True,
                    )
                    try:
                        messages = _fetch_inbound_from_prospect(
                            client, access, user_email=user_email, prospect_email=pe
                        )
                    except Exception as retry_exc:  # noqa: BLE001
                        errors.append(f"prospect={prospect.id}: {retry_exc}"[:300])
                        continue
                else:
                    errors.append(f"prospect={prospect.id}: HTTP {exc.response.status_code}"[:300])
                    continue
            except Exception as exc:  # noqa: BLE001
                errors.append(f"prospect={prospect.id}: {exc}"[:300])
                continue

            active_conv = resolve_active_outlook_conversation_id(
                db,
                client,
                access,
                prospect=prospect,
                user_email=user_email,
            )
            scoped = _filter_inbound_for_active_sequence(
                db,
                prospect=prospect,
                messages=messages,
                conversation_id=active_conv,
                trace=trace,
            )

            examined += len(scoped)
            if scoped:
                prospects_matched += 1
            for item in scoped:
                mid = (item.get("id") or "").strip()
                if not mid:
                    continue
                if _is_microsoft_account_noise(item):
                    trace.append(f"skip_ms_noise prospect={prospect.id} mid={mid[:16]}")
                    continue
                from_addr = (
                    ((item.get("from") or {}).get("emailAddress") or {}).get("address") or ""
                ).strip()
                pe = _norm_email(prospect.email)
                ue = _norm_email(user_email)
                if pe_norm and ue and pe_norm == ue:
                    if _norm_email(from_addr) == ue:
                        continue
                    if from_addr and "@" in from_addr and not _prospect_email_poisoned(
                        from_addr, user_email
                    ):
                        from app.services.email_deliverability import deliverable_email_skip_reason

                        if not deliverable_email_skip_reason(from_addr):
                            prospect.email = from_addr.strip()
                elif not _message_from_prospect(item, prospect_email=prospect.email):
                    continue
                plain, subject = _message_plain_and_subject(item)
                from app.services.meeting_slot_parser import strip_email_reply_quotes

                plain = strip_email_reply_quotes(plain) or plain
                if not plain.strip():
                    continue
                replies_detected += 1
                imp, outcome = _handle_inbound_message(
                    db,
                    campaign=campaign,
                    prospect=prospect,
                    gmail_message_id=mid,
                    inbound_plain=plain,
                    subject=subject,
                    trace=trace,
                    mail_provider="microsoft",
                )
                imported += imp
                if outcome == "draft":
                    auto_drafts += 1
                elif outcome == "sent":
                    auto_sent += 1

    if inbound_auto_reply_enabled():
        try:
            process_due_inbound_auto_reply_tasks(
                db,
                campaign_id=campaign_id,
                force_due=bool(allow_manual),
            )
        except Exception as exc:  # noqa: BLE001
            errors.append(f"auto_reply_tasks: {exc}"[:200])

    logger.info(
        "microsoft inbound sync finished campaign_id=%s imported=%s replies_detected=%s",
        campaign_id,
        imported,
        replies_detected,
    )
    return {
        "imported": imported,
        "skipped_no_thread": skipped,
        "threads_examined": examined,
        "messages_fetched": examined,
        "replies_detected": replies_detected,
        "prospects_matched": prospects_matched,
        "auto_drafts": auto_drafts,
        "auto_sent": auto_sent,
        "prospects_scanned": len(to_scan),
        "errors": errors[:12],
        "trace": trace[-40:],
        "provider": "microsoft",
    }