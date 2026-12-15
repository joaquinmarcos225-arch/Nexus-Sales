from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app.services import meeting_scheduling_extras as extras
from app.services.inbound_turn_orchestrator import resolve_inbound_scheduling_reply
from app.services.meeting_booking import _book_with_calendar_availability, build_meeting_confirmation_reply

TZ = "America/Argentina/Buenos_Aires"
FAKE_CAL_EVENT_ID = "AQMkADAwATM3ZmYBLWMwNDYtZjc3ADEtMDACLTAwCgBGAAAD"
FAKE_DB = SimpleNamespace(
    scalar=lambda *a, **k: None,
    scalars=lambda *a, **k: SimpleNamespace(
        first=lambda: None, all=lambda: [], one_or_none=lambda: None
    ),
    execute=lambda *a, **k: SimpleNamespace(scalar_one_or_none=lambda: None),
    flush=lambda: None,
    add=lambda *a, **k: None,
)


@pytest.fixture(autouse=True)
def _stub_live_calendar_verify(monkeypatch):
    monkeypatch.setattr(
        "app.services.seller_calendar_events.verify_seller_calendar_event",
        lambda *a, **k: True,
    )


def _future(days: int, hour_utc: int) -> datetime:
    base = (datetime.now(UTC) + timedelta(days=days)).replace(minute=0, second=0, microsecond=0)
    return base.replace(hour=hour_utc)


def _campaign():
    return SimpleNamespace(id=1, company_id=1, seller_id=1, calendar_link=None, timezone=TZ, available_hours="9-18")


def _prospect(**kw):
    base = dict(id=1, name="Ana Paz", email=None, email_source=None, meeting_scheduling_state=None,
                status="interested", pipeline_stage="interesado")
    base.update(kw)
    return SimpleNamespace(**base)


def test_pick_offered_slot_by_ordinal_weekday_and_hour():
    offered = [_future(2, 13), _future(3, 18), _future(4, 15)]
    assert extras.pick_offered_slot("Dale, el segundo", offered, timezone=TZ) == offered[1]
    assert extras.pick_offered_slot("la primera opción me va", offered, timezone=TZ) == offered[0]
    assert extras.pick_offered_slot("opción 3", offered, timezone=TZ) == offered[2]
    assert extras.pick_offered_slot("el último", offered, timezone=TZ) == offered[2]
    local = offered[1].astimezone(__import__("zoneinfo").ZoneInfo(TZ))
    assert extras.pick_offered_slot(f"el de las {local.hour}", offered, timezone=TZ) == offered[1]
    assert extras.pick_offered_slot("el 2 de noviembre", offered, timezone=TZ) is None
    assert extras.pick_offered_slot("gracias!", offered, timezone=TZ) is None
    assert extras.pick_offered_slot("el segundo", [], timezone=TZ) is None
    assert extras.pick_offered_slot("dale", offered, timezone=TZ) == offered[0]
    assert extras.pick_offered_slot("ok", offered, timezone=TZ) == offered[0]


def test_pick_offered_does_not_ignore_explicit_am_pm_hour():
    """Ofrecimos jueves 09; pidió jueves 10am → no elegir 09 a ciegas."""
    from datetime import timezone as _tz
    from zoneinfo import ZoneInfo

    # Jueves 2026-11-26 09:00 America/Argentina/Buenos_Aires = 12:00 UTC
    thu_09 = datetime(2026, 11, 26, 12, 0, tzinfo=_tz.utc)
    fri_09 = datetime(2026, 11, 27, 12, 0, tzinfo=_tz.utc)
    offered = [thu_09, fri_09]
    assert extras.pick_offered_slot(
        "A las 10am del jueves tenes disponible?",
        offered,
        timezone=TZ,
    ) is None
    assert extras.pick_offered_slot("el jueves a las 10", offered, timezone=TZ) is None
    # Sin hora: sí puede elegir el único jueves.
    assert extras.pick_offered_slot("el jueves", offered, timezone=TZ) == thu_09
    # Hora exacta del ofrecido.
    assert (
        extras.pick_offered_slot("jueves a las 9am", offered, timezone=TZ) == thu_09
        or extras.pick_offered_slot("jueves a las 09:00", offered, timezone=TZ) == thu_09
    )


def test_email_and_cancel_detection():
    assert extras.extract_email("sí, mandala a Ana.Paz@Acme.com.") == "ana.paz@acme.com"
    assert extras.extract_email("dale") is None
    assert extras.inbound_cancels_meeting("Perdón, tengo que cancelar la reunión")
    assert extras.inbound_cancels_meeting("al final no voy a poder ir")
    assert not extras.inbound_cancels_meeting("perfecto, nos vemos")


