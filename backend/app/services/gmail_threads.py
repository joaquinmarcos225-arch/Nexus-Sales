"""Utilidades Gmail API para hilos y mensajes (sin dependencias de inbound/sync)."""

from __future__ import annotations

import urllib.parse
from typing import TYPE_CHECKING

import httpx
from email.utils import parseaddr

from app.services.gmail_api_quota import (
    UNIT_MESSAGE_FULL,
    UNIT_MESSAGE_METADATA,
    UNIT_MESSAGES_LIST,
    UNIT_THREAD_GET,
    GmailQuotaExhausted,
    GmailRateLimitError,
    parse_gmail_error_response,
)

if TYPE_CHECKING:
    from app.services.gmail_api_quota import GmailQuotaBudget, GmailQuotaContext, GmailRetryPolicy

GMAIL_API = "https://gmail.googleapis.com/gmail/v1/users/me"

RESOLVE_MAX_QUERIES = 2
RESOLVE_MAX_METADATA_PER_QUERY = 3


def parse_address_email(header_value: str) -> str:
    _, addr = parseaddr(header_value or "")
    return (addr or "").strip().lower()


def norm_email(s: str | None) -> str:
    return (s or "").strip().lower()


def gmail_get(
    client: httpx.Client,
    access: str,
    path: str,
    *,
    params: dict | None = None,
    budget: GmailQuotaBudget | None = None,
    retry: GmailRetryPolicy | None = None,
    unit_cost: int | None = None,
) -> dict:
    url = f"{GMAIL_API}{path}"
    if unit_cost is None:
        if "/threads/" in path:
            cost = UNIT_THREAD_GET
        elif "/messages/" in path and path != "/messages":
            fmt = (params or {}).get("format") or "full"
            cost = UNIT_MESSAGE_METADATA if fmt == "metadata" else UNIT_MESSAGE_FULL
        elif path == "/messages":
            cost = UNIT_MESSAGES_LIST
        else:
            cost = UNIT_MESSAGES_LIST
    else:
        cost = unit_cost

    attempt = 0
    max_attempts = 1 + (retry.max_retries if retry else 0)

    while attempt < max_attempts:
        if budget is not None and not budget.try_charge(cost):
            raise GmailQuotaExhausted("local quota budget exhausted before request")

        res = client.get(
            url,
            headers={"Authorization": f"Bearer {access}"},
            params=params or {},
            timeout=45.0,
        )
        if res.status_code == 401:
            return {"_unauthorized": True, "text": res.text}

        if res.is_success:
            return res.json()

        parsed = parse_gmail_error_response(res)
        if isinstance(parsed, GmailRateLimitError) and retry is not None and attempt < max_attempts - 1:
            if retry.sleep_before_retry(attempt):
                attempt += 1
                continue
        if parsed is not None:
            if isinstance(parsed, GmailRateLimitError):
                raise parsed
            raise httpx.HTTPStatusError(
                parsed.message or f"Gmail API HTTP {parsed.http_status}",
                request=res.request,
                response=res,
            )
        res.raise_for_status()

    raise GmailRateLimitError(http_status=403, message="rate limit retries exhausted")


def fetch_thread_full(
    client: httpx.Client,
    access: str,
    thread_id: str,
    *,
    quota_ctx: GmailQuotaContext | None = None,
) -> dict | None:
    tid = urllib.parse.quote(thread_id, safe="")
    budget = quota_ctx.budget if quota_ctx else None
    retry = quota_ctx.retry if quota_ctx else None
    try:
        data = gmail_get(
            client,
            access,
            f"/threads/{tid}",
            params={"format": "full"},
            budget=budget,
            retry=retry,
            unit_cost=UNIT_THREAD_GET,
        )
    except GmailRateLimitError:
        if quota_ctx:
            quota_ctx.mark_rate_limited()
        raise
    except GmailQuotaExhausted:
        if quota_ctx:
            quota_ctx.mark_quota_exhausted()
        raise
    except httpx.HTTPStatusError as exc:
        if exc.response is not None and exc.response.status_code in (403, 404):
            parsed = parse_gmail_error_response(exc.response)
            if isinstance(parsed, GmailRateLimitError):
                if quota_ctx:
                    quota_ctx.mark_rate_limited()
                raise parsed from exc
            return None
        raise
    if data.get("_unauthorized"):
        return None
    return data


