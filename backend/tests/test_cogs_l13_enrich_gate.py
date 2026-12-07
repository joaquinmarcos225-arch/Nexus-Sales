"""L13: no enrich Prospeo si el hit no pasa piso ICP."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

from app.services.lead_sourcing.role_person_search import search_role_first_people


def test_search_skips_enrich_for_noisy_role(monkeypatch):
    """Hit con rol ICP ok pero ruido → no pagar enrich-person."""
    campaign = SimpleNamespace(
        target_role="CEO",
        target_country="Argentina",
        target_industry=None,
        target_company_size=None,
        outreach_mode="b2b",
        require_whatsapp=False,
        product_id=None,
        id=1,
    )

    # Título alineado al ICP para entrar al pool; is_noisy_prospect corta enrich.
    hit = {
        "person_id": "p1",
        "full_name": "Noise CEO",
        "current_job_title": "CEO",
        "linkedin": "https://linkedin.com/in/noise-ceo",
        "email": None,
        "company_name": "",
    }

    monkeypatch.setattr(
        "app.services.lead_sourcing.role_person_search.build_role_first_filter_variants",
        lambda *a, **k: ([("v1", {})], {"ok": True}),
    )
    monkeypatch.setattr(
        "app.services.lead_sourcing.role_person_search._search_person_raw",
        lambda *a, **k: ([hit], None, None, 200, ""),
    )
    monkeypatch.setattr(
        "app.services.lead_sourcing.role_person_search.is_noisy_prospect",
        lambda **kwargs: True,
    )

    enrich_calls = {"n": 0}

    def _enrich(person, **kwargs):
        enrich_calls["n"] += 1
        return person

    with patch(
        "app.services.lead_sourcing.role_person_search._maybe_enrich_if_needed",
        side_effect=_enrich,
    ):
        _leads, diag = search_role_first_people(campaign, limit=5, max_enrich=5)

    assert enrich_calls["n"] == 0
    assert int(diag.get("enrich_skipped_icp") or 0) >= 1
    assert int(diag.get("enriched") or 0) == 0
