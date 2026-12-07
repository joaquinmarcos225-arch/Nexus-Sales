"""Etapa 3: validación geográfica local y progresiva."""

from __future__ import annotations

from types import SimpleNamespace

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.models.company import Company
from app.services.lead_sourcing.icp_import_gate import lead_passes_icp_import_gate
from app.services.lead_sourcing.location_check import (
    assess_person_geo,
    cache_country_inputs,
    country_allowed,
    infer_country_from_phone,
)
from app.services.lead_sourcing.role_person_search import person_dict_to_role_lead
from app.models.nexus_contact_cache import NexusContactCache
from app.services.nexus_contact_cache import (
    find_cached_leads_for_campaign,
    upsert_contact_from_import,
)


def test_person_country_matching():
    geo = assess_person_geo(
        campaign_region="Argentina",
        person_country="Argentina",
    )
    assert geo.status == "confirmed"
    assert geo.resolved_country == "Argentina"
    assert geo.evidence == "person_country"


def test_person_country_incompatible():
    geo = assess_person_geo(
        campaign_region="Argentina",
        person_country="Philippines",
    )
    assert geo.status == "contradictory"
    assert geo.resolved_country == "Philippines"


def test_identifiable_location_text():
    geo = assess_person_geo(
        campaign_region="Argentina",
        person_location="Buenos Aires",
    )
    assert geo.status == "confirmed"
    assert geo.resolved_country == "Argentina"
    assert geo.evidence == "person_location"


def test_company_country_is_secondary_and_does_not_confirm():
    geo = assess_person_geo(
        campaign_region="Argentina",
        company_country="Argentina",
    )
    assert geo.status == "incomplete"
    assert geo.resolved_country is None
    assert geo.company_country == "Argentina"


def test_phone_prefix_is_not_independent_confirmation():
    assert infer_country_from_phone("+5491122334455") == "Argentina"
    geo = assess_person_geo(
        campaign_region="Argentina",
        phone="+5491122334455",
    )
    assert geo.status == "incomplete"
    assert geo.phone_country == "Argentina"
    assert geo.resolved_country is None


def test_missing_geo_data_is_incomplete():
    geo = assess_person_geo(campaign_region="Argentina")
    assert geo.status == "incomplete"
    assert geo.resolved_country is None


def test_person_vs_company_contradiction_is_review():
    geo = assess_person_geo(
        campaign_region="Argentina",
        person_country="Argentina",
        company_country="Brazil",
    )
    assert geo.status == "review"
    assert geo.resolved_country == "Argentina"
    assert geo.company_country == "Brazil"


def test_latam_without_brazil_rejects_brazil_person():
    geo = assess_person_geo(
        campaign_region="LATAM (sin Brasil)",
        person_country="Brazil",
    )
    assert geo.status == "contradictory"
    geo_ok = assess_person_geo(
        campaign_region="LATAM (sin Brasil)",
        person_country="Mexico",
    )
    assert geo_ok.status == "confirmed"
    assert country_allowed("Brazil", ["LATAM (sin Brasil)"]) is False


def test_latam_with_brazil_accepts_brazil_person():
    geo = assess_person_geo(
        campaign_region="LATAM + Brasil",
        person_country="Brasil",
    )
    assert geo.status == "confirmed"


def test_icp_label_is_not_treated_as_person_country():
    geo = assess_person_geo(
        campaign_region="LATAM - Brasil",
        person_country="LATAM - Brasil",
    )
    assert geo.status == "incomplete"
    assert geo.resolved_country is None


def test_does_not_overwrite_person_country_with_company():
    geo = assess_person_geo(
        campaign_region="Argentina",
        person_country="Chile",
        company_country="Argentina",
    )
    assert geo.resolved_country == "Chile"
    assert geo.company_country == "Argentina"
    assert geo.status == "contradictory"


