"""Calendar sync: sin secuencia / sin reunión Nexus = no-op."""

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock

from app.services.meeting_booking import CREATION_AUTO_NEXUS, CREATION_SYNC
from app.services.meeting_confirmation import process_meeting


def test_process_meeting_skips_without_sequence():
    db = MagicMock()
    prospect = SimpleNamespace(id=1, sequence_started_at=None)
    campaign = SimpleNamespace(id=2)
    meeting = SimpleNamespace(
        id=9,
        prospect_id=1,
        campaign_id=2,
        creation_method=CREATION_AUTO_NEXUS,
        scheduled_for=datetime(2026, 12, 1, tzinfo=UTC),
        google_calendar_event_id="ev1",
    )
    db.get.side_effect = lambda model, pk: prospect if pk == 1 else campaign
    assert process_meeting(db, meeting, now=datetime(2026, 11, 14, tzinfo=UTC)) == "skip_no_sequence"


def test_process_meeting_skips_calendar_sync_ghost():
    db = MagicMock()
    prospect = SimpleNamespace(id=1, sequence_started_at=datetime(2026, 11, 1, tzinfo=UTC))
    campaign = SimpleNamespace(id=2)
    meeting = SimpleNamespace(
        id=9,
        prospect_id=1,
        campaign_id=2,
        creation_method=CREATION_SYNC,
        scheduled_for=datetime(2026, 12, 1, tzinfo=UTC),
        google_calendar_event_id="ev1",
    )
    db.get.side_effect = lambda model, pk: prospect if pk == 1 else campaign
    assert (
        process_meeting(db, meeting, now=datetime(2026, 11, 14, tzinfo=UTC))
        == "skip_calendar_sync_ghost"
    )
