"""Outlook auto-reply: ID de hilo Graph vs import Gmail."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

from app.services.gmail_inbound_sync import gmail_sync_only_skip_reason
from app.services.inbound_auto_reply import (
    _is_graph_message_id,
    _scheduling_inbound_exempt_from_ai_cap,
    resolve_microsoft_reply_message_id,
)


def test_is_graph_message_id():
    assert _is_graph_message_id("AQMkADAwATM3ZmYBLWMwNDYtZjc3ADEtMDACLTAwCgBGAAAD")
    assert not _is_graph_message_id("18abc123gmail")
    assert not _is_graph_message_id("ms-reply-1")


def test_resolve_microsoft_reply_from_sibling_inbound_row():
    graph = "AQMkADAwATM3ZmYBLWMwNDYtZjc3ADEtMDACLTAwCgBGAAAD3T9cdyqumEW3"
    gmail_mid = "18f2a1b2c3d4e5f6"
    anchor = SimpleNamespace(created_at=None)
    graph_row = SimpleNamespace(
        gmail_message_id=graph,
        created_at=None,
    )
    db = MagicMock()
    db.scalars.return_value.first.return_value = anchor
    db.scalars.return_value.all.return_value = [graph_row]

    got = resolve_microsoft_reply_message_id(db, 201, gmail_mid)
    assert got == graph


def test_gmail_scan_skips_when_outlook_thread_active(monkeypatch):
    prospect = SimpleNamespace(id=201, sequence_started_at="2026-12-14")
    db = MagicMock()

    def _has_outbound(_db, _pid):
        return True

    monkeypatch.setattr(
        "app.services.gmail_inbound_sync.prospect_has_email_outbound",
        _has_outbound,
    )
    monkeypatch.setattr(
        "app.services.inbound_auto_reply.prospect_email_outbound_via_outlook",
        lambda _db, _pid: True,
    )
    assert gmail_sync_only_skip_reason(db, prospect) == "outlook_hilo_activo"  # type: ignore[arg-type]


def test_scheduling_exempt_from_ai_cap():
    assert _scheduling_inbound_exempt_from_ai_cap("a las 13 hrs está bien.")
    assert not _scheduling_inbound_exempt_from_ai_cap("gracias")