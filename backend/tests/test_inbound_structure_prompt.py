"""Inbound: estructura por canal solo vía prompt (sin post-proceso en envío IA)."""

from unittest.mock import patch

from app.services.openai_inbound_free import (
    INBOUND_AI_PASSTHROUGH_RULE,
    inbound_channel_structure_prompt,
)
from app.services import openai_service


def test_inbound_channel_structure_includes_passthrough_and_email():
    block = inbound_channel_structure_prompt("email")
    assert INBOUND_AI_PASSTHROUGH_RULE.splitlines()[0] in block
    assert "FORMATO email" in block


def test_inbound_channel_structure_whatsapp_bubbles():
    block = inbound_channel_structure_prompt("whatsapp")
    assert "FORMATO WhatsApp" in block
    assert "burbuja" in block.lower()


def test_inbound_channel_structure_whatsapp_scheduling():
    block = inbound_channel_structure_prompt("whatsapp", scheduling=True)
    assert "Agenda en WA" in block


@patch.object(openai_service, "openai_configured", return_value=True)
@patch.object(
    openai_service,
    "generate_linkedin_inbound_reply",
    return_value="Genial.\n\n¿Te va el martes 10:00?",
)
def test_whatsapp_compose_passes_scheduling_structure_to_openai(_gen, _cfg):
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from app.services.whatsapp_reply_compose import compose_whatsapp_inbound_reply

    p = SimpleNamespace(
        id=1,
        name="Ana",
        company_name="Acme",
        role="CEO",
        interest_level="medium",
        email="a@acme.com",
        meeting_scheduling_state=None,
    )
    c = SimpleNamespace(
        id=5,
        name="T",
        tone="directo",
        timezone="America/Argentina/Buenos_Aires",
        calendar_link="",
        product_id=1,
        seller_id=1,
    )
    db = MagicMock()
    with patch(
        "app.services.ai_instruction_context.campaign_education_blob",
        return_value="",
    ), patch(
        "app.services.whatsapp_reply_compose.prefer_offline_whatsapp_reply",
        return_value=False,
    ), patch(
        "app.services.whatsapp_reply_compose.history_or_load",
        return_value=[],
    ), patch(
        "app.services.whatsapp_reply_compose.messages_to_conversation_history",
        return_value=[],
    ), patch(
        "app.services.whatsapp_reply_compose._prospect_payload",
        return_value={"name": "Ana"},
    ), patch(
        "app.services.whatsapp_reply_compose._campaign_payload",
        return_value={"name": "T"},
    ), patch(
        "app.services.whatsapp_reply_compose._product_payload",
        return_value={"name": "P"},
    ):
        compose_whatsapp_inbound_reply(
            db, prospect=p, campaign=c, inbound_text="Me interesa"
        )
    assert _gen.call_args.kwargs.get("scheduling_stage") is True
    assert _gen.call_args.kwargs.get("inbound_channel") == "whatsapp"
    edu = _gen.call_args.kwargs.get("education") or ""
    assert "FORMATO WhatsApp" in edu


@patch.object(
    openai_service,
    "_raw_chat",
    return_value='{"subject":"Agenda","body":"Hola Ana,\\n\\n¿Martes 10?\\n\\nSaludos."}',
)
def test_gmail_booking_prompt_includes_email_structure(_raw):
    openai_service.generate_gmail_draft_email(
        prospect={"name": "Ana", "company_name": "Acme", "role": "CEO", "email": "a@acme.com"},
        campaign={"name": "Test", "tone": "directo", "calendar_link": "https://cal.example/x"},
        product={"name": "Nexus", "value_proposition": "VP"},
        tone="directo",
        education="",
        conversation_history=[{"direction": "outbound", "message": "Hola"}],
        last_prospect_inbound="¿Agendamos?",
        prospect_booking_priority=True,
    )
    system = _raw.call_args[0][0]
    assert INBOUND_AI_PASSTHROUGH_RULE.splitlines()[0] in system
    assert "FORMATO email" in system