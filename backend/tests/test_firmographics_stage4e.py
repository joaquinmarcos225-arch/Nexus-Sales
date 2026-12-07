"""Etapa 4E: clasificador central en company-first / Brave, misma decisión que gate/caché."""

from __future__ import annotations

from types import SimpleNamespace

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.models.company import Company
from app.schemas.lead_sourcing import CompanyCandidateRead
from app.services.lead_sourcing.firmographics import (
    annotate_company_firmographics,
    assess_company_firmographics,
    extract_brave_observed_industry,
    overlay_company_firmographics,
)
from app.services.lead_sourcing.icp_import_gate import (
    ICP_TIER_NEAR,
    ICP_TIER_PERFECT,
    ICP_TIER_REJECT,
    assess_icp_identity,
    icp_identity_hard_reason,
    lead_passes_icp_import_gate,
)
from app.services.lead_sourcing.mvp_enrichment import _lead_from_prospeo_person
from app.services.lead_sourcing.providers.web_search_company import WebSearchCompanyProvider
from app.services.nexus_contact_cache import (
    find_cached_companies_for_campaign,
    upsert_contact_from_import,
)


def _session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def _campaign(**kw):
    base = dict(
        id=1,
        target_role="CEO",
        target_country="Argentina",
        target_industry="SaaS",
        target_company_size="51-100",
        icp_ai_last_analysis=None,
    )
    base.update(kw)
    return SimpleNamespace(**base)


def _company(**kw):
    defaults = dict(
        external_id="websearch-acme",
        provider="web_search",
        name="Acme",
        website_url="https://www.linkedin.com/company/acme",
        industry=None,
        industry_origin=None,
        country="Argentina",
        company_domain="acme.com",
        company_size=None,
        employee_count=None,
        size_origin=None,
        canonical_key="acme.com",
        result_kind="company",
        icp_relevance_score=80,
    )
    defaults.update(kw)
    return CompanyCandidateRead(**defaults)


def _person(**kw):
    org = {
        "name": "Acme",
        "domain": "acme.com",
        "industry": kw.pop("org_industry", None),
        "employee_range": kw.pop("org_range", None),
        "employee_count": kw.pop("org_count", None),
        "company_size": kw.pop("org_size", None),
    }
    p = {
        "person_id": "p1",
        "first_name": "Ana",
        "last_name": "Paz",
        "full_name": "Ana Paz",
        "current_job_title": kw.pop("role", "CEO"),
        "linkedin_url": "https://www.linkedin.com/in/ana-paz",
        "email": kw.pop("email", "ana@acme.com"),
        "location": {"country": kw.pop("person_country", "Argentina")},
        "company": org,
    }
    p.update(kw)
    return p


def _lead_from(company, person=None, campaign=None, **kw):
    camp = campaign or _campaign()
    return _lead_from_prospeo_person(
        person=person or _person(),
        company=company,
        campaign_id=camp.id,
        fit_score=80,
        fit_threshold=70,
        idx=0,
        icp_target_role=camp.target_role,
        icp_target_industry=camp.target_industry,
        icp_target_country=camp.target_country,
        icp_target_company_size=camp.target_company_size,
        **kw,
    )


def _identity(**kw):
    camp = _campaign()
    return assess_icp_identity(
        campaign_industry=kw.get("campaign_industry", camp.target_industry),
        campaign_country=kw.get("campaign_country", camp.target_country),
        campaign_company_size=kw.get("campaign_company_size", camp.target_company_size),
        prospect_industry=kw.get("prospect_industry"),
        prospect_country=kw.get("prospect_country", "Argentina"),
        company_size=kw.get("company_size"),
        employee_count=kw.get("employee_count"),
        industry_origin=kw.get("industry_origin"),
        size_origin=kw.get("size_origin"),
    )


def _search_companies(monkeypatch, snippet, *, title="Acme | LinkedIn", industry="SaaS"):
    hits = [("https://www.linkedin.com/company/acme", title, snippet)]
    monkeypatch.setattr(
        "app.services.lead_sourcing.providers.web_search_company.search_web",
        lambda *a, **k: hits,
    )
    monkeypatch.setattr(
        "app.services.lead_sourcing.providers.web_search_company.configured_backend",
        lambda: SimpleNamespace(label="brave_mock"),
    )
    monkeypatch.setattr(
        "app.services.lead_sourcing.providers.web_search_company.score_company_relevance",
        lambda *a, **k: 90,
    )
    monkeypatch.setattr(
        "app.services.lead_sourcing.sourcing_efficiency.brave_search_limits",
        lambda **k: (1, 5),
    )
    camp = _campaign(target_industry=industry, target_company_size=None)
    return WebSearchCompanyProvider().search_companies(camp, limit=5)