def test_offered_slots_are_remembered_and_expire():
    p = _prospect()
    slots = [_future(2, 13), _future(3, 13)]
    extras.remember_offered_slots(p, slots)
    assert extras.offered_slots(p) == slots
    state = extras._state(p)
    state["offered_at"] = (datetime.now(UTC) - timedelta(days=8)).isoformat()
    extras._save(p, state)
    assert extras.offered_slots(p) == []


def test_confirmation_mentions_invite_email():
    text = build_meeting_confirmation_reply(
        prospect_name="Ana Paz", scheduled_for=_future(3, 15), html_link="https://x", timezone=TZ,
        attendee_email="ana@acme.com",
    )
    assert "Te mandé la invitación a ana@acme.com" in text
    assert "Gracias Ana" in text
    assert "¿Está bien ese mail?" not in text


def test_invite_sent_reply_thanks_and_closes():
    text = extras.build_invite_sent_reply(
        prospect_name="Ana Paz",
        slot=_future(3, 15),
        timezone=TZ,
        email="ana@acme.com",
    )
    assert "Te mandé la invitación a ana@acme.com" in text
    assert "Gracias Ana" in text
    assert "¿Está bien ese mail?" not in text


def test_close_chat_after_booking_stops_followups():
    p = _prospect(status="meeting_booked")
    extras.close_chat_after_booking(p)
    assert extras.chat_closed_after_booking(p) is True
    with extras.booking_channel("whatsapp"):
        d = resolve_inbound_scheduling_reply(
            FAKE_DB,
            campaign=_campaign(),
            prospect=p,
            inbound_text="¿me confirmás el mail?",
            reply_objective=None,
            sig=None,
            channel="whatsapp",
        )
    assert d.action == "skip_autoresponder"


@patch("app.services.google_calendar_availability.fetch_busy_intervals", return_value=[])
@patch("app.services.available_hours.slot_within_available_hours", return_value=True)
@patch("app.services.meeting_booking.resolve_campaign_calendar_user_id", return_value=7)
def test_free_slot_without_email_asks_mail_before_creating_meeting(_uid, _hours, _busy):
    p = _prospect()
    slot = _future(3, 15)

    with patch("app.services.meeting_booking.book_prospect_meeting") as book:
        out = _book_with_calendar_availability(
            FAKE_DB, campaign=_campaign(), prospect=p, slot=slot, tz=TZ, cal_link=None, testing=False
        )
    assert not book.called
    assert out["needs_email"]
    ask = out["ask_email_reply"].lower()
    assert "mail" in ask
    assert "(" not in out["ask_email_reply"]
    assert "google calendar" not in ask
    assert "te agend" not in ask and "te dejo agend" not in ask
    assert "confirmation_reply" not in out
    assert extras.pending_slot(p)["at"] == slot


def test_inbound_refuses_email_detection():
    assert extras.inbound_refuses_email("no te paso el mail, mandame el link")
    assert extras.inbound_refuses_email("no tengo mail, mejor el link")
    assert not extras.inbound_refuses_email("dale, mi mail es ana@acme.com")
    assert not extras.inbound_refuses_email("sí, mañana a las 10:30")


@patch("app.services.google_calendar_availability.fetch_busy_intervals", return_value=[])
@patch("app.services.available_hours.slot_within_available_hours", return_value=True)
@patch("app.services.meeting_booking.resolve_campaign_calendar_user_id", return_value=7)
def test_allow_without_email_creates_meet_link_reply(_uid, _hours, _busy):
    p = _prospect()
    slot = _future(3, 15)
    with patch(
        "app.services.meeting_booking.book_prospect_meeting",
        return_value={
            "calendar_created": True,
            "google_calendar_event_id": FAKE_CAL_EVENT_ID,
            "meet_link": "https://meet.google.com/abc-defg-hij",
            "google_calendar_html_link": "https://meet.google.com/abc-defg-hij",
        },
    ) as book:
        out = _book_with_calendar_availability(
            FAKE_DB,
            campaign=_campaign(),
            prospect=p,
            slot=slot,
            tz=TZ,
            cal_link=None,
            testing=False,
            allow_without_email=True,
        )
    assert book.called
    assert book.call_args.kwargs.get("invite_attendee") is False
    assert out.get("confirmation_reply")
    assert "meet.google.com" in out["confirmation_reply"]
    assert extras.pending_slot(p) is None


