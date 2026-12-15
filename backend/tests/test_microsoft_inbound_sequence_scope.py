"""Outlook inbound: no mezclar hilos / secuencias anteriores."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock

from app.services.microsoft_inbound_sync import (
    _conversation_matches,
    _filter_inbound_for_active_sequence,
    _is_graph_message_id,
    _latest_outbound_graph_message_id,
)


def test_is_graph_message_id():
    assert _is_graph_message_id("AQMkADAwATM3ZmYBLWMwNDYtZjc3ADEtMDACLTAw")
    assert not _is_graph_message_id("ms-sent")
    assert not _is_graph_message_id("")


def test_filter_keeps_only_active_conversation_and_sequence():
    started = datetime(2026, 12, 14, 3, 0, tzinfo=UTC)
    prospect = SimpleNamespace(id=201, sequence_started_at=started)
    old_msg = {
        "id": "old",
        "conversationId": "conv-old",
        "receivedDateTime": "2026-12-13T10:00:00Z",
    }
    new_msg = {
        "id": "new",
        "conversationId": "conv-new",
        "receivedDateTime": "2026-12-14T04:00:00Z",
    }
    wrong_conv = {
        "id": "x",
        "conversationId": "conv-old",
        "receivedDateTime": "2026-12-14T04:30:00Z",
    }
    db = MagicMock()
    db.scalar.return_value = 0

    trace: list[str] = []
    out = _filter_inbound_for_active_sequence(
        db,
        prospect=prospect,  # type: ignore[arg-type]
        messages=[old_msg, new_msg, wrong_conv],
        conversation_id="conv-new",
        trace=trace,
    )
    assert len(out) == 1
    assert out[0]["id"] == "new"


def test_conversation_matches_prefix_when_db_truncated():
    full = "AQMkADAwATM3ZmYBLWMwNDYtZjc3ADEtMDACLTAwCgBGAAAD3T9cdyqumEW3LNzWjpex1wcA"
    short = full[:64]
    assert _conversation_matches(short, full)
    assert _conversation_matches(full, short)


def test_latest_outbound_graph_id_naive_created_at_ok():
    started = datetime(2026, 12, 14, 3, 0, tzinfo=UTC)
    row = SimpleNamespace(
        created_at=datetime(2026, 12, 14, 4, 0),  # naive UTC
        gmail_message_id="AQMkADAwATM3ZmYBLWMwNDYtZjc3ADEtMDACLTAwCgBGAAAD",
    )
    db = MagicMock()
    db.scalars.return_value.all.return_value = [row]
    mid = _latest_outbound_graph_message_id(db, 201, started)
    assert mid == row.gmail_message_id


def test_filter_fallback_when_active_conv_mismatch():
    started = datetime(2026, 12, 14, 3, 0, tzinfo=UTC)
    prospect = SimpleNamespace(id=201, sequence_started_at=started)
    reply_other_thread = {
        "id": "reply",
        "conversationId": "conv-reply-split",
        "receivedDateTime": "2026-12-14T16:00:00Z",
    }
    db = MagicMock()
    db.scalar.return_value = 0
    trace: list[str] = []
    out = _filter_inbound_for_active_sequence(
        db,
        prospect=prospect,  # type: ignore[arg-type]
        messages=[reply_other_thread],
        conversation_id="conv-day1-active",
        trace=trace,
    )
    assert len(out) == 1
    assert out[0]["id"] == "reply"
    assert any("ms_scope_conv_fallback" in t for t in trace)


def test_first_inbound_in_sequence_takes_latest_only():
    started = datetime(2026, 12, 14, 3, 0, tzinfo=UTC)
    prospect = SimpleNamespace(id=1, sequence_started_at=started)
    a = {
        "id": "a",
        "conversationId": "c1",
        "receivedDateTime": "2026-12-14T04:00:00Z",
    }
    b = {
        "id": "b",
        "conversationId": "c1",
        "receivedDateTime": "2026-12-14T05:00:00Z",
    }
    db = MagicMock()
    db.scalar.return_value = 0
    out = _filter_inbound_for_active_sequence(
        db,
        prospect=prospect,  # type: ignore[arg-type]
        messages=[a, b],
        conversation_id="c1",
        trace=[],
    )
    assert len(out) == 1
    assert out[0]["id"] == "b"