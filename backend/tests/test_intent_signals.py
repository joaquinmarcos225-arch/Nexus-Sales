from datetime import UTC, datetime
from types import SimpleNamespace

from app.services import intent_signals as isg

NOW = datetime(2026, 10, 5, tzinfo=UTC)

PROSPEO_COMPANY = {
    "name": "Acme Logística",
    "employee_count": 40,
    "job_postings": {
        "active_count": 3,
        "active_titles": ["Vendedor B2B", "Ejecutivo de cuentas", "Operario de depósito"],
    },
    "funding": {"latest_funding_date": "2026-05-01T00:00:00", "latest_funding_stage": "Series A"},
}


def _campaign(role="Gerente comercial", product="Plataforma de prospección de ventas"):
    return SimpleNamespace(
        target_role=role,
        product=SimpleNamespace(name="Nexus", description=product, value_proposition=""),
    )


def test_raw_from_company_keeps_only_useful_bits():
    raw = isg.raw_from_company(PROSPEO_COMPANY)
    assert raw["job_count"] == 3 and raw["funding_date"] == "2026-05-01"
    assert isg.raw_from_company({"name": "X"}) is None
    assert isg.raw_from_company(None) is None


def test_campaign_areas_role_first_and_short_words_whole():
    assert isg.campaign_areas(target_role="Gerente comercial", product_text="operaciones de logística") == ["ventas"]
    assert isg.campaign_areas(target_role="", product_text="software contable y facturación") == ["finanzas"]
    assert "operaciones" not in isg.campaign_areas(target_role="", product_text="cooperativa agrícola")


def test_hiring_in_area_is_high_and_lists_matching_titles():
    data = isg.build_signals(isg.raw_from_company(PROSPEO_COMPANY), campaign=_campaign(), now=NOW)
    assert data["level"] == isg.LEVEL_HIGH
    assert data["hiring_area"] == "ventas"
    assert data["hiring_titles"] == ["Vendedor B2B", "Ejecutivo de cuentas"]
    assert data["mention"] == {"status": isg.MENTION_PENDING}
    assert any(i.startswith("Contratando en ventas (2 búsquedas") for i in data["items"])
    assert any("Levantó inversión (Series A) hace 5 meses" == i for i in data["items"])


def test_hiring_outside_area_is_not_mentioned():
    company = {**PROSPEO_COMPANY, "funding": {}, "job_postings": {"active_count": 1, "active_titles": ["Operario"]}}
    data = isg.build_signals(isg.raw_from_company(company), campaign=_campaign(), now=NOW)
    assert data["level"] == isg.LEVEL_NONE and "mention" not in data


def test_growth_is_medium_and_old_funding_not_high():
    company = {
        "employee_count": 20,
        "job_postings": {"active_count": 6, "active_titles": ["Operario"] * 6},
        "funding": {"latest_funding_date": "2024-01-01T00:00:00", "latest_funding_stage": "Seed"},
    }
    data = isg.build_signals(isg.raw_from_company(company), campaign=_campaign(), now=NOW)
    assert data["level"] == isg.LEVEL_MEDIUM
    assert not any("inversión" in i for i in data["items"])


def test_hit_confirms_hiring_requires_job_site_company_and_area():
    kw = {"company_name": "Acme Logística", "company_domain": "acme.com", "area": "ventas"}
    ok = ("https://www.linkedin.com/jobs/view/123", "Vendedor B2B - Acme Logística", "Buenos Aires")
    assert isg.hit_confirms_hiring(ok, **kw)
    assert isg.hit_confirms_hiring(("https://acme.com/trabaja/vendedor-b2b", "Sumate a Acme Logística", ""), **kw)
    generic = ("https://www.glassdoor.com.ar/Empleo/acme-empleos.htm", "Empleos de Acme Logística", "vendedor y más")
    assert not isg.hit_confirms_hiring(generic, **kw)
    listing = ("https://mx.indeed.com/Empleos-de-Ejecutivo-de-cuentas", "Ejecutivo de cuentas", "Acme Logística")
    assert not isg.hit_confirms_hiring(listing, **kw)
    single = ("https://mx.indeed.com/viewjob?jk=1", "Ejecutivo de cuentas - Acme Logística", "")
    assert isg.hit_confirms_hiring(single, **kw)
    stale = ("https://mx.indeed.com/q-acme-vendedor.html", "Vendedor - Acme Logística", "29 de julio, 2025")
    assert not isg.hit_confirms_hiring(stale, **kw)
    assert not isg.hit_confirms_hiring(("https://diario.com/nota", "Acme Logística vendedor", ""), **kw)
    assert not isg.hit_confirms_hiring(("https://www.linkedin.com/jobs/view/1", "Vendedor - Otra SA", ""), **kw)
    closed = ("https://www.linkedin.com/jobs/view/9", "Vendedor - Acme Logística", "No longer accepting applications")
    assert not isg.hit_confirms_hiring(closed, **kw)


def _prospect():
    p = SimpleNamespace(intent_signals=None, company_website="https://acme.com")
    isg.save(p, isg.build_signals(isg.raw_from_company(PROSPEO_COMPANY), campaign=_campaign(), now=NOW))
    return p


def test_mention_added_only_when_verified(monkeypatch):
    calls = []

    def fake_verify(**kw):
        calls.append(kw)
        return True, "https://www.linkedin.com/jobs/view/123"

    monkeypatch.setattr(isg, "verify_hiring", fake_verify)
    p = _prospect()
    body = "Hola Ana,\n\nTe escribo porque ayudamos a equipos comerciales.\n\nSaludos"
    out = isg.apply_hiring_mention(p, body, company_name="Acme Logística")
    assert out.startswith("Hola Ana,\n\nPor lo que vi, están sumando gente al equipo comercial")
    assert "Te escribo porque" in out
    data = isg.load(p)
    assert data["mention"]["status"] == isg.MENTION_VERIFIED and data["mention"]["used"] is True
    isg.apply_hiring_mention(p, body, company_name="Acme Logística")
    assert len(calls) == 1


def test_no_mention_when_not_verified(monkeypatch):
    monkeypatch.setattr(isg, "verify_hiring", lambda **kw: (False, None))
    p = _prospect()
    body = "Hola Ana,\n\nTe escribo porque..."
    assert isg.apply_hiring_mention(p, body, company_name="Acme Logística") == body
    assert isg.load(p)["mention"]["status"] == isg.MENTION_UNVERIFIED


def test_level_rank_orders_high_first():
    high = _prospect()
    none = SimpleNamespace(intent_signals=None)
    assert sorted([none, high], key=isg.level_rank)[0] is high