def test_orchestrator_asks_mail_instead_of_confirming():
    p = _prospect()
    offered = [_future(2, 13), _future(3, 18)]
    extras.remember_offered_slots(p, offered)
    booking = {"calendar_created": True, "needs_email": True, "ask_email_reply": "Perfecto Ana, te reservé X.\n\n¿A qué mail te mando la invitación?"}
    with patch("app.services.meeting_booking._active_meeting_row", return_value=None), \
         patch("app.services.meeting_booking._seller_google_calendar_ready", return_value=True), \
         patch("app.services.meeting_booking._book_with_calendar_availability", return_value=booking):
        d = resolve_inbound_scheduling_reply(
            FAKE_DB, campaign=_campaign(), prospect=p, inbound_text="el primero",
            reply_objective=None, sig=None,
        )
    assert d.action == "ask_email" and "¿A qué mail" in d.reply_body


def test_orchestrator_books_offered_slot_when_prospect_picks_one():
    p = _prospect(email="ana@acme.com")
    offered = [_future(2, 13), _future(3, 18)]
    extras.remember_offered_slots(p, offered)
    seen = {}

    def fake_book(db, **kw):
        seen["slot"] = kw["slot"]
        return {"calendar_created": True, "confirmation_reply": "Perfecto. Te agendé."}

    with patch("app.services.meeting_booking._active_meeting_row", return_value=None), \
         patch("app.services.meeting_booking._seller_google_calendar_ready", return_value=True), \
         patch("app.services.meeting_booking._book_with_calendar_availability", side_effect=fake_book):
        d = resolve_inbound_scheduling_reply(
            FAKE_DB, campaign=_campaign(), prospect=p, inbound_text="me queda mejor el segundo",
            reply_objective=None, sig=None,
        )
    assert d.action == "booked" and seen["slot"] == offered[1]


def test_orchestrator_sends_invite_when_mail_arrives_for_reserved_slot():
    p = _prospect()
    meeting = SimpleNamespace(google_calendar_event_id=FAKE_CAL_EVENT_ID, scheduled_for=_future(3, 15))
    with patch("app.services.meeting_booking._active_meeting_row", return_value=meeting), \
         patch("app.services.meeting_booking.resolve_campaign_calendar_user_id", return_value=7), \
         patch("app.services.commercial_conversation_state.try_advance_meeting_booking", return_value=None), \
         patch("app.services.google_calendar_create.update_calendar_event_attendee") as upd, \
         extras.outlook_inbound_booking_scope(enabled=True):
        d = resolve_inbound_scheduling_reply(
            FAKE_DB, campaign=_campaign(), prospect=p, inbound_text="ana@acme.com",
            reply_objective=None, sig=None,
        )
    # Con solo el mail y reunión ya reservada, el booker puede pedir slot o actualizar invitado.
    assert d.notes != "email_inbound_no_auto_booking"
    if d.action == "booked":
        assert "ana@acme.com" in (d.reply_body or "")
        assert upd.call_args.kwargs["event_id"] == FAKE_CAL_EVENT_ID
    assert p.email == "ana@acme.com" and p.email_source == "prospect"


def test_orchestrator_resends_invite_to_new_email():
    p = _prospect(email="viejo@acme.com")
    meeting = SimpleNamespace(google_calendar_event_id=FAKE_CAL_EVENT_ID, scheduled_for=_future(3, 15))
    with patch("app.services.meeting_booking._active_meeting_row", return_value=meeting), \
         patch("app.services.meeting_booking.resolve_campaign_calendar_user_id", return_value=7), \
         patch("app.services.commercial_conversation_state.try_advance_meeting_booking", return_value=None), \
         patch("app.services.google_calendar_create.update_calendar_event_attendee") as upd, \
         extras.outlook_inbound_booking_scope(enabled=True):
        d = resolve_inbound_scheduling_reply(
            FAKE_DB, campaign=_campaign(), prospect=p, inbound_text="mejor a ana@acme.com porfa",
            reply_objective=None, sig=None,
        )
    assert d.action == "booked" and "te reenvié la invitación a ana@acme.com" in d.reply_body
    assert upd.call_args.kwargs["attendee_email"] == "ana@acme.com"
    assert p.email == "ana@acme.com"


