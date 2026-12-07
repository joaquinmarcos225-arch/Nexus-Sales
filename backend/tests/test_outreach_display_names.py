"""Nombres reales en copy — sin Test/Demo/roles."""

from app.services.openai_fallback import _build_day1_sections, _first_name, _sender_label
from app.services.outreach_display_names import (
    outreach_company_display,
    prospect_greeting_name,
    sender_first_name,
)


def test_outreach_company_strips_demo_noise():
    assert outreach_company_display("CostGuard Demo Client") == "CostGuard"
    assert outreach_company_display("Acme SA") == "Acme SA"
    assert outreach_company_display("Demo Test") == ""


def test_company_name_from_corporate_email():
    from app.services.outreach_display_names import company_name_from_domain, resolve_prospect_company_name

    assert company_name_from_domain("juan@acme.com.ar") == "Acme"
    assert company_name_from_domain("https://www.mercado-libre.com") == "Mercado Libre"
    assert company_name_from_domain("ana@gmail.com") == ""
    assert resolve_prospect_company_name(company_name="-", email="lucia@patagonia.com.ar") == "Patagonia"
    assert resolve_prospect_company_name(company_name="Empresa", email="x@globant.com") == "Globant"


def test_prospect_company_rejects_generic_empresa():
    from app.services.outreach_display_names import prospect_company_display, scrub_generic_empresa_in_copy

    assert prospect_company_display("Empresa") == ""
    assert prospect_company_display("Acme SA") == "Acme SA"
    text = "Soy Joaquín de CostGuard.\n\nTe escribo por tu rol en Empresa."
    out = scrub_generic_empresa_in_copy(text, prospect_company="Empresa", brand="CostGuard")
    assert "en Empresa" not in out
    assert "CostGuard" in out or "tu equipo" in out
    filled = scrub_generic_empresa_in_copy(
        "Vi que en [Empresa] están creciendo.", prospect_company="Acme SA"
    )
    assert "Acme SA" in filled
    assert "[Empresa]" not in filled


def test_feminize_role_for_women():
    from app.services.outreach_display_names import prospect_role_for_outreach

    assert prospect_role_for_outreach("Director Comercial", "Vanessa López") == "Directora Comercial"
    assert prospect_role_for_outreach("Director Comercial", "Juan Pérez") == "Director Comercial"
    assert prospect_role_for_outreach("Vendedor", "María Gómez") == "Vendedora"
    assert (
        prospect_role_for_outreach(
            "Commercial & Business Development Director | FMCG",
            "Vanessa López",
        )
        == "Directora de desarrollo de negocios"
    )
    assert prospect_role_for_outreach("Gerente comercial", "Jessica") == "Gerente comercial"
    assert "gerenta" not in prospect_role_for_outreach("Gerente comercial", "Jessica").lower()


def test_junior_roles_are_omitted_from_outreach():
    from app.services.outreach_display_names import prospect_role_for_outreach

    assert prospect_role_for_outreach("Pasante de marketing", "Ana") == ""
    assert prospect_role_for_outreach("Intern", "Ana") == ""
    assert prospect_role_for_outreach("Marketing Intern", "Ana") == ""
    assert prospect_role_for_outreach("CEO", "Ana") == "CEO"
    assert prospect_role_for_outreach("Gerente comercial", "Ana") == "Gerente comercial"
    assert prospect_role_for_outreach("Student Success Manager", "Ana") == "Student Success Manager"


def test_company_named_whenever_we_have_it():
    from app.services.outreach_display_names import prospect_company_for_outreach

    assert (
        prospect_company_for_outreach(
            company_name="Destileria16",
            email="vanessa@gmail.com",
            source_provider="prospeo",
        )
        == "Destileria16"
    )
    assert prospect_company_for_outreach(company_name="", source_provider="prospeo") == ""
    # Manual: confiar en lo que cargó el SDR
    assert (
        prospect_company_for_outreach(
            company_name="Acme SA",
            source_provider="manual",
        )
        == "Acme SA"
    )
    # Mail corporativo que coincide → ok nombrar
    assert (
        prospect_company_for_outreach(
            company_name="Globant",
            email="ana@globant.com",
            source_provider="prospeo",
        )
        == "Globant"
    )


def test_greet_with_first_name_not_surname_or_number():
    # Nombre de pila = primer token. «Test 2» no debe saludar «Hola 2».
    assert prospect_greeting_name("Test 2") == "Test"
    assert prospect_greeting_name("María López") == "María"
    assert prospect_greeting_name("Test Mail Nexus") == "Test"
    assert prospect_greeting_name({"name": "Test"}) == ""
    assert prospect_greeting_name("2") == ""
    assert _first_name({"name": "Joaquín Marcos"}) == "Joaquín"
    assert _first_name({"name": "Test 2"}) == "Test"


def test_sender_skips_director_test():
    class U:
        first_name = "Director"
        name = "Director Test"

    assert sender_first_name(user=U(), campaign_sender="Director Test", fallback="Ana") == "Ana"
    assert _sender_label({"sender_name": "Director Test"}) == "Ana"
    assert _sender_label({"sender_name": "Joaquín"}) == "Joaquín"


def test_day1_greeting_uses_real_names():
    sections = _build_day1_sections(
        prospect={"name": "María López", "company_name": "Acme SA"},
        campaign={
            "sender_name": "Joaquín",
            "brand_name": "CostGuard",
            "name": "Outband LATAM Q2",
        },
        product={
            "name": "Plataforma Nexus",
            "value_proposition": (
                "Automatiza entre un 60% y un 90% de las tareas manuales de prospección outbound."
            ),
        },
    )
    assert sections["greeting"] == "Hola María, ¿cómo estás?"
    body = sections["_bank_body"]
    assert "Joaquín" in body
    assert "CostGuard" in body
    assert "Test" not in sections["greeting"]
    assert "Director" not in body
    assert "Test" not in body
    assert "Demo" not in body


def test_day1_uses_first_name_even_if_test_prefix():
    sections = _build_day1_sections(
        prospect={"name": "Test Mail Nexus", "company_name": "Acme"},
        campaign={"sender_name": "Joaquín", "brand_name": "CostGuard", "name": "X"},
        product={"name": "Nexus", "value_proposition": "Automatiza prospección outbound."},
    )
    assert sections["greeting"] == "Hola Test, ¿cómo estás?"
