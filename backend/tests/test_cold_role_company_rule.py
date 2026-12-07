"""Regla: el primer mensaje nombra nombre, rol y empresa del prospecto cuando los tenemos."""

import re

import pytest

from app.models.prospect import Prospect
from app.services.cold_message_bank import render_cold_bank_touch
from app.services.multichannel_sequence import _prospect_payload

CAMPAIGN = {"id": 1, "sender_name": "Joaquin", "brand_name": "CostGuard", "outreach_mode": "b2b"}
PRODUCT = {
    "name": "Nexus Sales",
    "value_proposition": "Centralizamos la prospección multicanal con IA para conseguir más reuniones",
}


def _render(channel, prospect):
    return render_cold_bank_touch(channel=channel, prospect=prospect, campaign=CAMPAIGN, product=PRODUCT, first_touch=True)


@pytest.mark.parametrize("channel", ["email", "linkedin", "whatsapp"])
def test_manual_prospect_always_named_with_role_and_company(channel):
    for pid in range(1, 80):
        p = {"id": pid, "name": "Joaquin Ray", "company_name": "Prueba", "role": "CEO",
             "email": "joaquin@gmail.com", "source_provider": "manual"}
        body = _render(channel, p).body
        assert "Joaquin" in body
        assert "Prueba" in body, body
        assert "CEO" in body, body
        assert "tu equipo" not in body.lower(), body
        assert ".Te" not in body, body


@pytest.mark.parametrize("channel", ["email", "linkedin", "whatsapp"])
def test_never_two_te_escribo_in_a_row(channel):
    for pid in range(1, 80):
        for company in ("Costguard", "Prueba"):
            p = {"id": pid, "name": "Joaquin Ray", "company_name": company, "role": "CEO",
                 "email": "joaquin@gmail.com", "source_provider": "manual"}
            body = _render(channel, p).body
            assert body.lower().count("te escribo") <= 1, body
            assert "CEO" in body and company in body, body


def test_guard_merges_company_only_sentence():
    from app.services.cold_message_bank import _ensure_role_and_company

    body = (
        "Hola Joaquin, ¿cómo estás?\n\nSoy Joaquin de CostGuard. Te escribo pensando en Costguard.\n\n"
        "Con Nexus Sales incrementamos reuniones."
    )
    out = _ensure_role_and_company(body, slots={"empresa": "Costguard", "rol": "CEO", "marca": "CostGuard"})
    assert "Vi que sos CEO de Costguard" in out


def test_ai_style_first_email_injects_role_when_sparse_crm():
    """Path IA: si el modelo omite el rol y lo tenemos, el guard lo inserta."""
    from app.services.cold_message_bank import _ensure_role_and_company

    body = (
        "Hola Eduardo,\n\n"
        "¿Cómo estás?\n\n"
        "Soy Joaquin (CostGuard). Con Nexus Sales incrementamos reuniones "
        "comerciales mediante prospección centralizada y IA entrenada en el "
        "producto del cliente.\n\n"
        "¿Tiene sentido una reunión breve para ver si aplica a Revista Prescribe?\n\n"
        "Saludos, Joaquin"
    )
    out = _ensure_role_and_company(
        body,
        slots={"empresa": "Revista Prescribe", "rol": "Director", "marca": "CostGuard"},
    )
    assert "Vi que sos Director de Revista Prescribe" in out
    assert "Director" in out
    # El rol no queda solo en el CTA: va en el cuerpo tras la presentación.
    assert re.search(
        r"Soy Joaquin \(CostGuard\)\.\s*Vi que sos Director de Revista Prescribe",
        out,
    )


@pytest.mark.parametrize("channel", ["email", "linkedin", "whatsapp"])
def test_verified_company_and_role_always_named(channel):
    for pid in range(1, 80):
        p = {"id": pid, "name": "Ana Lopez", "company_name": "Acme Logística", "role": "Gerente Comercial",
             "email": "ana@acmelogistica.com", "source_provider": "prospeo"}
        body = _render(channel, p).body
        assert "Acme Logística" in body, body
        assert "Comercial" in body, body
        assert ".Te" not in body, body


def test_junior_role_omitted_but_company_kept():
    body = _render(
        "email",
        {
            "id": 4,
            "name": "Ana",
            "company_name": "Humand",
            "role": "Pasante de marketing",
            "email": "ana@humand.co",
            "source_provider": "prospeo",
        },
    ).body
    low = body.lower()
    assert "humand" in low, body
    assert "pasante" not in low, body
    assert "intern" not in low, body
    intern = _render(
        "email",
        {
            "id": 5,
            "name": "Ana",
            "company_name": "Humand",
            "role": "Intern",
            "email": "ana@humand.co",
            "source_provider": "prospeo",
        },
    ).body
    assert "Humand" in intern
    assert "Intern" not in intern
    assert "pasante" not in intern.lower()


def test_role_only_when_company_unknown():
    for pid in range(1, 40):
        body = _render("email", {"id": pid, "name": "Ana", "role": "CEO"}).body
        assert "CEO" in body, body
        assert ".Te" not in body, body


def test_sequence_payload_carries_data_to_verify_company():
    p = Prospect(name="Ana", company_name="Acme", role="CEO", email="ana@acme.com",
                 company_website="https://acme.com", source_provider="manual")
    data = _prospect_payload(p)
    assert data["email"] == "ana@acme.com"
    assert data["company_website"] == "https://acme.com"
    assert data["source_provider"] == "manual"
