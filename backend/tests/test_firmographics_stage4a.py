"""Etapa 4A: clasificador central de industria y tamaño."""

from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.models.company import Company
from app.models.nexus_contact_cache import NexusCompanyCache, NexusContactCache
from app.services.lead_sourcing.firmographics import (
    assess_company_firmographics,
    cache_firmographic_inputs,
    parse_size_bounds,
    should_write_industry,
    should_write_size,
)
from app.services.lead_sourcing.icp_import_gate import industry_hard_score, parse_employee_bounds
from app.services.lead_sourcing.industry_aliases import equivalent_industry
from app.services.nexus_contact_cache import upsert_contact_from_import


def _session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def test_saas_equivalent_to_software_development():
    out = assess_company_firmographics(
        campaign_industry="SaaS",
        industry="Software Development",
        industry_origin="prospeo",
    )
    assert out.industry.status == "equivalent"
    assert out.combined == "confirmed"
    assert out.confirmed is True


def test_inmobiliaria_equivalent_to_real_estate():
    out = assess_company_firmographics(
        campaign_industry="Inmobiliaria",
        industry="Real Estate",
        industry_origin="prospeo",
    )
    assert out.industry.status == "equivalent"
    assert out.industry.canonical == "real_estate"


def test_logistica_equivalent_to_transportation_logistics():
    out = assess_company_firmographics(
        campaign_industry="Logística",
        industry="Transportation, Logistics, Supply Chain and Storage",
        industry_origin="prospeo",
    )
    assert out.industry.status == "equivalent"
    bare = assess_company_firmographics(
        campaign_industry="Logística",
        industry="Transportation",
        industry_origin="prospeo",
    )
    assert bare.industry.status == "contradictory"


def test_software_development_vs_it_services_is_similar_not_equivalent():
    out = assess_company_firmographics(
        campaign_industry="Software Development",
        industry="IT Services and IT Consulting",
        industry_origin="prospeo",
    )
    assert out.industry.status == "similar"
    assert out.combined == "similar"
    assert out.confirmed is False
    reverse = assess_company_firmographics(
        campaign_industry="IT / Servicios tecnológicos",
        industry="Software Development",
        industry_origin="prospeo",
    )
    assert reverse.industry.status == "similar"


def test_unknown_industry_is_incomplete():
    out = assess_company_firmographics(campaign_industry="SaaS")
    assert out.industry.status == "incomplete"
    assert out.combined == "incomplete"
    assert out.confirmed is False
    mixed = assess_company_firmographics(
        campaign_industry="SaaS",
        campaign_company_size="51-100",
        industry=None,
        employee_count=80,
        size_origin="prospeo",
    )
    assert mixed.industry.status == "incomplete"
    assert mixed.size.status == "exact"
    assert mixed.combined == "incomplete"
    assert mixed.confirmed is False


def test_industry_copied_from_icp_is_not_evidence():
    out = assess_company_firmographics(
        campaign_industry="SaaS",
        industry="SaaS",
        industry_origin="icp",
    )
    assert out.industry.status == "incomplete"
    assert out.industry.observed is None
    assert out.confirmed is False


def test_exact_size_range():
    out = assess_company_firmographics(
        campaign_company_size="51-100",
        employee_count=80,
        size_origin="prospeo",
    )
    assert out.size.status == "exact"
    assert out.combined == "confirmed"


def test_1000_plus_matches_5000_employees():
    assert parse_size_bounds(company_size="1000+") == (1000, 10**9)
    out = assess_company_firmographics(
        campaign_company_size="1000+",
        employee_count=5000,
        size_origin="prospeo",
    )
    assert out.size.status == "exact"
    assert out.confirmed is True


def test_ui_ranges_11_50_and_51_200():
    assert parse_size_bounds(company_size="11–50") == (11, 50)
    assert parse_size_bounds(company_size="51–200") == (51, 200)
    contained = assess_company_firmographics(
        campaign_company_size="11–50",
        employee_count=30,
        size_origin="prospeo",
    )
    assert contained.size.status == "exact"
    adjacent = assess_company_firmographics(
        campaign_company_size="11–50",
        company_size="51–200",
        size_origin="prospeo",
    )
    assert adjacent.size.status == "similar"
    assert adjacent.confirmed is False


def test_pyme_startup_smb_enterprise():
    pyme = assess_company_firmographics(
        campaign_company_size="PyME",
        employee_count=80,
        size_origin="prospeo",
    )
    assert pyme.size.status == "exact"
    startup = assess_company_firmographics(
        campaign_company_size="Startup",
        employee_count=8,
        size_origin="prospeo",
    )
    assert startup.size.status == "exact"
    smb = assess_company_firmographics(
        campaign_company_size="SMB",
        employee_count=150,
        size_origin="prospeo",
    )
    assert smb.size.status == "exact"
    enterprise = assess_company_firmographics(
        campaign_company_size="Enterprise",
        employee_count=5000,
        size_origin="prospeo",
    )
    assert enterprise.size.status == "exact"
    too_small = assess_company_firmographics(
        campaign_company_size="Enterprise",
        employee_count=40,
        size_origin="prospeo",
    )
    assert too_small.size.status == "contradictory"


def test_adjacent_ranges_are_similar_not_equivalent():
    out = assess_company_firmographics(
        campaign_company_size="51-100",
        company_size="101-200",
        size_origin="prospeo",
    )
    assert out.size.status == "similar"
    assert out.confirmed is False


