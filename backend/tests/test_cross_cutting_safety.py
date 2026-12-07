"""Validaciones cruzadas: idempotencia enrich, pausa de secuencia, duplicados lógicos."""

from __future__ import annotations

from datetime import UTC, datetime

from app.models.prospect import Prospect
from app.services.lead_sourcing.prospeo_phone import decide_enrich_mobile
from app.services.prospect_sequence import _sequence_held_for_conversation


def test_decide_enrich_mobile_idempotent_skip_flag():
    person = {"person_id": "p1", "_nexus_skip_mobile_enrich": True, "email": {"email": "a@b.com"}}
    assert decide_enrich_mobile(person, want_mobile=True) is False
    assert decide_enrich_mobile(person, want_mobile=True) is False


def test_sequence_held_when_paused_for_inbound():
    p = Prospect(
        id=1,
        company_id=1,
        campaign_id=1,
        name="Ana",
        sequence_paused=True,
        last_inbound_at=datetime.now(UTC),
    )
    assert _sequence_held_for_conversation(p) is True


def test_sequence_not_held_when_only_paused_flag():
    p = Prospect(
        id=2,
        company_id=1,
        campaign_id=1,
        name="Bob",
        sequence_paused=False,
    )
    assert _sequence_held_for_conversation(p) is False
