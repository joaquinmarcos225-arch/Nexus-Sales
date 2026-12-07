"""Ventana de envío: días hábiles 8:30–19 hora local."""

from datetime import UTC, datetime

import pytest

from app.services.send_window import is_within_send_window, snap_to_send_window


@pytest.fixture(autouse=True)
def _send_window_on(monkeypatch):
    monkeypatch.setenv("NEXUS_SEND_WINDOW_ENABLED", "1")


def test_before_eight_thirty_is_outside():
    now = datetime(2026, 9, 3, 11, 0, tzinfo=UTC)  # jueves 8:00 AR
    assert is_within_send_window(now, timezone="America/Argentina/Buenos_Aires") is False


def test_eight_thirty_is_inside():
    now = datetime(2026, 9, 3, 11, 30, tzinfo=UTC)  # jueves 8:30 AR
    assert is_within_send_window(now, timezone="America/Argentina/Buenos_Aires") is True


def test_weekday_afternoon_is_inside_window():
    now = datetime(2026, 9, 3, 16, 0, tzinfo=UTC)  # jueves 13:00 AR
    assert is_within_send_window(now, timezone="America/Argentina/Buenos_Aires") is True


def test_saturday_is_outside_window():
    now = datetime(2026, 9, 5, 15, 0, tzinfo=UTC)  # sábado
    assert is_within_send_window(now, timezone="America/Argentina/Buenos_Aires") is False


def test_late_night_snaps_to_next_morning():
    when = datetime(2026, 9, 3, 2, 0, tzinfo=UTC)  # miércoles 23:00 AR
    snapped = snap_to_send_window(when, timezone="America/Argentina/Buenos_Aires")
    # 8:30 AR = 11:30 UTC
    assert snapped.hour == 11
    assert snapped.minute == 30
    assert snapped.weekday() == 3  # jueves


def test_friday_evening_snaps_to_monday():
    when = datetime(2026, 9, 4, 22, 0, tzinfo=UTC)  # viernes 19:00 AR
    snapped = snap_to_send_window(when, timezone="America/Argentina/Buenos_Aires")
    # lunes 8:30 AR = lunes 11:30 UTC
    assert snapped.weekday() == 0
    assert snapped.hour == 11
    assert snapped.minute == 30
