import pytest

from app.services.prospect_in_use import (
    InUseIndex,
    InUseInfo,
    blocking_message,
    company_domain_key,
    company_name_key,
    email_company_domain,
)


@pytest.mark.parametrize(
    "a,b",
    [
        ("Acme S.A.", "ACME"),
        ("Mercado Libre S.R.L.", "mercado libre"),
        ("Grupo Ñandú SAS", "Grupo Nandu"),
        ("Acme Inc.", "Acme"),
    ],
)
def test_same_company_names_match(a, b):
    assert company_name_key(a) == company_name_key(b)


@pytest.mark.parametrize("name", ["", "—", "Independiente", "Freelance", "Self-employed", "Confidencial", "AB"])
def test_generic_company_names_never_block(name):
    assert company_name_key(name) is None


def test_free_mail_is_not_a_company():
    assert email_company_domain("ana@gmail.com") is None
    assert email_company_domain("ana@acme.com.ar") == "acme.com.ar"
    assert company_domain_key("https://www.acme.com/contacto") == "acme.com"
    assert company_domain_key("linkedin.com") is None


def _index_with_acme() -> InUseIndex:
    info = InUseInfo(prospect_id=1, campaign_id=2, campaign_name="Q4", seller_name="Joaquín", company_name="Acme")
    idx = InUseIndex()
    idx.domains["acme.com"] = info
    idx.company_names[company_name_key("Acme")] = info
    idx.person_ids["p1"] = info
    return idx


def test_blocking_reasons():
    idx = _index_with_acme()
    assert idx.blocking({"person_id": "p1"})["reason"] == "person"
    assert idx.blocking({"person_id": "p2", "company_name": "ACME S.A."})["reason"] == "company"
    assert idx.blocking({"person_id": "p3", "email": "leo@acme.com", "company_name": "Otro nombre"})["reason"] == "company"
    assert idx.blocking({"person_id": "p4", "company_name": "Globex"}) is None


def test_blocking_messages_are_clear():
    idx = _index_with_acme()
    msg = blocking_message(idx.blocking({"person_id": "p2", "company_name": "Acme"}))
    assert "otra persona de Acme" in msg and "«Q4»" in msg and "Joaquín" in msg
    assert "pidió que no la contacten" in blocking_message({"reason": "opt_out"})
