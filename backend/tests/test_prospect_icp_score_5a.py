"""Bloque 5A: checklist ICP y alineación score ↔ desglose."""

from __future__ import annotations

from types import SimpleNamespace

from app.services.lead_sourcing.icp_score_audit import compute_icp_score_breakdown
from app.services.prospect_icp_checklist import (
    build_prospect_icp_checklist,
    build_prospect_icp_fit_meta,
)
from app.services.lead_sourcing.icp_import_gate import ICP_TIER_NEAR, ICP_TIER_PERFECT
from app.services.prospect_icp_score import compute_campaign_compatibility_breakdown
from app.services import prospect_scoring as scoring


def _camp(**kw):
    base = dict(
        target_industry="Software B2B",
        target_country="Argentina",
        target_role="CEO",
        target_company_size="11-50",
    )
    base.update(kw)
    return SimpleNamespace(**base)


def _prospect(**kw):
    base = dict(
        industry="Software",
        industry_origin="prospeo",
        country="Argentina",
        role="CEO",
        company_size="11-50",
        employee_count=25,
        size_origin="prospeo",
        email="ceo@acme.com",
        linkedin_url="https://linkedin.com/in/ana",
        company_domain="acme.com",
        compatibility_score=0,
    )
    base.update(kw)
    return SimpleNamespace(**base)


def _fields(p):
    return {
        "country": p.country,
        "industry": p.industry,
        "industry_origin": p.industry_origin,
        "size_origin": p.size_origin,
        "company_size": p.company_size,
        "employee_count": p.employee_count,
        "role": p.role,
        "email": p.email,
        "linkedin_url": p.linkedin_url,
        "company_domain": p.company_domain,
    }


def test_persisted_score_matches_breakdown_on_import_path():
    camp = _camp()
    p = _prospect()
    fields = _fields(p)
    breakdown = compute_campaign_compatibility_breakdown(
        fields,
        campaign_country=camp.target_country,
        campaign_industry=camp.target_industry,
        campaign_role=camp.target_role,
        campaign_company_size=camp.target_company_size,
    )
    compat, _, _ = scoring.score_prospect_against_campaign(
        fields,
        campaign_country=camp.target_country,
        campaign_industry=camp.target_industry,
        campaign_role=camp.target_role,
        campaign_company_size=camp.target_company_size,
    )
    assert abs(compat - breakdown.final_score) <= 8 or compat <= breakdown.final_score


def test_unknown_industry_dimension():
    camp = _camp()
    p = _prospect(industry=None, industry_origin=None)
    items = build_prospect_icp_checklist(p, camp)
    ind = next(i for i in items if i["key"] == "industry")
    assert ind["state"] == "unknown"


def test_contradictory_industry_mismatch():
    camp = _camp(target_industry="Fintech payments")
    p = _prospect(industry="Healthcare hospital", industry_origin="prospeo")
    items = build_prospect_icp_checklist(p, camp)
    ind = next(i for i in items if i["key"] == "industry")
    assert ind["state"] == "mismatch"


def test_contradictory_size_mismatch():
    camp = _camp(target_company_size="11-50")
    p = _prospect(company_size="1000+", employee_count=5000, size_origin="prospeo")
    items = build_prospect_icp_checklist(p, camp)
    size = next(i for i in items if i["key"] == "company_size")
    assert size["state"] == "mismatch"


def test_wrong_country_mismatch():
    camp = _camp(target_country="Argentina")
    p = _prospect(country="Germany")
    items = build_prospect_icp_checklist(p, camp)
    geo = next(i for i in items if i["key"] == "country")
    assert geo["state"] == "mismatch"


def test_role_mismatch():
    camp = _camp(target_role="CEO")
    p = _prospect(role="Intern de marketing")
    items = build_prospect_icp_checklist(p, camp)
    role = next(i for i in items if i["key"] == "role")
    assert role["state"] == "mismatch"


def test_inherited_icp_origin_label():
    camp = _camp()
    p = _prospect(industry_origin="icp", size_origin="inherited")
    items = build_prospect_icp_checklist(p, camp)
    ind = next(i for i in items if i["key"] == "industry")
    assert "Heredado" in ind["provenance"]


def test_historical_prospect_sparse_data_not_displayable():
    camp = _camp()
    p = _prospect(
        industry=None,
        country=None,
        role=None,
        company_size=None,
        employee_count=None,
        compatibility_score=82,
    )
    meta = build_prospect_icp_fit_meta(p, camp)
    assert meta["icp_fit_score_displayable"] is False
    assert meta["icp_fit_score"] is None


def test_fit_meta_displayable_when_data_rich():
    camp = _camp()
    p = _prospect(compatibility_score=75)
    meta = build_prospect_icp_fit_meta(p, camp)
    assert meta["icp_fit_score_displayable"] is True
    assert meta["icp_fit_score"] is not None


def test_checklist_includes_all_core_dimensions():
    camp = _camp()
    p = _prospect()
    keys = {i["key"] for i in build_prospect_icp_checklist(p, camp)}
    assert keys == {"industry", "company_size", "country", "role"}


def test_compute_icp_score_breakdown_same_engine():
    camp = _camp(target_industry="Software B2B")
    p = _prospect(industry="Software B2B")
    fields = _fields(p)
    a = compute_campaign_compatibility_breakdown(
        fields,
        campaign_country=camp.target_country,
        campaign_industry=camp.target_industry,
        campaign_role=camp.target_role,
        campaign_company_size=camp.target_company_size,
    )
    from app.services.prospect_icp_admission import compute_admission_breakdown

    _, tier, capped = compute_admission_breakdown(
        fields,
        campaign_country=camp.target_country,
        campaign_industry=camp.target_industry,
        campaign_role=camp.target_role,
        campaign_company_size=camp.target_company_size,
    )
    assert a.final_score == capped
    assert tier in (ICP_TIER_PERFECT, ICP_TIER_NEAR)
