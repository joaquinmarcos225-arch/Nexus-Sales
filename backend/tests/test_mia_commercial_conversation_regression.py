"""Regresión: conversación tipo Mia (mail → horario → book, sin re-pedir mail)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app.services.commercial_conversation_state import (
    inbound_requires_orchestrator,
    prospect_booking_email,
    sync_commercial_facts,
)
from app.services.inbound_turn_orchestrator import resolve_inbound_scheduling_reply

FAKE_DB = object()
MIA_MAIL = "mialamaslindadelmundo@gmail.com"


def _campaign():
    return SimpleNamespace(
        id=5,
        company_id=1,
        seller_id=14,
        timezone="America/Argentina/Buenos_Aires",
        calendar_link=None,
        available_hours=None,
        name="Secuencias individuales",
    )


def _prospect(**kw):
    base = dict(
        id=65,
        name="Mia Alvarez",
        email=None,
        email_source=None,
        meeting_scheduling_state=None,
        company_name="Humand",
        role="BDR",
    )
    base.update(kw)
    return SimpleNamespace(**base)


def _future(days: int, hour: int):
    now = datetime.now(UTC)
    target = now + timedelta(days=days)
    return target.replace(hour=hour, minute=0, second=0, microsecond=0)


def _booking_ok():
    slot = _future(3, 15)
    return {
        "calendar_created": True,
        "google_calendar_event_id": "evt_mia",
        "meet_link": "https://meet.google.com/abc-defg-hij",
        "confirmation_reply": (
            f"Listo Mia, te agendé. Te mandé la invitación a {MIA_MAIL} en Calendar (con Meet).\n\n"
            "Link por acá:\nhttps://meet.google.com/abc-defg-hij"
        ),
        "requested_slot": slot.isoformat(),
    }


@patch("app.services.meeting_booking._conversation_day_context", return_value=None)
@patch("app.services.meeting_booking._active_meeting_row", return_value=None)
@patch("app.services.meeting_booking._book_with_calendar_availability")
def test_slot_then_email_in_separate_messages_books(book_fn, _active, _ctx):
    """Martes 15 → mail en otro mensaje: usa slot_at en estado commercial."""
    p = _prospect()
    book_fn.side_effect = [
        {
            "calendar_created": False,
            "needs_email": True,
            "ask_email_reply": "¿Me pasás tu mail así te mando la invitación?",
            "slot_busy": False,
        },
        _booking_ok(),
    ]
    camp = _campaign()

    d1 = resolve_inbound_scheduling_reply(
        FAKE_DB,
        campaign=camp,
        prospect=p,
        inbound_text="El martes a las 15 hs",
        reply_objective=None,
        sig=None,
        channel="whatsapp",
    )
    assert d1.action == "ask_email"
    assert "mail" in (d1.reply_body or "").lower()

    d2 = resolve_inbound_scheduling_reply(
        FAKE_DB,
        campaign=camp,
        prospect=p,
        inbound_text=f"Mi email es {MIA_MAIL}",
        reply_objective=None,
        sig=None,
        channel="whatsapp",
    )
    assert book_fn.called
    assert d2.action == "booked"
    assert "me pasás tu mail" not in (d2.reply_body or "").lower()


@patch("app.services.meeting_booking._conversation_day_context", return_value=None)
@patch("app.services.meeting_booking._active_meeting_row", return_value=None)
def test_meeting_intent_week_next_asks_concrete_slot(_active, _ctx):
    p = _prospect()
    sync_commercial_facts(
        p,
        "Me interesa, podríamos hablar la semana que viene",
        timezone="America/Argentina/Buenos_Aires",
    )
    d = resolve_inbound_scheduling_reply(
        FAKE_DB,
        campaign=_campaign(),
        prospect=p,
        inbound_text="Me interesa, podríamos hablar la semana que viene",
        reply_objective=None,
        sig=None,
        channel="whatsapp",
    )
    assert d.action == "ask_slot"
    assert "horario" in (d.reply_body or "").lower()


@patch("app.services.meeting_booking._conversation_day_context", return_value=None)
@patch("app.services.meeting_booking._active_meeting_row", return_value=None)
@patch("app.services.meeting_booking._book_with_calendar_availability")
def test_mia_flow_email_then_slot_books_without_reasking_mail(book_fn, _active, _ctx):
    p = _prospect()
    book_fn.return_value = _booking_ok()

    d1 = resolve_inbound_scheduling_reply(
        FAKE_DB,
        campaign=_campaign(),
        prospect=p,
        inbound_text=f"Perfecto. Mi mail es {MIA_MAIL}.",
        reply_objective=None,
        sig=None,
        channel="whatsapp",
    )
    assert d1.action == "ask_slot"
    assert MIA_MAIL in d1.reply_body.lower()
    assert "mail" not in d1.reply_body.lower().split("anoto")[-1][:20] or "horario" in d1.reply_body.lower()
    assert prospect_booking_email(p) == MIA_MAIL

    d2 = resolve_inbound_scheduling_reply(
        FAKE_DB,
        campaign=_campaign(),
        prospect=p,
        inbound_text="El lunes a las 15 hs estaría bien",
        reply_objective=None,
        sig=None,
        channel="whatsapp",
    )
    assert book_fn.called
    assert d2.action == "booked"
    assert MIA_MAIL in d2.reply_body.lower()
    assert "meet.google.com" in d2.reply_body
    assert "me pasás tu mail" not in d2.reply_body.lower()


@patch("app.services.meeting_booking._conversation_day_context", return_value=None)
@patch("app.services.meeting_booking._active_meeting_row", return_value=None)
@patch("app.services.meeting_booking._book_with_calendar_availability")
def test_mia_ya_te_lo_pase_does_not_reask_mail(book_fn, _active, _ctx):
    p = _prospect(email=MIA_MAIL, email_source="prospect")
    sync_commercial_facts(
        p,
        f"Mi mail es {MIA_MAIL}",
        timezone="America/Argentina/Buenos_Aires",
    )
    book_fn.return_value = _booking_ok()

    d = resolve_inbound_scheduling_reply(
        FAKE_DB,
        campaign=_campaign(),
        prospect=p,
        inbound_text="Ya te lo pasé",
        reply_objective=None,
        sig=None,
        channel="whatsapp",
    )
    assert "me pasás tu mail" not in (d.reply_body or "").lower()
    assert d.action in ("ask_slot", "booked", "ask_email")
    if d.action == "ask_slot":
        assert MIA_MAIL in d.reply_body.lower()


def test_inbound_requires_orchestrator_on_ya_te_lo_pase():
    p = _prospect(email=MIA_MAIL, email_source="prospect")
    sync_commercial_facts(p, MIA_MAIL, timezone="America/Argentina/Buenos_Aires")
    assert inbound_requires_orchestrator(p, "Ya te lo pasé") is True


@patch("app.services.meeting_booking._conversation_day_context", return_value=None)
@patch("app.services.meeting_booking._active_meeting_row", return_value=None)
@patch("app.services.meeting_booking._book_with_calendar_availability")
def test_email_and_slot_same_message_books(book_fn, _active, _ctx):
    p = _prospect()
    book_fn.return_value = _booking_ok()
    d = resolve_inbound_scheduling_reply(
        FAKE_DB,
        campaign=_campaign(),
        prospect=p,
        inbound_text=f"El lunes 15 hs, mail {MIA_MAIL}",
        reply_objective=None,
        sig=None,
        channel="whatsapp",
    )
    assert book_fn.called
    assert d.action == "booked"


@patch("app.services.meeting_booking._conversation_day_context", return_value=None)
@patch("app.services.meeting_booking._active_meeting_row", return_value=None)
@patch("app.services.meeting_booking._book_with_calendar_availability")
def test_slot_busy_offers_alternatives_not_fake_confirm(book_fn, _active, _ctx):
    p = _prospect(email=MIA_MAIL, email_source="prospect")
    book_fn.return_value = {
        "calendar_created": False,
        "slot_busy": True,
        "alternatives_reply": "Ese horario no me queda libre. ¿Te sirve martes 10?",
        "alternative_slots": [],
    }
    d = resolve_inbound_scheduling_reply(
        FAKE_DB,
        campaign=_campaign(),
        prospect=p,
        inbound_text="El lunes a las 15 hs",
        reply_objective=None,
        sig=None,
        channel="whatsapp",
    )
    assert d.action == "alternatives"
    assert "te agendé" not in (d.reply_body or "").lower()


@patch("app.services.meeting_booking._conversation_day_context", return_value=None)
@patch("app.services.meeting_booking._active_meeting_row", return_value=None)
@patch("app.services.meeting_booking._book_with_calendar_availability")
def test_calendar_reconnect_no_fake_invite_sent(book_fn, _active, _ctx):
    p = _prospect(email=MIA_MAIL, email_source="prospect")
    book_fn.return_value = {
        "calendar_created": False,
        "requires_calendar_reconnect": True,
        "operator_alert": "reconectar",
    }
    d = resolve_inbound_scheduling_reply(
        FAKE_DB,
        campaign=_campaign(),
        prospect=p,
        inbound_text="El lunes a las 15 hs",
        reply_objective=None,
        sig=None,
        channel="whatsapp",
    )
    assert d.action == "booking_failed"
    assert d.reply_body is None or "te mandé la invitación" not in (d.reply_body or "").lower()
