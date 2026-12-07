"""Etapa 1: repositorio central reutilizable — identidad, ICP, exclusiones, métricas."""

from __future__ import annotations

from types import SimpleNamespace

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.models.company import Company
from app.models.nexus_contact_cache import NexusContactCache, NexusContactDelivery
from app.services.lead_sourcing import cogs_runtime_metrics as cogs
from app.services.nexus_contact_cache import (
    contact_delivered_to_tenant,
    find_cached_contacts_for_company,
    find_cached_leads_for_campaign,
    lookup_revealed_contact,
    upsert_contact_from_import,
)


def _session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def _tenants(db):
    a = Company(name="Tenant A", plan="starter", employee_count=2)
    b = Company(name="Tenant B", plan="starter", employee_count=2)
    db.add_all([a, b])
    db.flush()
    return a, b


def _campaign(tenant_id, **kw):
    base = dict(
        id=1,
        company_id=tenant_id,
        target_role="CEO",
        target_country="Argentina",
        target_industry=None,
        target_company_size=None,
    )
    base.update(kw)
    return SimpleNamespace(**base)


def _seed_contact(db, *, tenant_id, record_delivery=True, **kw):
    defaults = dict(
        name="Ana Paz",
        role="CEO",
        email="ana@globant.com",
        linkedin_url="https://www.linkedin.com/in/ana-paz",
        company_name="Globant",
        company_domain="globant.com",
        country="Argentina",
        city="Córdoba",
        company_size="5001-10000",
        employee_count=8000,
        source_provider="prospeo",
        source_external_id="px-42",
        source_person_id="px-42",
        record_delivery=record_delivery,
    )
    defaults.update(kw)
    return upsert_contact_from_import(db, tenant_company_id=tenant_id, campaign_id=None, **defaults)


def test_contact_recovered_from_central_repo():
    db = _session()
    a, b = _tenants(db)
    _seed_contact(db, tenant_id=b.id)
    db.commit()
    leads, diag = find_cached_leads_for_campaign(db, _campaign(a.id), limit=10)
    assert diag["kept"] == 1
    assert len(leads) == 1
    assert leads[0].provider == "nexus_cache"
    assert leads[0].email == "ana@globant.com"
    assert leads[0].source_person_id == "px-42"
    assert leads[0].company_domain == "globant.com"
    assert leads[0].city == "Córdoba"


def test_icp_mismatch_is_not_delivered():
    db = _session()
    a, b = _tenants(db)
    _seed_contact(db, tenant_id=b.id, country="Philippines")
    db.commit()
    leads, diag = find_cached_leads_for_campaign(db, _campaign(a.id), limit=10)
    assert leads == []
    assert diag["skipped_geo"] >= 1

    _seed_contact(
        db,
        tenant_id=b.id,
        email="luis@globant.com",
        linkedin_url="https://www.linkedin.com/in/luis-soto",
        source_person_id="px-99",
        source_external_id="px-99",
        country="Argentina",
        employee_count=8000,
        company_size="5001-10000",
    )
    db.commit()
    sized = _campaign(a.id, target_company_size="11-50")
    leads2, diag2 = find_cached_leads_for_campaign(db, sized, limit=10)
    assert all(l.email != "luis@globant.com" for l in leads2)
    assert diag2["skipped_size"] >= 1 or diag2["skipped_icp"] >= 1


def test_already_delivered_to_same_company_is_excluded():
    db = _session()
    a, b = _tenants(db)
    _seed_contact(db, tenant_id=b.id, record_delivery=True)
    db.commit()
    contact = db.scalars(select(NexusContactCache)).one()
    db.add(NexusContactDelivery(contact_cache_id=contact.id, tenant_company_id=a.id))
    db.commit()
    leads, diag = find_cached_leads_for_campaign(db, _campaign(a.id), limit=10)
    assert leads == []
    assert diag["kept"] == 0
    assert contact_delivered_to_tenant(
        db, a.id, email="ana@globant.com", source_person_id="px-42"
    )


def test_same_contact_is_candidate_for_other_company():
    db = _session()
    a, b = _tenants(db)
    _seed_contact(db, tenant_id=a.id, record_delivery=True)
    db.commit()
    leads, diag = find_cached_leads_for_campaign(db, _campaign(b.id), limit=10)
    assert diag["kept"] == 1
    assert leads[0].email == "ana@globant.com"
    assert not contact_delivered_to_tenant(db, b.id, email="ana@globant.com")


def test_duplicates_detected_across_campaigns_same_person_id():
    db = _session()
    a, b = _tenants(db)
    first = _seed_contact(
        db,
        tenant_id=a.id,
        record_delivery=False,
        email="old@globant.com",
        source_person_id="px-42",
        source_external_id="role-prospeo-1-px-42-0",
    )
    second = _seed_contact(
        db,
        tenant_id=a.id,
        record_delivery=False,
        email="ana@globant.com",
        source_person_id="px-42",
        source_external_id="role-prospeo-8-px-42-3",
    )
    db.commit()
    assert first is not None and second is not None
    assert first.id == second.id
    assert len(db.scalars(select(NexusContactCache)).all()) == 1
    hit = lookup_revealed_contact(db, source_person_id="px-42", source_provider="prospeo")
    assert hit is not None
    assert hit.id == first.id
    # Un mail válido no se pisa con otro; la identidad sí se unifica.