def _session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def test_reused_contacts_use_the_same_geo_rules():
    db = _session()
    a = Company(name="Tenant A", plan="starter", employee_count=2)
    b = Company(name="Tenant B", plan="starter", employee_count=2)
    db.add_all([a, b])
    db.flush()
    upsert_contact_from_import(
        db,
        tenant_company_id=b.id,
        campaign_id=None,
        name="Ana AR",
        role="CEO",
        email="ana@acme.com",
        linkedin_url="https://www.linkedin.com/in/ana-ar",
        company_name="Acme",
        company_domain="acme.com",
        country="Argentina",
        city="Buenos Aires",
        source_provider="prospeo",
        source_external_id="px-ar",
        source_person_id="px-ar",
        record_delivery=False,
    )
    upsert_contact_from_import(
        db,
        tenant_company_id=b.id,
        campaign_id=None,
        name="Luis PH",
        role="CEO",
        email="luis@acme.com",
        linkedin_url="https://www.linkedin.com/in/luis-ph",
        company_name="Acme",
        company_domain="acme.com",
        country="Philippines",
        source_provider="prospeo",
        source_external_id="px-ph",
        source_person_id="px-ph",
        record_delivery=False,
    )
    db.commit()
    campaign = SimpleNamespace(
        id=1,
        company_id=a.id,
        target_role="CEO",
        target_country="Argentina",
        target_industry=None,
        target_company_size=None,
    )
    leads, diag = find_cached_leads_for_campaign(db, campaign, limit=10)
    assert all(lead.country != "Philippines" for lead in leads)
    assert diag["skipped_geo"] >= 1
    kept = [lead for lead in leads if lead.email == "ana@acme.com"]
    assert kept
    assert kept[0].geo_status == "confirmed"
    assert kept[0].country == "Argentina"


def test_historical_cache_country_is_not_assumed_personal():
    db = _session()
    a = Company(name="Tenant A", plan="starter", employee_count=2)
    b = Company(name="Tenant B", plan="starter", employee_count=2)
    db.add_all([a, b])
    db.flush()
    row = NexusContactCache(
        full_name="Histórico",
        role="CEO",
        email="hist@acme.com",
        linkedin_url="https://www.linkedin.com/in/historico",
        linkedin_slug="historico",
        company_name="Acme",
        company_domain="acme.com",
        country="Argentina",
        country_origin=None,
        source_provider="prospeo",
        source_external_id="px-hist",
        source_person_id="px-hist",
    )
    db.add(row)
    db.commit()
    person_c, company_c = cache_country_inputs(row)
    assert person_c is None
    assert company_c == "Argentina"
    geo = assess_person_geo(
        campaign_region="Argentina",
        person_country=person_c,
        company_country=company_c,
    )
    assert geo.status == "incomplete"
    assert geo.resolved_country is None
    campaign = SimpleNamespace(
        id=1,
        company_id=a.id,
        target_role="CEO",
        target_country="Argentina",
        target_industry=None,
        target_company_size=None,
    )
    leads, diag = find_cached_leads_for_campaign(db, campaign, limit=10)
    hist = [lead for lead in leads if lead.email == "hist@acme.com"]
    assert not any(lead.geo_status == "confirmed" for lead in hist)
    assert all(lead.country is None for lead in hist)
    assert int(diag.get("skipped_geo") or 0) >= 1 or not hist


def test_new_cache_write_marks_person_origin():
    db = _session()
    a = Company(name="Tenant A", plan="starter", employee_count=1)
    db.add(a)
    db.flush()
    row = upsert_contact_from_import(
        db,
        tenant_company_id=a.id,
        campaign_id=None,
        name="Nuevo",
        role="CEO",
        email="nuevo@acme.com",
        linkedin_url="https://www.linkedin.com/in/nuevo",
        country="Chile",
        company_country="Argentina",
        source_provider="prospeo",
        source_external_id="px-new",
        source_person_id="px-new",
        record_delivery=False,
    )
    db.commit()
    assert row.country == "Chile"
    assert row.country_origin == "person"
    person_c, company_c = cache_country_inputs(row)
    assert person_c == "Chile"
    assert company_c is None


def test_historical_upsert_does_not_relabel_existing_country():
    db = _session()
    a = Company(name="Tenant A", plan="starter", employee_count=1)
    db.add(a)
    db.flush()
    row = NexusContactCache(
        full_name="Viejo",
        role="CEO",
        email="viejo@acme.com",
        linkedin_url="https://www.linkedin.com/in/viejo",
        linkedin_slug="viejo",
        country="Argentina",
        country_origin=None,
        source_provider="prospeo",
        source_external_id="px-viejo",
        source_person_id="px-viejo",
    )
    db.add(row)
    db.flush()
    again = upsert_contact_from_import(
        db,
        tenant_company_id=a.id,
        campaign_id=None,
        name="Viejo",
        email="viejo@acme.com",
        linkedin_url="https://www.linkedin.com/in/viejo",
        country="Chile",
        country_origin="person",
        source_provider="prospeo",
        source_external_id="px-viejo",
        source_person_id="px-viejo",
        record_delivery=False,
    )
    db.commit()
    assert again.id == row.id
    assert again.country == "Argentina"
    assert again.country_origin is None
    person_c, company_c = cache_country_inputs(again)
    assert person_c is None
    assert company_c == "Argentina"


