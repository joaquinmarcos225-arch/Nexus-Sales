"""Tests — Mi estilo (perfil SDR)."""

import json

from app.schemas.user_outreach_style import UserOutreachStyleUpdate, _normalize_examples
from app.services.user_outreach_style import (
    build_style_prompt_block,
    extract_question_cta,
    examples_for_channel,
)
from app.models.user_outreach_style import UserOutreachStyle
from app.models.user import User


def test_normalize_examples_caps_at_ten():
    many = [f"Ejemplo {i}" for i in range(15)]
    assert len(_normalize_examples(many)) == 10


def test_style_prompt_block_includes_country_and_examples():
    user = User(id=1, first_name="Joaquín", name="Joaquín Pérez", email="j@test.com")
    style = UserOutreachStyle(
        user_id=1,
        country="Argentina",
        examples_linkedin='["Hola Ana,\\nSoy Joaquín de CostGuard."]',
        examples_email="[]",
        examples_whatsapp="[]",
    )
    block = build_style_prompt_block(user=user, style=style, channel="linkedin")
    assert "Estilo personal" in block
    assert "Argentina" in block
    assert "Joaquín" in block
    assert "CostGuard" in block
    assert "Ejemplos LinkedIn" in block
    assert "levemente distinto" in block


def test_examples_for_channel():
    style = UserOutreachStyle(
        user_id=1,
        examples_linkedin='["LI"]',
        examples_email='["Mail"]',
        examples_whatsapp='["WA"]',
    )
    assert examples_for_channel(style, "linkedin") == ["LI"]
    assert examples_for_channel(style, "email") == ["Mail"]
    assert examples_for_channel(style, "whatsapp") == ["WA"]


def test_extract_question_cta():
    text = "Hola\n\nCuerpo.\n\n¿Te parece bien coordinar?"
    assert extract_question_cta(text) == "¿Te parece bien coordinar?"


_PROSPECT = {
    "id": 77,
    "name": "Jorge Pérez",
    "company_name": "Grupo Andes",
    "role": "CEO",
    "source_provider": "manual",
}
_CAMPAIGN = {"id": 9, "sender_name": "Joaquin", "brand_name": "CostGuard", "outreach_mode": "b2b"}
_PRODUCT = {
    "name": "Nexus Sales",
    "value_proposition": "Automatizamos el outreach multicanal para agendar más reuniones.",
}


def test_seller_structure_has_priority_over_default_bank():
    from app.services.lead_sourcing.sdr_playbook_outreach import generate_sdr_playbook_touch

    style = UserOutreachStyle(
        user_id=1,
        examples_email=json.dumps(
            [
                "Buen día [Nombre], ¿cómo va?\n\nSoy [SDR] de [Tuempresa]. "
                "Vi lo que hacen en [Empresa].\n\n[Valor]\n\n¿Charlamos 15 minutos?\n\nAbrazo,\n[SDR]"
            ]
        ),
        examples_linkedin="[]",
        examples_whatsapp="[]",
    )
    _subject, body, reasoning = generate_sdr_playbook_touch(
        channel="email",
        prospect=_PROSPECT,
        campaign=_CAMPAIGN,
        product=_PRODUCT,
        education="",
        step_day=1,
        step_objective="primer contacto",
        prior_touches=[],
        seller_style=style,
    )
    assert body.startswith("Buen día Jorge, ¿cómo va?")
    assert "Soy Joaquin de CostGuard. Vi lo que hacen en Grupo Andes." in body
    assert "¿Charlamos 15 minutos?" in body
    assert "[" not in body
    assert reasoning.bank_template_id == "seller-email-cold"


def test_style_example_without_placeholders_keeps_paragraphs_and_prospect_name():
    from app.services.seller_style_compose import render_style_guided_cold_body

    style = UserOutreachStyle(
        user_id=1,
        examples_email='["Hola Martín, ¿cómo va?\\n\\nTexto.\\n\\n¿Lo vemos el jueves?"]',
        examples_linkedin="[]",
        examples_whatsapp="[]",
    )
    out = render_style_guided_cold_body(
        channel="email",
        body="Hola Jorge, ¿cómo estás?\n\nSoy Joaquin.\n\n¿Te sirve una call?\n\nSaludos,\nJoaquin",
        style=style,
    )
    assert out.startswith("Hola Jorge, ¿cómo va?")
    assert "Martín" not in out
    assert "\n\n¿Lo vemos el jueves?\n\n" in out


def test_update_schema_strips_empty():
    payload = UserOutreachStyleUpdate(
        examples_linkedin=["  ", "Hola", ""],
    )
    assert payload.examples_linkedin == ["Hola"]
