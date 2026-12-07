"""No barrer Gmail from:email si Nexus no mandó mail a ese prospecto."""

from types import SimpleNamespace
from unittest.mock import MagicMock

from app.services import gmail_inbound_sync as gis


def test_search_skips_without_email_outbound(monkeypatch):
    db = MagicMock()
    prospect = SimpleNamespace(
        id=166,
        email="joaquinmarcos225@gmail.com",
        status="meeting_booked",
        gmail_thread_id="poison-calendar-thread",
    )
    campaign = SimpleNamespace(id=1)
    monkeypatch.setattr(gis, "prospect_has_email_outbound", lambda *_a, **_k: False)

    imported, fetched, replies, last = gis._sync_prospect_via_gmail_search(
        db,
        client=MagicMock(),
        access="tok",
        prospect=prospect,
        campaign=campaign,
        user_email="alvarez.costguard@gmail.com",
        trace=[],
    )
    assert (imported, fetched, replies, last) == (0, 0, 0, "skipped")


def test_thread_sync_skips_and_clears_orphan_thread(monkeypatch):
    from datetime import UTC, datetime

    db = MagicMock()
    prospect = SimpleNamespace(
        id=69,
        email="equipo@costguard.com.ar",
        status="interested",
        sequence_started_at=datetime.now(UTC),
        gmail_thread_id="1a1d6d2f98ac7c16",
    )
    campaign = SimpleNamespace(id=5)
    monkeypatch.setattr(gis, "prospect_has_email_outbound", lambda *_a, **_k: False)

    imported, threads, msgs, replies, last = gis._sync_prospect_via_thread(
        db,
        client=MagicMock(),
        access="tok",
        prospect=prospect,
        campaign=campaign,
        user_email="someone@costguard.com.ar",
        trace=[],
    )
    assert (imported, threads, msgs, replies, last) == (0, 0, 0, 0, "skipped")
    assert prospect.gmail_thread_id is None
    db.flush.assert_called()


def test_search_skips_when_prospect_email_is_connected_mailbox():
    db = MagicMock()
    prospect = SimpleNamespace(
        id=1,
        email="alvarez.costguard@gmail.com",
        status="contacted",
        gmail_thread_id="thread-1",
    )
    campaign = SimpleNamespace(id=1)
    # Even with outbound, never treat own mailbox as prospect.
    imported, fetched, replies, last = gis._sync_prospect_via_gmail_search(
        db,
        client=MagicMock(),
        access="tok",
        prospect=prospect,
        campaign=campaign,
        user_email="alvarez.costguard@gmail.com",
        trace=[],
    )
    assert (imported, fetched, replies, last) == (0, 0, 0, "skipped")


def test_scan_skip_reason_requires_sequence_and_outbound(monkeypatch):
    from datetime import UTC, datetime

    db = MagicMock()
    prospect = SimpleNamespace(id=1, gmail_thread_id="x", sequence_started_at=None)
    assert gis.gmail_inbound_scan_skip_reason(db, prospect) == "sin_secuencia"
    prospect.sequence_started_at = datetime(2026, 11, 1, tzinfo=UTC)
    monkeypatch.setattr(gis, "prospect_has_email_outbound", lambda *_a, **_k: False)
    assert gis.gmail_inbound_scan_skip_reason(db, prospect) == "sin_outbound_email_nexus"
    monkeypatch.setattr(gis, "prospect_has_email_outbound", lambda *_a, **_k: True)
    assert gis.gmail_inbound_scan_skip_reason(db, prospect) is None