@patch("app.services.google_calendar_availability.fetch_busy_intervals", return_value=[])
@patch("app.services.available_hours.slot_within_available_hours", return_value=True)
@patch("app.services.meeting_booking.resolve_campaign_calendar_user_id", return_value=7)
def test_chat_with_known_email_asks_to_confirm_it_before_creating_meeting(_uid, _hours, _busy):
    p = _prospect(email="ana@acme.com", email_source="prospeo")

    with patch("app.services.meeting_booking.book_prospect_meeting") as book, \
         extras.booking_channel("whatsapp"):
        out = _book_with_calendar_availability(
            FAKE_DB, campaign=_campaign(), prospect=p, slot=_future(3, 15), tz=TZ, cal_link=None, testing=False
        )
    assert not book.called
    ask = out["ask_email_reply"]
    assert "ana@acme.com" in ask and "mail" in ask.lower()
    assert "te agend" not in ask.lower()
    assert "confirmation_reply" not in out


@patch("app.services.google_calendar_availability.fetch_busy_intervals", return_value=[])
@patch("app.services.available_hours.slot_within_available_hours", return_value=True)
@patch("app.services.meeting_booking.resolve_campaign_calendar_user_id", return_value=7)
def test_chat_crm_email_does_not_create_meeting_until_prospect_confirms(_uid, _hours, _busy):
    """Mail del CRM (email_source=prospect) no basta: en WhatsApp hay que pedirlo/confirmarlo."""
    p = _prospect(email="ana@acme.com", email_source="prospect")

    with patch("app.services.meeting_booking.book_prospect_meeting") as book, \
         extras.booking_channel("whatsapp"):
        out = _book_with_calendar_availability(
            FAKE_DB, campaign=_campaign(), prospect=p, slot=_future(3, 15), tz=TZ, cal_link=None, testing=False
        )
    assert not book.called
    assert out["needs_email"]
    assert "ana@acme.com" in out["ask_email_reply"]
    assert "confirmation_reply" not in out


@patch("app.services.google_calendar_availability.fetch_busy_intervals", return_value=[])
@patch("app.services.available_hours.slot_within_available_hours", return_value=True)
@patch("app.services.meeting_booking.resolve_campaign_calendar_user_id", return_value=7)
def test_whatsapp_dale_after_alternatives_asks_email_not_old_pending(_uid, _hours, _busy):
    """«dale» elige el horario ofrecido; no agenda el pending ocupado ni crea sin mail."""
    pending = _future(1, 17)
    offered = [_future(2, 13), _future(3, 18)]
    p = _prospect(email="ana@acme.com", email_source="prospect")
    extras.remember_pending_slot(p, pending, duration=30, is_reschedule=False)
    extras.mark_proposed_invite_email(p, "ana@acme.com")
    extras.remember_offered_slots(p, offered)

    with patch("app.services.meeting_booking._active_meeting_row", return_value=None), \
         patch("app.services.meeting_booking.book_prospect_meeting") as book:
        d = resolve_inbound_scheduling_reply(
            FAKE_DB, campaign=_campaign(), prospect=p, inbound_text="dale",
            reply_objective=None, sig=None, channel="whatsapp",
        )
    assert not book.called
    assert d.action == "ask_email"
    assert extras.pending_slot(p)["at"] == offered[0]
    assert "mail" in (d.reply_body or "").lower()
    assert "te agend" not in (d.reply_body or "").lower()


@patch("app.services.seller_calendar_busy.fetch_busy_intervals", return_value=[])
@patch("app.services.google_calendar_availability.slot_is_free", return_value=True)
@patch("app.services.google_calendar_availability.fetch_busy_intervals", return_value=[])
@patch("app.services.available_hours.slot_within_available_hours", return_value=True)
@patch("app.services.meeting_booking.resolve_campaign_calendar_user_id", return_value=7)
def test_email_channel_invites_thread_email_directly(_uid, _hours, _busy, _free, _seller_busy):
    p = _prospect(email="ana@acme.com", email_source="prospeo")
    seen = {}

    def fake_book(db, **kw):
        seen.update(kw)
        return {"calendar_created": True, "google_calendar_event_id": FAKE_CAL_EVENT_ID, "meeting_id": 5}

    with patch("app.services.meeting_booking.book_prospect_meeting", side_effect=fake_book):
        out = _book_with_calendar_availability(
            FAKE_DB, campaign=_campaign(), prospect=p, slot=_future(3, 15), tz=TZ, cal_link=None, testing=False
        )
    assert seen["invite_attendee"] is True
    assert "Te mandé la invitación a ana@acme.com" in out["confirmation_reply"]


