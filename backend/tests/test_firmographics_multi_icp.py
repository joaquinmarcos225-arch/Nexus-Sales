"""ICP multi-industria / multi-tamaño no debe marcar matches reales como contradictorios."""

from __future__ import annotations

from app.services.lead_sourcing.firmographics import (
    assess_company_firmographics,
    parse_all_size_bounds,
    parse_size_bounds,
)


UBER_INDUSTRIES = (
    "Restaurants, Retail Pharmacies, Retail Groceries, "
    "Food and Beverage Retail, General Retail, Food and Beverage Services"
)
UBER_SIZES = "11–50, 51–200, 201–1000, 1000+"


def test_parse_all_size_bounds_multi_band_en_dash():
    bands = parse_all_size_bounds(UBER_SIZES)
    assert (11, 50) in bands
    assert (51, 200) in bands
    assert (201, 1000) in bands
    assert any(b[0] == 1000 for b in bands)
    unified = parse_size_bounds(company_size=UBER_SIZES)
    assert unified is not None
    assert unified[0] <= 11
    assert unified[1] >= 1000


def test_food_and_beverage_services_matches_multi_industry_icp():
    firm = assess_company_firmographics(
        campaign_industry=UBER_INDUSTRIES,
        campaign_company_size=UBER_SIZES,
        industry="Food and Beverage Services",
        industry_origin="prospeo",
        company_size="201-500",
        employee_count=246,
        size_origin="prospeo",
    )
    assert firm.industry.status in {"exact", "equivalent"}
    assert firm.size.status in {"exact", "equivalent"}
    assert firm.contradicts_icp is False


def test_general_retail_with_tiny_company_size_not_industry_contradict():
    firm = assess_company_firmographics(
        campaign_industry=UBER_INDUSTRIES,
        campaign_company_size=UBER_SIZES,
        industry="General Retail",
        industry_origin="prospeo",
        company_size="1-10",
        employee_count=3,
        size_origin="prospeo",
    )
    assert firm.industry.status in {"exact", "equivalent"}
    # 1-10 fuera del ICP de tamaños → size contradictory/similar, no industria.
    assert firm.industry.status != "contradictory"
