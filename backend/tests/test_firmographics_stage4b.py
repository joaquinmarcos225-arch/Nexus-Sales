"""Etapa 4B: clasificador central en el gate de importación y la reutilización de caché."""

from __future__ import annotations

from types import SimpleNamespace

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.models.company import Company
from app.services.lead_sourcing.firmographics import (
    assess_company_firmographics,
    parse_size_bounds,
)
from app.services.lead_sourcing.icp_import_gate import (
    ICP_TIER_NEAR,
    ICP_TIER_PERFECT,
    ICP_TIER_REJECT,
    assess_icp_identity,
    icp_identity_hard_reason,
    icp_import_gate_reason,
    lead_passes_icp_import_gate,
    parse_employee_bounds,
)
from app.services.nexus_contact_cache import (
    find_cached_leads_for_campaign,
    upsert_contact_from_import,
)


def _session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def _camp(**kw):
    return SimpleNamespace(
        target_role=kw.get("target_role", "Head of Sales"),
        target_industry=kw.get("target_industry", "SaaS"),
        target_country=kw.get("target_country", "LATAM + Brasil"),
        target_company_size=kw.get("target_company_size", "51-100"),
    )


def _lead(**kw):
    defaults = dict(
        role="Head of Sales",
        industry="Software Development",
        country="Brasil",
        company_name="Andes Analytics",
        company_domain="andes.com",
        linkedin_url="https://linkedin.com/in/x",
        email="a@andes.com",
        compatibility_score=80,
        company_size=None,
        employee_count=80,
        industry_origin="prospeo",
        size_origin="prospeo",
    )
    defaults.update(kw)
    return SimpleNamespace(**defaults)


def _identity(**kw):
    camp = _camp()
    return assess_icp_identity(
        campaign_industry=kw.get("campaign_industry", camp.target_industry),
        campaign_country=kw.get("campaign_country", camp.target_country),
        campaign_company_size=kw.get("campaign_company_size", camp.target_company_size),
        prospect_industry=kw.get("prospect_industry", "Software Development"),
        prospect_country=kw.get("prospect_country", "Brasil"),
        company_size=kw.get("company_size"),
        employee_count=kw.get("employee_count", 80),
        industry_origin=kw.get("industry_origin", "prospeo"),
        size_origin=kw.get("size_origin", "prospeo"),
    )


def test_equivalent_industry_and_size_can_confirm():
    firm = assess_company_firmographics(
        campaign_industry="SaaS",
        campaign_company_size="51-100",
        industry="Software Development",
        industry_origin="prospeo",
        employee_count=80,
        size_origin="prospeo",
    )
    assert firm.industry.status == "equivalent"
    assert firm.size.status == "exact"
    assert firm.combined == "confirmed"
    tier, _, reason = _identity()
    assert tier == ICP_TIER_PERFECT
    assert reason is None
    assert lead_passes_icp_import_gate(_lead(), _camp())


def test_exact_industry_contradictory_size_rejects():
    firm = assess_company_firmographics(
        campaign_industry="SaaS",
        campaign_company_size="51-100",
        industry="SaaS",
        industry_origin="prospeo",
        employee_count=5000,
        size_origin="prospeo",
    )
    assert firm.industry.status == "exact"
    assert firm.size.status == "contradictory"
    assert firm.combined == "contradictory"
    tier, _, reason = _identity(
        prospect_industry="SaaS",
        employee_count=5000,
    )
    assert tier == ICP_TIER_REJECT
    assert reason and "tamaño" in reason.lower()
    assert not lead_passes_icp_import_gate(
        _lead(industry="SaaS", employee_count=5000),
        _camp(),
    )


def test_contradictory_industry_exact_size_rejects():
    firm = assess_company_firmographics(
        campaign_industry="SaaS",
        campaign_company_size="51-100",
        industry="Construction",
        industry_origin="prospeo",
        employee_count=80,
        size_origin="prospeo",
    )
    assert firm.industry.status == "contradictory"
    assert firm.size.status == "exact"
    assert firm.combined == "contradictory"
    tier, _, reason = _identity(prospect_industry="Construction")
    assert tier == ICP_TIER_REJECT
    assert reason and "industria" in reason.lower()
    assert not lead_passes_icp_import_gate(
        _lead(industry="Construction"),
        _camp(),
    )


def test_incomplete_data_is_not_auto_confirmed():
    firm = assess_company_firmographics(
        campaign_industry="SaaS",
        campaign_company_size="51-100",
        industry=None,
        employee_count=80,
        size_origin="prospeo",
    )
    assert firm.industry.status == "incomplete"
    assert firm.combined == "incomplete"
    assert firm.confirmed is False
    tier, _, reason = _identity(prospect_industry=None)
    assert tier == ICP_TIER_NEAR
    assert reason is None
    lead = _lead(industry=None, industry_origin=None)
    assert lead_passes_icp_import_gate(lead, _camp()) is True


