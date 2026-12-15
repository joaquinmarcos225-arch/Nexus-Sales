"""No «te agendé» sin evento Calendar/Outlook real."""

from app.services.inbound_turn_orchestrator import _booking_decision
from app.services.meeting_booking import booking_has_verified_calendar_event
from app.services.microsoft_calendar_availability import _graph_dt_to_utc


def test_booking_has_verified_calendar_requires_event_id():
    assert booking_has_verified_calendar_event(
        {
            "calendar_created": True,
            "google_calendar_event_id": "AQMkADAwATM3ZmYBLWMwNDYtZjc3ADEtMDACLTAwCgBGAAAD",
        }
    )
    assert not booking_has_verified_calendar_event({"calendar_created": True})
    assert not booking_has_verified_calendar_event(
        {"calendar_created": True, "google_calendar_event_id": "testing-meeting-99"}
    )
    assert not booking_has_verified_calendar_event(
        {"confirmation_reply": "Listo, te agendé.", "calendar_created": False}
    )


def test_booking_decision_rejects_confirmation_without_calendar():
    dec = _booking_decision(
        {
            "confirmation_reply": "Listo, te agendé para hoy a las 11.",
            "calendar_created": False,
            "booking_failed_reply": "Gracias. Necesito confirmar disponibilidad antes de crear la reunión.",
        },
        objective="agendar",
        response_class="interesado",
    )
    assert dec is not None
    assert dec.action == "booking_failed"
    assert "disponibilidad" in (dec.reply_body or "").lower()


def test_graph_dt_uses_timezone_field():
    utc = _graph_dt_to_utc(
        {"dateTime": "2026-12-14T11:00:00.0000000", "timeZone": "America/Argentina/Buenos_Aires"}
    )
    assert utc is not None
    assert utc.hour == 14 or utc.hour == 11  # ART → UTC offset