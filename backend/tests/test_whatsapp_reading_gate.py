from datetime import UTC, datetime
from types import SimpleNamespace

from app.services import meeting_scheduling_extras as extras
from app.services.whatsapp_web_watch import whatsapp_reading_allowed


def _campaign(**kw):
    base = dict(status="running", automation_paused=False)
    base.update(kw)
    return SimpleNamespace(**base)


def _prospect(**kw):
    base = dict(sequence_started_at=datetime(2026, 10, 1, tzinfo=UTC), sequence_group="follow_ups",
                sequence_paused=True, meeting_scheduling_state=None)
    base.update(kw)
    return SimpleNamespace(**base)


def test_reads_live_conversation_even_if_paused_by_reply():
    assert whatsapp_reading_allowed(_prospect(), _campaign())


def test_no_reading_when_campaign_paused_or_not_running():
    assert not whatsapp_reading_allowed(_prospect(), _campaign(status="paused"))
    assert not whatsapp_reading_allowed(_prospect(), _campaign(status="draft"))
    assert not whatsapp_reading_allowed(_prospect(), _campaign(automation_paused=True))
    assert not whatsapp_reading_allowed(_prospect(), None)


def test_no_reading_when_sequence_not_started_paused_by_sdr_or_finished():
    assert not whatsapp_reading_allowed(_prospect(sequence_started_at=None), _campaign())
    paused = _prospect()
    extras._save(paused, {"manual_pause": True})
    assert not whatsapp_reading_allowed(paused, _campaign())
    done = _prospect()
    extras._save(done, {"meeting_done_id": 7})
    assert not whatsapp_reading_allowed(done, _campaign())
    assert not whatsapp_reading_allowed(_prospect(sequence_group="encajonado"), _campaign())


def test_no_reading_after_meeting_booked():
    assert not whatsapp_reading_allowed(_prospect(status="meeting_booked"), _campaign())
    closed = _prospect(status="interested")
    extras.close_chat_after_booking(closed)
    assert not whatsapp_reading_allowed(closed, _campaign())