def test_1000_plus_accepts_5000_employees():
    assert parse_employee_bounds(company_size="1000+") == (1000, 10**9)
    assert parse_employee_bounds(company_size="1000+") == parse_size_bounds(
        company_size="1000+"
    )
    firm = assess_company_firmographics(
        campaign_company_size="1000+",
        employee_count=5000,
        size_origin="prospeo",
    )
    assert firm.size.status == "exact"
    tier, _, reason = assess_icp_identity(
        campaign_industry=None,
        campaign_country=None,
        campaign_company_size="1000+",
        prospect_industry=None,
        prospect_country=None,
        employee_count=5000,
        size_origin="prospeo",
    )
    assert tier == ICP_TIER_PERFECT
    assert reason is None
    assert lead_passes_icp_import_gate(
        _lead(
            industry=None,
            industry_origin=None,
            employee_count=5000,
            size_origin="prospeo",
        ),
        _camp(target_industry=None, target_country=None, target_company_size="1000+"),
    )


def test_adjacent_ranges_are_not_equivalent():
    firm = assess_company_firmographics(
        campaign_company_size="51-100",
        company_size="101-200",
        size_origin="prospeo",
    )
    assert firm.size.status == "similar"
    assert firm.confirmed is False
    tier, _, reason = assess_icp_identity(
        campaign_industry=None,
        campaign_country=None,
        campaign_company_size="51-100",
        prospect_industry=None,
        prospect_country=None,
        company_size="101-200",
        size_origin="prospeo",
    )
    assert tier == ICP_TIER_NEAR
    assert reason is None
    hard = icp_identity_hard_reason(
        campaign_industry=None,
        campaign_country=None,
        campaign_company_size="51-100",
        prospect_industry=None,
        prospect_country=None,
        company_size="101-200",
        size_origin="prospeo",
        perfect_only=True,
    )
    assert hard is not None


def test_industry_origin_icp_is_not_evidence():
    firm = assess_company_firmographics(
        campaign_industry="SaaS",
        industry="SaaS",
        industry_origin="icp",
        campaign_company_size="51-100",
        employee_count=80,
        size_origin="prospeo",
    )
    assert firm.industry.status == "incomplete"
    assert firm.confirmed is False
    tier, _, reason = _identity(
        prospect_industry="SaaS",
        industry_origin="icp",
    )
    assert tier == ICP_TIER_NEAR
    assert reason is None
    assert lead_passes_icp_import_gate(
        _lead(industry="SaaS", industry_origin="icp"),
        _camp(),
        perfect_only=True,
    ) is False


def test_historical_without_origin_is_not_auto_confirmed():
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
    tier, _, reason = _identity(
        industry_origin=None,
        size_origin=None,
    )
    assert tier == ICP_TIER_NEAR
    assert reason is None
    assert lead_passes_icp_import_gate(
        _lead(industry_origin=None, size_origin=None),
        _camp(),
        perfect_only=True,
    ) is False


def test_cache_and_gate_same_classification():
    cases = [
        dict(
            industry="Software Development",
            industry_origin="prospeo",
            employee_count=80,
            size_origin="prospeo",
            combined="confirmed",
            tier=ICP_TIER_PERFECT,
        ),
        dict(
            industry="SaaS",
            industry_origin="prospeo",
            employee_count=5000,
            size_origin="prospeo",
            combined="contradictory",
            tier=ICP_TIER_REJECT,
        ),
        dict(
            industry="Construction",
            industry_origin="prospeo",
            employee_count=80,
            size_origin="prospeo",
            combined="contradictory",
            tier=ICP_TIER_REJECT,
        ),
        dict(
            industry="Software Development",
            industry_origin=None,
            employee_count=80,
            size_origin=None,
            combined="review",
            tier=ICP_TIER_NEAR,
        ),
        dict(
            industry="SaaS",
            industry_origin="icp",
            employee_count=80,
            size_origin="prospeo",
            combined="incomplete",
            tier=ICP_TIER_NEAR,
        ),
    ]
    camp = _camp()
    for case in cases:
        firm = assess_company_firmographics(
            campaign_industry=camp.target_industry,
            campaign_company_size=camp.target_company_size,
            industry=case["industry"],
            industry_origin=case["industry_origin"],
            employee_count=case["employee_count"],
            size_origin=case["size_origin"],
        )
        tier, _, _ = assess_icp_identity(
            campaign_industry=camp.target_industry,
            campaign_country=camp.target_country,
            campaign_company_size=camp.target_company_size,
            prospect_industry=case["industry"],
            prospect_country="Brasil",
            employee_count=case["employee_count"],
            industry_origin=case["industry_origin"],
            size_origin=case["size_origin"],
        )
        assert firm.combined == case["combined"], case
        assert tier == case["tier"], case


