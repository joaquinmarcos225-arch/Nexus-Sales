"""Anclas humanas variadas en outreach."""

from app.services.outreach_human_anchor import (
    has_outreach_human_anchor,
    pick_outreach_context_anchor,
)


def test_pick_anchor_varies_by_seed():
    a = pick_outreach_context_anchor(empresa="Acme", rol="CTO", seed="1|2")
    b = pick_outreach_context_anchor(empresa="Acme", rol="CTO", seed="3|4")
    assert a
    assert b
    assert "te escribo por tu rol" not in a.lower()
    assert "te escribo por tu rol" not in b.lower()


def test_has_human_anchor_detects_variants():
    assert has_outreach_human_anchor("Vi Acme y pensé en escribirte.")
    assert has_outreach_human_anchor("Te contacto por lo que vi de Acme.")
    assert not has_outreach_human_anchor("Con Nexus automatizamos la prospección.")
    assert not has_outreach_human_anchor("Te busco por Acme, sin ir directo al pitch.")
