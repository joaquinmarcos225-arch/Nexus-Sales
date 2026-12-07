"""Etapa 4D: clasificador central en role-first y B2C; misma decisión que gate/caché."""

from __future__ import annotations

from types import SimpleNamespace

from app.services.lead_sourcing.b2c_person_search import person_dict_to_lead
from app.services.lead_sourcing.firmographics import assess_company_firmographics
from app.services.lead_sourcing.icp_import_gate import (
    ICP_TIER_NEAR,
    ICP_TIER_PERFECT,
    ICP_TIER_REJECT,
    assess_icp_identity,
    icp_identity_hard_reason,
    size_hard_score,
)
from app.services.lead_sourcing.role_person_search import person_dict_to_role_lead


def _camp(**kw):
    base = dict(
        id=1,
        target_role="CEO",
        target_country="Argentina",
        target_industry="SaaS",
        target_company_size="51-100",
    )
    base.update(kw)
    return SimpleNamespace(**base)


def _person(**kw):
    p = {
        "person_id": "p1",
        "first_name": "Ana",
        "last_name": "Paz",
        "full_name": "Ana Paz",
        "current_job_title": "CEO",
        "linkedin_url": "https://www.linkedin.com/in/ana-paz",
        "location": {"country": "Argentina"},
        "company": {
            "name": "Acme",
            "domain": "acme.com",
            "industry": "Software Development",
            "employee_range": "51-100",
            "employee_count": 80,
        },
    }
    company = dict(p["company"])
    if "industry" in kw:
        company["industry"] = kw.pop("industry")
    if "employee_count" in kw:
        company["employee_count"] = kw.pop("employee_count")
    if "employee_range" in kw:
        company["employee_range"] = kw.pop("employee_range")
        company["company_size"] = company["employee_range"]
    p["company"] = company
    p["_search_company"] = dict(company)
    p.update(kw)
    return p


def _b2c_lead(person, campaign, **extra):
    return person_dict_to_lead(
        person,
        campaign_id=campaign.id,
        idx=0,
        country_hint=campaign.target_country,
        interests=list(extra.get("interests") or []),
        locations=["Argentina"],
        campaign=campaign,
    )


def _engines(person, campaign, *, monkeypatch):
    monkeypatch.setattr(
        "app.services.lead_sourcing.role_person_search.resolve_canonical_locations",
        lambda *a, **k: ["Argentina"],
    )
    firm = assess_company_firmographics(
        campaign_industry=campaign.target_industry,
        campaign_company_size=campaign.target_company_size,
        industry=person["company"].get("industry"),
        industry_origin="prospeo",
        company_size=person["company"].get("employee_range") or person["company"].get("company_size"),
        employee_count=person["company"].get("employee_count"),
        size_origin="prospeo",
    )
    tier, _, reason = assess_icp_identity(
        campaign_industry=campaign.target_industry,
        campaign_country=campaign.target_country,
        campaign_company_size=campaign.target_company_size,
        prospect_industry=person["company"].get("industry"),
        prospect_country="Argentina",
        company_size=person["company"].get("employee_range") or person["company"].get("company_size"),
        employee_count=person["company"].get("employee_count"),
        industry_origin="prospeo",
        size_origin="prospeo",
    )
    cache_reason = icp_identity_hard_reason(
        campaign_industry=campaign.target_industry,
        campaign_country=campaign.target_country,
        campaign_company_size=campaign.target_company_size,
        prospect_industry=person["company"].get("industry"),
        prospect_country="Argentina",
        company_size=person["company"].get("employee_range") or person["company"].get("company_size"),
        employee_count=person["company"].get("employee_count"),
        industry_origin="prospeo",
        size_origin="prospeo",
    )
    role_lead = person_dict_to_role_lead(person, campaign=campaign, idx=0)
    return firm, tier, reason, cache_reason, role_lead


