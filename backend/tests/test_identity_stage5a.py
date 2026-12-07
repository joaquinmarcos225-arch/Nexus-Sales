"""Etapa 5A: hidratación estricta, source_person_id Explorar, fail-closed de entregas."""

from __future__ import annotations

from types import SimpleNamespace

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.models.campaign import Campaign
from app.models.company import Company
from app.models.enums import CampaignStatus, UserRole
from app.models.nexus_contact_cache import NexusContactCache
from app.models.product import Product
from app.models.prospect import Prospect
from app.models.seller_allocation import SellerCreditAllocation
from app.models.user import User
from app.schemas.lead_sourcing import LeadCandidateRead
from app.services import explorar as explorar_svc
from app.services.lead_sourcing import pipeline_store as store
from app.services.lead_sourcing.service import import_people
from app.services.nexus_contact_cache import (
    DELIVERY_CHECK_FAILED,
    DeliveryCheckError,
    contact_delivered_to_tenant,
    hydrate_prospect_from_cache,
    lookup_contact_by_name_company,
    lookup_revealed_contact,
    upsert_contact_from_import,
)


def _session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def _tenant(db):
    company = Company(name="Co", plan="starter", employee_count=5)
    db.add(company)
    db.flush()
    user = User(
        company_id=company.id,
        email="sdr@test.com",
        first_name="SDR",
        last_name="T",
        name="SDR T",
        role=UserRole.sdr.value,
        password_hash="x",
    )
    db.add(user)
    db.flush()
    db.add(
        SellerCreditAllocation(
            company_id=company.id, seller_id=user.id, allocated_balance=5, used_balance=0
        )
    )
    db.flush()
    return company, user


def _campaign(db, company, seller, *, prospect_count=10):
    product = Product(company_id=company.id, name="P", description="d", is_active=True)
    db.add(product)
    db.flush()
    camp = Campaign(
        company_id=company.id,
        seller_id=seller.id,
        product_id=product.id,
        name="Camp",
        prospect_count=prospect_count,
        calendar_link="https://cal.test",
        timezone="America/Argentina/Buenos_Aires",
        available_hours="9-18",
        tone="profesional",
        estimated_meetings_min=1,
        estimated_meetings_max=2,
        estimated_cost_min=1,
        estimated_cost_max=2,
        status=CampaignStatus.running.value,
        target_role="CEO",
    )
    db.add(camp)
    db.flush()
    return camp


def _lead(**kw):
    base = dict(
        external_id="px-imp-1",
        provider="prospeo",
        name="Ana Paz",
        company_name="Acme",
        role="CEO",
        email="ana@acme.com",
        company_domain="acme.com",
        linkedin_url="https://www.linkedin.com/in/ana-paz-nx",
        country="Argentina",
        compatibility_score=90,
        source_person_id="px-imp-1",
        contact_kind="person",
    )
    base.update(kw)
    return LeadCandidateRead(**base)


def test_similar_names_at_similar_companies_do_not_share_phones():
    db = _session()
    db.add(
        NexusContactCache(
            full_name="Ana Pérez",
            company_name="Acme Latam",
            email="ana@acme.com",
            phone="+5491111111111",
            whatsapp="+5491111111111",
        )
    )
    db.commit()
    hit, reason = lookup_contact_by_name_company(
        db, full_name="Ana Pérez", company_name="Acme Latam Holdings"
    )
    assert hit is None
    assert reason == "no_match"

    prospect = SimpleNamespace(
        name="Ana Pérez",
        company_name="Acme Latam Holdings",
        company_domain=None,
        email=None,
        linkedin_url=None,
        phone=None,
        whatsapp=None,
        source_provider=None,
        source_external_id=None,
        source_person_id=None,
    )
    filled = hydrate_prospect_from_cache(db, prospect, missing={"email", "phone"})
    assert filled == {}
    assert prospect.phone is None
    assert prospect.email is None


def test_legal_suffix_is_same_company_for_hydration():
    db = _session()
    db.add(
        NexusContactCache(
            full_name="Ana Pérez",
            company_name="Acme Latam",
            email="ana@acme.com",
            phone="+5491112345678",
            whatsapp="+5491112345678",
        )
    )
    db.commit()
    hit, reason = lookup_contact_by_name_company(
        db, full_name="Ana Pérez", company_name="Acme Latam SA"
    )
    assert reason is None
    assert hit is not None
    assert hit.email == "ana@acme.com"


def test_ambiguous_same_name_same_company_does_not_hydrate():
    db = _session()
    db.add_all(
        [
            NexusContactCache(
                full_name="Ana Pérez",
                company_name="Acme Latam",
                email="ana.a@acme.com",
                phone="+5491111111111",
            ),
            NexusContactCache(
                full_name="Ana Pérez",
                company_name="Acme Latam SA",
                email="ana.b@acme.com",
                phone="+5491122222222",
            ),
        ]
    )
    db.commit()
    hit, reason = lookup_contact_by_name_company(
        db, full_name="Ana Pérez", company_name="Acme Latam"
    )
    assert hit is None
    assert reason == "ambiguous"


def test_digital_anchor_hydrates_even_when_company_names_differ():
    db = _session()
    db.add(
        NexusContactCache(
            full_name="Ana Pérez",
            company_name="Otra SA",
            email="ana@acme.com",
            linkedin_url="https://www.linkedin.com/in/ana-perez-nx",
            phone="+5491133333333",
            whatsapp="+5491133333333",
            source_person_id="px-ana",
        )
    )
    db.commit()
    hit = lookup_revealed_contact(
        db,
        linkedin_url="https://www.linkedin.com/in/ana-perez-nx",
        source_person_id="px-ana",
    )
    assert hit is not None
    prospect = SimpleNamespace(
        name="Ana Pérez",
        company_name="Acme Holdings",
        company_domain=None,
        email=None,
        linkedin_url="https://www.linkedin.com/in/ana-perez-nx",
        phone=None,
        whatsapp=None,
        source_provider="prospeo",
        source_external_id="px-ana",
        source_person_id="px-ana",
    )
    filled = hydrate_prospect_from_cache(db, prospect, missing={"email", "phone"})
    assert filled.get("email") == "ana@acme.com"
    assert filled.get("phone") == "+5491133333333"


