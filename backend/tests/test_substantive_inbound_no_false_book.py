"""Pregunta de producto en mail inbound no debe disparar agenda falsa."""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.services.meeting_scheduling_extras import booking_channel

TZ = "America/Argentina/Buenos_Aires"
UTC = timezone.utc


def test_try_advance_substantive_contame_mas_does_not_book():
    from app.services.commercial_conversation_state import try_advance_meeting_booking

    campaign = SimpleNamespace(
        id=1,
        company_id=1,
        seller_id=1,
        calendar_link=None,
        timezone=TZ,
        available_hours="9-18",
        seller=None,
    )
    prospect = SimpleNamespace(
        id=201,
        name="Joaquin",
        email="joaquin.costguard@outlook.com",
        email_source="enrichment",
        status="replied",
        meeting_scheduling_state=None,
    )
    body = (
        "Me interesa. Contame más sobre Nexus Sales.\n\n"
        "-----Original Message-----\n"
        "From: JJFerni <fernandezjoaquinjose@gmail.com>\n"
        "Sent: Monday, 14 December 2026 02:59:10\n"
        "To: Joaquin Fernandez <joaquin.costguard@outlook.com>\n"
    )
    booked: list[datetime] = []

    def _fake_book(*_args, **kwargs):
        booked.append(kwargs["slot"])
        return {"calendar_created": True, "confirmation_reply": "no"}

    db = MagicMock()
    with (
        patch(
            "app.services.meeting_booking._active_meeting_row",
            return_value=None,
        ),
        patch(
            "app.services.meeting_booking._book_with_calendar_availability",
            side_effect=_fake_book,
        ),
        patch(
            "app.services.inbound_slot_understanding.understand_inbound_slot",
            return_value=SimpleNamespace(
                slot=None,
                asks_our_availability=False,
                confirms_offered_index=None,
            ),
        ),
    ):
        with booking_channel("email"):
            decision = try_advance_meeting_booking(
                db,
                campaign=campaign,  # type: ignore[arg-type]
                prospect=prospect,  # type: ignore[arg-type]
                inbound_text=body,
                testing=True,
            )

    assert decision is None
    assert not booked