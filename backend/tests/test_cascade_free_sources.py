"""Cascada: sitio de la empresa y b?squeda web antes de Prospeo (sin deducir mails)."""

from types import SimpleNamespace

from app.models.prospect import Prospect
from app.services import manual_prospect_channel_enrichment as mpce
from app.services.lead_sourcing import company_site_contacts as site
from app.services.whatsapp_phone_validation import sanitize_whatsapp_mobile

# El conftest apaga estos pasos (abren la red); ac? se prueban las funciones reales.
REAL_FIND_ON_SITE = site.find_contacts_on_company_site
REAL_BRAVE_PHONE = mpce._try_brave_phone

HTML = """
<html><body>
<a href="mailto:info@acme.com">info@acme.com</a>
<div class="team"><h3>Ana Paz</h3><p>CEO</p>
<a href="https://wa.me/5491161558852">WhatsApp</a>
<a href="mailto:ana.paz@acme.com">Escribile</a></div>
<footer><a href="https://wa.me/5491199990000">Ventas</a></footer>
</body></html>
"""


def _extract(html, name="Ana Paz"):
    return site.extract_person_contacts(
        html,
        person_name=name,
        email_matches=mpce._email_matches_person,
        mobile_sanitizer=sanitize_whatsapp_mobile,
    )


def test_site_takes_personal_email_and_whatsapp_next_to_the_name():
    got = _extract(HTML)
    assert got == {"email": "ana.paz@acme.com", "phone": "5491161558852"}


def test_site_ignores_generic_email_and_numbers_far_from_the_name():
    html = "<p>Ana Paz</p>" + ("x" * 2000) + '<a href="https://wa.me/5491199990000">x</a> info@acme.com'
    assert _extract(html) == {}
    assert _extract(HTML, name="Leo Gil") == {}


def test_site_walks_contact_pages_until_found():
    pages = {"https://www.acme.com": "<p>home</p>", "https://www.acme.com/contacto": HTML}
    seen = []

    def fetcher(url):
        seen.append(url)
        if url not in pages:
            raise RuntimeError("404")
        return pages[url]

    got = REAL_FIND_ON_SITE("www.acme.com", person_name="Ana Paz", want={"email", "phone"}, fetcher=fetcher)
    assert got == {"email": "ana.paz@acme.com", "phone": "5491161558852"}
    assert seen == ["https://www.acme.com", "https://www.acme.com/contacto"]


def _prospect(**kw):
    base = dict(id=1, company_id=1, campaign_id=1, name="Ana Paz", company_name="Acme", status="imported",
                compatibility_score=80, interest_probability=50, company_website="https://acme.com",
                source_provider="prospeo", email="ana@acme.com")
    base.update(kw)
    return Prospect(**base)


def test_free_sources_fill_phone_before_prospeo(monkeypatch):
    monkeypatch.setattr(
        "app.services.lead_sourcing.company_site_contacts.find_contacts_on_company_site",
        lambda *a, **k: {"phone": "5491161558852"},
    )
    called = []
    monkeypatch.setattr(mpce, "_try_prospeo_enrich", lambda *a, **k: called.append(1) or {})
    p = _prospect()
    out = mpce.enrich_missing_channels(None, p, needed_channels={"phone"}, allow_mobile=True, force_mobile=True)
    assert out["from_free_sources"] == {"phone": "5491161558852"}
    assert called == []
    assert p.whatsapp == "5491161558852" and p.phone_source == "website"
    assert p.mobile_verification == "unverified"
    assert p.email_verification == "verified"


def test_brave_phone_used_when_site_has_nothing(monkeypatch):
    monkeypatch.setattr(mpce, "_try_brave_phone", lambda p: {"phone": "5491161558852", "source": "brave"})
    monkeypatch.setattr(mpce, "_try_prospeo_enrich", lambda *a, **k: {})
    p = _prospect()
    mpce.enrich_missing_channels(None, p, needed_channels={"phone"}, allow_mobile=True, force_mobile=True)
    assert p.phone_source == "brave"


def test_prospeo_still_runs_when_free_sources_find_nothing(monkeypatch):
    called = []

    def fake_prospeo(prospect, missing, **kw):
        called.append(set(missing))
        prospect.whatsapp = "5491161558852"
        missing.discard("phone")
        return {"phone": "5491161558852"}

    monkeypatch.setattr(mpce, "_try_prospeo_enrich", fake_prospeo)
    p = _prospect()
    mpce.enrich_missing_channels(None, p, needed_channels={"phone"}, allow_mobile=True, force_mobile=True)
    assert called and p.whatsapp == "5491161558852"


def test_brave_phone_requires_name_in_the_same_result(monkeypatch):
    hits = [
        ("https://x.com/a", "Otra persona", "Celular +54 9 11 6155-8852"),
        ("https://x.com/b", "Ana Paz - Acme", "Contacto: +54 9 11 6155-8853"),
    ]
    monkeypatch.setattr("app.services.lead_sourcing.providers.web_search_backends.search_web", lambda *a, **k: hits)
    got = REAL_BRAVE_PHONE(SimpleNamespace(id=1, name="Ana Paz", company_name="Acme"))
    assert got["phone"].replace(" ", "").replace("-", "").endswith("1161558853")
