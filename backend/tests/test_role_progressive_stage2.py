"""Etapa 2: clasificación progresiva de cargos (exacto → equivalente → similar)."""

from __future__ import annotations

from types import SimpleNamespace
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.models.company import Company
from app.services.lead_sourcing.icp_import_gate import (
    lead_passes_icp_import_gate,
    role_match_passes,
)
from app.services.lead_sourcing.role_alignment import (
    classify_role_tier,
    equivalent_title_variants,
    select_by_role_tiers,
)
from app.services.lead_sourcing.role_person_search import (
    collect_role_first_people_progressive,
    search_role_first_people,
)
from app.services.nexus_contact_cache import (
    find_cached_leads_for_campaign,
    upsert_contact_from_import,
)


def test_exact_normalizes_case_spaces_and_format():
    assert classify_role_tier("Head of Sales", "head of  sales") == "exact"
    assert classify_role_tier("Director Comercial", "Directora Comercial") == "exact"
    assert classify_role_tier("Head of Sales", "Sales Head LATAM") == "exact"


def test_exact_is_not_a_shared_word():
    assert classify_role_tier("Head of Sales", "Sales") is None
    assert classify_role_tier("Head of Sales", "Customer Success") is None
    assert classify_role_tier("Head of Sales", "Head of Design") is None


def test_equivalents_are_true_semantic_matches():
    assert classify_role_tier("Head of Sales", "Director of Sales") == "equivalent"
    assert classify_role_tier("Director of Sales", "Director Comercial") == "equivalent"
    assert classify_role_tier("Head of Sales", "Director Comercial") == "equivalent"
    assert "Director of Sales" in equivalent_title_variants("Head of Sales")
    assert "Director Comercial" in equivalent_title_variants("Head of Sales")


def test_presales_is_not_equivalent_of_head_of_sales():
    assert classify_role_tier("Head of Sales", "Pre-Sales") is None
    assert classify_role_tier("Head of Sales", "Head of Pre-Sales") is None
    assert classify_role_tier("Head of Sales", "Presales Manager") is None
    assert classify_role_tier("Head of Sales", "Preventa") is None


def test_subdirector_is_not_equivalent_of_director():
    assert classify_role_tier("Director of Sales", "Subdirector de Ventas") is None
    assert classify_role_tier("Director of Sales", "Sub Director of Sales") is None
    assert classify_role_tier("Director Comercial", "Subgerente Comercial") is None


def test_assistants_and_incompatible_roles_are_rejected():
    assert classify_role_tier("Head of Sales", "Asistente de Ventas") is None
    assert classify_role_tier("Head of Sales", "Sales Assistant") is None
    assert classify_role_tier("CEO", "Assistant to the CEO") is None
    assert classify_role_tier("Head of Sales", "SDR") is None


def test_similar_is_last_resort_not_exact_or_equivalent():
    assert classify_role_tier("Head of Sales", "VP of Sales") == "similar"
    assert classify_role_tier("Head of Sales", "Vice President of Sales") == "similar"
    assert classify_role_tier("Head of Sales", "Gerente de Ventas") == "similar"
    assert classify_role_tier("Head of Sales", "Gerente de Ventas") != "equivalent"


def test_fill_prioritizes_exact_then_equivalent_then_similar():
    icp = "Head of Sales"
    items = [
        SimpleNamespace(role="VP of Sales", name="similar"),
        SimpleNamespace(role="Director Comercial", name="equiv"),
        SimpleNamespace(role="Head of Sales LATAM", name="exact"),
        SimpleNamespace(role="Gerente de Ventas", name="similar2"),
        SimpleNamespace(role="Director of Sales", name="equiv2"),
        SimpleNamespace(role="Pre-Sales", name="bad"),
    ]
    filled = select_by_role_tiers(
        items, icp_role=icp, get_role=lambda item: item.role, limit=3
    )
    assert [item.name for item in filled] == ["exact", "equiv", "equiv2"]

    only_lower = select_by_role_tiers(
        [items[0], items[3], items[1]],
        icp_role=icp,
        get_role=lambda item: item.role,
        limit=2,
    )
    assert [item.name for item in only_lower] == ["equiv", "similar"]


def test_fill_stops_at_quota_without_mixing_lower_when_exact_is_enough():
    icp = "Head of Sales"
    items = [
        SimpleNamespace(role="Head of Sales", name="e1"),
        SimpleNamespace(role="head of sales", name="e2"),
        SimpleNamespace(role="Director of Sales", name="eq"),
        SimpleNamespace(role="VP of Sales", name="sim"),
    ]
    filled = select_by_role_tiers(
        items, icp_role=icp, get_role=lambda item: item.role, limit=2
    )
    assert [item.name for item in filled] == ["e1", "e2"]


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
        target_role="Head of Sales",
        target_country="Argentina",
        target_industry=None,
        target_company_size=None,
    )
    base.update(kw)
    return SimpleNamespace(**base)


