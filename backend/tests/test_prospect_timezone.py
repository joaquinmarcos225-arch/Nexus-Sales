from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from app.services.prospect_timezone import prospect_timezone, zone_from_location, zone_from_phone
from app.services.send_window import is_within_send_window, snap_to_send_window


@pytest.fixture(autouse=True)
def _send_window_on(monkeypatch):
    monkeypatch.setenv("NEXUS_SEND_WINDOW_ENABLED", "1")


def _p(country=None, phone=None, whatsapp=None):
    return SimpleNamespace(country=country, phone=phone, whatsapp=whatsapp)


@pytest.mark.parametrize(
    "text,zone",
    [
        ("Argentina", "America/Argentina/Buenos_Aires"),
        ("México", "America/Mexico_City"),
        ("Tijuana, Baja California, México", "America/Tijuana"),
        ("Cancún, Quintana Roo, Mexico", "America/Cancun"),
        ("Santa Cruz de Tenerife, Canarias, España", "Atlantic/Canary"),
        ("Madrid, Spain", "Europe/Madrid"),
        ("San Francisco, CA", "America/Los_Angeles"),
        ("Austin, Texas, United States", "America/Chicago"),
        ("Bogotá D.C., Colombia", "America/Bogota"),
        ("CL", "America/Santiago"),
        ("La Paz, Bolivia", "America/La_Paz"),
        ("", None),
        ("Atlantis", None),
    ],
)
def test_zone_from_location(text, zone):
    assert zone_from_location(text) == zone


@pytest.mark.parametrize(
    "number,zone",
    [
        ("+5491155554444", "America/Argentina/Buenos_Aires"),
        ("+525512345678", "America/Mexico_City"),
        ("+59899123456", "America/Montevideo"),
        ("0034612345678", "Europe/Madrid"),
        ("+18095551234", "America/Santo_Domingo"),
        ("+14155551234", None),
        ("1155554444", None),
        (None, None),
    ],
)
def test_zone_from_phone(number, zone):
    assert zone_from_phone(number) == zone


def test_fallback_order():
    camp = SimpleNamespace(timezone="America/Argentina/Buenos_Aires", target_country="México")
    assert prospect_timezone(_p(country="Chile"), camp) == "America/Santiago"
    assert prospect_timezone(_p(whatsapp="+573001234567"), camp) == "America/Bogota"
    assert prospect_timezone(_p(), camp) == "America/Mexico_City"
    multi = SimpleNamespace(timezone="Europe/Madrid", target_country="Argentina, México y Chile")
    assert prospect_timezone(_p(), multi) == "Europe/Madrid"
    assert prospect_timezone(_p(), None) is None


def test_window_follows_prospect_not_sdr():
    # 13:00 UTC lunes = 10:00 Buenos Aires, 07:00 Ciudad de México.
    now = datetime(2026, 10, 5, 13, 0, tzinfo=UTC)
    camp = SimpleNamespace(timezone="America/Argentina/Buenos_Aires", target_country=None)
    mx = prospect_timezone(_p(country="México"), camp)
    ar = prospect_timezone(_p(country="Argentina"), camp)
    assert is_within_send_window(now, timezone=ar)
    assert not is_within_send_window(now, timezone=mx)
    assert snap_to_send_window(now, timezone=mx) == datetime(2026, 10, 5, 15, 0, tzinfo=UTC)


def test_day1_auto_send_waits_for_prospect_window(monkeypatch):
    from app.services import campaign_sequence_channels as csc
    from app.services import real_initial_outreach as rio

    monkeypatch.setenv("NEXUS_REAL_MODE", "1")
    monkeypatch.setenv("NEXUS_AUTO_SEND_ENABLED", "1")
    monkeypatch.setattr(rio, "prospect_has_any_outbound", lambda db, pid: False)
    monkeypatch.setattr(rio, "deliverable_email_skip_reason", lambda addr: None)
    monkeypatch.setattr(csc, "effective_channel_for_day", lambda c, d: "email")

    def _no_generation(*a, **k):
        raise AssertionError("no debe generar contenido fuera de horario")

    monkeypatch.setattr(rio, "generate_playbook_touch_for_prospect", _no_generation)
    monkeypatch.setattr(
        "app.services.send_window.datetime",
        SimpleNamespace(now=lambda tz=None: datetime(2026, 10, 5, 13, 0, tzinfo=UTC)),
    )
    camp = SimpleNamespace(
        automation_paused=False,
        outreach_email_mode="auto_send",
        allowed_channels=None,
        seller_id=7,
        timezone="America/Argentina/Buenos_Aires",
        target_country=None,
    )
    prospect = SimpleNamespace(
        id=1, email="ana@acme.mx", owner_user_id=None, country="México", phone=None, whatsapp=None
    )
    out = rio.deliver_initial_outreach_via_gmail(None, campaign=camp, prospect=prospect, education="")
    assert out == rio.OUTSIDE_SEND_WINDOW


def test_scheduler_skips_outside_prospect_window(monkeypatch):
    from app.services import sequence_touch_scheduler as sts

    monkeypatch.setattr(sts, "_prospect_eligible", lambda p: True)
    monkeypatch.setattr(sts, "next_executable_day", lambda p, c: 3)
    monkeypatch.setattr(sts, "is_assisted_sequence_touch_due", lambda *a, **k: True)
    monkeypatch.setattr(sts, "_playbook_step", lambda d, c: SimpleNamespace(channel="email"))
    camp = SimpleNamespace(timezone="America/Argentina/Buenos_Aires", target_country=None)
    now = datetime(2026, 10, 5, 13, 0, tzinfo=UTC)
    assert sts.evaluate_scheduled_touch(_p(country="Argentina"), now=now, campaign=camp) == (3, None)
    assert sts.evaluate_scheduled_touch(_p(country="México"), now=now, campaign=camp) == (
        None,
        "outside_send_window",
    )