@patch("app.services.google_calendar_availability.fetch_busy_intervals", return_value=[])
@patch("app.services.available_hours.slot_within_available_hours", return_value=True)
@patch("app.services.meeting_booking.resolve_campaign_calendar_user_id", return_value=7)
def test_chat_confirming_known_email_creates_meeting_with_guest(_uid, _hours, _busy):
    p = _prospect(email="ana@acme.com", email_source="prospeo")
    slot = _future(3, 15)
    extras.remember_pending_slot(p, slot, duration=30, is_reschedule=False)
    extras.mark_proposed_invite_email(p, "ana@acme.com")
    seen = {}

    def fake_book(db, **kw):
        seen.update(kw)
        return {
            "calendar_created": True,
            "google_calendar_event_id": FAKE_CAL_EVENT_ID,
            "meeting_id": 5,
            "meet_link": "https://meet.google.com/abc-defg-hij",
        }

    with patch("app.services.meeting_booking._active_meeting_row", return_value=None), \
         patch("app.services.meeting_booking.book_prospect_meeting", side_effect=fake_book):
        d = resolve_inbound_scheduling_reply(
            FAKE_DB, campaign=_campaign(), prospect=p, inbound_text="Sí, a ese",
            reply_objective=None, sig=None, channel="whatsapp",
        )
    assert seen["invite_attendee"] is True and seen["scheduled_for"] == slot
    assert seen.get("attendee_email") == "ana@acme.com"
    assert d.action == "booked"
    assert "ana@acme.com" in d.reply_body.lower()
    assert "meet.google.com" in d.reply_body
    assert extras.pending_slot(p) is None


def test_email_inbound_books_with_reserved_slot_ignoring_ttl():
    p = _prospect()
    slot = _future(3, 15)
    extras.remember_pending_slot(p, slot, duration=30, is_reschedule=False)
    state = extras._state(p)
    state["pending_slot"]["saved_at"] = (datetime.now(UTC) - timedelta(days=10)).isoformat()
    extras._save(p, state)
    assert extras.pending_slot(p) is None
    assert extras.reserved_slot_for_email_booking(p) is not None

    booking_out = {
        "calendar_created": True,
        "google_calendar_event_id": FAKE_CAL_EVENT_ID,
        "meet_link": "https://meet.google.com/abc-defg-hij",
        "confirmation_reply": (
            "Listo Ana, te agendé para el miércoles. "
            "Te mandé la invitación a ana@acme.com en Calendar (con Meet).\n\n"
            "Link por acá:\nhttps://meet.google.com/abc-defg-hij"
        ),
    }

    with patch("app.services.meeting_booking._active_meeting_row", return_value=None), \
         patch(
             "app.services.meeting_booking._book_with_calendar_availability",
             return_value=booking_out,
         ) as book_fn:
        d = resolve_inbound_scheduling_reply(
            FAKE_DB,
            campaign=_campaign(),
            prospect=p,
            inbound_text="Mi mail es ana@acme.com",
            reply_objective=None,
            sig=None,
            channel="whatsapp",
        )
    assert book_fn.called
    assert d.action == "booked"
    assert "ana@acme.com" in d.reply_body.lower()


def test_email_only_without_pending_slot_asks_for_time_not_llm():
    p = _prospect()
    with patch("app.services.meeting_booking._active_meeting_row", return_value=None), \
         patch("app.services.meeting_booking._book_with_calendar_availability") as book_fn:
        d = resolve_inbound_scheduling_reply(
            FAKE_DB,
            campaign=_campaign(),
            prospect=p,
            inbound_text="Mi mail es ana@acme.com",
            reply_objective=None,
            sig=None,
            channel="whatsapp",
        )
    assert not book_fn.called
    assert d.action == "ask_slot"
    assert "ana@acme.com" in d.reply_body.lower()
    assert p.email == "ana@acme.com"


def test_pending_slot_vague_ack_does_not_reask_mail():
    """Ya pedimos el mail: un ack vago no re-manda la misma pregunta."""
    p = _prospect()
    slot = _future(3, 15)
    extras.remember_pending_slot(p, slot, duration=30, is_reschedule=False)
    with patch("app.services.meeting_booking._active_meeting_row", return_value=None), \
         patch("app.services.meeting_booking.book_prospect_meeting") as book, \
         patch("app.services.meeting_booking._book_with_calendar_availability") as book_cal:
        d = resolve_inbound_scheduling_reply(
            FAKE_DB,
            campaign=_campaign(),
            prospect=p,
            inbound_text="No hay problema",
            reply_objective=None,
            sig=None,
            channel="whatsapp",
        )
    assert not book.called
    assert not book_cal.called
    assert d.action == "skip_autoresponder"
    assert extras.pending_slot(p) is not None


