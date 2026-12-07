"""Campañas usan las mismas reglas de cargo que el buscador."""

from types import SimpleNamespace

import pytest

from app.services.lead_sourcing.icp_import_gate import role_match_passes
from app.services.lead_sourcing.role_alignment import prospeo_role_title_includes
from app.services.lead_sourcing.role_person_search import build_role_first_filter_variants


def test_titles_sent_as_typed_without_aliases():
    assert prospeo_role_title_includes("Gerente de Ventas, CEO") == ["Gerente de Ventas", "CEO"]


@pytest.mark.parametrize(
    ("campaign_role", "prospect_role", "ok"),
    [
        ("Gerente de Ventas", "Gerente de Ventas LatAm", True),
        ("Gerente de Ventas", "Subgerente de Ventas", False),
        ("Gerente de Ventas", "Asistente del Gerente de Ventas", False),
        ("Gerente de Ventas", "Director Comercial", False),
        ("CEO", "Owner", False),
        ("CEO", "CEO & Founder", True),
        ("CEO, Gerente General", "Gerente General", True),
        (None, "Cualquier cargo", True),
    ],
)
def test_campaign_role_is_strict_like_explorar(campaign_role, prospect_role, ok):
    assert role_match_passes(campaign_role, prospect_role) is ok


def test_role_first_without_industry_does_not_filter_industry(monkeypatch):
    monkeypatch.setattr(
        "app.services.lead_sourcing.role_person_search.resolve_canonical_locations",
        lambda *a, **k: ["Argentina"],
    )
    campaign = SimpleNamespace(target_role="CEO", target_country="Argentina", target_industry=None)
    variants, meta = build_role_first_filter_variants(campaign)
    assert meta["industry_keywords"] == []
    assert all("company_industry" not in f for _, f in variants)
    assert all(f["person_job_title"]["include"] == ["CEO"] for _, f in variants)


@pytest.mark.parametrize(
    "country,locations,ok",
    [
        ("Argentina", ["Buenos Aires, Argentina"], True),
        ("Uruguay", ["Buenos Aires, Argentina"], False),
        ("Philippines", ["Argentina", "Mexico"], False),
        ("Mexico", ["Argentina", "Mexico"], True),
        ("United States", ["North America"], True),
        ("United States", ["Miami, Florida"], True),
        (None, ["Argentina"], True),
        ("Venezuela", ["Mendoza, Venezuela, Bolivarian Republic of"], True),
        ("Mexico", ["Valencia, New Mexico"], True),
    ],
)
def test_country_allowed(country, locations, ok):
    from app.services.lead_sourcing.location_check import country_allowed

    assert country_allowed(country, locations) is ok


def test_country_allowed_expands_latam_and_rejects_brazil():
    from app.services.lead_sourcing.location_check import country_allowed

    minus = ["LATAM (sin Brasil)"]
    assert country_allowed("Brazil", minus) is False
    assert country_allowed("Brasil", minus) is False
    assert country_allowed("Argentina", minus) is True
    assert country_allowed(None, minus) is True
    assert country_allowed("Brazil", ["LATAM"]) is False
    assert country_allowed("Brazil", ["LATAM + Brasil"]) is True
    assert country_allowed("Brazil", ["Brasil"]) is True


def test_resolver_keeps_only_the_best_suggestion_country(monkeypatch):
    from app.services.lead_sourcing import b2c_person_search as b2c

    fake = {
        "C\u00f3rdoba": ["C\u00f3rdoba, Argentina", "C\u00f3rdoba, Spain"],
        "Medell\u00edn": ["Medellin, Colombia", "Medell\u00edn, Colombia"],
        "Buenos Aires, Argentina": ["Buenos Aires, Argentina"],
    }
    monkeypatch.setattr(b2c, "suggest_locations", lambda q, limit=8: fake.get(q, [])[:limit])
    assert b2c.resolve_canonical_locations("C\u00f3rdoba") == ["C\u00f3rdoba, Argentina"]
    assert b2c.resolve_canonical_locations("Medell\u00edn") == ["Medellin, Colombia", "Medell\u00edn, Colombia"]
    assert b2c.resolve_canonical_locations("CABA") == ["Buenos Aires, Argentina"]
    assert b2c.resolve_canonical_locations("Capital Federal") == ["Buenos Aires, Argentina"]


def _campaign_ns(**kw):
    base = dict(id=1, target_role="CEO", target_country="Argentina", target_industry=None, target_company_size=None)
    base.update(kw)
    return SimpleNamespace(**base)


def _person(**kw):
    p = {
        "person_id": "p1",
        "first_name": "Ana",
        "last_name": "Paz",
        "full_name": "Ana Paz",
        "current_job_title": "CEO",
        "linkedin_url": "https://www.linkedin.com/in/ana-paz",
        "location": {"country": "Argentina"},
        "_search_company": {"name": "Acme", "domain": "acme.com", "industry": "Software Development",
                            "employee_range": "11-20", "employee_count": 15},
    }
    p.update(kw)
    return p


def test_campaign_rejects_person_from_other_country(monkeypatch):
    from app.services.lead_sourcing import role_person_search as rps

    monkeypatch.setattr(rps, "resolve_canonical_locations", lambda *a, **k: ["Argentina"])
    camp = _campaign_ns()
    assert rps.person_dict_to_role_lead(_person(), campaign=camp, idx=0) is not None
    assert rps.person_dict_to_role_lead(_person(location={"country": "Philippines"}), campaign=camp, idx=0) is None


def test_role_lead_keeps_person_location_country_and_passes_import_gate(monkeypatch):
    from app.services.lead_sourcing import role_person_search as rps
    from app.services.lead_sourcing.icp_import_gate import lead_passes_icp_import_gate

    monkeypatch.setattr(rps, "resolve_canonical_locations", lambda *a, **k: ["Argentina", "Mexico"])
    camp = _campaign_ns(target_role="Director Comercial", target_country="LATAM (sin Brasil)")
    person = _person(current_job_title="Director Comercial", location={"country": "Mexico"})
    lead = rps.person_dict_to_role_lead(person, campaign=camp, idx=0)
    assert lead is not None and lead.country == "Mexico"
    assert lead_passes_icp_import_gate(lead, camp)


def test_campaign_uses_search_company_for_name_and_size_not_industry(monkeypatch):
    from app.services.lead_sourcing import role_person_search as rps

    monkeypatch.setattr(rps, "resolve_canonical_locations", lambda *a, **k: ["Argentina"])
    lead = rps.person_dict_to_role_lead(_person(), campaign=_campaign_ns(target_industry="SaaS"), idx=0)
    assert lead is not None and lead.company_name == "Acme"
    assert lead.industry == "Software Development"
    assert lead.company_size == "11-20"
    assert lead.employee_count == 15
    assert lead.compatibility_score >= 70
    big = _person(_search_company={"name": "Big", "employee_range": "5001-10000", "employee_count": 8000})
    assert rps.person_dict_to_role_lead(big, campaign=_campaign_ns(target_company_size="11-50"), idx=0) is None


def test_normalize_search_row_keeps_company_apart():
    from app.services.lead_sourcing.providers.prospeo_mvp import _normalize_search_row

    out = _normalize_search_row({"person": {"person_id": "x", "full_name": "A"}, "company": {"name": "Acme"}})
    assert out["_search_company"] == {"name": "Acme"}
    assert "company" not in out
