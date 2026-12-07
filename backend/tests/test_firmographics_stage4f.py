"""Etapa 4F: matriz de consistencia industria/tamaño entre motores. Mocks, sin proveedores reales."""

from __future__ import annotations

from types import SimpleNamespace

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.models.company import Company
from app.schemas.lead_sourcing import CompanyCandidateRead
from app.services import explorar as explorar_svc
from app.services.lead_sourcing.b2c_person_search import person_dict_to_lead
from app.services.lead_sourcing.firmographics import (
    assess_company_firmographics,
    cache_firmographic_inputs,
    extract_brave_observed_industry,
)
from app.services.lead_sourcing.icp_import_gate import (
    ICP_TIER_NEAR,
    ICP_TIER_PERFECT,
    ICP_TIER_REJECT,
    assess_icp_identity,
    icp_identity_hard_reason,
    lead_passes_icp_import_gate,
)
from app.services.lead_sourcing.icp_score_audit import (
    _score_company_size,
    _score_industry,
    compute_icp_score_breakdown,
)
from app.services.lead_sourcing.mvp_enrichment import _lead_from_prospeo_person
from app.services.lead_sourcing.role_person_search import person_dict_to_role_lead
from app.services.nexus_contact_cache import upsert_contact_from_import
from app.services.prospect_scoring import score_prospect_against_campaign


def _session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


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


def _row(
    *,
    industry="Software Development",
    industry_origin="prospeo",
    company_size="51-100",
    employee_count=80,
    size_origin="prospeo",
    country="Argentina",
):
    return SimpleNamespace(
        industry=industry,
        industry_origin=industry_origin,
        company_size=company_size,
        employee_count=employee_count,
        size_origin=size_origin,
        country=country,
        employer=None,
    )


def _explorar_filters(camp):
    out = {}
    if camp.target_industry:
        out["company_industry"] = {"include": [camp.target_industry]}
    if camp.target_company_size:
        out["company_headcount_range"] = [camp.target_company_size]
    return out


def _person(*, industry="Software Development", count=80, size="51-100", role="CEO", country="Argentina"):
    return {
        "person_id": "p1",
        "first_name": "Ana",
        "last_name": "Paz",
        "full_name": "Ana Paz",
        "current_job_title": role,
        "linkedin_url": "https://www.linkedin.com/in/ana-paz",
        "email": "ana@acme.com",
        "location": {"country": country},
        "company": {
            "name": "Acme",
            "domain": "acme.com",
            "industry": industry,
            "employee_range": size,
            "employee_count": count,
            "company_size": size,
        },
        "_search_company": {"name": "Acme", "domain": "acme.com", "industry": industry},
    }


def _company_cand(**kw):
    defaults = dict(
        external_id="co1",
        provider="web_search",
        name="Acme",
        website_url="https://acme.com",
        company_domain="acme.com",
        country="Argentina",
        industry=kw.pop("industry", "Computer Software"),
        industry_origin=kw.pop("industry_origin", "brave"),
        company_size=kw.pop("company_size", None),
        employee_count=kw.pop("employee_count", None),
        size_origin=kw.pop("size_origin", None),
        canonical_key="acme.com",
        result_kind="company",
        icp_relevance_score=80,
    )
    defaults.update(kw)
    return CompanyCandidateRead(**defaults)


def _lead_ns(camp, *, industry, industry_origin, company_size, employee_count, size_origin):
    return SimpleNamespace(
        role="CEO",
        industry=industry,
        country="Argentina",
        company_name="Acme",
        company_domain="acme.com",
        linkedin_url="https://linkedin.com/in/ana-paz",
        email="ana@acme.com",
        compatibility_score=80,
        company_size=company_size,
        employee_count=employee_count,
        industry_origin=industry_origin,
        size_origin=size_origin,
        geo_status="confirmed",
    )