def test_explorar_source_identity_does_not_invent_ids():
    assert explorar_svc.explorar_source_identity({}) == (None, None, None)
    assert explorar_svc.explorar_source_identity({"name": "Ana"}) == (None, None, None)
    provider, pid, ext = explorar_svc.explorar_source_identity(
        {"person_id": "px-real", "source_provider": "prospeo"}
    )
    assert provider == "prospeo"
    assert pid == "px-real"
    assert ext == "px-real"
    assert not str(ext).startswith("explorar-")
    # Snapshot viejo sin source_*: usa person_id original, no fabrica explorar-{id}.
    provider2, pid2, ext2 = explorar_svc.explorar_source_identity({"person_id": "px-old-cache"})
    assert (provider2, pid2, ext2) == ("prospeo", "px-old-cache", "px-old-cache")


def test_source_person_id_survives_explorar_add_to_campaign(monkeypatch):
    from app.routes.explorar import ExplorarAddRequest, explorar_add_to_campaign
    from app.services.lead_sourcing.providers import prospeo_mvp

    monkeypatch.setattr(
        prospeo_mvp,
        "enrich_person_by_id",
        lambda pid, **kw: {
            "full_name": "Ana Paz",
            "email": {"email": "ana@acme.com"},
            "mobile": {"mobile": "+5491100000000"},
        },
    )
    monkeypatch.setattr(
        prospeo_mvp,
        "extract_email_phone",
        lambda p: ((p.get("email") or {}).get("email"), (p.get("mobile") or {}).get("mobile")),
    )
    db = _session()
    company, user = _tenant(db)
    camp = _campaign(db, company, user)
    snap = {
        "person_id": "px-explorar-1",
        "source_person_id": "px-explorar-1",
        "source_provider": "prospeo",
        "name": "Ana Paz",
        "company_name": "Acme",
        "role": "CEO",
    }
    out = explorar_add_to_campaign(
        company.id,
        ExplorarAddRequest(campaign_id=camp.id, people=[snap]),
        db=db,
        _company=None,
        user=user,
    )
    assert out["added"] == 1
    row = db.scalars(select(Prospect)).first()
    assert row is not None
    assert row.source_person_id == "px-explorar-1"
    assert row.source_external_id == "px-explorar-1"
    assert row.source_provider == "prospeo"
    assert not str(row.source_external_id).startswith("explorar-")
    found = explorar_svc.find_used_prospect(
        db, company_id=company.id, person_id="px-explorar-1"
    )
    assert found is not None
    assert found.id == row.id


def test_already_delivered_contact_is_not_imported(monkeypatch):
    db = _session()
    company, _user = _tenant(db)
    upsert_contact_from_import(
        db,
        tenant_company_id=company.id,
        campaign_id=None,
        name="Ana Paz",
        role="CEO",
        email="ana@acme.com",
        linkedin_url="https://www.linkedin.com/in/ana-paz-nx",
        company_name="Acme",
        source_person_id="px-imp-1",
        source_external_id="px-imp-1",
        record_delivery=True,
    )
    db.commit()
    assert contact_delivered_to_tenant(
        db, company.id, email="ana@acme.com", source_person_id="px-imp-1"
    )

    campaign = SimpleNamespace(
        id=1,
        company_id=company.id,
        target_role="CEO",
        target_industry=None,
        target_country=None,
        target_company_size=None,
    )
    lead = _lead()
    monkeypatch.setattr(store, "get_or_create", lambda db, cid: SimpleNamespace(fit_threshold=70))
    monkeypatch.setattr(store, "load_people", lambda row: [lead])
    persist_calls = []

    def persist_fn(_db, _campaign, payload):
        persist_calls.append(payload)
        raise AssertionError("no debe persistir un contacto ya entregado")

    result = import_people(db, campaign, ["px-imp-1"], persist_fn=persist_fn)
    assert persist_calls == []
    assert result.imported == 0
    assert result.skipped_duplicates >= 1


def test_delivery_check_error_blocks_import(monkeypatch):
    db = _session()
    company, _user = _tenant(db)
    campaign = SimpleNamespace(
        id=1,
        company_id=company.id,
        target_role="CEO",
        target_industry=None,
        target_country=None,
        target_company_size=None,
    )
    lead = _lead()
    monkeypatch.setattr(store, "get_or_create", lambda db, cid: SimpleNamespace(fit_threshold=70))
    monkeypatch.setattr(store, "load_people", lambda row: [lead])

    def boom(*_a, **_k):
        raise DeliveryCheckError(DELIVERY_CHECK_FAILED)

    monkeypatch.setattr(
        "app.services.nexus_contact_cache.check_contact_delivered_to_tenant",
        boom,
    )
    persist_calls = []

    def persist_fn(*_a, **_k):
        persist_calls.append(1)
        raise AssertionError("no importar si falla la verificación")

    result = import_people(db, campaign, ["px-imp-1"], persist_fn=persist_fn)
    assert persist_calls == []
    assert result.imported == 0
    assert result.skipped_missing >= 1
    assert any("verificar" in (e or "").lower() for e in result.errors)
