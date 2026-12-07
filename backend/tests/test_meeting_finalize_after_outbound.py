"""Calendar hold → outbound confirmación → recién ahí agendado / chat cerrado."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.services import meeting_scheduling_extras as extras
from app.services.commercial_conversation_state import mark_meeting_booked_in_state


def _prospect(**kw):
    base = dict(
        id=66,
        name="Joaquin",
        email="j@test.com",
        status="interested",
        pipeline_stage="interesado",
        commercial_state="interesado",
        meeting_scheduling_state=None,
        sequence_paused=False,
        sequence_group=None,
        sequence_state=None,
        defer_resume_at=None,
        linkedin_assisted_draft=None,
        whatsapp_assisted_draft=None,
        ai_paused=False,
        campaign_id=5,
    )
    base.update(kw)
    return SimpleNamespace(**base)


def test_mark_meeting_booked_in_state_does_not_close_chat():
    p = _prospect()
    mark_meeting_booked_in_state(
        p,
        calendar_event_id="evt-1",
        slot_iso="2026-11-19T20:00:00+00:00",
    )
    assert extras.chat_closed_after_booking(p) is False
    assert extras.auto_reply_silenced(p) is None
    commercial = extras._state(p).get("commercial") or {}
    assert commercial.get("status") == "booked"
    assert commercial.get("calendar_event_id") == "evt-1"
    assert not commercial.get("auto_reply_closed")


def test_finalize_after_confirmation_promotes_to_agendado():
    p = _prospect()
    mark_meeting_booked_in_state(p, calendar_event_id="evt-1")
    campaign = SimpleNamespace(id=5, company_id=1, name="Camp")
    db = MagicMock()
    reply = (
        "Listo Joaquin, te agendé para el jueves 19/11 a las 17:00.\n\n"
        "Te mandé la invitación a j@test.com (con Meet).\n\n"
        "Gracias Joaquin, nos vemos ahí."
    )
    with patch(
        "app.services.multichannel_sequence.enforce_meeting_priority_over_sequence"
    ) as enf, patch(
        "app.services.pipeline_sync.sync_pipeline_from_status"
    ), patch(
        "app.services.meeting_scheduling_extras.cancel_pending_auto_replies_for_prospect"
    ) as cancel:
        ok = extras.finalize_meeting_after_confirmation_sent(
            db, prospect=p, campaign=campaign, reply_body=reply
        )
    assert ok is True
    assert p.status == "meeting_booked"
    assert p.pipeline_stage == "reunion_agendada"
    assert p.commercial_state == "reunion_agendada"
    assert extras.chat_closed_after_booking(p) is True
    assert extras.auto_reply_silenced(p) == "meeting_booked"
    enf.assert_called_once()
    cancel.assert_called_once()


def test_finalize_ignores_non_confirmation_outbound():
    p = _prospect()
    mark_meeting_booked_in_state(p, calendar_event_id="evt-1")
    campaign = SimpleNamespace(id=5, company_id=1, name="Camp")
    db = MagicMock()
    ok = extras.finalize_meeting_after_confirmation_sent(
        db,
        prospect=p,
        campaign=campaign,
        reply_body="El costo depende del volumen. ¿Te parece si lo vemos?",
    )
    assert ok is False
    assert p.status == "interested"
    assert extras.chat_closed_after_booking(p) is False


def test_resolve_commercial_calendar_hold_is_pendiente_until_closed():
    from app.services import prospect_commercial_state as pcs

    p = _prospect()
    mark_meeting_booked_in_state(p, calendar_event_id="evt-1")
    db = MagicMock()
    with patch(
        "app.services.meeting_booking.prospect_has_calendar_confirmed_meeting",
        return_value=True,
    ), patch(
        "app.services.meeting_booking.prospect_has_pending_meeting",
        return_value=False,
    ):
        assert pcs.resolve_commercial_state(p, db=db) == pcs.COMMERCIAL_REUNION_PENDIENTE
        extras.close_chat_after_booking(p)
        p.status = "meeting_booked"
        assert pcs.resolve_commercial_state(p, db=db) == pcs.COMMERCIAL_REUNION_AGENDADA
