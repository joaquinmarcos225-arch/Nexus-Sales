"""Industry-first variants must keep strict ICP first, then relax so LATAM/retail no queda en 0."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

from app.services.lead_sourcing.role_person_search import build_role_first_filter_variants


def _camp(**kwargs):
    base = dict(
        target_country="LATAM (sin Brasil)",
        target_role="Gerente de Operaciones, Operations Manager",
        target_industry=(
            "Restaurants, Retail Pharmacies, Retail Groceries, "
            "Food and Beverage Retail, General Retail, Food and Beverage Services"
        ),
        allowed_channels='["linkedin", "whatsapp"]',
        sequence_plan={
            "mode": "fixed",
            "steps": [
                {"day": 1, "channel": "linkedin"},
                {"day": 4, "channel": "whatsapp"},
            ],
        },
    )
    base.update(kwargs)
    return SimpleNamespace(**base)


def test_industry_variants_end_with_relaxed_loc_titles():
    with (
        patch(
            "app.services.lead_sourcing.role_person_search.resolve_canonical_locations",
            return_value=["Chile", "Argentina", "Mexico", "Colombia", "Peru", "Uruguay"],
        ),
        patch(
            "app.services.lead_sourcing.role_person_search.prospeo_role_title_includes",
            return_value=["Operations Manager", "Gerente de Operaciones"],
        ),
    ):
        variants, meta = build_role_first_filter_variants(_camp(), require_mobile=True)

    labels = [lab for lab, _ in variants]
    assert any(lab.startswith("loc+titles+industry") for lab in labels)
    assert any("relaxed" in lab for lab in labels)
    # Strict industry before relaxed.
    first_industry = next(i for i, lab in enumerate(labels) if "industry" in lab and "relaxed" not in lab)
    first_relaxed = next(i for i, lab in enumerate(labels) if "relaxed" in lab)
    assert first_industry < first_relaxed
    assert meta.get("prefer_free_mobile") is True
    assert int(meta.get("max_locations") or 0) >= 10


def test_li_first_puts_non_email_variant_before_email():
    with (
        patch(
            "app.services.lead_sourcing.role_person_search.resolve_canonical_locations",
            return_value=["Chile"],
        ),
        patch(
            "app.services.lead_sourcing.role_person_search.prospeo_role_title_includes",
            return_value=["Operations Manager"],
        ),
    ):
        variants, meta = build_role_first_filter_variants(_camp())

    assert meta.get("prefer_email_first") is False
    # First industry pair: bare label before +email
    industry_pair = [(lab, filt) for lab, filt in variants if lab.startswith("loc+titles+industry")]
    assert industry_pair
    assert not industry_pair[0][0].endswith("+email")
    assert "person_contact_details" not in industry_pair[0][1]
    assert industry_pair[1][0].endswith("+email")
