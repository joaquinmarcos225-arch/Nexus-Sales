"""Etapa 4F aprobada: orígenes en prospects + ranking Brave sin bonus por eco ICP."""

from __future__ import annotations

from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.database.session import _apply_sqlite_light_migrations
from app.models.campaign import Campaign
from app.models.company import Company
from app.models.enums import UserRole
from app.models.nexus_contact_cache import NexusContactCache, NexusCompanyCache
from app.models.product import Product
from app.models.prospect import Prospect
from app.models.user import User
from app.routes.prospects import _persist_new_prospect, _serialize
from app.schemas.lead_sourcing import LeadCandidateRead
from app.schemas.prospect import ProspectCreate
from app.services.lead_sourcing.company_relevance import (
    MIN_COMPANY_RELEVANCE,
    score_company_relevance,
)
from app.services.lead_sourcing.firmographics import assess_company_firmographics
from app.services.lead_sourcing.icp_intelligence import CompanyIcpProfile
from app.services.lead_sourcing.icp_score_audit import _score_industry
from app.services.lead_sourcing.mapper import to_prospect_create
from app.services.nexus_contact_cache import upsert_contact_from_import
from app.services.prospect_scoring import score_prospect_against_campaign


def _session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def _seed(db):
    company = Company(name="Acme Tenant", plan="starter", employee_count=5)
    db.add(company)
    db.flush()
    sdr = User(
        company_id=company.id,
        email="sdr@test.com",
        first_name="A",
        last_name="Sdr",
        name="A Sdr",
        role=UserRole.sdr.value,
        password_hash="x",
    )
    product = Product(company_id=company.id, name="Prod", description="d", is_active=True)
    db.add_all([sdr, product])
    db.flush()
    camp = Campaign(
        company_id=company.id,
        seller_id=sdr.id,
        product_id=product.id,
        name="Camp A",
        prospect_count=10,
        target_industry="SaaS",
        target_country="Argentina",
        target_role="CEO",
        target_company_size="51-100",
        calendar_link="https://cal.example.com",
        timezone="America/Argentina/Buenos_Aires",
        available_hours="9-18",
        tone="profesional",
        estimated_meetings_min=1,
        estimated_meetings_max=3,
        estimated_cost_min=10,
        estimated_cost_max=30,
    )
    db.add(camp)
    db.flush()
    return company, camp


def _icp_profile(**kw):
    base = dict(industry="SaaS", country="Argentina", industry_user_set=True)
    base.update(kw)
    return CompanyIcpProfile(**base)


def test_sqlite_migration_adds_prospect_origin_columns():
    engine = create_engine("sqlite:///:memory:")
    with engine.connect() as conn:
        conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, role TEXT, name TEXT, first_name TEXT)"))
        conn.execute(
            text(
                """
                CREATE TABLE prospects (
                    id INTEGER PRIMARY KEY,
                    company_id INTEGER NOT NULL,
                    campaign_id INTEGER NOT NULL,
                    name VARCHAR(255) NOT NULL,
                    company_name VARCHAR(255) NOT NULL,
                    industry VARCHAR(255),
                    company_size VARCHAR(64),
                    employee_count INTEGER,
                    status VARCHAR(32) NOT NULL,
                    compatibility_score INTEGER NOT NULL,
                    interest_probability INTEGER NOT NULL
                )
                """
            )
        )
        conn.commit()
    assert "industry_origin" not in {c["name"] for c in inspect(engine).get_columns("prospects")}
    _apply_sqlite_light_migrations(engine)
    cols = {c["name"] for c in inspect(engine).get_columns("prospects")}
    assert "industry_origin" in cols
    assert "size_origin" in cols
    with engine.connect() as conn:
        conn.execute(
            text(
                "INSERT INTO prospects (company_id, campaign_id, name, company_name, "
                "industry, status, compatibility_score, interest_probability) "
                "VALUES (1, 1, 'Hist', 'Old Co', 'SaaS', 'imported', 80, 40)"
            )
        )
        conn.commit()
        row = conn.execute(
            text("SELECT industry_origin, size_origin FROM prospects WHERE name='Hist'")
        ).one()
    assert row[0] is None
    assert row[1] is None


def test_mapper_copies_industry_and_size_origins():
    lead = LeadCandidateRead(
        external_id="p-1",
        provider="prospeo",
        name="Ana Paz",
        company_name="Andes",
        industry="Software Development",
        industry_origin="brave",
        company_size="51-100",
        employee_count=80,
        size_origin="prospeo",
        email="ana@andes.com",
    )
    payload = to_prospect_create(lead)
    assert payload.industry_origin == "brave"
    assert payload.size_origin == "prospeo"
    assert payload.company_size == "51-100"
    assert payload.employee_count == 80


