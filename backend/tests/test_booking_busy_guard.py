"""Agendar solo si el calendario del vendedor confirma hueco libre."""

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.services.meeting_booking import book_prospect_meeting


def test_book_fails_closed_when_busy_check_raises():
    anchor = datetime(2026, 12, 14, 16, 0, tzinfo=UTC)
    prospect = SimpleNamespace(id=1, name="Ana", email="a@test.com", campaign_id=1)
    campaign = SimpleNamespace(
        id=1,
        company_id=1,
        seller_id=6,
        timezone="America/Argentina/Buenos_Aires",
        available_hours=None,
    )
    db = MagicMock()
    db.execute.return_value.scalar_one_or_none.return_value = prospect
    db.scalars.return_value.all.return_value = []

    with patch(
        "app.services.meeting_booking.resolve_campaign_calendar_user_id",
        return_value=6,
    ), patch(
        "app.services.meeting_booking.default_meeting_title",
        return_value="Reunión",
    ), patch(
        "app.services.seller_calendar_busy.fetch_busy_intervals",
        side_effect=RuntimeError("graph down"),
    ), patch("app.services.meeting_booking.find_real_alternative_slots", return_value=[]):
        out = book_prospect_meeting(
            db,
            campaign=campaign,  # type: ignore[arg-type]
            prospect=prospect,  # type: ignore[arg-type]
            scheduled_for=anchor,
            create_google_event=True,
            testing=False,
            check_availability=False,
        )

    assert out.get("calendar_created") is False
    assert out.get("slot_busy") is True
    assert "verificar el calendario" in (out.get("calendar_error") or "").lower()


def test_book_rejects_when_slot_occupied():
    anchor = datetime(2026, 12, 14, 16, 0, tzinfo=UTC)
    end = datetime(2026, 12, 14, 16, 30, tzinfo=UTC)
    prospect = SimpleNamespace(id=1, name="Ana", email="a@test.com", campaign_id=1)
    campaign = SimpleNamespace(
        id=1,
        company_id=1,
        seller_id=6,
        timezone="America/Argentina/Buenos_Aires",
        available_hours=None,
    )
    db = MagicMock()
    db.execute.return_value.scalar_one_or_none.return_value = prospect
    db.scalars.return_value.all.return_value = []

    with patch(
        "app.services.meeting_booking.resolve_campaign_calendar_user_id",
        return_value=6,
    ), patch(
        "app.services.meeting_booking.default_meeting_title",
        return_value="Reunión",
    ), patch(
        "app.services.seller_calendar_busy.fetch_busy_intervals",
        return_value=[(anchor, end)],
    ), patch(
        "app.services.meeting_booking.find_real_alternative_slots",
        return_value=[datetime(2026, 12, 14, 17, 0, tzinfo=UTC)],
    ):
        out = book_prospect_meeting(
            db,
            campaign=campaign,  # type: ignore[arg-type]
            prospect=prospect,  # type: ignore[arg-type]
            scheduled_for=anchor,
            create_google_event=True,
            testing=False,
            check_availability=False,
        )

    assert out.get("slot_busy") is True
    assert out.get("calendar_created") is False