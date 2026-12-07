"""Etapa 5B: company-first reutiliza caché si la empresa no tiene país, sin relajar geo/ICP."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.models.company import Company
from app.schemas.lead_sourcing import CompanyCandidateRead
from app.services.lead_sourcing.icp_import_gate import ICP_TIER_REJECT, assess_icp_identity
from app.services.lead_sourcing.mvp_enrichment import (
    company_icp_reject_is_incomplete_geo,
    run_mvp_company_enrichment,
)
from app.services.nexus_contact_cache import (
    find_cached_contacts_for_company,
    upsert_contact_from_import,
)


def _session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def _campaign(tenant_id, **kw):
    camp = MagicMock()
    camp.id = 1
    camp.company_id = tenant_id
    camp.target_role = "CEO"
    camp.target_country = "Argentina"
    camp.target_industry = "SaaS"
    camp.target_company_size = kw.pop("target_company_size", None)
    for key, value in kw.items():
        setattr(camp, key, value)
    return camp


def _brave_company(**kw):
    defaults = dict(
        external_id="websearch-acme",
        provider="web_search",
        name="Acme SA",
        company_domain="acme.com",
        website_url="https://acme.com",
        country=None,
        industry=None,
        domain_trust="verified",
        icp_relevance_score=80,
        result_kind="company",
    )
    defaults.update(kw)
    return CompanyCandidateRead(**defaults)


def _seed(db, *, tenant_id, record_delivery=False, **kw):
    defaults = dict(
        name="Ana Paz",
        role="CEO",
        email="ana@acme.com",
        linkedin_url="https://www.linkedin.com/in/ana-paz-5b",
        company_name="Acme SA",
        company_domain="acme.com",
        country="Argentina",
        country_origin="person",
        industry="SaaS",
        industry_origin="prospeo",
        source_provider="prospeo",
        source_external_id="px-5b-ana",
        source_person_id="px-5b-ana",
        record_delivery=record_delivery,
    )
    defaults.update(kw)
    return upsert_contact_from_import(db, tenant_company_id=tenant_id, campaign_id=None, **defaults)


def _passthrough_domains(companies, *_a, **_k):
    return list(companies), {"attempted": 0, "resolved": 0, "unresolved": 0}


def _run(db, campaign, companies, mock_search):
    mock_prospeo = MagicMock()
    mock_prospeo.is_configured.return_value = True
    with patch(
        "app.services.lead_sourcing.mvp_enrichment.get_contact_enrichment_provider",
        return_value=mock_prospeo,
    ), patch(
        "app.services.lead_sourcing.mvp_enrichment.resolve_corporate_domains_for_companies",
        side_effect=_passthrough_domains,
    ), patch(
        "app.services.lead_sourcing.mvp_enrichment.search_people_at_company_with_diagnostic",
        mock_search,
    ), patch(
        "app.services.lead_sourcing.mvp_enrichment.enrich_company_domain",
        side_effect=AssertionError("no llamar firmographics reales"),
    ), patch(
        "app.services.lead_sourcing.providers.web_search_backends.search_web",
        side_effect=AssertionError("no llamar Brave"),
    ):
        return run_mvp_company_enrichment(
            companies=companies,
            people=[],
            campaign=campaign,
            fit_threshold=70,
            db=db,
            skip_company_firmographics=True,
            cached_prospeo_health={"configured": True},
        )


def test_incomplete_geo_reason_is_not_contradiction():
    tier, _, reason = assess_icp_identity(
        campaign_industry="SaaS",
        campaign_country="Argentina",
        campaign_company_size=None,
        prospect_industry="SaaS",
        prospect_country=None,
        industry_origin="brave",
    )
    assert tier == ICP_TIER_REJECT
    assert company_icp_reject_is_incomplete_geo(reason)
    assert not company_icp_reject_is_incomplete_geo(
        "ubicación no coincide con ICP (país fuera de región ICP)"
    )
    assert not company_icp_reject_is_incomplete_geo(
        "industria no coincide con ICP (contradictory)"
    )


def test_company_without_country_reuses_cached_person_with_personal_geo():
    db = _session()
    tenant = Company(name="Tenant", plan="starter", employee_count=1)
    db.add(tenant)
    db.flush()
    _seed(db, tenant_id=tenant.id)
    db.commit()
    mock_search = MagicMock(return_value=([], {"request_executed": False}))
    _, people, stats = _run(db, _campaign(tenant.id), [_brave_company()], mock_search)
    mock_search.assert_not_called()
    assert int(stats.get("nexus_cache_contacts") or 0) == 1
    assert int(stats.get("companies_rejected_icp") or 0) == 0
    lead = next(p for p in people if p.email == "ana@acme.com")
    assert lead.country == "Argentina"
    assert lead.geo_status == "confirmed"
    assert lead.provider == "nexus_cache"


def test_company_without_country_does_not_confirm_contact_without_personal_geo():
    db = _session()
    tenant = Company(name="Tenant", plan="starter", employee_count=1)
    db.add(tenant)
    db.flush()
    _seed(db, tenant_id=tenant.id, country=None, country_origin=None)
    db.commit()
    camp = _campaign(tenant.id)
    leads, diag = find_cached_contacts_for_company(
        db, camp, company_domain="acme.com", company_name="Acme SA", limit=3
    )
    assert leads == []
    assert int(diag.get("skipped_geo") or 0) >= 1
    mock_search = MagicMock(return_value=([], {"request_executed": True, "search_outcome": "no_results"}))
    _, people, stats = _run(db, camp, [_brave_company()], mock_search)
    mock_search.assert_called_once()
    assert not any(p.email == "ana@acme.com" for p in people)
    assert int(stats.get("nexus_cache_contacts") or 0) == 0
    assert int(stats.get("companies_rejected_icp") or 0) == 0


def test_company_without_country_rejects_contradictory_personal_geo():
    db = _session()
    tenant = Company(name="Tenant", plan="starter", employee_count=1)
    db.add(tenant)
    db.flush()
    _seed(db, tenant_id=tenant.id, country="Germany", country_origin="person")
    db.commit()
    camp = _campaign(tenant.id)
    leads, diag = find_cached_contacts_for_company(
        db, camp, company_domain="acme.com", company_name="Acme SA", limit=3
    )
    assert leads == []
    assert int(diag.get("skipped_geo") or 0) >= 1
    mock_search = MagicMock(return_value=([], {"request_executed": True, "search_outcome": "no_results"}))
    _, people, _stats = _run(db, camp, [_brave_company()], mock_search)
    mock_search.assert_called_once()
    assert not any(p.email == "ana@acme.com" for p in people)


def test_company_without_country_skips_already_delivered_to_tenant():
    db = _session()
    tenant = Company(name="Tenant", plan="starter", employee_count=1)
    db.add(tenant)
    db.flush()
    _seed(db, tenant_id=tenant.id, record_delivery=True)
    db.commit()
    camp = _campaign(tenant.id)
    leads, diag = find_cached_contacts_for_company(
        db, camp, company_domain="acme.com", company_name="Acme SA", limit=3
    )
    assert leads == []
    assert int(diag.get("skipped_delivered") or 0) >= 1 or int(diag.get("kept") or 0) == 0
    mock_search = MagicMock(return_value=([], {"request_executed": True, "search_outcome": "no_results"}))
    _, people, _stats = _run(db, camp, [_brave_company()], mock_search)
    mock_search.assert_called_once()
    assert not any(p.email == "ana@acme.com" for p in people)


def test_company_with_contradictory_country_does_not_use_cache():
    db = _session()
    tenant = Company(name="Tenant", plan="starter", employee_count=1)
    db.add(tenant)
    db.flush()
    _seed(db, tenant_id=tenant.id)
    db.commit()
    mock_search = MagicMock(return_value=([], {"request_executed": False}))
    _, people, stats = _run(
        db,
        _campaign(tenant.id),
        [_brave_company(country="Germany")],
        mock_search,
    )
    mock_search.assert_not_called()
    assert people == []
    assert int(stats.get("nexus_cache_contacts") or 0) == 0
    assert int(stats.get("companies_rejected_icp") or 0) == 1


def test_company_without_valid_cache_continues_normal_search():
    db = _session()
    tenant = Company(name="Tenant", plan="starter", employee_count=1)
    db.add(tenant)
    db.flush()
    db.commit()
    mock_search = MagicMock(
        return_value=([], {"request_executed": True, "search_outcome": "no_results"})
    )
    _, people, stats = _run(db, _campaign(tenant.id), [_brave_company()], mock_search)
    mock_search.assert_called_once()
    assert people == []
    assert int(stats.get("nexus_cache_contacts") or 0) == 0
    assert int(stats.get("companies_rejected_icp") or 0) == 0


def test_cache_still_applies_role_industry_and_size_filters():
    db = _session()
    tenant = Company(name="Tenant", plan="starter", employee_count=1)
    db.add(tenant)
    db.flush()
    _seed(
        db,
        tenant_id=tenant.id,
        name="Recruiter",
        role="Talent Acquisition Manager",
        email="ta@acme.com",
        linkedin_url="https://www.linkedin.com/in/ta-acme",
        source_person_id="px-ta",
        source_external_id="px-ta",
    )
    _seed(
        db,
        tenant_id=tenant.id,
        name="Oil Exec",
        role="CEO",
        email="oil@acme.com",
        linkedin_url="https://www.linkedin.com/in/oil-acme",
        industry="Oil & Gas",
        industry_origin="brave",
        source_person_id="px-oil",
        source_external_id="px-oil",
    )
    _seed(
        db,
        tenant_id=tenant.id,
        name="Tiny CEO",
        role="CEO",
        email="tiny@acme.com",
        linkedin_url="https://www.linkedin.com/in/tiny-acme",
        employee_count=8,
        company_size="1-10",
        size_origin="prospeo",
        source_person_id="px-tiny",
        source_external_id="px-tiny",
    )
    _seed(
        db,
        tenant_id=tenant.id,
        name="Good CEO",
        role="CEO",
        email="good@acme.com",
        linkedin_url="https://www.linkedin.com/in/good-acme",
        employee_count=80,
        company_size="51-100",
        size_origin="prospeo",
        source_person_id="px-good",
        source_external_id="px-good",
    )
    db.commit()
    camp = SimpleNamespace(
        id=1,
        company_id=tenant.id,
        target_role="CEO",
        target_country="Argentina",
        target_industry="SaaS",
        target_company_size="51-100",
    )
    leads, diag = find_cached_contacts_for_company(
        db, camp, company_domain="acme.com", company_name="Acme SA", limit=10
    )
    emails = {lead.email for lead in leads}
    assert emails == {"good@acme.com"}
    assert int(diag.get("skipped_role") or 0) + int(diag.get("skipped_noisy") or 0) >= 1
    assert int(diag.get("skipped_industry") or 0) >= 1
    assert int(diag.get("skipped_size") or 0) >= 1

    mock_search = MagicMock(return_value=([], {"request_executed": False}))
    _, people, stats = _run(
        db,
        _campaign(tenant.id, target_company_size="51-100"),
        [_brave_company()],
        mock_search,
    )
    mock_search.assert_not_called()
    assert {p.email for p in people} == {"good@acme.com"}
    assert int(stats.get("nexus_cache_contacts") or 0) == 1