def test_exact_industry_and_size_agree_across_engines(monkeypatch):
    camp = _camp(target_industry="Software Development")
    person = _person(industry="Software Development", employee_count=80, employee_range="51-100")
    firm, tier, _, cache_reason, role_lead = _engines(person, camp, monkeypatch=monkeypatch)
    assert firm.industry.status == "exact"
    assert firm.size.status == "exact"
    assert firm.combined == "confirmed"
    assert tier == ICP_TIER_PERFECT
    assert cache_reason is None
    assert role_lead is not None
    assert role_lead.industry_origin == "prospeo"
    assert role_lead.size_origin == "prospeo"
    leftover_b2c = _camp(target_industry="Software Development", target_company_size="51-100")
    b2c = _b2c_lead(person, leftover_b2c)
    assert b2c is not None


def test_valid_equivalence_agrees_across_engines(monkeypatch):
    camp = _camp()
    person = _person(industry="Software Development", employee_count=80)
    firm, tier, _, cache_reason, role_lead = _engines(person, camp, monkeypatch=monkeypatch)
    # SaaS ≈ Software Development (equivalent) o exact si el ICP se expandió a label Prospeo.
    assert firm.industry.status in {"exact", "equivalent"}
    assert firm.size.status == "exact"
    assert firm.combined == "confirmed"
    assert tier == ICP_TIER_PERFECT
    assert cache_reason is None
    assert role_lead is not None
    assert _b2c_lead(person, camp) is not None


def test_contradictory_industry_exact_size_rejected_everywhere(monkeypatch):
    camp = _camp()
    person = _person(industry="Construction", employee_count=80)
    firm, tier, reason, cache_reason, role_lead = _engines(person, camp, monkeypatch=monkeypatch)
    assert firm.industry.status == "contradictory"
    assert firm.size.status == "exact"
    assert firm.contradicts_icp is True
    assert tier == ICP_TIER_REJECT
    assert reason and "industria" in reason.lower()
    assert cache_reason is not None
    assert role_lead is None
    assert _b2c_lead(person, camp) is None


def test_exact_industry_contradictory_size_rejected_everywhere(monkeypatch):
    camp = _camp(target_industry="Software Development")
    person = _person(industry="Software Development", employee_count=5000, employee_range=None)
    person["company"].pop("company_size", None)
    person["_search_company"].pop("company_size", None)
    person["company"].pop("employee_range", None)
    person["_search_company"].pop("employee_range", None)
    firm, tier, reason, cache_reason, role_lead = _engines(person, camp, monkeypatch=monkeypatch)
    assert firm.industry.status == "exact"
    assert firm.size.status == "contradictory"
    assert firm.contradicts_icp is True
    assert tier == ICP_TIER_REJECT
    assert reason and "tamaño" in reason.lower()
    assert cache_reason is not None
    assert role_lead is None
    assert _b2c_lead(person, camp) is None


def test_adjacent_ranges_are_similar_not_dropped(monkeypatch):
    camp = _camp(target_industry=None, target_company_size="51-100")
    person = _person(industry=None, employee_range="101-200", employee_count=None)
    person["company"].pop("employee_count", None)
    person["_search_company"].pop("employee_count", None)
    firm, tier, _, cache_reason, role_lead = _engines(person, camp, monkeypatch=monkeypatch)
    assert firm.size.status == "similar"
    assert firm.confirmed is False
    assert tier == ICP_TIER_NEAR
    assert cache_reason is None
    assert role_lead is not None
    score, note = size_hard_score(
        campaign_size="51-100",
        company_size="101-200",
        origin="prospeo",
    )
    assert score == 70
    assert "adyacente" in note.lower() or "similar" in note.lower() or "banda" in note.lower()


def test_1000_plus_accepts_5000_in_role_first(monkeypatch):
    camp = _camp(target_industry=None, target_company_size="1000+")
    person = _person(industry=None, employee_count=5000, employee_range="1000+")
    firm, tier, _, cache_reason, role_lead = _engines(person, camp, monkeypatch=monkeypatch)
    assert firm.size.status == "exact"
    assert tier == ICP_TIER_PERFECT
    assert cache_reason is None
    assert role_lead is not None


