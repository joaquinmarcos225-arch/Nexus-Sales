"""Agenda WhatsApp vía orquestador — Calendar mockeado (sin OAuth)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app.services.commercial_conversation_state import sync_commercial_facts
from app.services.inbound_turn_orchestrator import resolve_inbound_scheduling_reply

FAKE_DB = object()
QA_MAIL = "wa.qa.clean@costguard.com.ar"


def _campaign():
    return SimpleNamespace(
        id=9,
        company_id=1,
        seller_id=14,
        timezone="America/Argentina/Buenos_Aires",
        calendar_link="https://calendar.google.com/calendar/appointments/test",
        available_hours="Lun–Vie 9:00–18:00",
        name="Secuencias individuales",
    )


def _prospect(**kw):
    base = dict(
        id=9001,
        name="WA QA Clean",
        email=None,
        email_source=None,
        meeting_scheduling_state=None,
        company_name="WA QA Co",
        role="Head of Sales",
    )
    base.update(kw)
    return SimpleNamespace(**base)


def _future(days: int, hour: int):
    now = datetime.now(UTC)
    target = now + timedelta(days=days)
    return target.replace(hour=hour, minute=0, second=0, microsecond=0)


def _book_ok(*, event_id: str = "evt_qa_mock"):
    slot = _future(4, 15)
    return {
        "calendar_created": True,
        "google_calendar_event_id": event_id,
        "meet_link": "https://meet.google.com/qa-mock",
        "confirmation_reply": (
            f"Listo, te agendé. Te mandé la invitación a {QA_MAIL} en Calendar (con Meet)."
        ),
        "requested_slot": slot.isoformat(),
    }


@patch("app.services.meeting_booking._conversation_day_context", return_value=None)
@patch("app.services.meeting_booking._active_meeting_row", return_value=None)
@patch("app.services.meeting_booking._book_with_calendar_availability")
def test_slot_then_email_separate_messages_books(book_fn, _active, _ctx):
    p = _prospect()
    camp = _campaign()

    book_fn.side_effect = [
        {
            "calendar_created": False,
            "needs_email": True,
            "ask_email_reply": "¿Me pasás tu mail así te mando la invitación?",
            "slot_busy": False,
        },
        _book_ok(),
    ]
    d1 = resolve_inbound_scheduling_reply(
        FAKE_DB,
        campaign=camp,
        prospect=p,
        inbound_text="Mañana a las 15 hs",
        reply_objective=None,
        sig=None,
        channel="whatsapp",
        testing=True,
    )
    assert d1.action in ("ask_email", "ask_slot", "booked", "alternatives")

    sync_commercial_facts(p, "Mañana a las 15 hs", timezone=camp.timezone)
    d2 = resolve_inbound_scheduling_reply(
        FAKE_DB,
        campaign=camp,
        prospect=p,
        inbound_text=f"Mi mail es {QA_MAIL}",
        reply_objective=None,
        sig=None,
        channel="whatsapp",
        testing=True,
    )
    assert d2.action == "booked"
    assert book_fn.called
    assert d2.meeting_booking.get("google_calendar_event_id")


@patch("app.services.meeting_booking._conversation_day_context", return_value=None)
@patch("app.services.meeting_booking._active_meeting_row", return_value=None)
@patch("app.services.meeting_booking._book_with_calendar_availability")
def test_busy_slot_offers_alternatives(book_fn, _active, _ctx):
    p = _prospect(email=QA_MAIL, email_source="prospect")
    sync_commercial_facts(p, QA_MAIL, timezone="America/Argentina/Buenos_Aires")
    book_fn.return_value = {
        "calendar_created": False,
        "slot_busy": True,
        "alternatives_reply": "Ese horario está ocupado. ¿Te sirve el miércoles 11 hs?",
        "alternative_slots": [],
    }
    d = resolve_inbound_scheduling_reply(
        FAKE_DB,
        campaign=_campaign(),
        prospect=p,
        inbound_text="Mañana a las 15 hs",
        reply_objective=None,
        sig=None,
        channel="whatsapp",
        testing=True,
    )
    assert d.action == "alternatives"
    assert "ocupado" in (d.reply_body or "").lower() or "miércoles" in (d.reply_body or "").lower()


@patch("app.services.meeting_booking._conversation_day_context", return_value=None)
@patch("app.services.meeting_booking._active_meeting_row", return_value=None)
@patch("app.services.meeting_booking._book_with_calendar_availability")
def test_calendar_reconnect_no_fake_confirm(book_fn, _active, _ctx):
    p = _prospect(email=QA_MAIL, email_source="prospect")
    sync_commercial_facts(p, QA_MAIL, timezone="America/Argentina/Buenos_Aires")
    book_fn.return_value = {
        "calendar_created": False,
        "requires_calendar_reconnect": True,
        "operator_alert": "Google Calendar necesita reconexión.",
    }
    d = resolve_inbound_scheduling_reply(
        FAKE_DB,
        campaign=_campaign(),
        prospect=p,
        inbound_text="Mañana a las 15 hs",
        reply_objective=None,
        sig=None,
        channel="whatsapp",
        testing=True,
    )
    assert d.action == "booking_failed"
    assert not (d.reply_body or "").strip() or "agend" not in (d.reply_body or "").lower()


@patch("app.services.meeting_booking._conversation_day_context", return_value=None)
@patch("app.services.meeting_booking._active_meeting_row", return_value=None)
@patch("app.services.meeting_booking._book_with_calendar_availability")
def test_success_mock_sets_event_id(book_fn, _active, _ctx):
    p = _prospect(email=QA_MAIL, email_source="prospect")
    sync_commercial_facts(
        p,
        f"Mi mail es {QA_MAIL}",
        timezone="America/Argentina/Buenos_Aires",
    )
    sync_commercial_facts(p, "Mañana a las 15 hs", timezone="America/Argentina/Buenos_Aires")
    book_fn.return_value = _book_ok(event_id="evt_unique_qa")
    d = resolve_inbound_scheduling_reply(
        FAKE_DB,
        campaign=_campaign(),
        prospect=p,
        inbound_text="Mañana a las 15 hs",
        reply_objective=None,
        sig=None,
        channel="whatsapp",
        testing=True,
    )
    assert d.action == "booked"
    assert d.meeting_booking.get("google_calendar_event_id") == "evt_unique_qa"


@patch("app.services.meeting_booking._conversation_day_context", return_value=None)
@patch("app.services.meeting_booking._active_meeting_row", return_value=None)
@patch("app.services.meeting_booking._book_with_calendar_availability")
def test_duplicate_book_reuses_idempotent(book_fn, _active, _ctx):
    p = _prospect(email=QA_MAIL, email_source="prospect")
    sync_commercial_facts(p, QA_MAIL, timezone="America/Argentina/Buenos_Aires")
    book_fn.return_value = _book_ok(event_id="evt_dup_qa")
    camp = _campaign()
    text = "El jueves a las 11 hs"
    d1 = resolve_inbound_scheduling_reply(
        FAKE_DB,
        campaign=camp,
        prospect=p,
        inbound_text=text,
        reply_objective=None,
        sig=None,
        channel="whatsapp",
        testing=True,
    )
    assert d1.action == "booked"
    # Simula el cierre real post-invite (el mock no corre book_prospect_meeting).
    from app.services.meeting_scheduling_extras import close_chat_after_booking

    p.status = "meeting_booked"
    close_chat_after_booking(p)
    calls_after_first = book_fn.call_count
    d2 = resolve_inbound_scheduling_reply(
        FAKE_DB,
        campaign=camp,
        prospect=p,
        inbound_text="¿Quedó algo pendiente con la reunión del jueves?",
        reply_objective=None,
        sig=None,
        channel="whatsapp",
        testing=True,
    )
    assert d2.action == "skip_autoresponder"
    assert book_fn.call_count == calls_after_first


@patch("app.services.meeting_booking._conversation_day_context", return_value=None)
@patch("app.services.meeting_booking._active_meeting_row", return_value=None)
@patch("app.services.meeting_booking._book_with_calendar_availability")
def test_recovers_known_email_and_slot(book_fn, _active, _ctx):
    p = _prospect()
    tz = "America/Argentina/Buenos_Aires"
    sync_commercial_facts(p, f"Mi mail es {QA_MAIL}", timezone=tz)
    sync_commercial_facts(p, "Mañana a las 15 hs", timezone=tz)
    book_fn.return_value = _book_ok()
    d = resolve_inbound_scheduling_reply(
        FAKE_DB,
        campaign=_campaign(),
        prospect=p,
        inbound_text="Volviendo a la reunión, mañana 15 hs sigue bien",
        reply_objective=None,
        sig=None,
        channel="whatsapp",
        testing=True,
    )
    assert d.action == "booked"
    assert book_fn.called


def test_sync_commercial_facts_does_not_downgrade_booked_status():
    import json

    p = _prospect(
        meeting_scheduling_state=json.dumps(
            {
                "commercial": {
                    "status": "booked",
                    "calendar_event_id": "testing-meeting-1",
                    "email": QA_MAIL,
                    "slot_at": "2026-11-03T18:00:00+00:00",
                }
            }
        )
    )
    sync_commercial_facts(
        p,
        "Volviendo a la reunión, el martes 15 hs sigue bien. ¿Quedó algo pendiente?",
        timezone="America/Argentina/Buenos_Aires",
    )
    block = json.loads(p.meeting_scheduling_state)["commercial"]
    assert block["status"] == "booked"
    assert block["calendar_event_id"] == "testing-meeting-1"


@patch("app.services.meeting_booking._conversation_day_context", return_value=None)
@patch("app.services.meeting_booking._active_meeting_row", return_value=None)
@patch("app.services.meeting_booking._book_with_calendar_availability")
def test_already_booked_pending_question_no_second_book(book_fn, _active, _ctx):
    import json

    p = _prospect(
        meeting_scheduling_state=json.dumps(
            {
                "commercial": {
                    "status": "booked",
                    "calendar_event_id": "testing-meeting-1",
                    "email": QA_MAIL,
                    "slot_at": "2026-11-03T18:00:00+00:00",
                }
            }
        ),
        email=QA_MAIL,
        email_source="prospect",
    )
    d = resolve_inbound_scheduling_reply(
        FAKE_DB,
        campaign=_campaign(),
        prospect=p,
        inbound_text="Volviendo a la reunión, el martes 15 hs sigue bien. ¿Quedó algo pendiente?",
        reply_objective=None,
        sig=None,
        channel="whatsapp",
        testing=True,
    )
    assert d.action == "skip_autoresponder"
    book_fn.assert_not_called()