def _seed(db, *, tenant_id, **kw):
    defaults = dict(
        name="Ana Paz",
        role="Head of Sales",
        email="ana@acme.com",
        linkedin_url="https://www.linkedin.com/in/ana-paz",
        company_name="Acme",
        company_domain="acme.com",
        country="Argentina",
        source_provider="prospeo",
        source_external_id="px-1",
        source_person_id="px-1",
        record_delivery=False,
    )
    defaults.update(kw)
    return upsert_contact_from_import(db, tenant_company_id=tenant_id, campaign_id=None, **defaults)


def test_cached_contacts_respect_progressive_classification():
    db = _session()
    a, b = _tenants(db)
    _seed(
        db,
        tenant_id=b.id,
        name="Exacta",
        role="Head of Sales",
        email="exact@acme.com",
        linkedin_url="https://www.linkedin.com/in/exacta",
        source_person_id="px-exact",
        source_external_id="px-exact",
    )
    _seed(
        db,
        tenant_id=b.id,
        name="Equivalente",
        role="Director Comercial",
        email="equiv@acme.com",
        linkedin_url="https://www.linkedin.com/in/equivalente",
        source_person_id="px-equiv",
        source_external_id="px-equiv",
    )
    _seed(
        db,
        tenant_id=b.id,
        name="Similar",
        role="VP of Sales",
        email="sim@acme.com",
        linkedin_url="https://www.linkedin.com/in/similar",
        source_person_id="px-sim",
        source_external_id="px-sim",
    )
    _seed(
        db,
        tenant_id=b.id,
        name="Presales",
        role="Pre-Sales Manager",
        email="pre@acme.com",
        linkedin_url="https://www.linkedin.com/in/presales",
        source_person_id="px-pre",
        source_external_id="px-pre",
    )
    db.commit()

    exact_only, _ = find_cached_leads_for_campaign(db, _campaign(a.id), limit=1)
    assert [lead.role for lead in exact_only] == ["Head of Sales"]
    assert exact_only[0].role_match_tier == "exact"

    two, _ = find_cached_leads_for_campaign(db, _campaign(a.id), limit=2)
    assert [lead.role_match_tier for lead in two] == ["exact", "equivalent"]

    three, _ = find_cached_leads_for_campaign(db, _campaign(a.id), limit=3)
    assert [lead.role_match_tier for lead in three] == ["exact", "equivalent", "similar"]
    assert all(lead.role != "Pre-Sales Manager" for lead in three)


def _hit(pid, title, **kw):
    person = {
        "person_id": pid,
        "first_name": pid,
        "last_name": "Test",
        "full_name": f"{pid} Test",
        "current_job_title": title,
        "linkedin_url": f"https://www.linkedin.com/in/{pid}",
        "email": f"{pid}@acme.com",
        "location": {"country": "Argentina"},
        "_search_company": {
            "name": "Acme",
            "domain": "acme.com",
            "industry": "Software Development",
            "employee_range": "11-20",
            "employee_count": 15,
        },
    }
    person.update(kw)
    return person


def test_search_stops_when_exact_quota_is_filled(monkeypatch):
    campaign = SimpleNamespace(
        id=1,
        target_role="Head of Sales",
        target_country="Argentina",
        target_industry=None,
        target_company_size=None,
        outreach_mode="b2b",
        require_whatsapp=False,
        product_id=None,
        company_id=1,
    )
    calls: list[list[str]] = []

    def fake_search(*, filters, page=1):
        include = list((filters.get("person_job_title") or {}).get("include") or [])
        calls.append(include)
        if any("Director" in title or "Jefe" in title for title in include):
            raise AssertionError("no hay que consultar equivalentes si el cupo exacto ya se llenó")
        return (
            [
                _hit("e1", "Head of Sales"),
                _hit("e2", "Head of Sales LATAM"),
            ],
            None,
            None,
            200,
            "",
        )

    monkeypatch.setattr(
        "app.services.lead_sourcing.role_person_search.resolve_canonical_locations",
        lambda *a, **k: ["Argentina"],
    )
    monkeypatch.setattr(
        "app.services.lead_sourcing.role_person_search._search_person_raw",
        fake_search,
    )
    monkeypatch.setattr(
        "app.services.lead_sourcing.role_person_search.PROSPEO_SEARCH_THROTTLE_SEC",
        0,
    )

    leads, diag = collect_role_first_people_progressive(campaign, limit=2, max_enrich=0, db=None)
    assert len(leads) == 2
    assert {lead.role_match_tier for lead in leads} == {"exact"}
    assert diag["provider_queries"] == 1
    assert diag["stopped_at"] == "exact_search"
    assert calls
    assert all(
        include == ["Head of Sales"] or include[0] == "Head of Sales"
        for include in calls
    )