def _matrix(camp, *, industry, industry_origin, company_size, employee_count, size_origin, monkeypatch=None):
    firm = assess_company_firmographics(
        campaign_industry=camp.target_industry,
        campaign_company_size=camp.target_company_size,
        industry=industry,
        industry_origin=industry_origin,
        company_size=company_size,
        employee_count=employee_count,
        size_origin=size_origin,
    )
    tier, _, _ = assess_icp_identity(
        campaign_industry=camp.target_industry,
        campaign_country=camp.target_country,
        campaign_company_size=camp.target_company_size,
        prospect_industry=industry,
        prospect_country="Argentina",
        company_size=company_size,
        employee_count=employee_count,
        industry_origin=industry_origin,
        size_origin=size_origin,
    )
    cache_hard = icp_identity_hard_reason(
        campaign_industry=camp.target_industry,
        campaign_country=camp.target_country,
        campaign_company_size=camp.target_company_size,
        prospect_industry=industry,
        prospect_country="Argentina",
        company_size=company_size,
        employee_count=employee_count,
        industry_origin=industry_origin,
        size_origin=size_origin,
    )
    cache_in = cache_firmographic_inputs(
        _row(
            industry=industry,
            industry_origin=industry_origin,
            company_size=company_size,
            employee_count=employee_count,
            size_origin=size_origin,
        )
    )
    explorar = explorar_svc.assess_explorar_firmographics(
        {
            "industry": industry,
            "industry_origin": industry_origin,
            "company_size": company_size,
            "employee_count": employee_count,
            "size_origin": size_origin,
            "role": "CEO",
        },
        _explorar_filters(camp),
    )
    breakdown = compute_icp_score_breakdown(
        campaign_industry=camp.target_industry,
        campaign_country=camp.target_country,
        campaign_role=camp.target_role,
        campaign_company_size=camp.target_company_size,
        prospect_industry=industry,
        prospect_country="Argentina",
        prospect_role="CEO",
        company_size=company_size,
        employee_count=employee_count,
        industry_origin=industry_origin,
        size_origin=size_origin,
        email="ana@acme.com",
        linkedin_url="https://linkedin.com/in/ana-paz",
        company_domain="acme.com",
    )
    gate_ok = lead_passes_icp_import_gate(
        _lead_ns(
            camp,
            industry=industry,
            industry_origin=industry_origin,
            company_size=company_size,
            employee_count=employee_count,
            size_origin=size_origin,
        ),
        camp,
    )
    role_lead = None
    company_lead = None
    if monkeypatch is not None:
        monkeypatch.setattr(
            "app.services.lead_sourcing.role_person_search.resolve_canonical_locations",
            lambda *a, **k: ["Argentina"],
        )
        role_lead = person_dict_to_role_lead(
            _person(
                industry=industry,
                count=employee_count,
                size=company_size,
            ),
            campaign=camp,
            idx=0,
        )
        company_lead = _lead_from_prospeo_person(
            person=_person(industry=industry, count=employee_count, size=company_size),
            company=_company_cand(
                industry=industry,
                industry_origin=industry_origin,
                company_size=company_size,
                employee_count=employee_count,
                size_origin=size_origin,
            ),
            campaign_id=camp.id,
            fit_score=80,
            fit_threshold=70,
            idx=0,
            icp_target_role=camp.target_role,
            icp_target_industry=camp.target_industry,
            icp_target_country=camp.target_country,
            icp_target_company_size=camp.target_company_size,
        )
    return {
        "firm": firm,
        "tier": tier,
        "cache_hard": cache_hard,
        "cache_in": cache_in,
        "explorar": explorar,
        "breakdown": breakdown,
        "gate_ok": gate_ok,
        "role_lead": role_lead,
        "company_lead": company_lead,
    }


def test_exact_consistent_across_engines(monkeypatch):
    camp = _camp(target_industry="Software Development")
    m = _matrix(
        camp,
        industry="Software Development",
        industry_origin="prospeo",
        company_size="51-100",
        employee_count=80,
        size_origin="prospeo",
        monkeypatch=monkeypatch,
    )
    assert m["firm"].industry.status == "exact"
    assert m["firm"].size.status == "exact"
    assert m["firm"].combined == "confirmed"
    assert m["tier"] == ICP_TIER_PERFECT
    assert m["cache_hard"] is None
    assert m["explorar"].combined == "confirmed"
    assert m["gate_ok"] is True
    assert m["role_lead"] is not None
    assert m["company_lead"] is not None
    assert m["breakdown"].industry_score == 100
    assert m["breakdown"].company_size_score == 100
    assert m["breakdown"].final_score >= 70


def test_equivalent_consistent_across_engines(monkeypatch):
    camp = _camp()
    m = _matrix(
        camp,
        industry="Software Development",
        industry_origin="prospeo",
        company_size=None,
        employee_count=80,
        size_origin="prospeo",
        monkeypatch=monkeypatch,
    )
    assert m["firm"].industry.status == "equivalent"
    assert m["firm"].size.status == "exact"
    assert m["firm"].combined == "confirmed"
    assert m["tier"] == ICP_TIER_PERFECT
    assert m["explorar"].industry.status == "equivalent"
    assert m["gate_ok"] is True
    assert m["breakdown"].industry_score == 90
    assert m["role_lead"] is not None
    assert m["company_lead"] is not None