def test_prospect_roundtrip_keeps_brave_and_prospeo_origins():
    db = _session()
    _company, camp = _seed(db)
    payload = ProspectCreate(
        name="Ana Paz",
        company_name="Andes",
        role="CEO",
        industry="Software Development",
        industry_origin="brave",
        company_size="51-100",
        employee_count=80,
        size_origin="prospeo",
        country="Argentina",
        email="ana@andes.com",
        source_provider="prospeo",
        source_external_id="4f-final-1",
    )
    row = _persist_new_prospect(db, camp, payload)
    db.commit()
    pid = row.id
    db.expire_all()
    stored = db.get(Prospect, pid)
    assert stored is not None
    assert stored.industry == "Software Development"
    assert stored.industry_origin == "brave"
    assert stored.size_origin == "prospeo"
    assert stored.company_size == "51-100"
    assert stored.employee_count == 80
    read = _serialize(stored)
    assert read.industry_origin == "brave"
    assert read.size_origin == "prospeo"


def test_historical_null_origin_stays_review_on_rescore():
    firm_hist = assess_company_firmographics(
        campaign_industry="SaaS",
        industry="Software Development",
        industry_origin=None,
        company_size="51-100",
        employee_count=80,
        size_origin=None,
    )
    firm_obs = assess_company_firmographics(
        campaign_industry="SaaS",
        industry="Software Development",
        industry_origin="prospeo",
        company_size="51-100",
        employee_count=80,
        size_origin="prospeo",
    )
    assert firm_hist.industry.status == "review"
    assert firm_obs.industry.status == "equivalent"
    assert _score_industry("Software Development", "SaaS")[0] == 50
    assert _score_industry("Software Development", "SaaS", origin="prospeo")[0] == 90

    hist_score, _, _ = score_prospect_against_campaign(
        {
            "industry": "Software Development",
            "industry_origin": None,
            "country": "Argentina",
            "role": "CEO",
            "email": "ana@andes.com",
        },
        campaign_country="Argentina",
        campaign_industry="SaaS",
        campaign_role="CEO",
    )
    obs_score, _, _ = score_prospect_against_campaign(
        {
            "industry": "Software Development",
            "industry_origin": "prospeo",
            "country": "Argentina",
            "role": "CEO",
            "email": "ana@andes.com",
        },
        campaign_country="Argentina",
        campaign_industry="SaaS",
        campaign_role="CEO",
    )
    assert hist_score < obs_score


def test_rescore_uses_origins_stored_on_prospect_row():
    db = _session()
    company, camp = _seed(db)
    db.add(
        Prospect(
            company_id=company.id,
            campaign_id=camp.id,
            name="Ana Paz",
            company_name="Andes",
            role="CEO",
            industry="Software Development",
            industry_origin="prospeo",
            company_size="51-100",
            employee_count=80,
            size_origin="prospeo",
            country="Argentina",
            email="ana@andes.com",
            status="imported",
            compatibility_score=50,
            interest_probability=30,
        )
    )
    db.commit()
    stored = db.scalars(select(Prospect)).first()
    compat, _, _ = score_prospect_against_campaign(
        {
            "industry": stored.industry,
            "industry_origin": stored.industry_origin,
            "size_origin": stored.size_origin,
            "company_size": stored.company_size,
            "employee_count": stored.employee_count,
            "country": stored.country,
            "role": stored.role,
            "email": stored.email,
        },
        campaign_country=camp.target_country,
        campaign_industry=camp.target_industry,
        campaign_role=camp.target_role,
    )
    assert stored.industry_origin == "prospeo"
    assert compat >= 70


def test_cache_reads_origins_from_prospect_not_provider():
    db = _session()
    company, camp = _seed(db)
    prospect = Prospect(
        company_id=company.id,
        campaign_id=camp.id,
        name="Ana Paz",
        company_name="Andes",
        role="CEO",
        industry="computer software",
        industry_origin="brave",
        company_size="51-100",
        employee_count=80,
        size_origin="prospeo",
        country="Argentina",
        email="ana@andes.com",
        source_provider="prospeo",
        status="imported",
        compatibility_score=80,
        interest_probability=40,
    )
    db.add(prospect)
    db.flush()
    upsert_contact_from_import(
        db,
        tenant_company_id=company.id,
        campaign_id=camp.id,
        prospect=prospect,
        record_delivery=False,
    )
    db.commit()
    contact = db.scalars(select(NexusContactCache)).first()
    company_row = db.scalars(select(NexusCompanyCache)).first()
    assert contact is not None
    assert contact.industry_origin == "brave"
    assert contact.size_origin == "prospeo"
    assert company_row is not None
    assert company_row.industry_origin == "brave"
    assert company_row.size_origin == "prospeo"


def test_brave_ranking_skips_plus28_on_icp_query_echo():
    profile = _icp_profile()
    echo = score_company_relevance(
        profile,
        name="Acme",
        url="https://acme.com",
        title="Top SaaS companies in Argentina",
        snippet="A directory of SaaS companies hiring in Argentina this year.",
    )
    evidence = score_company_relevance(
        profile,
        name="Acme",
        url="https://acme.com",
        title="Acme",
        snippet="Acme is a computer software company in Argentina.",
    )
    assert echo == 38 - 22 + 14
    assert evidence >= MIN_COMPANY_RELEVANCE
    assert evidence >= echo + 28
    assert evidence - echo >= 28
