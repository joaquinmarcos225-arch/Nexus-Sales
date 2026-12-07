"""Copy LinkedIn: no repetir empresa del prospecto ni el producto."""

from unittest.mock import MagicMock

from app.models.prospect import Prospect
from app.services import linkedin_assisted_service as las
from app.services.cold_message_bank import render_cold_bank_touch
from app.services.linkedin_copy_quality import (
    company_aliases,
    linkedin_copy_is_repetitive,
    mention_count,
    polish_linkedin_outbound,
)
from app.services.outreach_display_names import company_label_for_outreach, prospect_role_for_outreach

ANDRES_LI = """Hola Andrés, ¿cómo estás?

Te contacto desde CostGuard. Soy Joaquín. Vi ISS - Intelligent Security Systems y me pareció oportuno escribirte por tu lugar como Regional Sales Manager Intelligent Security Systems ISS.

Te había escrito por mail sobre Nexus Sales.

Nosotros ofrecemos Nexus Sales para que incrementen más reuniones comerciales. Centralizamos la prospección y el contacto multicanal automatizado con una IA entrenada para vender el producto o servicio del cliente.

¿Podemos coordinar 10 o 15 minutos?"""

CAMP = {"id": 1, "sender_name": "Joaquín", "brand_name": "CostGuard", "outreach_mode": "b2b"}
PROD = {
    "name": "Nexus Sales",
    "value_proposition": (
        "Incrementamos reuniones comerciales centralizando la prospección "
        "y contacto multicanal con IA entrenada en el producto del cliente."
    ),
    "description": "Automatiza la búsqueda y el contacto por Mail, WhatsApp y LinkedIn.",
}
ANDRES = {
    "name": "Andrés",
    "company_name": "ISS - Intelligent Security Systems",
    "role": "Regional Sales Manager Intelligent Security Systems ISS",
    "email": "andres@iss-security.com",
    "source_provider": "prospeo",
}


def test_company_label_drops_acronym_plus_full_name():
    assert (
        company_label_for_outreach("ISS - Intelligent Security Systems")
        == "Intelligent Security Systems"
    )
    assert (
        company_label_for_outreach("Intelligent Security Systems ISS")
        == "Intelligent Security Systems"
    )
    assert company_label_for_outreach("Acme SA") == "Acme SA"


def test_pasted_andres_message_is_flagged_repetitive():
    assert linkedin_copy_is_repetitive(
        ANDRES_LI,
        company="ISS - Intelligent Security Systems",
        product="Nexus Sales",
    )
    assert ANDRES_LI.lower().count("nexus sales") == 2
    assert mention_count(ANDRES_LI, company_aliases("ISS - Intelligent Security Systems")) >= 2


def test_polish_drops_product_from_retomo():
    out = polish_linkedin_outbound(
        ANDRES_LI,
        company="ISS - Intelligent Security Systems",
        product="Nexus Sales",
    )
    assert out.lower().count("nexus sales") == 1
    assert "sobre Nexus Sales" not in out
    assert "ISS - Intelligent" not in out


def test_linkedin_bank_does_not_repeat_company_or_product():
    prior = [{"channel": "email", "body": "Hola Andrés, te escribí por mail sobre Nexus Sales."}]
    for pid in range(1, 16):
        body = render_cold_bank_touch(
            channel="linkedin",
            prospect={**ANDRES, "id": pid},
            campaign=CAMP,
            product=PROD,
            prior_touches=prior,
            first_touch=True,
            step_day=4,
        ).body
        low = body.lower()
        assert low.count("nexus sales") == 1, body
        assert "iss - intelligent" not in low
        assert "regional sales manager intelligent" not in low
        assert "me pareció oportuno" not in low
        assert "te contacto desde" not in low
        assert mention_count(body, company_aliases(ANDRES["company_name"])) == 1
        assert "gerente comercial" in low
        assert "intelligent security systems" in low
        assert not linkedin_copy_is_repetitive(
            body,
            company=ANDRES["company_name"],
            product="Nexus Sales",
        )


def test_crm_floor_andres_iss_is_clean():
    campaign = MagicMock()
    campaign.id = 1
    campaign.sender_name = "Joaquín"
    campaign.seller = None
    campaign.company = MagicMock()
    campaign.company.name = "CostGuard"
    product = MagicMock()
    product.name = "Nexus Sales"
    product.description = PROD["description"]
    product.value_proposition = PROD["value_proposition"]
    campaign.product = product

    p = Prospect(
        id=77,
        company_id=1,
        campaign_id=1,
        name="Andrés Pérez",
        company_name="ISS - Intelligent Security Systems",
        role="Regional Sales Manager Intelligent Security Systems ISS",
        email="andres@iss-security.com",
        source_provider="prospeo",
        status="imported",
    )
    draft = las._crm_only_linkedin_draft(p, campaign)
    low = draft.lower()
    assert low.count("nexus sales") == 1
    assert "iss - intelligent" not in low
    assert "me pareció oportuno" not in low
    assert "te contacto desde" not in low
    assert mention_count(draft, company_aliases(p.company_name)) == 1
    assert not las._is_stale_linkedin_crm_floor(draft)
    assert not las._is_interim_linkedin_draft(draft, p)
    assert las._is_interim_linkedin_draft(ANDRES_LI, p)


def test_role_strips_company_headline():
    assert (
        prospect_role_for_outreach(
            "Regional Sales Manager Intelligent Security Systems ISS",
            "Andrés",
            company_name="ISS - Intelligent Security Systems",
        )
        == "Gerente comercial regional"
    )
