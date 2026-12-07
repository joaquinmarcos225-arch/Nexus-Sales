"""Validación 5A/5B: coherencia entre import, caché, company-first y role-first."""

from __future__ import annotations

import time
from types import SimpleNamespace

from app.services.lead_sourcing.icp_import_gate import (
    ICP_TIER_REJECT,
    assess_icp_identity,
    icp_import_gate_reason,
    lead_passes_icp_import_gate,
)
from app.services.lead_sourcing.prospeo_lead_fit import score_prospeo_contact_fit
from app.services.lead_sourcing.role_person_search import person_dict_to_role_lead
from app.services.prospect_icp_admission import evaluate_contact_admission
from app.services.prospect_icp_checklist import build_prospect_icp_checklist
from app.services import prospect_scoring as scoring


def _camp(**kw):
    return SimpleNamespace(
        target_industry=kw.get("target_industry", "SaaS B2B"),
        target_country=kw.get("target_country", "Argentina"),
        target_role=kw.get("target_role", "CEO"),
        target_company_size=kw.get("target_company_size", "11-50"),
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


def test_contradictory_industry_rejected_across_paths():
    camp = _camp(target_industry="Fintech")
    fields = _fields(industry="Hospital healthcare", industry_origin="prospeo")
    tier, _, _ = assess_icp_identity(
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
    ev = evaluate_contact_admission(fields, campaign=camp)
    assert ev.gate_reason is not None
    assert ev.compatibility_score <= 44
    score_cache, _ = score_prospeo_contact_fit(
        email=fields["email"],
        company_domain=fields["company_domain"],
        company_icp_score=80,
        role=fields["role"],
        fit_threshold=70,
        icp_target_industry=camp.target_industry,
        icp_target_country=camp.target_country,
        icp_target_role=camp.target_role,
        icp_target_company_size=camp.target_company_size,
        prospect_industry=fields["industry"],
        prospect_country=fields["country"],
        industry_origin=fields["industry_origin"],
        company_size=fields["company_size"],
        employee_count=fields["employee_count"],
        size_origin=fields["size_origin"],
        linkedin_url=fields["linkedin_url"],
    )
    assert score_cache <= 44
    lead = SimpleNamespace(**fields, compatibility_score=score_cache)
    assert not lead_passes_icp_import_gate(lead, camp)


def test_known_industry_unknown_country_still_rejected():
    tier, _, reason = assess_icp_identity(
        campaign_industry="SaaS",
        campaign_country="Argentina",
        campaign_company_size=None,
        prospect_industry="SaaS",
        prospect_country=None,
        industry_origin="prospeo",
    )
    assert tier == ICP_TIER_REJECT
    assert reason and "ubicación" in reason.lower()


def test_role_first_and_scoring_agree_on_wrong_industry():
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
        "email": "a@acme.com",
        "linkedin_url": "https://linkedin.com/in/ana",
        "organization": {"name": "Acme", "primary_domain": "acme.com"},
        "title": "CEO",
        "country": "Argentina",
        "industry": "Hospital healthcare",
        "employee_count": 30,
    }
    assert person_dict_to_role_lead(person, campaign=camp, fit_threshold=70, idx=0) is None


def test_manual_import_fields_match_gate_and_checklist():
    camp = _camp()
    fields = _fields()
    ev = evaluate_contact_admission(fields, campaign=camp)
    score_path, _, _ = scoring.score_prospect_against_campaign(
        fields,
        campaign_country=camp.target_country,
        campaign_industry=camp.target_industry,
        campaign_role=camp.target_role,
        campaign_company_size=camp.target_company_size,
    )
    assert ev.compatibility_score == score_path
    assert ev.gate_reason is None
    checklist = build_prospect_icp_checklist(
        SimpleNamespace(**fields, compatibility_score=ev.compatibility_score),
        camp,
    )
    assert checklist
    assert ev.compatibility_score == ev.breakdown.final_score


def test_synthetic_batch_scoring_local_time():
    """Solo CPU local; no mide Prospeo/DB/red."""
    camp = _camp()
    fields = _fields()
    n = 400
    t0 = time.perf_counter()
    for i in range(n):
        f = {**fields, "email": f"u{i}@acme.com"}
        evaluate_contact_admission(f, campaign=camp)
    elapsed = time.perf_counter() - t0
    per_ms = (elapsed / n) * 1000
    assert per_ms < 50, f"scoring demasiado lento: {per_ms:.2f} ms/contacto"
    assert elapsed < 15, f"batch {n} tardó {elapsed:.2f}s"
