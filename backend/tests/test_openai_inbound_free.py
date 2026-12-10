"""IA libre inbound producto/info — banner y ficha amplia."""

from unittest.mock import patch

from app.services.openai_inbound_free import (
    INBOUND_PRODUCT_FINAL_BANNER,
    product_brief_for_inbound_prompt,
)
from app.services import openai_service


def test_product_brief_for_inbound_prompt_uses_full_vp():
    blob = product_brief_for_inbound_prompt(
        {
            "name": "Nexus",
            "value_proposition": "x" * 400,
            "description": "desc",
        }
    )
    assert "Nexus" in blob
    assert "x" * 200 in blob


@patch.object(
    openai_service,
    "_raw_chat",
    return_value=(
        '{"subject":"Automatización","body":"Hola Ana,\\n\\n'
        "Nexus centraliza outbound en un solo lugar con secuencias multicanal.\\n\\n"
        'Si te sirve, coordinamos una call breve."}'
    ),
)
def test_gmail_consultative_inbound_uses_product_passthrough_banner(_raw):
    subj, body = openai_service.generate_gmail_draft_email(
        prospect={"name": "Ana López", "company_name": "Acme", "role": "CEO", "email": "a@acme.com"},
        campaign={"name": "Test", "tone": "directo", "calendar_link": ""},
        product={
            "name": "Nexus",
            "value_proposition": "Automatiza outbound multicanal con IA.",
            "description": "Secuencias email, LinkedIn y WhatsApp.",
        },
        tone="directo",
        education="Educación campaña.",
        conversation_history=[
            {"direction": "outbound", "message": "Hola Ana"},
        ],
        last_prospect_inbound="¿Cómo funciona Nexus para mi equipo?",
        prospect_substantive_questions=True,
    )
    assert subj
    assert "Nexus" in body or "outbound" in body.lower()
    system = _raw.call_args[0][0]
    assert INBOUND_PRODUCT_FINAL_BANNER.splitlines()[0] in system
    assert "Automatiza outbound" in _raw.call_args[0][1]


@patch.object(openai_service, "_chat", return_value="Respuesta completa con CTA suave.")
@patch.object(openai_service, "openai_configured", return_value=True)
def test_generate_inbound_includes_free_banner_and_skips_scrub(_cfg, _chat):
    from app.services.openai_service import inbound_text_needs_substantive_answer

    assert inbound_text_needs_substantive_answer("¿cómo funciona?")

    out = openai_service.generate_linkedin_inbound_reply(
        prospect={"name": "Ana", "company_name": "Acme", "role": "CEO"},
        inbound_message="¿cómo funciona Nexus?",
        conversation_history=[],
        campaign={"name": "Test", "tone": "directo"},
        product={"name": "Nexus", "value_proposition": "Automatiza outbound multicanal."},
        education="Educación campaña.",
        inbound_channel="whatsapp",
        inbound_product_passthrough=True,
        max_words=70,
    )
    assert "Respuesta completa" in out
    system, user_prompt, *_ = _chat.call_args[0]
    assert INBOUND_PRODUCT_FINAL_BANNER.splitlines()[0] in system
    assert "Automatiza outbound" in system or "Automatiza outbound" in user_prompt