def test_search_uses_equivalents_only_when_needed(monkeypatch):
    campaign = SimpleNamespace(
        id=1,
        target_role="Head of Sales",
        target_country="Argentina",
        target_industry=None,
        target_company_size=None,
        outreach_mode="b2b",
        require_whatsapp=False,
        product_id=None,
        company_id=1,
    )

    def fake_search(*, filters, page=1):
        include = list((filters.get("person_job_title") or {}).get("include") or [])
        if include == ["Head of Sales"] or (
            include and include[0] == "Head of Sales" and "Director" not in " ".join(include)
        ):
            return ([_hit("e1", "Head of Sales")], None, None, 200, "")
        return (
            [
                _hit("eq1", "Director of Sales"),
                _hit("pre", "Pre-Sales Manager"),
                _hit("sub", "Subdirector de Ventas"),
            ],
            None,
            None,
            200,
            "",
        )

    monkeypatch.setattr(
        "app.services.lead_sourcing.role_person_search.resolve_canonical_locations",
        lambda *a, **k: ["Argentina"],
    )
    monkeypatch.setattr(
        "app.services.lead_sourcing.role_person_search._search_person_raw",
        fake_search,
    )
    monkeypatch.setattr(
        "app.services.lead_sourcing.role_person_search.PROSPEO_SEARCH_THROTTLE_SEC",
        0,
    )

    leads, diag = collect_role_first_people_progressive(campaign, limit=2, max_enrich=0, db=None)
    assert len(leads) == 2
    assert [lead.role_match_tier for lead in leads] == ["exact", "equivalent"]
    assert {lead.role for lead in leads} == {"Head of Sales", "Director of Sales"}
    assert diag["provider_queries"] == 2
    assert all("Pre-Sales" not in (lead.role or "") for lead in leads)
    assert all("Subdirector" not in (lead.role or "") for lead in leads)


def test_similar_only_fills_remaining_quota(monkeypatch):
    campaign = SimpleNamespace(
        id=1,
        target_role="Head of Sales",
        target_country="Argentina",
        target_industry=None,
        target_company_size=None,
        outreach_mode="b2b",
        require_whatsapp=False,
        product_id=None,
        company_id=1,
    )

    def fake_search(*, filters, page=1):
        include = list((filters.get("person_job_title") or {}).get("include") or [])
        joined = " ".join(include)
        if "Director" in joined or "Jefe" in joined:
            return ([], None, None, 200, "")
        return (
            [
                _hit("e1", "Head of Sales"),
                _hit("s1", "VP of Sales"),
            ],
            None,
            None,
            200,
            "",
        )

    monkeypatch.setattr(
        "app.services.lead_sourcing.role_person_search.resolve_canonical_locations",
        lambda *a, **k: ["Argentina"],
    )
    monkeypatch.setattr(
        "app.services.lead_sourcing.role_person_search._search_person_raw",
        fake_search,
    )
    monkeypatch.setattr(
        "app.services.lead_sourcing.role_person_search.PROSPEO_SEARCH_THROTTLE_SEC",
        0,
    )

    leads, _diag = collect_role_first_people_progressive(campaign, limit=2, max_enrich=0, db=None)
    assert [lead.role_match_tier for lead in leads] == ["exact", "similar"]
    assert leads[1].role == "VP of Sales"


def test_existing_strict_campaign_filter_still_rejects_cross_seniority():
    assert role_match_passes("Gerente de Ventas", "Director Comercial") is False
    assert role_match_passes("Gerente de Ventas", "Gerente de Ventas LatAm") is True
    assert role_match_passes("Head of Sales", "Pre-Sales") is False


def test_import_gate_accepts_selected_equivalent_not_presales():
    camp = SimpleNamespace(
        target_role="Head of Sales",
        target_industry=None,
        target_country="Argentina",
        target_company_size=None,
    )
    equiv = SimpleNamespace(
        role="Director Comercial",
        industry="Software Development",
        country="Argentina",
        company_name="Acme",
        company_domain="acme.com",
        linkedin_url="https://www.linkedin.com/in/equiv",
        email="eq@acme.com",
        company_size="11-20",
        employee_count=15,
        compatibility_score=80,
    )
    bad = SimpleNamespace(
        role="Pre-Sales Manager",
        industry="Software Development",
        country="Argentina",
        company_name="Acme",
        company_domain="acme.com",
        linkedin_url="https://www.linkedin.com/in/pre",
        email="pre@acme.com",
        company_size="11-20",
        employee_count=15,
        compatibility_score=80,
    )
    assert lead_passes_icp_import_gate(equiv, camp)
    assert not lead_passes_icp_import_gate(bad, camp)


def test_standalone_search_does_not_call_real_providers(monkeypatch):
    campaign = SimpleNamespace(
        id=1,
        target_role="CEO",
        target_country="Argentina",
        target_industry=None,
        target_company_size=None,
        outreach_mode="b2b",
        require_whatsapp=False,
        product_id=None,
    )
    monkeypatch.setattr(
        "app.services.lead_sourcing.role_person_search.resolve_canonical_locations",
        lambda *a, **k: ["Argentina"],
    )
    monkeypatch.setattr(
        "app.services.lead_sourcing.role_person_search._search_person_raw",
        lambda **k: ([_hit("ceo1", "CEO")], None, None, 200, ""),
    )
    monkeypatch.setattr(
        "app.services.lead_sourcing.role_person_search.enrich_person_by_id",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("no enrich Prospeo real")),
    )
    leads, diag = search_role_first_people(campaign, limit=1, max_enrich=0)
    assert len(leads) == 1
    assert leads[0].role_match_tier == "exact"
    assert diag["kept"] == 1
    assert diag.get("enriched", 0) == 0