def test_origin_icp_is_not_evidence(monkeypatch):
    camp = _camp()
    firm = assess_company_firmographics(
        campaign_industry="SaaS",
        campaign_company_size="51-100",
        industry="SaaS",
        industry_origin="icp",
        employee_count=80,
        size_origin="prospeo",
    )
    assert firm.industry.status == "incomplete"
    assert firm.confirmed is False
    tier, _, reason = assess_icp_identity(
        campaign_industry="SaaS",
        campaign_country="Argentina",
        campaign_company_size="51-100",
        prospect_industry="SaaS",
        prospect_country="Argentina",
        employee_count=80,
        industry_origin="icp",
        size_origin="prospeo",
    )
    # Industria pedida + solo stamp ICP (sin evidencia) → rechazo duro de calidad.
    assert tier == ICP_TIER_REJECT
    assert reason and "industria desconocida" in reason


def test_historical_without_origin_is_not_auto_confirmed(monkeypatch):
    camp = _camp()
    firm = assess_company_firmographics(
        campaign_industry="SaaS",
        campaign_company_size="51-100",
        industry="Software Development",
        industry_origin=None,
        employee_count=80,
        size_origin=None,
    )
    assert firm.industry.status == "review"
    assert firm.size.status == "review"
    assert firm.confirmed is False
    tier, _, _ = assess_icp_identity(
        campaign_industry="SaaS",
        campaign_country="Argentina",
        campaign_company_size="51-100",
        prospect_industry="Software Development",
        prospect_country="Argentina",
        employee_count=80,
        industry_origin=None,
        size_origin=None,
    )
    assert tier == ICP_TIER_NEAR


def test_unrequested_dims_do_not_penalize_role_first_or_b2c(monkeypatch):
    camp = _camp(target_industry=None, target_company_size=None)
    person = _person(industry="Oil & Gas", employee_count=8, employee_range="1-10")
    firm, tier, _, cache_reason, role_lead = _engines(person, camp, monkeypatch=monkeypatch)
    assert firm.industry.status is None
    assert firm.size.status is None
    assert firm.combined is None
    assert cache_reason is None
    assert role_lead is not None
    b2c_camp = _camp(target_industry=None, target_company_size=None, target_role="Personal Trainer")
    b2c = _b2c_lead(person, b2c_camp, interests=["fitness"])
    assert b2c is not None
    assert b2c.industry == "Oil & Gas"


def test_missing_company_data_is_incomplete_not_invented(monkeypatch):
    camp = _camp()
    person = _person()
    person["company"] = {"name": "Acme", "domain": "acme.com"}
    person["_search_company"] = {"name": "Acme", "domain": "acme.com"}
    firm, tier, _, cache_reason, role_lead = _engines(person, camp, monkeypatch=monkeypatch)
    assert firm.industry.status == "incomplete"
    assert firm.size.status == "incomplete"
    assert firm.confirmed is False
    # Sin industria observada con ICP industria → no entra como importable.
    assert tier == ICP_TIER_REJECT
    assert cache_reason is not None
    assert role_lead is None


def test_b2c_does_not_require_industry_or_size():
    camp = _camp(target_industry=None, target_company_size=None, target_role="Personal Trainer")
    person = {
        "person_id": "p2",
        "full_name": "Luis Coach",
        "current_job_title": "Running coach",
        "linkedin_url": "https://www.linkedin.com/in/luis-coach",
        "location": {"country": "Argentina"},
        "company": {"name": "Gym SA", "industry": "Wellness"},
    }
    lead = _b2c_lead(person, camp, interests=["running"])
    assert lead is not None
    assert lead.industry == "Wellness"
    assert lead.industry_origin == "prospeo"
    assert lead.industry != "running"


def test_role_and_geo_still_filter(monkeypatch):
    monkeypatch.setattr(
        "app.services.lead_sourcing.role_person_search.resolve_canonical_locations",
        lambda *a, **k: ["Argentina"],
    )
    camp = _camp(target_industry=None, target_company_size=None)
    ok = person_dict_to_role_lead(_person(), campaign=camp, idx=0)
    assert ok is not None
    geo_miss = person_dict_to_role_lead(
        _person(location={"country": "Philippines"}), campaign=camp, idx=0
    )
    assert geo_miss is None
    role_miss = person_dict_to_role_lead(
        _person(current_job_title="Recruiter"), campaign=camp, idx=0
    )
    assert role_miss is None