def fetch_message_full(
    client: httpx.Client,
    access: str,
    message_id: str,
    *,
    quota_ctx: GmailQuotaContext | None = None,
) -> dict | None:
    qmid = urllib.parse.quote(message_id, safe="")
    budget = quota_ctx.budget if quota_ctx else None
    retry = quota_ctx.retry if quota_ctx else None
    try:
        data = gmail_get(
            client,
            access,
            f"/messages/{qmid}",
            params={"format": "full"},
            budget=budget,
            retry=retry,
            unit_cost=UNIT_MESSAGE_FULL,
        )
    except GmailRateLimitError:
        if quota_ctx:
            quota_ctx.mark_rate_limited()
        raise
    except GmailQuotaExhausted:
        if quota_ctx:
            quota_ctx.mark_quota_exhausted()
        raise
    except httpx.HTTPStatusError:
        return None
    if data.get("_unauthorized"):
        return None
    return data


def fetch_message_metadata(
    client: httpx.Client,
    access: str,
    message_id: str,
    *,
    quota_ctx: GmailQuotaContext | None = None,
    extra_params: dict | None = None,
) -> dict | None:
    qmid = urllib.parse.quote(message_id, safe="")
    params: dict = {"format": "metadata"}
    if extra_params:
        params.update(extra_params)
    budget = quota_ctx.budget if quota_ctx else None
    retry = quota_ctx.retry if quota_ctx else None
    try:
        data = gmail_get(
            client,
            access,
            f"/messages/{qmid}",
            params=params,
            budget=budget,
            retry=retry,
            unit_cost=UNIT_MESSAGE_METADATA,
        )
    except GmailRateLimitError:
        if quota_ctx:
            quota_ctx.mark_rate_limited()
        raise
    except GmailQuotaExhausted:
        if quota_ctx:
            quota_ctx.mark_quota_exhausted()
        raise
    except httpx.HTTPStatusError:
        return None
    if data.get("_unauthorized"):
        return None
    return data


def resolve_thread_id_for_prospect(
    client: httpx.Client,
    access: str,
    *,
    user_email: str,
    prospect_email: str,
    quota_ctx: GmailQuotaContext | None = None,
) -> str | None:
    pe = prospect_email.strip()
    ue = user_email.strip()
    if not pe or not ue:
        return None

    # Primero mail NUESTRO al prospecto (hilo Nexus). Nunca priorizar from:prospect
    # suelto: engancha invites de Calendar y conversaciones ajenas.
    queries = [
        f"to:{pe} from:{ue} newer_than:30d",
        f"from:{pe} to:{ue} newer_than:30d",
    ][:RESOLVE_MAX_QUERIES]

    best_tid: str | None = None
    best_internal = -1
    seen_mids: set[str] = set()
    budget = quota_ctx.budget if quota_ctx else None
    retry = quota_ctx.retry if quota_ctx else None

    for q in queries:
        try:
            data = gmail_get(
                client,
                access,
                "/messages",
                params={"q": q, "maxResults": "12"},
                budget=budget,
                retry=retry,
                unit_cost=UNIT_MESSAGES_LIST,
            )
        except GmailRateLimitError:
            if quota_ctx:
                quota_ctx.mark_rate_limited()
            raise
        except GmailQuotaExhausted:
            if quota_ctx:
                quota_ctx.mark_quota_exhausted()
            return None
        if data.get("_unauthorized"):
            return None
        meta_fetches = 0
        for ref in data.get("messages") or []:
            if meta_fetches >= RESOLVE_MAX_METADATA_PER_QUERY:
                break
            mid = ref.get("id")
            if not mid or mid in seen_mids:
                continue
            seen_mids.add(mid)
            meta_fetches += 1
            meta = fetch_message_metadata(client, access, str(mid), quota_ctx=quota_ctx)
            if meta is None:
                if quota_ctx and quota_ctx.should_stop_prospect_loop():
                    return best_tid
                continue
            tid = (meta.get("threadId") or "").strip()
            internal = int(meta.get("internalDate") or 0)
            if tid and internal >= best_internal:
                best_internal = internal
                best_tid = tid
    return best_tid
