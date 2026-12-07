"""Tests presupuesto Gmail API y parser rateLimitExceeded."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import httpx
import pytest

from app.services.gmail_api_quota import (
    GmailQuotaBudget,
    GmailQuotaContext,
    GmailQuotaExhausted,
    GmailRateLimitError,
    GmailRetryPolicy,
    is_rate_limit_error,
    parse_gmail_error_response,
)
from app.services.gmail_threads import (
    RESOLVE_MAX_METADATA_PER_QUERY,
    RESOLVE_MAX_QUERIES,
    gmail_get,
    resolve_thread_id_for_prospect,
)


def _rate_limit_response() -> httpx.Response:
    body = {
        "error": {
            "code": 403,
            "message": "Quota exceeded for quota metric 'Total Query Cost'",
            "status": "PERMISSION_DENIED",
            "errors": [{"reason": "rateLimitExceeded", "domain": "usageLimits"}],
        }
    }
    req = httpx.Request("GET", "https://gmail.googleapis.com/gmail/v1/users/me/messages")
    return httpx.Response(403, request=req, json=body)


def test_parse_rate_limit_exceeded():
    parsed = parse_gmail_error_response(_rate_limit_response())
    assert isinstance(parsed, GmailRateLimitError)
    assert "rateLimitExceeded" in parsed.reasons
    assert is_rate_limit_error(parsed)


def test_parse_permission_denied_not_rate_limit():
    body = {
        "error": {
            "code": 403,
            "message": "Insufficient Permission",
            "status": "PERMISSION_DENIED",
            "errors": [{"reason": "forbidden", "domain": "global"}],
        }
    }
    req = httpx.Request("GET", "https://gmail.googleapis.com/gmail/v1/users/me/messages")
    res = httpx.Response(403, request=req, json=body)
    parsed = parse_gmail_error_response(res)
    assert parsed is not None
    assert not isinstance(parsed, GmailRateLimitError)


def test_parse_404_not_rate_limit():
    req = httpx.Request("GET", "https://gmail.googleapis.com/gmail/v1/users/me/messages/x")
    res = httpx.Response(404, request=req, json={"error": {"code": 404, "message": "Not Found"}})
    parsed = parse_gmail_error_response(res)
    assert parsed is not None
    assert not isinstance(parsed, GmailRateLimitError)


def test_parse_401_not_rate_limit():
    req = httpx.Request("GET", "https://gmail.googleapis.com/gmail/v1/users/me/messages")
    res = httpx.Response(
        401,
        request=req,
        json={
            "error": {
                "code": 401,
                "message": "Invalid Credentials",
                "errors": [{"reason": "authError", "domain": "global"}],
            }
        },
    )
    parsed = parse_gmail_error_response(res)
    assert parsed is not None
    assert not isinstance(parsed, GmailRateLimitError)


def test_budget_shared_and_exhausted():
    b = GmailQuotaBudget(limit=10)
    assert b.try_charge(5)
    assert b.try_charge(5)
    assert b.exhausted
    assert not b.try_charge(1)
    with pytest.raises(GmailQuotaExhausted):
        b.charge_or_raise(1)


def test_gmail_get_no_request_when_budget_exhausted():
    client = MagicMock()
    budget = GmailQuotaBudget(limit=5)
    budget.try_charge(5)
    with pytest.raises(GmailQuotaExhausted):
        gmail_get(client, "tok", "/messages", params={"q": "x"}, budget=budget)
    client.get.assert_not_called()


def test_gmail_get_retries_only_rate_limit():
    client = MagicMock()
    ok = httpx.Response(200, json={"messages": []})
    client.get.side_effect = [_rate_limit_response(), ok]
    retry = GmailRetryPolicy(max_retries=2, delays_sec=(0, 0), deadline_monotonic=1e12)
    with patch("app.services.gmail_api_quota.time.sleep"):
        out = gmail_get(
            client,
            "tok",
            "/messages",
            params={"q": "newer_than:1d"},
            budget=GmailQuotaBudget(limit=100),
            retry=retry,
        )
    assert out["messages"] == []
    assert client.get.call_count == 2


def test_resolve_thread_max_queries_and_metadata():
    client = MagicMock()
    list_resp = httpx.Response(200, json={"messages": [{"id": f"m{i}"} for i in range(5)]})
    meta_resp = httpx.Response(200, json={"threadId": "t1", "internalDate": "100"})
    client.get.side_effect = [list_resp, list_resp] + [meta_resp] * RESOLVE_MAX_METADATA_PER_QUERY

    budget = GmailQuotaBudget(limit=500)
    tid = resolve_thread_id_for_prospect(
        client,
        "tok",
        user_email="seller@example.com",
        prospect_email="p@example.com",
        quota_ctx=GmailQuotaContext(budget=budget, retry=GmailRetryPolicy(deadline_monotonic=1e12)),
    )
    assert tid == "t1"
    list_calls = [c for c in client.get.call_args_list if c.kwargs.get("params", {}).get("q")]
    assert len(list_calls) == RESOLVE_MAX_QUERIES


def test_manual_sync_context_independent_budget():
    a = GmailQuotaContext.for_manual_sync()
    b = GmailQuotaContext.for_manual_sync()
    a.budget.try_charge(80)
    assert not b.budget.exhausted