def test_brave_matching_industry(monkeypatch):
    found = _search_companies(
        monkeypatch,
        "Acme is a computer software company based in Buenos Aires, Argentina.",
        industry="SaaS",
    )
    assert found
    company = next(c for c in found if c.result_kind == "company")
    assert company.industry
    assert company.industry_origin == "brave"
    assert company.industry.lower() != "saas"
    firm = assess_company_firmographics(
        campaign_industry="SaaS",
        industry=company.industry,
        industry_origin=company.industry_origin,
    )
    assert firm.industry.status in {"exact", "equivalent"}
    assert company.industry_status in {"exact", "equivalent"}
    assert company.firmographic_status == "confirmed"


def test_brave_equivalent_industry(monkeypatch):
    found = _search_companies(
        monkeypatch,
        "Andes Analytics builds software development tools for B2B teams in Argentina.",
        industry="SaaS",
    )
    company = next(c for c in found if c.result_kind == "company")
    assert company.industry_origin == "brave"
    assert company.industry_status == "equivalent"
    assert firm_status(company) == "confirmed"


def firm_status(company):
    return company.firmographic_status


def test_brave_similar_industry(monkeypatch):
    found = _search_companies(
        monkeypatch,
        "Acme provides IT Services and IT Consulting from Argentina.",
        industry="Software Development",
    )
    company = next(c for c in found if c.result_kind == "company")
    assert company.industry_origin == "brave"
    assert company.industry_status == "similar"
    assert company.firmographic_status == "similar"
    tier, _, reason = _identity(
        campaign_industry="Software Development",
        prospect_industry=company.industry,
        industry_origin="brave",
        campaign_company_size=None,
    )
    assert tier == ICP_TIER_NEAR
    assert reason is None


def test_brave_no_industry(monkeypatch):
    found = _search_companies(
        monkeypatch,
        "Acme is a leading company headquartered in Buenos Aires, Argentina.",
        industry="SaaS",
    )
    company = next(c for c in found if c.result_kind == "company")
    assert company.industry is None
    assert company.industry_origin is None
    assert company.industry_status == "incomplete"
    assert company.firmographic_status == "incomplete"


def test_brave_contradictory_industry(monkeypatch):
    found = _search_companies(
        monkeypatch,
        "Acme is a real estate agency serving buyers in Buenos Aires, Argentina.",
        industry="SaaS",
    )
    companies = [c for c in found if c.result_kind == "company"]
    assert companies == []
    observed = extract_brave_observed_industry(
        title="Acme | LinkedIn",
        snippet="Acme is a real estate agency serving buyers in Buenos Aires, Argentina.",
        campaign_industry="SaaS",
    )
    assert observed
    firm = assess_company_firmographics(
        campaign_industry="SaaS",
        industry=observed,
        industry_origin="brave",
    )
    assert firm.industry.status == "contradictory"
    assert firm.contradicts_icp is True


def test_icp_query_is_not_copied_as_observed_industry():
    observed = extract_brave_observed_industry(
        title="Top SaaS companies in Argentina 2024",
        snippet="A directory of SaaS companies hiring in Argentina this year.",
        campaign_industry="SaaS",
    )
    assert observed is None
    company = annotate_company_firmographics(
        _company(industry=None, industry_origin=None),
        campaign_industry="SaaS",
        campaign_company_size="51-100",
    )
    assert company.industry is None
    assert company.industry_status == "incomplete"
    stamped = assess_company_firmographics(
        campaign_industry="SaaS",
        industry="SaaS",
        industry_origin="icp",
    )
    assert stamped.industry.status == "incomplete"
    assert stamped.industry.observed is None


