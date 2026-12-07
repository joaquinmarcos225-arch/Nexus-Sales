"""Etapa 0: los datos del proveedor sobreviven normalización → pipeline → prospects."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.models.campaign import Campaign
from app.models.company import Company
from app.models.crm_exclusion import CrmExclusion
from app.models.enums import UserRole
from app.models.lead_sourcing_pipeline import LeadSourcingPipeline
from app.models.product import Product
from app.models.user import User
from app.schemas.lead_sourcing import LeadCandidateRead
from app.schemas.prospect import ProspectCreate
from app.services.lead_sourcing.mapper import to_prospect_create
from app.services.lead_sourcing.pipeline_store import load_people, save_people
from app.services.lead_sourcing.providers.prospeo_mvp import _normalize_search_row
from app.services.lead_sourcing.role_person_search import person_dict_to_role_lead
from app.services.nexus_contact_cache import _fill_if_empty, upsert_contact_from_import
from app.services.outreach_display_names import (
    is_placeholder_company_name,
    prospect_company_display,
)


@pytest.fixture(autouse=True)
def _no_external_location_lookup(monkeypatch):
    monkeypatch.setattr(
        "app.services.lead_sourcing.role_person_search.resolve_canonical_locations",
        lambda *a, **k: ["Argentina"],
    )


def _session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def _seed(db):
    company = Company(name="Tenant", plan="starter", employee_count=5)
    db.add(company)
    db.flush()
    user = User(
        company_id=company.id,
        email="sdr@test.com",
        first_name="A",
        last_name="Sdr",
        name="A Sdr",
        role=UserRole.sdr.value,
        password_hash="x",
    )
    product = Product(company_id=company.id, name="Prod", description="d", is_active=True)
    db.add_all([user, product])
    db.flush()
    camp = Campaign(
        company_id=company.id,
        seller_id=user.id,
        product_id=product.id,
        name="Camp",
        prospect_count=10,
        calendar_link="https://cal.example.com",
        timezone="America/Argentina/Buenos_Aires",
        available_hours="9-18",
        tone="profesional",
        estimated_meetings_min=1,
        estimated_meetings_max=3,
        estimated_cost_min=10,
        estimated_cost_max=30,
        target_role="CEO",
        target_country="Argentina",
    )
    db.add(camp)
    db.flush()
    return company, camp


def _campaign_ns(**kw):
    base = dict(
        id=1,
        target_role="CEO",
        target_country="Argentina",
        target_industry=None,
        target_company_size=None,
    )
    base.update(kw)
    return SimpleNamespace(**base)


def _search_row(**overrides):
    row = {
        "person": {
            "person_id": "px-42",
            "first_name": "Ana",
            "last_name": "Paz",
            "full_name": "Ana Paz",
            "current_job_title": "CEO",
            "linkedin_url": "https://www.linkedin.com/in/ana-paz",
            "location": {"country": "Argentina", "city": "Córdoba"},
            "company": {"id": "c1"},
        },
        "company": {
            "name": "Globant",
            "domain": "globant.com",
            "industry": "IT Services",
            "employee_range": "5001-10000",
            "employee_count": 8000,
        },
    }
    row.update(overrides)
    return row


def test_normalize_keeps_person_company_location_and_size():
    person = _normalize_search_row(_search_row())
    lead = person_dict_to_role_lead(person, campaign=_campaign_ns(), idx=0)
    assert lead is not None
    assert lead.name == "Ana Paz"
    assert lead.role == "CEO"
    assert lead.role_normalized == "CEO"
    assert lead.company_name == "Globant"
    assert lead.company_domain == "globant.com"
    assert lead.country == "Argentina"
    assert lead.city == "Córdoba"
    assert lead.industry == "IT Services"
    assert lead.company_size == "5001-10000"
    assert lead.employee_count == 8000
    assert lead.source_person_id == "px-42"
    assert lead.provider == "prospeo"


def test_pipeline_save_and_load_keeps_identity_fields():
    person = _normalize_search_row(_search_row())
    lead = person_dict_to_role_lead(person, campaign=_campaign_ns(), idx=0)
    assert lead is not None
    row = LeadSourcingPipeline(campaign_id=1, stage="leads_detected")
    save_people(row, [lead])
    loaded = load_people(row)
    assert len(loaded) == 1
    got = loaded[0]
    assert got.company_name == "Globant"
    assert got.company_domain == "globant.com"
    assert got.country == "Argentina"
    assert got.city == "Córdoba"
    assert got.industry == "IT Services"
    assert got.company_size == "5001-10000"
    assert got.employee_count == 8000
    assert got.source_person_id == "px-42"
    assert got.role == "CEO"


def test_fields_reach_prospects_and_read_model():
    from app.routes.prospects import _persist_new_prospect, _serialize

    db = _session()
    _company, camp = _seed(db)
    person = _normalize_search_row(_search_row())
    lead = person_dict_to_role_lead(person, campaign=_campaign_ns(), idx=0)
    assert lead is not None
    payload = to_prospect_create(lead)
    row = _persist_new_prospect(db, camp, payload)
    db.flush()
    assert row.company_name == "Globant"
    assert row.company_domain == "globant.com"
    assert row.country == "Argentina"
    assert row.city == "Córdoba"
    assert row.industry == "IT Services"
    assert row.company_size == "5001-10000"
    assert row.employee_count == 8000
    assert row.source_person_id == "px-42"
    assert row.source_provider == "prospeo"
    assert row.source_external_id
    assert row.role == "CEO"
    read = _serialize(row, camp, compact=True)
    assert read.company_name == "Globant"
    assert read.company_domain == "globant.com"
    assert read.city == "Córdoba"
    assert read.company_size == "5001-10000"
    assert read.employee_count == 8000
    assert read.source_person_id == "px-42"
    assert read.email_verification in {"none", "unverified", "verified"}


def test_unknown_values_stay_empty_not_invented():
    person = _normalize_search_row(
        {
            "person": {
                "person_id": "px-empty",
                "full_name": "Luis Soto",
                "current_job_title": "CEO",
                "linkedin_url": "https://www.linkedin.com/in/luis-soto",
            },
            "company": {},
        }
    )
    lead = person_dict_to_role_lead(
        person,
        campaign=_campaign_ns(target_country="LATAM - Brasil"),
        idx=0,
    )
    assert lead is not None
    assert lead.country is None
    assert lead.city is None
    assert lead.industry is None
    assert lead.company_size is None
    assert lead.employee_count is None
    assert lead.company_name in {"", "—"}
    payload = to_prospect_create(lead)
    assert payload.country is None
    assert payload.company_name == "—"
    assert payload.city is None
    assert payload.industry is None


def test_empty_incoming_does_not_erase_valid_cache_or_prospect_fields():
    from app.routes.prospects import _fill_identity_if_empty

    ns = SimpleNamespace(company_name="Globant", country="Argentina")
    _fill_if_empty(ns, "company_name", None)
    _fill_if_empty(ns, "company_name", "")
    _fill_if_empty(ns, "country", None)
    assert ns.company_name == "Globant"
    assert ns.country == "Argentina"

    prospect = SimpleNamespace(
        role="CEO",
        role_normalized="CEO",
        industry="IT Services",
        country="Argentina",
        city="Córdoba",
        company_domain="globant.com",
        company_size="5001-10000",
        employee_count=8000,
        source_person_id="px-42",
    )
    empty = ProspectCreate(name="Ana Paz", company_name="Globant")
    _fill_identity_if_empty(prospect, empty)
    assert prospect.country == "Argentina"
    assert prospect.city == "Córdoba"
    assert prospect.industry == "IT Services"
    assert prospect.company_domain == "globant.com"
    assert prospect.employee_count == 8000


def test_generic_empresa_is_not_confirmed_identity():
    assert is_placeholder_company_name("Empresa")
    assert prospect_company_display("Empresa") == ""

    person = _normalize_search_row(
        {
            "person": {
                "person_id": "px-emp",
                "full_name": "Ana Paz",
                "current_job_title": "CEO",
                "linkedin_url": "https://www.linkedin.com/in/ana-emp",
            },
            "company": {"name": "Empresa"},
        }
    )
    lead = person_dict_to_role_lead(person, campaign=_campaign_ns(), idx=0)
    assert lead is not None
    assert lead.company_name in {"", "—"}
    payload = to_prospect_create(lead)
    assert payload.company_name == "—"
    assert prospect_company_display(payload.company_name) == ""

    frozen = SimpleNamespace(company_name="Empresa", name="Empresa")
    _fill_if_empty(frozen, "company_name", "Globant")
    _fill_if_empty(frozen, "name", "Globant")
    assert frozen.company_name == "Globant"
    assert frozen.name == "Globant"
    _fill_if_empty(frozen, "company_name", "Empresa")
    assert frozen.company_name == "Globant"


def test_historical_people_json_without_new_fields_still_loads():
    row = LeadSourcingPipeline(campaign_id=9, stage="leads_detected")
    row.people_json = (
        '[{"external_id":"role-prospeo-6-old-0","provider":"prospeo",'
        '"name":"Ana Paz","company_name":"Empresa","role":"CEO",'
        '"country":"LATAM - Brasil"}]'
    )
    loaded = load_people(row)
    assert len(loaded) == 1
    got = loaded[0]
    assert got.name == "Ana Paz"
    assert got.company_name == "Empresa"
    assert got.company_size is None
    assert got.employee_count is None
    assert got.city is None
    assert got.source_person_id is None
    payload = to_prospect_create(got)
    assert payload.company_name == "—"
    assert payload.country == "LATAM - Brasil"


def test_exclusions_and_dedup_still_block():
    from fastapi import HTTPException

    from app.routes.prospects import _persist_new_prospect

    db = _session()
    company, camp = _seed(db)
    db.add(
        CrmExclusion(
            company_id=company.id,
            provider="hubspot",
            match_type="email",
            match_value="blocked@globant.com",
            reason="touched",
        )
    )
    db.flush()
    try:
        _persist_new_prospect(
            db,
            camp,
            ProspectCreate(
                name="Ana Paz",
                company_name="Globant",
                email="blocked@globant.com",
                source_provider="prospeo",
            ),
        )
        assert False, "expected exclusion 409"
    except HTTPException as exc:
        assert exc.status_code == 409

    first = _persist_new_prospect(
        db,
        camp,
        ProspectCreate(
            name="Ana Paz",
            company_name="Globant",
            email="ana@globant.com",
            linkedin_url="https://www.linkedin.com/in/ana-paz",
            source_provider="prospeo",
            source_external_id="role-prospeo-1-px-42-0",
        ),
    )
    db.flush()
    assert first.id
    try:
        _persist_new_prospect(
            db,
            camp,
            ProspectCreate(
                name="Ana Paz",
                company_name="Globant",
                email="ana@globant.com",
                linkedin_url="https://www.linkedin.com/in/ana-paz",
                source_provider="prospeo",
                source_external_id="role-prospeo-1-px-42-1",
            ),
        )
        assert False, "expected duplicate 409"
    except HTTPException as exc:
        assert exc.status_code == 409


def test_cache_upsert_skips_empresa_and_keeps_valid_name():
    db = _session()
    company, _camp = _seed(db)
    first = upsert_contact_from_import(
        db,
        tenant_company_id=company.id,
        campaign_id=None,
        name="Ana Paz",
        role="CEO",
        email="ana@globant.com",
        company_name="Empresa",
        company_domain="globant.com",
        source_provider="prospeo",
        source_external_id="px-42",
        source_person_id="px-42",
        record_delivery=False,
    )
    assert first is not None
    assert first.company_name is None
    assert first.company_domain == "globant.com"

    second = upsert_contact_from_import(
        db,
        tenant_company_id=company.id,
        campaign_id=None,
        name="Ana Paz",
        email="ana@globant.com",
        company_name="Globant",
        company_domain="globant.com",
        city="Córdoba",
        company_size="5001-10000",
        employee_count=8000,
        source_provider="prospeo",
        source_external_id="px-42",
        source_person_id="px-42",
        record_delivery=False,
    )
    assert second is not None
    assert second.company_name == "Globant"
    assert second.city == "Córdoba"
    assert second.employee_count == 8000

    third = upsert_contact_from_import(
        db,
        tenant_company_id=company.id,
        campaign_id=None,
        name="Ana Paz",
        email="ana@globant.com",
        company_name="Empresa",
        country=None,
        source_provider="prospeo",
        record_delivery=False,
    )
    assert third is not None
    assert third.company_name == "Globant"
    assert third.city == "Córdoba"