def test_similar_not_treated_as_equivalent(monkeypatch):
    camp = _camp(target_industry="Software Development")
    m = _matrix(
        camp,
        industry="IT Services and IT Consulting",
        industry_origin="prospeo",
        company_size="51-100",
        employee_count=80,
        size_origin="prospeo",
        monkeypatch=monkeypatch,
    )
    assert m["firm"].industry.status == "similar"
    assert m["firm"].confirmed is False
    assert m["tier"] == ICP_TIER_NEAR
    assert m["explorar"].industry.status == "similar"
    assert m["breakdown"].industry_score == 70
    assert m["breakdown"].industry_score < 90
    assert m["gate_ok"] is True
    assert m["role_lead"] is not None
    assert m["company_lead"] is not None


def test_incomplete_not_confirmed_not_auto_dropped(monkeypatch):
    camp = _camp()
    m = _matrix(
        camp,
        industry=None,
        industry_origin=None,
        company_size=None,
        employee_count=None,
        size_origin=None,
        monkeypatch=monkeypatch,
    )
    assert m["firm"].industry.status == "incomplete"
    assert m["firm"].confirmed is False
    assert m["tier"] == ICP_TIER_NEAR
    assert m["cache_hard"] is None
    assert m["explorar"].industry.status == "incomplete"
    assert m["gate_ok"] is True
    assert m["role_lead"] is not None
    assert m["company_lead"] is not None
    assert m["breakdown"].industry_score == 40 or m["breakdown"].industry_score == 0


def test_contradictory_rejected_everywhere(monkeypatch):
    camp = _camp()
    m = _matrix(
        camp,
        industry="Real Estate",
        industry_origin="prospeo",
        company_size="51-100",
        employee_count=80,
        size_origin="prospeo",
        monkeypatch=monkeypatch,
    )
    assert m["firm"].industry.status == "contradictory"
    assert m["firm"].contradicts_icp is True
    assert m["tier"] == ICP_TIER_REJECT
    assert m["cache_hard"]
    assert m["explorar"].industry.status == "contradictory"
    assert m["gate_ok"] is False
    assert m["role_lead"] is None
    assert m["company_lead"] is None
    assert m["breakdown"].industry_score == 0
    assert m["breakdown"].final_score < 70


def test_review_historical_without_origin():
    camp = _camp()
    m = _matrix(
        camp,
        industry="Software Development",
        industry_origin=None,
        company_size="51-100",
        employee_count=80,
        size_origin=None,
    )
    assert m["firm"].industry.status == "review"
    assert m["firm"].size.status == "review"
    assert m["firm"].confirmed is False
    assert m["tier"] == ICP_TIER_NEAR
    assert m["explorar"].industry.status == "review"
    assert m["breakdown"].industry_score == 50
    assert m["breakdown"].company_size_score == 50


def test_origin_icp_is_not_evidence():
    camp = _camp()
    m = _matrix(
        camp,
        industry="SaaS",
        industry_origin="icp",
        company_size="51-100",
        employee_count=80,
        size_origin="prospeo",
    )
    assert m["firm"].industry.status == "incomplete"
    assert m["firm"].confirmed is False
    assert m["tier"] == ICP_TIER_NEAR
    assert m["explorar"].industry.status == "incomplete"
    assert m["breakdown"].industry_score == 40


def test_unrequested_dims_do_not_penalize():
    camp = _camp(target_industry=None, target_company_size=None)
    m = _matrix(
        camp,
        industry="Oil & Gas",
        industry_origin="prospeo",
        company_size="1-10",
        employee_count=8,
        size_origin="prospeo",
    )
    assert m["firm"].industry.status is None
    assert m["firm"].size.status is None
    assert m["firm"].combined is None
    assert m["tier"] == ICP_TIER_PERFECT
    assert m["cache_hard"] is None
    assert m["explorar"].industry.status is None
    assert m["gate_ok"] is True
    b2c = person_dict_to_lead(
        _person(industry="Oil & Gas", count=8, size="1-10"),
        campaign_id=1,
        idx=0,
        country_hint="Argentina",
        interests=["running"],
        locations=["Argentina"],
        campaign=camp,
    )
    assert b2c is not None


