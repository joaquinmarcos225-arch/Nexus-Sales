"""D: priorizar móviles gratis del search sobre VERIFIED enmascarado."""

from __future__ import annotations

from app.services.lead_sourcing.prospeo_phone import search_mobile_sort_key


def test_search_mobile_sort_key_usable_before_masked_verified():
    usable = {
        "mobile": {"mobile": "+5491112345678", "revealed": True, "status": "VERIFIED"},
    }
    masked_verified = {
        "mobile": {"mobile": "+54911******78", "revealed": False, "status": "VERIFIED"},
    }
    neither = {"person_id": "x"}
    ordered = sorted([masked_verified, neither, usable], key=search_mobile_sort_key)
    assert ordered[0] is usable
    assert ordered[1] is masked_verified
    assert ordered[2] is neither