def test_prospeo_size_keeps_origin():
    company = _company(
        industry="Computer Software",
        industry_origin="brave",
    )
    lead = _lead_from(
        company,
        _person(org_industry=None, org_count=80, org_range="51-100"),
    )
    assert lead is not None
    assert lead.industry == "Computer Software"
    assert lead.industry_origin == "brave"
    assert lead.employee_count == 80
    assert lead.size_origin == "prospeo"
    firm = assess_company_firmographics(
        campaign_industry="SaaS",
        campaign_company_size="51-100",
        industry=lead.industry,
        industry_origin=lead.industry_origin,
        company_size=lead.company_size,
        employee_count=lead.employee_count,
        size_origin=lead.size_origin,
    )
    assert firm.size.status == "exact"
    assert firm.industry.status in {"exact", "equivalent"}
    assert firm.combined == "confirmed"


def test_size_1000_plus_with_5000_employees():
    lead = _lead_from(
        _company(industry="Software Development", industry_origin="brave"),
        _person(org_count=5000, org_range="1000+"),
        _campaign(target_company_size="1000+"),
    )
    assert lead is not None
    assert lead.employee_count == 5000
    assert lead.size_origin == "prospeo"
    firm = assess_company_firmographics(
        campaign_company_size="1000+",
        employee_count=5000,
        size_origin="prospeo",
    )
    assert firm.size.status == "exact"
    tier, _, reason = _identity(
        campaign_company_size="1000+",
        prospect_industry="Software Development",
        industry_origin="brave",
        employee_count=5000,
        size_origin="prospeo",
    )
    assert tier == ICP_TIER_PERFECT
    assert reason is None


def test_adjacent_size_ranges_are_similar():
    lead = _lead_from(
        _company(industry="Software Development", industry_origin="brave"),
        _person(org_range="101-200", org_size="101-200"),
    )
    assert lead is not None
    assert lead.size_origin == "prospeo"
    firm = assess_company_firmographics(
        campaign_company_size="51-100",
        company_size=lead.company_size,
        size_origin="prospeo",
        industry=lead.industry,
        industry_origin="brave",
    )
    assert firm.size.status == "similar"
    assert firm.confirmed is False
    tier, _, reason = _identity(
        prospect_industry=lead.industry,
        industry_origin="brave",
        company_size=lead.company_size,
        size_origin="prospeo",
    )
    assert tier == ICP_TIER_NEAR
    assert reason is None


def test_historical_without_origin_is_review():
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
    tier, _, _ = _identity(
        prospect_industry="Software Development",
        employee_count=80,
        industry_origin=None,
        size_origin=None,
    )
    assert tier == ICP_TIER_NEAR


def test_exact_industry_contradictory_size():
    lead = _lead_from(
        _company(industry="Computer Software", industry_origin="brave"),
        _person(org_count=8, org_range="1-10"),
        _campaign(target_company_size="1000+"),
    )
    assert lead is None
    firm = assess_company_firmographics(
        campaign_industry="SaaS",
        campaign_company_size="1000+",
        industry="Computer Software",
        industry_origin="brave",
        employee_count=8,
        size_origin="prospeo",
    )
    assert firm.industry.status in {"exact", "equivalent"}
    assert firm.size.status == "contradictory"
    assert firm.contradicts_icp is True
    tier, _, reason = _identity(
        campaign_company_size="1000+",
        prospect_industry="Computer Software",
        industry_origin="brave",
        employee_count=8,
        size_origin="prospeo",
    )
    assert tier == ICP_TIER_REJECT
    assert reason


def test_contradictory_industry_exact_size():
    lead = _lead_from(
        _company(industry="Real Estate", industry_origin="brave"),
        _person(org_count=80, org_range="51-100"),
    )
    assert lead is None
    company = annotate_company_firmographics(
        _company(industry="Real Estate", industry_origin="brave", employee_count=80, size_origin="prospeo"),
        campaign_industry="SaaS",
        campaign_company_size="51-100",
    )
    assert company.firmographic_status == "contradictory"
    tier, _, reason = _identity(
        prospect_industry="Real Estate",
        industry_origin="brave",
        employee_count=80,
        size_origin="prospeo",
    )
    assert tier == ICP_TIER_REJECT
    assert "industria" in (reason or "").lower()