def test_contradictory_industry_and_exact_size(monkeypatch):
    camp = _camp()
    m = _matrix(
        camp,
        industry="Real Estate",
        industry_origin="brave",
        company_size="51-100",
        employee_count=80,
        size_origin="prospeo",
        monkeypatch=monkeypatch,
    )
    assert m["firm"].industry.status == "contradictory"
    assert m["firm"].size.status == "exact"
    assert m["firm"].contradicts_icp is True
    assert m["tier"] == ICP_TIER_REJECT
    assert m["gate_ok"] is False
    assert m["role_lead"] is None
    assert m["breakdown"].final_score < 70


def test_exact_industry_contradictory_size(monkeypatch):
    camp = _camp(target_company_size="1000+")
    m = _matrix(
        camp,
        industry="Computer Software",
        industry_origin="brave",
        company_size="1-10",
        employee_count=8,
        size_origin="prospeo",
        monkeypatch=monkeypatch,
    )
    assert m["firm"].industry.status in {"exact", "equivalent"}
    assert m["firm"].size.status == "contradictory"
    assert m["tier"] == ICP_TIER_REJECT
    assert m["gate_ok"] is False
    assert m["company_lead"] is None
    assert m["breakdown"].company_size_score == 0
    assert m["breakdown"].final_score < 70


def test_adjacent_ranges_are_similar():
    camp = _camp()
    m = _matrix(
        camp,
        industry="Software Development",
        industry_origin="prospeo",
        company_size="101-200",
        employee_count=None,
        size_origin="prospeo",
    )
    assert m["firm"].size.status == "similar"
    assert m["firm"].confirmed is False
    assert m["tier"] == ICP_TIER_NEAR
    assert m["breakdown"].company_size_score == 70
    assert m["breakdown"].company_size_score < 90


def test_1000_plus_matches_5000_in_classifier_and_score():
    camp = _camp(target_company_size="1000+")
    m = _matrix(
        camp,
        industry="Software Development",
        industry_origin="prospeo",
        company_size=None,
        employee_count=5000,
        size_origin="prospeo",
    )
    assert m["firm"].size.status == "exact"
    assert m["tier"] == ICP_TIER_PERFECT
    assert _score_company_size(None, 5000, "1000+", origin="prospeo")[0] == 100
    assert m["breakdown"].company_size_score == 100
    assert m["gate_ok"] is True


def test_scoring_does_not_reward_icp_substring():
    score, _ = _score_industry("Retail Apparel and Fashion", "SaaS", origin="prospeo")
    assert score == 0
    score2, _ = _score_industry("SaaS", "SaaS", origin="icp")
    assert score2 < 90
    compat, _, _ = score_prospect_against_campaign(
        {
            "industry": "Real Estate",
            "industry_origin": "prospeo",
            "country": "Argentina",
            "role": "CEO",
            "email": "a@acme.com",
        },
        campaign_country="Argentina",
        campaign_industry="SaaS",
        campaign_role="CEO",
    )
    assert compat < 70


def test_cache_reuses_same_decision_as_gate():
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
        company_name="Andes",
        company_website="https://andes.com",
        country="Argentina",
        industry="Software Development",
        industry_origin="brave",
        employee_count=80,
        company_size="51-100",
        size_origin="prospeo",
        source_provider="prospeo",
        source_external_id="4f-1",
        record_delivery=False,
    )
    db.commit()
    from app.models.nexus_contact_cache import NexusContactCache
    from sqlalchemy import select

    row = db.scalars(select(NexusContactCache)).first()
    firm_in = cache_firmographic_inputs(row)
    camp = _camp()
    hard = icp_identity_hard_reason(
        campaign_industry=camp.target_industry,
        campaign_country=camp.target_country,
        campaign_company_size=camp.target_company_size,
        prospect_industry=firm_in["industry"],
        prospect_country="Argentina",
        company_size=firm_in["company_size"],
        employee_count=firm_in["employee_count"],
        industry_origin=firm_in["industry_origin"],
        size_origin=firm_in["size_origin"],
    )
    assert hard is None
    assert firm_in["industry_origin"] == "brave"
    assert firm_in["size_origin"] == "prospeo"


def test_brave_query_echo_is_not_evidence_unit():
    assert (
        extract_brave_observed_industry(
            title="Top SaaS companies in Argentina",
            snippet="Directory of SaaS companies hiring now.",
            campaign_industry="SaaS",
        )
        is None
    )
    observed = extract_brave_observed_industry(
        title="Acme",
        snippet="Acme is a computer software company in Argentina.",
        campaign_industry="SaaS",
    )
    assert observed
    firm = assess_company_firmographics(
        campaign_industry="SaaS",
        industry=observed,
        industry_origin="brave",
    )
    assert firm.industry.status in {"exact", "equivalent"}
