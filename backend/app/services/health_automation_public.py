"""Sanitiza metadata de jobs para GET /health/automation (endpoint público)."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import unquote

# Claves que nunca deben salir en health público (Calendar debug, asistentes, etc.).
_STRIP_KEYS = frozenset(
    {
        "debug_tail",
        "debug",
        "attendee_comparisons",
        "all_attendees_normalized",
        "guest_attendees_normalized",
        "organizer_raw",
        "organizer_normalized",
        "emails_in_description",
        "trace_tail",
        "per_campaign",
        "prospect_results",
        "task_log",
    }
)

_PER_SELLER_PUBLIC_KEYS = frozenset(
    {
        "company_id",
        "user_id",
        "matched",
        "created",
        "updated",
        "pipeline_updated",
        "reconciled",
        "events_seen",
        "prospects_indexed",
        "email_collisions",
    }
)

_EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", re.IGNORECASE)
_EVENT_ID_RE = re.compile(r"\b[a-z0-9]{16,}\b", re.IGNORECASE)


def _redact_sensitive_text(text: str) -> str:
    out = _EMAIL_RE.sub("[email]", unquote(text))
    if "event_id" in out.lower() or "gmail" in out.lower() or "calendar" in out.lower():
        out = _EVENT_ID_RE.sub("[id]", out)
    return out


def _sanitize_per_seller_row(row: dict[str, Any]) -> dict[str, Any]:
    return {k: row[k] for k in _PER_SELLER_PUBLIC_KEYS if k in row}


def sanitize_automation_meta_for_public(meta: Any) -> Any:
    """Elimina PII y debug de Calendar/Gmail; conserva contadores y errores genéricos."""
    if meta is None:
        return None
    if isinstance(meta, list):
        return [sanitize_automation_meta_for_public(item) for item in meta]
    if not isinstance(meta, dict):
        return meta

    out: dict[str, Any] = {}
    for key, value in meta.items():
        if key in _STRIP_KEYS:
            continue
        if key == "per_seller" and isinstance(value, list):
            out[key] = [
                _sanitize_per_seller_row(item)
                for item in value
                if isinstance(item, dict)
            ]
            continue
        if key == "errors" and isinstance(value, list):
            out[key] = [_redact_sensitive_text(str(item))[:500] for item in value]
            continue
        if key == "errors_detail" and isinstance(value, list):
            out[key] = [_redact_sensitive_text(str(item))[:500] for item in value]
            continue
        out[key] = sanitize_automation_meta_for_public(value)
    return out