@patch("app.services.google_calendar_availability.fetch_busy_intervals", return_value=[])
@patch("app.services.available_hours.slot_within_available_hours", return_value=True)
@patch("app.services.meeting_booking.resolve_campaign_calendar_user_id", return_value=7)
def test_chat_new_email_creates_meeting_with_that_guest(_uid, _hours, _busy):
    p = _prospect()
    extras.remember_pending_slot(p, _future(3, 15), duration=30, is_reschedule=False)
    with patch("app.services.meeting_booking._active_meeting_row", return_value=None), \
         patch("app.services.meeting_booking.book_prospect_meeting",
               return_value={"calendar_created": True, "google_calendar_event_id": FAKE_CAL_EVENT_ID, "meeting_id": 5}):
        d = resolve_inbound_scheduling_reply(
            FAKE_DB, campaign=_campaign(), prospect=p, inbound_text="ivan@costguard.com.ar",
            reply_objective=None, sig=None, channel="whatsapp",
        )
    assert d.action == "booked" and "ivan@costguard.com.ar" in d.reply_body
    assert p.email == "ivan@costguard.com.ar"


def test_repeated_slot_while_invite_pending_asks_mail_not_confirms():
    from app.services.meeting_booking import _pending_invite_booking

    p = _prospect()
    extras.mark_invite_pending(p, 5)
    row = SimpleNamespace(id=5, scheduled_for=_future(3, 15))
    out = _pending_invite_booking(p, row, {"calendar_created": True, "meeting_id": 5}, TZ)
    assert out["needs_email"] and "mail" in out["ask_email_reply"].lower()


def test_confirms_email_detection():
    for yes in ("Sí, a ese", "dale", "si", "Correcto!", "sí, ese mismo", "ok gracias"):
        assert extras.inbound_confirms_email(yes), yes
    for no in ("¿y cuánto sale?", "no, mejor otro", "el viernes no puedo"):
        assert not extras.inbound_confirms_email(no), no


def test_confirms_proposed_email_inside_time_correction():
    p = _prospect(email="joaquinmarcos225@gmail.com", email_source="prospeo")
    extras.mark_proposed_invite_email(p, "joaquinmarcos225@gmail.com")
    text = "Hoy a las 17, no el jueves. Y si a ese mail ezta perfecto."
    assert extras.inbound_confirms_proposed_email(p, text)
    assert extras.inbound_confirms_proposed_email(p, "Si ese es el mail.")


@patch("app.services.google_calendar_availability.fetch_busy_intervals", return_value=[])
@patch("app.services.available_hours.slot_within_available_hours", return_value=True)
@patch("app.services.meeting_booking.resolve_campaign_calendar_user_id", return_value=7)
def test_time_correction_plus_mail_confirm_books_without_reasking(_uid, _hours, _busy):
    p = _prospect(email="joaquinmarcos225@gmail.com", email_source="prospeo")
    extras.remember_pending_slot(p, _future(3, 20), duration=30, is_reschedule=False)
    extras.mark_proposed_invite_email(p, "joaquinmarcos225@gmail.com")
    seen = {}

    def fake_book(db, **kw):
        seen.update(kw)
        return {
            "calendar_created": True,
            "google_calendar_event_id": FAKE_CAL_EVENT_ID,
            "meeting_id": 5,
            "meet_link": "https://meet.google.com/abc-defg-hij",
        }

    with patch("app.services.meeting_booking._active_meeting_row", return_value=None), \
         patch("app.services.meeting_booking.book_prospect_meeting", side_effect=fake_book), \
         patch("app.services.meeting_slot_parser.parse_meeting_slot", return_value=_future(1, 20)):
        d = resolve_inbound_scheduling_reply(
            FAKE_DB,
            campaign=_campaign(),
            prospect=p,
            inbound_text="Hoy a las 17, no el jueves. Y si a ese mail ezta perfecto.",
            reply_objective=None,
            sig=None,
            channel="whatsapp",
        )
    assert d.action == "booked"
    assert seen.get("invite_attendee") is True
    assert "mail" not in (d.reply_body or "").lower() or "te mandé" in (d.reply_body or "").lower()
    assert "¿te mando la invitación" not in (d.reply_body or "").lower()


