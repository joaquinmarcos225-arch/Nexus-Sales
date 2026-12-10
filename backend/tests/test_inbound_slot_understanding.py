"""IA-first slot understanding: no pisar hora explícita con un ofrecido distinto."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import patch

from app.services.inbound_slot_understanding import (
    InboundSlotUnderstanding,
    clear_inbound_slot_understanding_cache,
    understand_inbound_slot,
)


TZ = "America/Argentina/Buenos_Aires"
THU_09 = datetime(2026, 11, 26, 12, 0, tzinfo=UTC)  # 09:00 AR
THU_10 = datetime(2026, 11, 26, 13, 0, tzinfo=UTC)  # 10:00 AR


def setup_function():
    clear_inbound_slot_understanding_cache()


def test_ai_prefers_explicit_10am_over_offered_09():
    ai = InboundSlotUnderstanding(
        slot=THU_10,
        asks_our_availability=True,
        confirms_offered_index=None,
        confidence=0.9,
        source="ai",
    )
    with patch(
        "app.services.inbound_slot_understanding._try_ai_understand",
        return_value=ai,
    ):
        out = understand_inbound_slot(
            "A las 10am del jueves tenes disponible?",
            timezone=TZ,
            offered=[THU_09],
            now=datetime(2026, 11, 25, 14, 0, tzinfo=UTC),
        )
    assert out.slot == THU_10
    assert out.asks_our_availability is True
    assert out.confirms_offered_index is None
    assert out.source == "ai"


def test_parser_fallback_when_ai_unavailable():
    with patch(
        "app.services.inbound_slot_understanding._try_ai_understand",
        return_value=None,
    ):
        out = understand_inbound_slot(
            "A las 10am del jueves tenes disponible?",
            timezone=TZ,
            offered=[THU_09],
            now=datetime(2026, 11, 25, 14, 0, tzinfo=UTC),
        )
    assert out.slot is not None
    assert out.slot.astimezone(UTC).hour == 13  # 10:00 AR
    assert out.source in {"parser", "ai+parser", "none"} or out.slot == THU_10


def test_try_advance_uses_ai_slot_not_offered_09():
    import json
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from app.services.commercial_conversation_state import try_advance_meeting_booking
    from app.services.meeting_scheduling_extras import remember_offered_slots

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
        id=181,
        name="Eduardo",
        email="fernandezjoaquinjose@gmail.com",
        status="replied",
        meeting_scheduling_state=None,
    )
    remember_offered_slots(prospect, [THU_09])
    booked: list[datetime] = []

    def _fake_book(*_args, **kwargs):
        booked.append(kwargs["slot"])
        return {
            "calendar_created": True,
            "google_calendar_event_id": "evt",
            "confirmation_reply": "ok",
            "scheduled_for": kwargs["slot"].isoformat(),
        }

    ai = InboundSlotUnderstanding(
        slot=THU_10,
        asks_our_availability=True,
        confirms_offered_index=None,
        confidence=0.95,
        source="ai",
    )
    db = MagicMock()
    with (
        patch(
            "app.services.inbound_slot_understanding._try_ai_understand",
            return_value=ai,
        ),
        patch(
            "app.services.meeting_booking._active_meeting_row",
            return_value=None,
        ),
        patch(
            "app.services.meeting_booking._book_with_calendar_availability",
            side_effect=_fake_book,
        ),
        patch(
            "app.services.inbound_turn_orchestrator._booking_decision",
            side_effect=lambda booking, **kw: SimpleNamespace(
                action="booked",
                reply_body=booking.get("confirmation_reply"),
                meeting_booking=booking,
                reply_objective="agendar",
                response_class="interesado",
                skip_reason=None,
                offered_slots=[],
                notes="t",
            ),
        ),
    ):
        # Email channel (default): confirming availability with concrete slot books.
        from app.services.meeting_scheduling_extras import booking_channel

        with booking_channel("email"):
            dec = try_advance_meeting_booking(
                db,
                campaign=campaign,  # type: ignore[arg-type]
                prospect=prospect,  # type: ignore[arg-type]
                inbound_text="A las 10am del jueves tenes disponible?",
                testing=True,
            )
    assert booked and booked[0] == THU_10
    assert dec is not None
    assert dec.action == "booked"
