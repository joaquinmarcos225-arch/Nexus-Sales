"""Bloque 3A: company_signals en company-first + compat import intent_signals."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.models.campaign import Campaign
from app.models.company import Company
from app.models.enums import UserRole
from app.models.product import Product
from app.models.prospect import Prospect
from app.models.user import User
from app.routes.prospects import _serialize
from app.schemas.lead_sourcing import CompanyCandidateRead, LeadCandidateRead
from app.services import intent_signals as isg
from app.services.lead_sourcing import pipeline_store as store
from app.services.lead_sourcing.mvp_enrichment import _lead_from_prospeo_person
from app.services.lead_sourcing.role_person_search import person_dict_to_role_lead
from app.services.lead_sourcing.service import import_people
from app.services.nexus_contact_cache import DELIVERY_NOT_DELIVERED

PROSPEO_ORG_SIGNALS = {
    "name": "Acme Logística",
    "domain": "acme.com",
    "job_postings": {
        "active_count": 2,
        "active_titles": ["Vendedor B2B", "Ejecutivo de cuentas"],
    },
    "funding": {"latest_funding_date": "2026-05-01T00:00:00", "latest_funding_stage": "Series A"},
}


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


def _campaign(db, company, user, product):
    c = Campaign(
        company_id=company.id,
        seller_id=user.id,
        product_id=product.id,
        name="Camp",
        prospect_count=5,
        calendar_link="https://cal.test",
        timezone="UTC",
        available_hours="9-18",
        tone="profesional",
        estimated_meetings_min=0,
        estimated_meetings_max=0,
        estimated_cost_min=0,
        estimated_cost_max=0,
        target_role="Gerente comercial",
        target_industry="Logística",
        target_country="Argentina",
        status="running",
        ai_context="ctx",
    )
    db.add(c)
    db.flush()
    return c


def _company_candidate():
    return CompanyCandidateRead(
        external_id="web-acme",
        provider="web_search",
        name="Acme Logística",
        website_url="https://acme.com",
        industry="Logística",
        industry_origin="brave",
        country="Argentina",
        company_domain="acme.com",
        company_size="51-100",
        employee_count=80,
        size_origin="prospeo",
        canonical_key="acme.com",
        result_kind="company",
        icp_relevance_score=80,
    )


def _person(*, org=None, **kw):
    org = org if org is not None else {"name": "Acme", "domain": "acme.com", "industry": "Logística"}
    p = {
        "person_id": "p1",
        "first_name": "Ana",
        "last_name": "Paz",
        "current_job_title": "Gerente comercial",
        "email": "ana@acme.com",
        "linkedin_url": "https://www.linkedin.com/in/ana-paz",
        "location": {"country": "Argentina"},
        "company": org,
    }
    p.update(kw)
    return p


def test_company_first_lead_sets_company_signals_when_prospeo_org_has_jobs():
    lead = _lead_from_prospeo_person(
        person=_person(org=PROSPEO_ORG_SIGNALS),
        company=_company_candidate(),
        campaign_id=1,
        fit_score=80,
        fit_threshold=70,
        idx=0,
        icp_target_role="Gerente comercial",
        icp_target_industry="Logística",
        icp_target_country="Argentina",
        icp_target_company_size="51-100",
    )
    assert lead is not None
    assert lead.company_signals is not None
    assert lead.company_signals.get("job_count") == 2
    assert lead.size_origin == "prospeo"


def test_company_first_lead_does_not_invent_company_signals():
    lead = _lead_from_prospeo_person(
        person=_person(org={"name": "Acme", "domain": "acme.com"}),
        company=_company_candidate(),
        campaign_id=1,
        fit_score=80,
        fit_threshold=70,
        idx=0,
        icp_target_role="Gerente comercial",
        icp_target_industry="Logística",
        icp_target_country="Argentina",
        icp_target_company_size="51-100",
    )
    assert lead is not None
    assert lead.company_signals is None


def test_role_first_still_sets_company_signals(db):
    company = Company(name="Co", employee_count=5, plan="starter")
    db.add(company)
    db.flush()
    user = User(
        company_id=company.id,
        email="sdr@test.com",
        first_name="S",
        last_name="T",
        name="S T",
        role=UserRole.sdr.value,
        password_hash="x",
    )
    product = Product(company_id=company.id, name="Nexus", description="ventas", is_active=True)
    db.add_all([user, product])
    db.flush()
    campaign = _campaign(db, company, user, product)
    person = {
        "person_id": "rf1",
        "first_name": "Ana",
        "last_name": "Paz",
        "current_job_title": "Gerente comercial",
        "email": "ana@acme.com",
        "linkedin_url": "https://www.linkedin.com/in/ana-paz",
        "company": PROSPEO_ORG_SIGNALS,
    }
    lead = person_dict_to_role_lead(person, campaign=campaign, idx=0, fit_threshold=70)
    assert lead is not None
    assert lead.company_signals is not None
    assert lead.company_signals.get("job_count") == 2


def test_import_persists_intent_signals_from_company_first_lead(db, monkeypatch):
    company = Company(name="Co", employee_count=5, plan="starter")
    db.add(company)
    db.flush()
    user = User(
        company_id=company.id,
        email="sdr@test.com",
        first_name="S",
        last_name="T",
        name="S T",
        role=UserRole.sdr.value,
        password_hash="x",
    )
    product = Product(company_id=company.id, name="Nexus", description="Plataforma comercial", is_active=True)
    db.add_all([user, product])
    db.flush()
    campaign = _campaign(db, company, user, product)
    campaign.product = product

    raw_signals = isg.raw_from_company(PROSPEO_ORG_SIGNALS)
    lead = LeadCandidateRead(
        external_id="px-signals-1",
        provider="prospeo",
        name="Ana Paz",
        company_name="Acme Logística",
        role="Gerente comercial",
        email="ana@acme.com",
        company_domain="acme.com",
        linkedin_url="https://www.linkedin.com/in/ana-paz",
        country="Argentina",
        compatibility_score=90,
        source_person_id="px-signals-1",
        contact_kind="person",
        company_signals=raw_signals,
        industry="Logística",
        industry_origin="prospeo",
        size_origin="prospeo",
        has_email=True,
        fit_tier="good",
    )

    monkeypatch.setattr(store, "get_or_create", lambda _db, _cid: SimpleNamespace(fit_threshold=70))
    monkeypatch.setattr(store, "load_people", lambda _row: [lead])
    monkeypatch.setattr(
        "app.services.nexus_contact_cache.check_contact_delivered_to_tenant",
        lambda *a, **k: DELIVERY_NOT_DELIVERED,
    )
    monkeypatch.setattr(
        "app.services.crm.exclusions.is_crm_excluded",
        lambda *a, **k: None,
    )
    monkeypatch.setattr(
        "app.services.prospect_in_use.build_in_use_index",
        lambda *a, **k: SimpleNamespace(company_match=lambda **kw: None),
    )

    saved: list[Prospect] = []

    def persist_fn(_db, camp, payload):
        p = Prospect(
            company_id=camp.company_id,
            campaign_id=camp.id,
            name=payload.name,
            company_name=payload.company_name or "Acme",
            role=payload.role,
            email=payload.email,
            country=payload.country or "Argentina",
            compatibility_score=lead.compatibility_score,
            interest_probability=50,
            industry_origin=lead.industry_origin,
            size_origin=lead.size_origin,
            status="imported",
        )
        _db.add(p)
        _db.flush()
        saved.append(p)
        return p

    result = import_people(db, campaign, [lead.external_id], persist_fn=persist_fn)
    assert result.imported == 1
    assert len(saved) == 1
    data = isg.load(saved[0])
    assert data is not None
    assert data.get("level") == isg.LEVEL_HIGH
    assert data.get("hiring_area") == "ventas"


def test_api_serialize_keeps_firmography_and_origins(db):
    company = Company(name="Co", employee_count=5, plan="starter")
    db.add(company)
    db.flush()
    user = User(
        company_id=company.id,
        email="sdr@test.com",
        first_name="S",
        last_name="T",
        name="S T",
        role=UserRole.sdr.value,
        password_hash="x",
    )
    product = Product(company_id=company.id, name="P", description="d", is_active=True)
    db.add_all([user, product])
    db.flush()
    campaign = _campaign(db, company, user, product)
    p = Prospect(
        company_id=company.id,
        campaign_id=campaign.id,
        name="Ana",
        company_name="Acme",
        role="CEO",
        industry="SaaS",
        company_size="51-100",
        employee_count=60,
        industry_origin="prospeo",
        size_origin="brave",
        company_website="https://acme.com",
        score_reason="Encaje alto por rol",
        compatibility_score=88,
        interest_probability=50,
        country="Argentina",
        status="imported",
    )
    db.add(p)
    db.flush()
    read = _serialize(p, campaign)
    assert read.industry == "SaaS"
    assert read.industry_origin == "prospeo"
    assert read.size_origin == "brave"
    assert read.score_reason == "Encaje alto por rol"
    checklist = read.icp_checklist or []
    assert len(checklist) >= 1
    keys = {item["key"] for item in checklist}
    assert "industry" in keys
    assert all(item["state"] in {"match", "mismatch", "unknown"} for item in checklist)