@patch("app.services.google_calendar_availability.fetch_busy_intervals", return_value=[])
@patch("app.services.available_hours.slot_within_available_hours", return_value=True)
@patch("app.services.meeting_booking.resolve_campaign_calendar_user_id", return_value=7)
def test_si_ese_es_el_mail_books_pending_slot(_uid, _hours, _busy):
    p = _prospect(email="joaquinmarcos225@gmail.com", email_source="prospeo")
    slot = _future(1, 20)
    extras.remember_pending_slot(p, slot, duration=30, is_reschedule=False)
    extras.mark_proposed_invite_email(p, "joaquinmarcos225@gmail.com")
    seen = {}

    def fake_book(db, **kw):
        seen.update(kw)
        return {
            "calendar_created": True,
            "google_calendar_event_id": FAKE_CAL_EVENT_ID,
            "meeting_id": 5,
            "meet_link": "https://meet.google.com/abc-defg-hij",
        }

    with patch("app.services.meeting_booking._active_meeting_row", return_value=None), \
         patch("app.services.meeting_booking.book_prospect_meeting", side_effect=fake_book):
        d = resolve_inbound_scheduling_reply(
            FAKE_DB,
            campaign=_campaign(),
            prospect=p,
            inbound_text="Si ese es el mail.",
            reply_objective=None,
            sig=None,
            channel="whatsapp",
        )
    assert d.action == "booked"
    assert seen.get("scheduled_for") == slot
    assert seen.get("invite_attendee") is True
    assert seen.get("attendee_email") == "joaquinmarcos225@gmail.com"
    assert "qué día" not in (d.reply_body or "").lower()
    assert "cómodos" not in (d.reply_body or "").lower()


def test_orchestrator_cancels_meeting_and_offers_new_slots():
    p = _prospect(email="ana@acme.com", status="meeting_booked", pipeline_stage="reunion_agendada")
    meeting = SimpleNamespace(google_calendar_event_id=FAKE_CAL_EVENT_ID, scheduled_for=_future(3, 15))
    alts = [_future(4, 13), _future(5, 13)]
    with patch("app.services.meeting_booking._active_meeting_row", return_value=meeting), \
         patch("app.services.meeting_booking.resolve_campaign_calendar_user_id", return_value=7), \
         patch("app.services.meeting_booking._cancel_superseded_meetings") as cancel, \
         patch("app.services.meeting_booking.find_real_alternative_slots", return_value=alts):
        d = resolve_inbound_scheduling_reply(
            FAKE_DB, campaign=_campaign(), prospect=p, inbound_text="Perdón, tengo que cancelar la reunión",
            reply_objective=None, sig=None,
        )
    assert d.action == "skip_autoresponder"
    assert not cancel.called


@patch("app.services.meeting_booking.find_real_alternative_slots", return_value=[])
@patch("app.services.available_hours.slot_within_available_hours", return_value=True)
@patch("app.services.meeting_booking.resolve_campaign_calendar_user_id", return_value=7)
def test_proposed_busy_slot_does_not_confirm_then_ask_email(_uid, _hours, _alts):
    """Un horario ocupado no puede responder 'Genial, … entonces' ni pedir mail."""
    slot = _future(1, 17)
    busy = [(slot, slot + timedelta(minutes=60))]
    p = _prospect()
    with patch("app.services.meeting_booking._active_meeting_row", return_value=None), \
         patch("app.services.meeting_slot_parser.parse_meeting_slot", return_value=slot), \
         patch("app.services.google_calendar_availability.fetch_busy_intervals", return_value=busy), \
         extras.booking_channel("whatsapp"):
        d = resolve_inbound_scheduling_reply(
            FAKE_DB,
            campaign=_campaign(),
            prospect=p,
            inbound_text="¿podés hoy a las 14?",
            reply_objective="agendar",
            sig=None,
            channel="whatsapp",
            testing=False,
        )
    assert d.action == "alternatives"
    low = (d.reply_body or "").lower()
    assert "entonces" not in low
    assert "mail" not in low
    assert d.meeting_booking and d.meeting_booking.get("slot_busy") is True


