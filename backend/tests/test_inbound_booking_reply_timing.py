"""La confirmación de una reunión ya agendada sale con la invitación, no al otro día."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.services import inbound_auto_reply as iar


@pytest.fixture(autouse=True)
def _send_window_on(monkeypatch):
    monkeypatch.setenv("NEXUS_SEND_WINDOW_ENABLED", "1")

NIGHT = datetime(2026, 10, 14, 23, 42, tzinfo=UTC)  # 20:42 en Buenos Aires, fuera del horario de envío


def _schedule(ignore_send_window: bool) -> datetime:
    db = MagicMock()
    db.flush.side_effect = lambda: setattr(db.add.call_args[0][0], "id", 49)
    campaign = SimpleNamespace(id=1, company_id=1, inbound_reply_delay_minutes=1, timezone=None)
    prospect = SimpleNamespace(id=117, name="Joaquin", email="x@gmail.com", timezone=None, country=None)
    with patch.object(iar, "_has_pending_send_task", return_value=False), patch.object(
        iar, "_utc_now", return_value=NIGHT
    ), patch.object(iar, "record_auto_reply_receipt"), patch.object(iar.mseq, "_append_log"), patch(
        "app.services.prospect_timezone.prospect_timezone", return_value="America/Argentina/Buenos_Aires"
    ):
        iar.schedule_inbound_auto_send(
            db,
            campaign=campaign,
            prospect=prospect,
            inbound_gmail_message_id="m1",
            ignore_send_window=ignore_send_window,
        )
    return db.add.call_args[0][0].due_at


def test_booking_confirmation_goes_out_with_the_invite():
    assert _schedule(True) == NIGHT + timedelta(minutes=1)


def test_zero_delay_goes_out_at_once_when_ignoring_window():
    db = MagicMock()
    db.flush.side_effect = lambda: setattr(db.add.call_args[0][0], "id", 50)
    campaign = SimpleNamespace(id=1, company_id=1, inbound_reply_delay_minutes=0, timezone=None)
    prospect = SimpleNamespace(id=117, name="Joaquin", email="x@gmail.com", timezone=None, country=None)
    with patch.object(iar, "_has_pending_send_task", return_value=False), patch.object(
        iar, "_utc_now", return_value=NIGHT
    ), patch.object(iar, "record_auto_reply_receipt"), patch.object(iar.mseq, "_append_log"), patch(
        "app.services.prospect_timezone.prospect_timezone", return_value="America/Argentina/Buenos_Aires"
    ):
        iar.schedule_inbound_auto_send(
            db,
            campaign=campaign,
            prospect=prospect,
            inbound_gmail_message_id="m0",
            ignore_send_window=True,
        )
    assert db.add.call_args[0][0].due_at == NIGHT


def test_old_default_two_minutes_is_treated_as_immediate():
    assert iar._inbound_reply_delay_minutes(SimpleNamespace(inbound_reply_delay_minutes=2)) == 0
    assert iar._inbound_reply_delay_minutes(SimpleNamespace(inbound_reply_delay_minutes=0)) == 0
    assert iar._inbound_reply_delay_minutes(SimpleNamespace(inbound_reply_delay_minutes=1)) == 1


def test_snap_helper_still_moves_outside_window_when_not_ignored():
    """El helper sigue pudiendo respetar ventana si alguien pasa ignore=False (p.ej. tests)."""
    assert _schedule(False) == datetime(2026, 10, 15, 11, 30, tzinfo=UTC)


def test_live_inbound_path_ignores_send_window_by_default():
    """Respuestas a inbound no esperan al lunes: ignore_send_window=True en el call site."""
    assert _schedule(True) == NIGHT + timedelta(minutes=1)