def test_role_and_geo_filters_still_work():
    camp = _camp()
    recruiter = _lead(role="Technical Recruiter", company_name="SaaS Talent")
    assert not lead_passes_icp_import_gate(recruiter, camp)
    reason = icp_import_gate_reason(
        campaign_role=camp.target_role,
        campaign_industry=camp.target_industry,
        campaign_country="LATAM - Brasil",
        campaign_company_size=camp.target_company_size,
        prospect_role="Head of Sales",
        prospect_industry="Software Development",
        prospect_country="Brasil",
        company_name="Andes Analytics",
        email="a@andes.com",
        linkedin_url="https://linkedin.com/in/x",
        employee_count=80,
        industry_origin="prospeo",
        size_origin="prospeo",
        compatibility_score=90,
    )
    assert reason is not None
    assert "ubicación" in reason.lower() or "país" in reason.lower()
    aligned = _lead()
    assert lead_passes_icp_import_gate(aligned, camp)


def test_cache_reuse_uses_central_classifier():
    db = _session()
    tenant_a = Company(name="Tenant A", plan="starter", employee_count=2)
    tenant_b = Company(name="Tenant B", plan="starter", employee_count=2)
    db.add_all([tenant_a, tenant_b])
    db.flush()

    upsert_contact_from_import(
        db,
        tenant_company_id=tenant_b.id,
        campaign_id=None,
        name="Ana Sales",
        role="Head of Sales",
        email="ana@andes.com",
        linkedin_url="https://www.linkedin.com/in/ana-sales",
        company_name="Andes Analytics",
        company_website="https://andes.com",
        country="Brasil",
        industry="Software Development",
        industry_origin="prospeo",
        employee_count=80,
        company_size="51-100",
        size_origin="prospeo",
        source_provider="prospeo",
        source_external_id="eq-1",
    )
    upsert_contact_from_import(
        db,
        tenant_company_id=tenant_b.id,
        campaign_id=None,
        name="Bob Builder",
        role="Head of Sales",
        email="bob@builders.com",
        linkedin_url="https://www.linkedin.com/in/bob-builder",
        company_name="Builders SA",
        company_website="https://builders.com",
        country="Brasil",
        industry="Construction",
        industry_origin="prospeo",
        employee_count=80,
        company_size="51-100",
        size_origin="prospeo",
        source_provider="prospeo",
        source_external_id="bad-1",
    )
    hist = upsert_contact_from_import(
        db,
        tenant_company_id=tenant_b.id,
        campaign_id=None,
        name="Carla Hist",
        role="Head of Sales",
        email="carla@old.com",
        linkedin_url="https://www.linkedin.com/in/carla-hist",
        company_name="Old Co",
        company_website="https://old.com",
        country="Brasil",
        industry="Software Development",
        industry_origin=None,
        employee_count=80,
        company_size="51-100",
        size_origin=None,
        source_provider=None,
        source_external_id="hist-1",
    )
    db.commit()
    assert hist is not None
    assert hist.industry_origin is None
    assert hist.size_origin is None

    campaign = SimpleNamespace(
        id=1,
        company_id=tenant_a.id,
        target_role="Head of Sales",
        target_country="LATAM + Brasil",
        target_industry="SaaS",
        target_company_size="51-100",
    )
    leads, diag = find_cached_leads_for_campaign(db, campaign, limit=10)
    emails = {lead.email for lead in leads}
    assert "ana@andes.com" in emails
    assert "bob@builders.com" not in emails
    assert "carla@old.com" in emails
    ana = next(lead for lead in leads if lead.email == "ana@andes.com")
    carla = next(lead for lead in leads if lead.email == "carla@old.com")
    assert ana.industry_origin == "prospeo"
    assert carla.industry_origin is None
    assert diag["skipped_industry"] >= 1
    ana_tier, _, _ = assess_icp_identity(
        campaign_industry="SaaS",
        campaign_country="LATAM + Brasil",
        campaign_company_size="51-100",
        prospect_industry=ana.industry,
        prospect_country=ana.country,
        company_size=ana.company_size,
        employee_count=ana.employee_count,
        industry_origin=ana.industry_origin,
        size_origin=ana.size_origin,
    )
    carla_tier, _, _ = assess_icp_identity(
        campaign_industry="SaaS",
        campaign_country="LATAM + Brasil",
        campaign_company_size="51-100",
        prospect_industry=carla.industry,
        prospect_country=carla.country,
        company_size=carla.company_size,
        employee_count=carla.employee_count,
        industry_origin=carla.industry_origin,
        size_origin=carla.size_origin,
    )
    assert ana_tier == ICP_TIER_PERFECT
    assert carla_tier == ICP_TIER_NEAR
