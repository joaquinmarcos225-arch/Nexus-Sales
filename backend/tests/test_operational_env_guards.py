"""P0: flags REAL_MODE, auto-send, scheduler y Gmail automation no activan envíos reales por error."""

import os
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.services import automation_runner as ar
from app.services.operational_safety import (
    auto_send_env_enabled,
    auto_send_operations_allowed,
    live_gmail_operations_allowed,
    operational_env_issues,
)


def test_real_mode_off_by_default_in_suite():
    from app.services import outreach_metrics as om

    assert om.is_real_mode() is False
    assert auto_send_env_enabled() is False
    assert live_gmail_operations_allowed() is False
    assert auto_send_operations_allowed() is False


def test_auto_send_without_real_mode_is_not_operational(monkeypatch):
    monkeypatch.setenv("NEXUS_AUTO_SEND_ENABLED", "1")
    assert auto_send_env_enabled() is True
    assert live_gmail_operations_allowed() is False
    assert auto_send_operations_allowed() is False
    ids = {i["id"] for i in operational_env_issues()}
    assert "auto_send_without_real_mode" in ids


def test_auto_send_with_real_mode_requires_both(monkeypatch):
    monkeypatch.setenv("NEXUS_REAL_MODE", "1")
    monkeypatch.setenv("NEXUS_AUTO_SEND_ENABLED", "1")
    assert auto_send_operations_allowed() is True


def test_real_mode_without_auto_send_blocks_auto_send(monkeypatch):
    monkeypatch.setenv("NEXUS_REAL_MODE", "1")
    assert live_gmail_operations_allowed() is True
    assert auto_send_operations_allowed() is False


def test_initial_outreach_tick_skips_without_real_mode(monkeypatch):
    monkeypatch.setenv("NEXUS_AUTOMATION_SCHEDULER", "1")
    out = ar.run_initial_outreach_tick()
    assert out.get("skipped") is True
    assert out.get("reason") == "real_mode_required"


def test_gmail_inbound_tick_skips_without_real_mode(monkeypatch):
    monkeypatch.setenv("NEXUS_AUTOMATION_SCHEDULER", "1")
    monkeypatch.setenv("ENABLE_GMAIL_AUTOMATION", "1")
    out = ar.run_gmail_inbound_tick()
    assert out.get("skipped") is True
    assert out.get("reason") == "real_mode_required"


def test_inbound_auto_reply_tick_skips_without_real_mode(monkeypatch):
    monkeypatch.setenv("NEXUS_AUTOMATION_SCHEDULER", "1")
    monkeypatch.setenv("ENABLE_GMAIL_AUTOMATION", "1")
    out = ar.run_inbound_auto_reply_tick()
    assert out.get("skipped") is True
    assert out.get("reason") == "real_mode_required"


def test_sourcing_refill_skips_without_real_mode(monkeypatch):
    monkeypatch.setenv("NEXUS_AUTOMATION_SCHEDULER", "1")
    monkeypatch.setenv("NEXUS_SOURCING_REFILL_ENABLED", "1")
    out = ar.run_sourcing_refill_tick()
    assert out.get("skipped") is True
    assert out.get("reason") == "real_mode_required"


def test_followups_tick_can_run_with_scheduler_dry_run(monkeypatch):
    """Scheduler sin REAL_MODE: follow-ups simulados OK; no Gmail real."""
    monkeypatch.setenv("NEXUS_AUTOMATION_SCHEDULER", "1")
    with patch.object(ar, "SessionLocal") as mock_sl:
        db = MagicMock()
        mock_sl.return_value = db
        with patch.object(ar, "try_acquire_job", return_value=object()):
            with patch.object(ar, "_active_campaigns", return_value=[]):
                with patch.object(ar, "finish_job_success"):
                    out = ar.run_followups_tick()
    assert out.get("skipped") is not True


def test_suite_clears_dangerous_env_flags():
    """Autouse conftest: no heredar REAL_MODE / auto-send / scheduler del .env local."""
    assert (os.getenv("NEXUS_REAL_MODE") or "").strip() == ""
    assert (os.getenv("NEXUS_AUTO_SEND_ENABLED") or "").strip() == ""
    assert (os.getenv("NEXUS_AUTOMATION_SCHEDULER") or "").strip() == ""
    assert (os.getenv("ENABLE_GMAIL_AUTOMATION") or "").strip() == ""


@patch("app.services.real_initial_outreach.send_email_for_user")
@patch("app.services.real_initial_outreach.get_valid_gmail_connection")
@patch("app.services.real_initial_outreach.generate_playbook_touch_for_prospect", return_value=("Hola", "Cuerpo"))
@patch("app.services.real_initial_outreach.persist_day1_playbook_draft")
@patch("app.services.send_window.is_within_send_window", return_value=True)
@patch("app.services.prospect_timezone.prospect_timezone", return_value="America/Argentina/Buenos_Aires")
def test_initial_gmail_send_blocked_without_real_mode(
    _tz,
    _win,
    _persist,
    _gen,
    mock_conn,
    mock_send,
    monkeypatch,
):
    from app.services.real_initial_outreach import deliver_initial_outreach_via_gmail

    monkeypatch.setenv("NEXUS_AUTO_SEND_ENABLED", "1")
    mock_conn.return_value = ("token", MagicMock(external_email="sdr@test.com"))
    db = MagicMock()
    db.get.return_value = SimpleNamespace(global_automation_stop=False)
    campaign = SimpleNamespace(
        automation_paused=False,
        company_id=1,
        seller_id=6,
        outreach_email_mode="auto_send",
        allowed_channels=None,
        calendar_link="",
    )
    prospect = SimpleNamespace(
        id=1,
        email="ana@acme.com",
        owner_user_id=6,
        gmail_thread_id=None,
        preferred_channel=None,
        status="imported",
        sequence_started_at=None,
        sequence_group=None,
        sequence_state=None,
        sequence_paused=False,
    )
    with patch(
        "app.services.real_initial_outreach.prospect_has_any_outbound",
        return_value=False,
    ):
        with patch(
            "app.services.campaign_sequence_channels.effective_channel_for_day",
            return_value="email",
        ):
            with patch("app.services.daily_send_limits.email_auto_send_ready", return_value=True):
                with patch("app.services.daily_send_limits.email_address_bounced", return_value=False):
                    result = deliver_initial_outreach_via_gmail(
                        db, campaign=campaign, prospect=prospect, education=""
                    )
    assert result == "skipped"
    mock_send.assert_not_called()