def test_upsert_dedupes_without_destroying_country():
    db = _session()
    a = Company(name="Tenant A", plan="starter", employee_count=1)
    db.add(a)
    db.flush()
    first = upsert_contact_from_import(
        db,
        tenant_company_id=a.id,
        campaign_id=None,
        name="Ana Paz",
        role="CEO",
        email="ana@acme.com",
        linkedin_url="https://www.linkedin.com/in/ana-paz",
        country="Argentina",
        country_origin="person",
        source_provider="prospeo",
        source_external_id="px-ana",
        source_person_id="px-ana",
        record_delivery=False,
    )
    second = upsert_contact_from_import(
        db,
        tenant_company_id=a.id,
        campaign_id=None,
        name="Ana Paz",
        role="CEO",
        email="ana@acme.com",
        linkedin_url="https://www.linkedin.com/in/ana-paz",
        country="Chile",
        country_origin="person",
        source_provider="prospeo",
        source_external_id="px-ana",
        source_person_id="px-ana",
        record_delivery=False,
    )
    db.commit()
    assert first.id == second.id
    assert db.query(NexusContactCache).count() == 1
    assert second.country == "Argentina"
    assert second.country_origin == "person"


def test_incomplete_is_not_presented_as_confirmed():
    geo = assess_person_geo(
        campaign_region="Argentina",
        company_country="Argentina",
        phone="+5491100000000",
    )
    assert geo.status == "incomplete"
    lead = SimpleNamespace(
        role="CEO",
        industry=None,
        country=None,
        company_name="Acme",
        company_domain="acme.com",
        linkedin_url="https://www.linkedin.com/in/x",
        email="a@acme.com",
        company_size=None,
        employee_count=None,
        compatibility_score=80,
        geo_status="incomplete",
        geo_reason=geo.reason,
    )
    camp = SimpleNamespace(
        target_role="CEO",
        target_industry=None,
        target_country="Argentina",
        target_company_size=None,
    )
    # Geo-only campaign: incomplete sigue el gate existente (desconocido).
    assert not lead_passes_icp_import_gate(lead, camp)
    lead.geo_status = "review"
    lead.country = "Argentina"
    assert lead_passes_icp_import_gate(lead, camp)
    lead.geo_status = "contradictory"
    lead.country = "Philippines"
    assert not lead_passes_icp_import_gate(lead, camp)


def test_role_first_keeps_person_country_not_company(monkeypatch):
    from app.services.lead_sourcing import role_person_search as rps

    monkeypatch.setattr(rps, "resolve_canonical_locations", lambda *a, **k: ["Argentina"])
    camp = SimpleNamespace(
        id=1,
        target_role="CEO",
        target_country="Argentina",
        target_industry=None,
        target_company_size=None,
    )
    person = {
        "person_id": "p1",
        "first_name": "Ana",
        "last_name": "Paz",
        "full_name": "Ana Paz",
        "current_job_title": "CEO",
        "linkedin_url": "https://www.linkedin.com/in/ana-paz",
        "location": {"country": "Chile"},
        "_search_company": {
            "name": "Acme",
            "domain": "acme.com",
            "country": "Argentina",
            "industry": "Software Development",
            "employee_range": "11-20",
            "employee_count": 15,
        },
    }
    assert person_dict_to_role_lead(person, campaign=camp, idx=0) is None

    person["location"] = {"city": "Buenos Aires"}
    lead = person_dict_to_role_lead(person, campaign=camp, idx=0)
    assert lead is not None
    assert lead.country == "Argentina"
    assert lead.company_country == "Argentina"
    assert lead.geo_status == "confirmed"


def test_existing_campaign_filters_still_work():
    assert country_allowed("Argentina", ["Buenos Aires, Argentina"]) is True
    assert country_allowed("Uruguay", ["Buenos Aires, Argentina"]) is False
    assert country_allowed(None, ["Argentina"]) is True
    assert country_allowed("Brazil", ["LATAM"]) is False
    assert country_allowed("Brazil", ["LATAM + Brasil"]) is True


def test_no_external_calls_in_geo_assessment(monkeypatch):
    def _boom(*_a, **_k):
        raise AssertionError("no hay que llamar proveedores para validar geo")

    monkeypatch.setattr(
        "app.services.lead_sourcing.providers.prospeo_mvp._search_person_raw",
        _boom,
        raising=False,
    )
    geo = assess_person_geo(
        campaign_region="LATAM - Brasil",
        person_country="Colombia",
        person_location="Bogotá",
        company_country="Mexico",
        phone="+573001112233",
    )
    assert geo.status in {"confirmed", "review"}
    assert geo.resolved_country in {"Colombia", None} or geo.person_country == "Colombia"
