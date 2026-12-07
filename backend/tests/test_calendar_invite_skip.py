"""Invitaciones Google Calendar no deben disparar Brain / auto-reply."""

from app.services.conversation_intelligence import (
    classify_commercial_response,
    looks_like_calendar_system_email,
)
from app.services.conversation_intelligence import InboundSignals
from app.services.nexus_brain.specialists.policy import run_policy


INVITE = """
[Gmail · respuesta real]
Asunto: Invitation: Demo Nexus Sales & GeoVictoria  @ Mon Nov 23, 2026 2pm - 2:30pm (GMT-3) (Joaquin Fernandez)

Demo Nexus Sales & GeoVictoria
Monday Nov 23, 2026 ⋅ 2pm – 2:30pm
Argentina Standard Time - Buenos Aires

Join with Google Meet
https://meet.google.com/dza-gbyn-hve?hs=224
"""


def test_looks_like_calendar_invite():
    assert looks_like_calendar_system_email(INVITE) is True
    assert looks_like_calendar_system_email("Hola, ¿mañana a las 15 te queda?") is False


def test_classify_calendar_as_autoresponder():
    sig = InboundSignals(
        objection_type=None,
        interest_level="low",
        prospect_wants_meeting=False,
        explicit_meeting_commitment=False,
        asks_concrete_questions=False,
        is_brushoff=False,
        prospect_timing_hold=False,
        defer_resume_at_iso=None,
    )
    cls, _ = classify_commercial_response(INVITE, sig)
    assert cls == "respuesta_automatica"


def test_brain_policy_skips_calendar_invite():
    campaign = type("C", (), {"id": 1})()
    prospect = type("P", (), {"id": 69, "ai_paused": False})()
    # auto_reply_silenced reads prospect attrs / state — stub minimal
    from unittest.mock import patch

    with patch(
        "app.services.meeting_scheduling_extras.auto_reply_silenced",
        return_value=None,
    ):
        out = run_policy(
            db=None,  # unused when silence is mocked and body non-empty
            campaign=campaign,
            prospect=prospect,
            inbound_text=INVITE,
            channel="email",
        )
    assert out["ok"] is False
    assert out["action"] == "skip_autoresponder"
    assert "Calendar" in (out["skip_reason"] or "") or "calendar" in (
        out["skip_reason"] or ""
    ).lower()


def test_process_gmail_inbound_does_not_persist_calendar_invite(monkeypatch):
    from unittest.mock import MagicMock

    from app.services import gmail_inbound_sync as gis

    db = MagicMock()
    db.scalar.return_value = 0
    prospect = MagicMock(id=69, interest_level="low")
    campaign = MagicMock(id=5, company_id=1)
    monkeypatch.setattr(
        "app.services.meeting_scheduling_extras.should_ignore_inbound_after_meeting",
        lambda *_a, **_k: False,
    )
    monkeypatch.setattr(gis, "gmail_inbound_scan_skip_reason", lambda *_a, **_k: None)

    inserted = gis.process_gmail_inbound_for_prospect(
        db,
        prospect=prospect,
        campaign=campaign,
        inbound_plain=INVITE,
        gmail_message_id="cal-mid-1",
        subject="Invitation: Demo Nexus Sales & GeoVictoria",
    )
    assert inserted is False
    db.add.assert_not_called()

