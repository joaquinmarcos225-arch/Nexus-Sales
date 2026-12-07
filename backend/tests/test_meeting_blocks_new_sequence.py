"""Prospecto con reunión agendada no vuelve a iniciar secuencia."""

from __future__ import annotations

from types import SimpleNamespace

from app.services.meeting_booking import (
    MEETING_BLOCKS_NEW_SEQUENCE_MSG,
    prospect_meeting_blocks_new_sequence,
)
from app.services.prospect_sequence import explain_start_sequence_block


def _prospect(**kw):
    base = dict(
        id=1,
        status="contacted",
        sequence_group="follow_ups",
        meeting_scheduling_state=None,
        sequence_started_at=None,
        owner_user_id=1,
        ownership_status="tomado",
    )
    base.update(kw)
    return SimpleNamespace(**base)


def test_meeting_booked_status_blocks():
    p = _prospect(status="meeting_booked")
    assert prospect_meeting_blocks_new_sequence(p) == MEETING_BLOCKS_NEW_SEQUENCE_MSG


def test_reuniones_group_blocks():
    p = _prospect(sequence_group="reuniones")
    assert prospect_meeting_blocks_new_sequence(p) == MEETING_BLOCKS_NEW_SEQUENCE_MSG


def test_explain_start_prefers_meeting_message():
    user = SimpleNamespace(id=1, role="sdr", company_id=1)
    p = _prospect(status="meeting_booked", ownership_status="libre", owner_user_id=None)
    msg = explain_start_sequence_block(user, p)
    assert msg == MEETING_BLOCKS_NEW_SEQUENCE_MSG
    assert "agendó una reunión" in msg.lower()
