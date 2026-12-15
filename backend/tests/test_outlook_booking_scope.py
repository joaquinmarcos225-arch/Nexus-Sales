"""Agenda auto solo con outlook_inbound_booking_scope (no Gmail)."""

from types import SimpleNamespace
from unittest.mock import MagicMock

from app.services.inbound_turn_orchestrator import resolve_inbound_scheduling_reply
from app.services.meeting_scheduling_extras import outlook_inbound_booking_scope


def test_gmail_email_channel_skips_booking():
    db = MagicMock()
    camp = SimpleNamespace(seller_id=1)
    prospect = SimpleNamespace(id=1)
    with outlook_inbound_booking_scope(enabled=False):
        dec = resolve_inbound_scheduling_reply(
            db,
            campaign=camp,  # type: ignore[arg-type]
            prospect=prospect,  # type: ignore[arg-type]
            inbound_text="martes 10am",
            reply_objective="agendar",
            sig=None,
            channel="email",
        )
    assert dec.action == "normal_reply"
    assert dec.notes == "email_inbound_no_auto_booking"


def test_outlook_scope_allows_scheduling_path_entry():
    db = MagicMock()
    camp = SimpleNamespace(seller_id=1)
    prospect = SimpleNamespace(id=1)
    with outlook_inbound_booking_scope(enabled=True):
        dec = resolve_inbound_scheduling_reply(
            db,
            campaign=camp,  # type: ignore[arg-type]
            prospect=prospect,  # type: ignore[arg-type]
            inbound_text="ok",
            reply_objective="seguimiento",
            sig=None,
            channel="email",
        )
    assert dec.notes != "email_inbound_no_auto_booking"