def test_incomplete_company_can_still_participate():
    company = annotate_company_firmographics(
        _company(industry=None, industry_origin=None),
        campaign_industry="SaaS",
        campaign_company_size="51-100",
    )
    assert company.industry_status == "incomplete"
    assert company.size_status == "incomplete"
    assert company.firmographic_status == "incomplete"
    lead = _lead_from(company, _person(org_industry=None, org_count=None, org_range=None))
    assert lead is not None
    assert lead.industry is None
    assert lead.industry_origin is None
    tier, _, reason = _identity(
        prospect_industry=None,
        industry_origin=None,
        employee_count=None,
        size_origin=None,
        campaign_company_size="51-100",
    )
    assert tier == ICP_TIER_NEAR
    assert reason is None
    assert lead_passes_icp_import_gate(
        SimpleNamespace(
            role="CEO",
            industry=None,
            country="Argentina",
            company_name="Acme",
            company_domain="acme.com",
            linkedin_url="https://linkedin.com/in/ana-paz",
            email="ana@acme.com",
            compatibility_score=80,
            company_size=None,
            employee_count=None,
            industry_origin=None,
            size_origin=None,
        ),
        _campaign(),
    )


def test_company_first_gate_and_cache_are_consistent():
    db = _session()
    tenant = Company(name="Tenant", plan="starter", employee_count=1)
    db.add(tenant)
    db.flush()
    upsert_contact_from_import(
        db,
        tenant_company_id=tenant.id,
        campaign_id=None,
        name="Ana Paz",
        role="CEO",
        email="ana@andes.com",
        company_name="Andes Analytics",
        company_website="https://www.andes.com",
        country="Argentina",
        industry="Software Development",
        industry_origin="brave",
        employee_count=80,
        company_size="51-100",
        size_origin="prospeo",
        source_provider="prospeo",
        source_external_id="cf-1",
        record_delivery=False,
    )
    db.commit()
    camp = _campaign(company_id=tenant.id)
    companies, diag = find_cached_companies_for_campaign(db, camp, limit=5)
    assert diag["kept"] == 1
    company = companies[0]
    assert company.industry == "Software Development"
    assert company.industry_origin == "brave"
    assert company.size_origin == "prospeo"
    assert company.employee_count == 80
    assert company.industry_status == "equivalent"
    assert company.size_status == "exact"
    gate_tier, _, gate_reason = assess_icp_identity(
        campaign_industry=camp.target_industry,
        campaign_country=camp.target_country,
        campaign_company_size=camp.target_company_size,
        prospect_industry=company.industry,
        prospect_country=company.country,
        company_size=company.company_size,
        employee_count=company.employee_count,
        industry_origin=company.industry_origin,
        size_origin=company.size_origin,
    )
    assert gate_tier == ICP_TIER_PERFECT
    assert gate_reason is None
    lead = _lead_from(
        company,
        _person(org_industry=None, org_count=None, email="ana@andes.com"),
        camp,
    )
    assert lead is not None
    assert lead.industry_origin == "brave"
    assert lead.size_origin == "prospeo"
    assert icp_identity_hard_reason(
        campaign_industry=camp.target_industry,
        campaign_country=camp.target_country,
        campaign_company_size=camp.target_company_size,
        prospect_industry=lead.industry,
        prospect_country=lead.country,
        company_size=lead.company_size,
        employee_count=lead.employee_count,
        industry_origin=lead.industry_origin,
        size_origin=lead.size_origin,
    ) is None


def test_role_and_geo_still_work():
    company = _company(industry="Software Development", industry_origin="brave")
    ok = _lead_from(company, _person(role="CEO", person_country="Argentina"))
    assert ok is not None
    assert ok.role == "CEO"
    geo_miss = _lead_from(company, _person(person_country="Philippines"))
    assert geo_miss is None
    recruiter = _lead_from(company, _person(role="Recruiter"))
    assert recruiter is None


def test_overlay_does_not_overwrite_prospeo_with_brave():
    prospeo = _company(
        industry="Software Development",
        industry_origin="prospeo",
        employee_count=80,
        size_origin="prospeo",
    )
    brave = _company(
        industry="IT Services",
        industry_origin="brave",
        employee_count=None,
        size_origin=None,
    )
    merged = overlay_company_firmographics(prospeo, brave)
    assert merged.industry == "Software Development"
    assert merged.industry_origin == "prospeo"
    assert merged.employee_count == 80
    assert merged.size_origin == "prospeo"
    filled = overlay_company_firmographics(
        _company(industry=None),
        _company(industry="Computer Software", industry_origin="brave"),
    )
    assert filled.industry == "Computer Software"
    assert filled.industry_origin == "brave"
