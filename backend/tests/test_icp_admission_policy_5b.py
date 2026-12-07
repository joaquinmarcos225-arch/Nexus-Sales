"""Bloque 5B: política PERFECT / NEAR / REJECT y coherencia gate ↔ score."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.models.enums import ProspectStatus
from app.services.lead_sourcing.icp_import_gate import (
    ICP_TIER_NEAR,
    ICP_TIER_PERFECT,
    ICP_TIER_REJECT,
    assess_icp_identity,
    icp_import_gate_reason,
    lead_passes_icp_import_gate,
)
from app.services.lead_sourcing.icp_score_audit import compute_icp_score_breakdown
from app.services.prospect_icp_admission import (
    apply_admission_score_cap,
    evaluate_contact_admission,
    tier_label,
)
from app.services.prospect_icp_checklist import build_prospect_icp_checklist
from app.services import prospect_scoring as scoring


def _camp(**kw):
    return SimpleNamespace(
        target_industry=kw.get("target_industry", "SaaS B2B"),
        target_country=kw.get("target_country", "Argentina"),
        target_role=kw.get("target_role", "CEO"),
        target_company_size=kw.get("target_company_size", "11-50"),
        **{k: v for k, v in kw.items() if k.startswith("target_") is False},
    )


def _fields(**kw):
    base = dict(
        role="CEO",
        industry="SaaS B2B",
        industry_origin="prospeo",
        country="Argentina",
        company_size="11-50",
        employee_count=30,
        size_origin="prospeo",
        email="ceo@acme.com",
        linkedin_url="https://linkedin.com/in/ceo",
        company_domain="acme.com",
        company_name="Acme",
    )
    base.update(kw)
    return base


def _lead_ns(camp, fields, **extra):
    payload = {**fields, "compatibility_score": extra.pop("compatibility_score", 85), "geo_status": None}
    payload.update(extra)
    return SimpleNamespace(**payload)


def test_perfect_company_and_contact():
    camp = _camp()
    ev = evaluate_contact_admission(_fields(), campaign=camp, fit_threshold=70)
    assert ev.tier == ICP_TIER_PERFECT
    assert ev.gate_reason is None
    assert ev.compatibility_score >= 65


def test_wrong_industry_high_signals_rejected():
    camp = _camp(target_industry="Fintech")
    fields = _fields(industry="Hospital healthcare", industry_origin="prospeo")
    tier, _, reason = assess_icp_identity(
        campaign_industry=camp.target_industry,
        campaign_country=camp.target_country,
        campaign_company_size=camp.target_company_size,
        prospect_industry=fields["industry"],
        prospect_country=fields["country"],
        company_size=fields["company_size"],
        employee_count=fields["employee_count"],
        industry_origin=fields["industry_origin"],
        size_origin=fields["size_origin"],
    )
    assert tier == ICP_TIER_REJECT
    assert reason
    ev = evaluate_contact_admission(fields, campaign=camp)
    assert ev.gate_reason is not None
    assert ev.compatibility_score <= 44


def test_wrong_size_rejected():
    camp = _camp(target_company_size="11-50")
    tier, _, _ = assess_icp_identity(
        campaign_industry=camp.target_industry,
        campaign_country=camp.target_country,
        campaign_company_size=camp.target_company_size,
        prospect_industry="SaaS",
        prospect_country="Argentina",
        company_size="1000+",
        employee_count=5000,
        industry_origin="prospeo",
        size_origin="prospeo",
    )
    assert tier == ICP_TIER_REJECT


def test_brazil_excluded_latam_minus():
    camp = _camp(target_country="LATAM (sin Brasil)", target_industry=None)
    lead = SimpleNamespace(
        role="CEO",
        industry=None,
        country="Brasil",
        company_name="Co",
        email="a@b.com",
        linkedin_url="https://linkedin.com/in/x",
        compatibility_score=80,
        company_size=None,
        employee_count=None,
        industry_origin=None,
        size_origin=None,
        geo_status=None,
    )
    assert not lead_passes_icp_import_gate(lead, camp, fit_threshold=70)


def test_unknown_country_with_industry_and_region_rejected():
    tier, _, reason = assess_icp_identity(
        campaign_industry="SaaS",
        campaign_country="Argentina",
        campaign_company_size=None,
        prospect_industry="SaaS",
        prospect_country=None,
        industry_origin="prospeo",
    )
    assert tier == ICP_TIER_REJECT
    assert "ubicación" in (reason or "").lower()


def test_valid_region_unknown_country_can_be_near():
    tier, _, _ = assess_icp_identity(
        campaign_industry=None,
        campaign_country="LATAM + Brasil",
        campaign_company_size=None,
        prospect_industry=None,
        prospect_country=None,
    )
    assert tier in (ICP_TIER_NEAR, ICP_TIER_REJECT)


def test_right_role_wrong_company_rejected():
    camp = _camp(target_industry="SaaS", target_role="CEO")
    fields = _fields(role="CEO", industry="Hospital healthcare", industry_origin="prospeo")
    assert not lead_passes_icp_import_gate(
        _lead_ns(camp, fields, compatibility_score=90),
        camp,
    )


def test_wrong_role_rejected():
    camp = _camp(target_role="CEO")
    reason = icp_import_gate_reason(
        campaign_role=camp.target_role,
        campaign_industry=camp.target_industry,
        campaign_country=camp.target_country,
        campaign_company_size=camp.target_company_size,
        prospect_role="Marketing Intern",
        prospect_industry="SaaS",
        prospect_country="Argentina",
        compatibility_score=95,
    )
    assert reason is not None


def test_seniority_incompatible_role_tier():
    camp = _camp(target_role="CEO")
    reason = icp_import_gate_reason(
        campaign_role=camp.target_role,
        campaign_industry=None,
        campaign_country="Argentina",
        campaign_company_size=None,
        prospect_role="Sales Development Representative",
        prospect_industry="SaaS",
        prospect_country="Argentina",
        compatibility_score=88,
    )
    assert reason is not None


def test_noisy_recruiter_excluded():
    camp = _camp()
    reason = icp_import_gate_reason(
        campaign_role=camp.target_role,
        campaign_industry=camp.target_industry,
        campaign_country=camp.target_country,
        campaign_company_size=camp.target_company_size,
        prospect_role="Technical Recruiter",
        prospect_industry="SaaS",
        prospect_country="Argentina",
        company_name="Staffing Co",
        compatibility_score=99,
    )
    assert reason is not None


def test_incomplete_data_near_not_perfect():
    tier, _, _ = assess_icp_identity(
        campaign_industry="SaaS",
        campaign_country="LATAM + Brasil",
        campaign_company_size="51-100",
        prospect_industry="SaaS",
        prospect_country="Brasil",
        employee_count=None,
        company_size=None,
        industry_origin="prospeo",
    )
    assert tier == ICP_TIER_NEAR


def test_near_score_capped_below_70():
    raw = compute_icp_score_breakdown(
        campaign_industry="SaaS",
        campaign_country="LATAM + Brasil",
        campaign_role="CEO",
        campaign_company_size="51-100",
        prospect_industry="SaaS",
        prospect_country="Brasil",
        prospect_role="CEO",
        email="a@acme.com",
        linkedin_url="https://linkedin.com/in/x",
    )
    capped = apply_admission_score_cap(raw.final_score, ICP_TIER_NEAR)
    assert capped <= 69


def test_role_first_path_uses_admission_cap(monkeypatch):
    from app.services.lead_sourcing import role_person_search as rps

    camp = SimpleNamespace(
        id=1,
        target_role="CEO",
        target_industry="Fintech payments",
        target_country="Argentina",
        target_company_size="11-50",
        product_id=1,
    )
    person = {
        "first_name": "Ana",
        "last_name": "Paz",
        "person_id": "p1",
        "email": "a@bad.com",
        "linkedin_url": "https://linkedin.com/in/ana",
        "organization": {"name": "Acme", "primary_domain": "acme.com"},
        "title": "CEO",
        "country": "Argentina",
        "industry": "Hospital healthcare",
        "employee_count": 30,
    }
    lead = rps.person_dict_to_role_lead(
        person,
        campaign=camp,
        fit_threshold=70,
        idx=0,
    )
    assert lead is None


def test_cache_scoring_respects_reject_tier():
    from app.services.lead_sourcing.prospeo_lead_fit import score_prospeo_contact_fit

    score, _ = score_prospeo_contact_fit(
        email="a@acme.com",
        company_domain="acme.com",
        company_icp_score=80,
        role="CEO",
        fit_threshold=70,
        icp_target_industry="Fintech",
        icp_target_country="Argentina",
        icp_target_role="CEO",
        icp_target_company_size="11-50",
        prospect_industry="Healthcare",
        prospect_country="Argentina",
        industry_origin="prospeo",
        linkedin_url="https://linkedin.com/in/x",
    )
    assert score <= 44


def test_score_gate_checklist_consistency():
    camp = _camp()
    fields = _fields()
    ev = evaluate_contact_admission(fields, campaign=camp)
    checklist = build_prospect_icp_checklist(
        SimpleNamespace(**fields, compatibility_score=ev.compatibility_score),
        camp,
    )
    assert ev.gate_reason is None
    assert all(i["state"] in {"match", "mismatch", "unknown"} for i in checklist)
    assert ev.compatibility_score == scoring.score_prospect_against_campaign(
        fields,
        campaign_country=camp.target_country,
        campaign_industry=camp.target_industry,
        campaign_role=camp.target_role,
        campaign_company_size=camp.target_company_size,
    )[0]


def test_latam_brasil_argentina_perfect_geo():
    tier, _, _ = assess_icp_identity(
        campaign_industry="SaaS",
        campaign_country="LATAM + Brasil",
        campaign_company_size=None,
        prospect_industry="SaaS",
        prospect_country="Argentina",
        industry_origin="prospeo",
    )
    assert tier in (ICP_TIER_PERFECT, ICP_TIER_NEAR)
    assert tier_label(tier) in {"PERFECT", "NEAR"}


def test_similar_industry_not_perfect():
    camp = _camp(target_industry="Enterprise SaaS")
    tier, _, _ = assess_icp_identity(
        campaign_industry=camp.target_industry,
        campaign_country=camp.target_country,
        campaign_company_size=camp.target_company_size,
        prospect_industry="Software",
        prospect_country="Argentina",
        company_size="11-50",
        employee_count=25,
        industry_origin="prospeo",
        size_origin="prospeo",
    )
    assert tier != ICP_TIER_PERFECT or tier == ICP_TIER_NEAR