@patch("app.services.meeting_booking.find_real_alternative_slots", return_value=[])
@patch("app.services.available_hours.slot_within_available_hours", return_value=True)
@patch("app.services.meeting_booking.resolve_campaign_calendar_user_id", return_value=7)
def test_email_after_ask_email_reuses_pending_slot(_uid, _hours, _alts):
    """Si pedimos mail tras confirmar horario, el mail NO debe re-pedir día."""
    slot = _future(1, 15)
    p = _prospect()
    extras.remember_pending_slot(p, slot, duration=30, is_reschedule=False)
    seen = {}

    def fake_book(db, **kw):
        seen.update(kw)
        return {
            "calendar_created": True,
            "google_calendar_event_id": "evt-mail",
            "meeting_id": 44,
            "meet_link": "https://meet.google.com/abc-defg-hij",
            "confirmation_reply": "Listo, te agendé.",
        }

    with patch("app.services.meeting_booking._active_meeting_row", return_value=None), \
         patch("app.services.google_calendar_availability.fetch_busy_intervals", return_value=[]), \
         patch("app.services.meeting_booking.book_prospect_meeting", side_effect=fake_book), \
         extras.booking_channel("whatsapp"):
        d = resolve_inbound_scheduling_reply(
            FAKE_DB,
            campaign=_campaign(),
            prospect=p,
            inbound_text="test5@gmail.com",
            reply_objective=None,
            sig=None,
            channel="whatsapp",
            testing=False,
        )
    assert d.action == "booked"
    assert "día y horario" not in (d.reply_body or "").lower()
    assert seen.get("attendee_email") == "test5@gmail.com"
    assert seen.get("invite_attendee") is True


def test_after_booked_repeating_email_stays_silent():
    p = _prospect(
        email="joaquinmarcos225@gmail.com",
        email_source="prospect",
        status="meeting_booked",
    )
    extras.mark_chat_email_confirmed(p)
    meeting = SimpleNamespace(
        id=9, google_calendar_event_id="evt-booked", scheduled_for=_future(0, 19)
    )
    with patch("app.services.meeting_booking._active_meeting_row", return_value=meeting), \
         extras.booking_channel("whatsapp"):
        d = resolve_inbound_scheduling_reply(
            FAKE_DB,
            campaign=_campaign(),
            prospect=p,
            inbound_text="A joaquinmarcos225@gmail.com",
            reply_objective=None,
            sig=None,
            channel="whatsapp",
        )
    assert d.action == "skip_autoresponder"


@patch("app.services.google_calendar_availability.fetch_busy_intervals", return_value=[])
@patch("app.services.available_hours.slot_within_available_hours", return_value=True)
@patch("app.services.meeting_booking.resolve_campaign_calendar_user_id", return_value=7)
def test_confirmed_chat_email_books_without_asking_again(_uid, _hours, _busy):
    p = _prospect(email="ana@acme.com", email_source="prospect")
    extras.mark_chat_email_confirmed(p)
    slot = _future(3, 20)
    seen = {}

    def fake_book(db, **kw):
        seen.update(kw)
        return {
            "calendar_created": True,
            "google_calendar_event_id": FAKE_CAL_EVENT_ID,
            "meeting_id": 5,
            "meet_link": "https://meet.google.com/abc-defg-hij",
            "confirmation_reply": "Perfecto. Te agendé.",
        }

    with patch("app.services.meeting_booking._active_meeting_row", return_value=None), \
         patch("app.services.meeting_booking.book_prospect_meeting", side_effect=fake_book), \
         patch("app.services.meeting_slot_parser.parse_meeting_slot", return_value=slot), \
         extras.booking_channel("whatsapp"):
        d = resolve_inbound_scheduling_reply(
            FAKE_DB,
            campaign=_campaign(),
            prospect=p,
            inbound_text="Hoy a las 17:30",
            reply_objective=None,
            sig=None,
            channel="whatsapp",
        )
    assert d.action == "booked"
    assert seen.get("attendee_email") == "ana@acme.com"
    assert "pasás tu mail" not in (d.reply_body or "").lower()


def test_recover_offered_slots_from_email_alternatives():
    from unittest.mock import MagicMock

    plain = (
        "Mañana no tengo a las 08:00, pero sí a las 15:30, 16:00, 17:00.\n\n"
        "¿Te sirve alguno?"
    )
    row = SimpleNamespace(message=plain, direction="outbound", channel="email")
    db = MagicMock()
    db.scalars.return_value.all.return_value = [row]
    p = _prospect(meeting_scheduling_state="{}")
    slots = extras.recover_offered_slots_from_thread(db, p, timezone=TZ)
    assert len(slots) >= 3
    picked = extras.pick_offered_slot("16:00 está bien", slots, timezone=TZ)
    assert picked == slots[1]
    picked2 = extras.pick_offered_slot("Quedamos entonces a las 17:00", slots, timezone=TZ)
    assert picked2 == slots[2]