def test_employee_count_conflicts_with_company_size():
    out = assess_company_firmographics(
        campaign_company_size="51-100",
        company_size="1-10",
        employee_count=5000,
        size_origin="prospeo",
    )
    assert out.size.status == "review"
    assert out.combined == "review"
    assert out.confirmed is False


def test_size_without_known_origin_is_not_confirmed():
    out = assess_company_firmographics(
        campaign_company_size="51-100",
        employee_count=80,
        size_origin=None,
    )
    assert out.size.status == "review"
    assert out.confirmed is False


def test_exact_industry_with_contradictory_size_is_not_confirmed():
    out = assess_company_firmographics(
        campaign_industry="SaaS",
        campaign_company_size="51-100",
        industry="Software Development",
        industry_origin="prospeo",
        employee_count=5000,
        size_origin="prospeo",
    )
    assert out.industry.status == "equivalent"
    assert out.size.status == "contradictory"
    assert out.combined == "contradictory"
    assert out.confirmed is False


def test_exact_size_with_contradictory_industry_is_not_confirmed():
    out = assess_company_firmographics(
        campaign_industry="SaaS",
        campaign_company_size="51-100",
        industry="Hospitals and Health Care",
        industry_origin="prospeo",
        employee_count=80,
        size_origin="prospeo",
    )
    assert out.industry.status == "contradictory"
    assert out.size.status == "exact"
    assert out.combined == "contradictory"
    assert out.confirmed is False


def test_unrequested_dimension_does_not_penalize():
    only_ind = assess_company_firmographics(
        campaign_industry="SaaS",
        industry="Software Development",
        industry_origin="prospeo",
        employee_count=12,
        size_origin="prospeo",
    )
    assert only_ind.size.status is None
    assert only_ind.combined == "confirmed"
    only_size = assess_company_firmographics(
        campaign_company_size="1–10 empleados",
        industry="Oil & Gas",
        industry_origin="prospeo",
        employee_count=8,
        size_origin="prospeo",
    )
    assert only_size.industry.status is None
    assert only_size.combined == "confirmed"


def test_historical_without_origin_is_review():
    out = assess_company_firmographics(
        campaign_industry="SaaS",
        campaign_company_size="51-100",
        industry="Software Development",
        industry_origin=None,
        employee_count=80,
        size_origin=None,
    )
    assert out.industry.status == "review"
    assert out.size.status == "review"
    assert out.combined == "review"
    assert out.confirmed is False
    row = NexusContactCache(
        full_name="Histórico",
        industry="Software Development",
        industry_origin=None,
        company_size="51-100",
        employee_count=80,
        size_origin=None,
        email="h@acme.com",
    )
    inputs = cache_firmographic_inputs(row)
    assert inputs["industry_origin"] is None
    assert inputs["size_origin"] is None


def test_does_not_overwrite_reliable_with_empty():
    assert should_write_industry(
        incoming=None,
        incoming_origin="prospeo",
        stored="Software Development",
        stored_origin="prospeo",
    ) is False
    assert should_write_industry(
        incoming="SaaS",
        incoming_origin="icp",
        stored="Software Development",
        stored_origin="prospeo",
    ) is False
    assert should_write_size(
        incoming_size=None,
        incoming_count=None,
        incoming_origin="brave",
        stored_size="51-100",
        stored_count=80,
        stored_origin="prospeo",
    ) is False
    db = _session()
    tenant = Company(name="T", plan="starter", employee_count=1)
    db.add(tenant)
    db.flush()
    first = upsert_contact_from_import(
        db,
        tenant_company_id=tenant.id,
        campaign_id=None,
        name="Ana",
        email="ana@acme.com",
        linkedin_url="https://www.linkedin.com/in/ana-firmo",
        company_name="Acme",
        company_domain="acme.com",
        industry="Software Development",
        industry_origin="prospeo",
        company_size="51-100",
        employee_count=80,
        size_origin="prospeo",
        source_provider="prospeo",
        source_external_id="px-1",
        record_delivery=False,
    )
    db.flush()
    again = upsert_contact_from_import(
        db,
        tenant_company_id=tenant.id,
        campaign_id=None,
        name="Ana",
        email="ana@acme.com",
        linkedin_url="https://www.linkedin.com/in/ana-firmo",
        company_name="Acme",
        company_domain="acme.com",
        industry=None,
        industry_origin="icp",
        company_size=None,
        employee_count=None,
        size_origin="icp",
        source_provider="prospeo",
        source_external_id="px-1",
        record_delivery=False,
    )
    db.commit()
    assert again.id == first.id
    assert again.industry == "Software Development"
    assert again.industry_origin == "prospeo"
    assert again.company_size == "51-100"
    assert again.employee_count == 80
    employer = db.get(NexusCompanyCache, again.company_cache_id)
    assert employer is not None
    assert employer.industry == "Software Development"
    assert employer.industry_origin == "prospeo"


def test_regression_import_gate_uses_central_aliases():
    """Etapa 4B: el gate usa el clasificador central (SaaS ≈ Software Development)."""
    score, _ = industry_hard_score(
        "Software Development", "SaaS", origin="prospeo"
    )
    assert score >= 90
    assert equivalent_industry("SaaS", "Software Development") is True


def test_regression_size_parser_treats_1000_plus_as_interval():
    """Etapa 4B: parse_employee_bounds y parse_size_bounds coinciden en 1000+."""
    assert parse_employee_bounds(company_size="1000+") == (1000, 10**9)
    assert parse_employee_bounds(company_size="1000+") == parse_size_bounds(
        company_size="1000+"
    )