def test_similar_names_are_not_merged():
    db = _session()
    a, _b = _tenants(db)
    _seed_contact(
        db,
        tenant_id=a.id,
        record_delivery=False,
        name="Ana Paz",
        email="ana@globant.com",
        source_person_id="px-1",
        source_external_id="px-1",
        linkedin_url="https://www.linkedin.com/in/ana-paz",
    )
    _seed_contact(
        db,
        tenant_id=a.id,
        record_delivery=False,
        name="Ana Paz",
        email="ana.paz@otro.com",
        source_person_id="px-2",
        source_external_id="px-2",
        linkedin_url="https://www.linkedin.com/in/ana-paz-otro",
    )
    db.commit()
    rows = db.scalars(select(NexusContactCache)).all()
    assert len(rows) == 2


def test_private_client_data_is_not_shared():
    db = _session()
    a, b = _tenants(db)
    _seed_contact(db, tenant_id=a.id, record_delivery=True)
    db.commit()
    leads, _ = find_cached_leads_for_campaign(db, _campaign(b.id), limit=10)
    assert len(leads) == 1
    dumped = leads[0].model_dump()
    assert "notes" not in dumped or dumped.get("notes") in (None, "")
    assert "conversation_summary" not in dumped
    assert dumped.get("provider") == "nexus_cache"
    row = db.scalars(select(NexusContactCache)).one()
    assert not hasattr(row, "notes") or getattr(row, "notes", None) is None


def test_cache_results_keep_quality_filters():
    db = _session()
    a, b = _tenants(db)
    _seed_contact(
        db,
        tenant_id=b.id,
        role="Talent Acquisition Recruiter",
        email="recruiter@x.com",
        linkedin_url="https://www.linkedin.com/in/recruiter-x",
        source_person_id="px-rec",
        source_external_id="px-rec",
    )
    db.commit()
    leads, diag = find_cached_leads_for_campaign(db, _campaign(a.id), limit=10)
    assert leads == []
    assert diag["skipped_role"] >= 1 or diag["skipped_noisy"] >= 1


def test_repeated_delivery_is_idempotent():
    db = _session()
    a, _b = _tenants(db)
    first = _seed_contact(db, tenant_id=a.id, record_delivery=True)
    second = _seed_contact(db, tenant_id=a.id, record_delivery=True)
    db.commit()
    assert first.id == second.id
    deliveries = db.scalars(select(NexusContactDelivery)).all()
    assert len(deliveries) == 1
    assert deliveries[0].tenant_company_id == a.id


def test_company_first_reuse_respects_domain_and_icp():
    db = _session()
    a, b = _tenants(db)
    _seed_contact(db, tenant_id=b.id, record_delivery=False)
    db.commit()
    leads, diag = find_cached_contacts_for_company(
        db,
        _campaign(a.id),
        company_domain="globant.com",
        company_name="Globant",
        limit=3,
    )
    assert diag["kept"] == 1
    assert leads[0].company_domain == "globant.com"
    other, diag_other = find_cached_contacts_for_company(
        db,
        _campaign(a.id),
        company_domain="acme.com",
        company_name="Acme",
        limit=3,
    )
    assert other == []
    assert diag_other["skipped_company"] >= 1


def test_empty_cache_leaves_room_for_existing_provider_flow():
    db = _session()
    a, _b = _tenants(db)
    leads, diag = find_cached_leads_for_campaign(db, _campaign(a.id), limit=8)
    assert leads == []
    assert diag["kept"] == 0
    remain = 8 - len(leads)
    assert remain == 8


def test_explorar_store_without_delivery_is_reusable_by_person_id():
    from app.services.explorar import store_in_contact_cache

    db = _session()
    a, b = _tenants(db)
    saved = store_in_contact_cache(
        db,
        company_id=a.id,
        hits=[
            {
                "person_id": "px-exp",
                "name": "Ana Paz",
                "role": "CEO",
                "company_name": "Globant",
                "linkedin_url": "https://www.linkedin.com/in/ana-exp",
                "email": "ana@globant.com",
                "country": "Argentina",
            }
        ],
        record_delivery=False,
    )
    assert saved == 1
    assert db.scalars(select(NexusContactDelivery)).all() == []
    hit = lookup_revealed_contact(db, source_person_id="px-exp", source_provider="prospeo")
    assert hit is not None
    leads, diag = find_cached_leads_for_campaign(db, _campaign(b.id), limit=5)
    assert diag["kept"] == 1
    assert leads[0].source_person_id == "px-exp"


def test_central_repo_metrics_are_local_counts_not_credit_claims():
    cogs.reset_for_tests()
    cogs.record_central_repo(reused=2, provider_new=3, skipped_duplicates=1, skipped_already_delivered=4, provider_calls_avoided=1)
    snap = cogs.snapshot()["central_repo"]
    assert snap["reused"] == 2
    assert snap["provider_new"] == 3
    assert snap["skipped_duplicates"] == 1
    assert snap["skipped_already_delivered"] == 4
    assert snap["provider_calls_avoided"] == 1
    assert "est_total_usd" in cogs.snapshot()
    cogs.reset_for_tests()
    assert cogs.snapshot()["central_repo"]["reused"] == 0
