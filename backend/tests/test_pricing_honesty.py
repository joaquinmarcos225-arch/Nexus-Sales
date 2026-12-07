"""Sin pricing en ficha: no inventar; diferir a call / insistencia honesta."""

from app.services.linkedin_reply_compose import (
    build_price_unknown_email_reply,
    inbound_insists_price_before_meeting,
    product_has_pricing_facts,
)
from app.services.openai_service import generate_gmail_draft_email


def test_product_has_pricing_facts_detects_numbers():
    assert product_has_pricing_facts("Plan Starter USD 99 / mes por seat") is True
    assert product_has_pricing_facts("Automatiza prospección outbound multicanal") is False


def test_insist_detection():
    assert inbound_insists_price_before_meeting(
        "Necesito el precio primero, sin número no agendo"
    )
    assert not inbound_insists_price_before_meeting(
        "Dale, y el pricing? Cómo se cobra con 3–4 SDRs?"
    )


def test_unknown_price_templates_have_no_fake_numbers():
    soft = build_price_unknown_email_reply(insist=False)
    hard = build_price_unknown_email_reply(insist=True, team_hint="3–4 SDRs")
    for text in (soft, hard):
        assert "usuario activo" not in text.lower()
        assert "$" not in text
        assert "usd" not in text.lower()
    assert "call" in soft.lower() or "call" in soft
    assert "15 min" in hard or "números" in hard.lower()


def test_generate_gmail_defers_price_without_product_facts():
    subject, body = generate_gmail_draft_email(
        prospect={"name": "Test", "company_name": "Acme", "role": "SDR Manager"},
        campaign={"tone": "profesional", "calendar_link": ""},
        product={
            "name": "Nexus Sales",
            "value_proposition": "Automatiza outbound multicanal con IA.",
            "description": "Plataforma B2B de ventas outbound.",
            "target_notes": "Equipos de SDRs.",
        },
        tone="profesional",
        education="Público objetivo: SDRs. Casos de uso: automatización outbound.",
        conversation_history=[
            {"direction": "outbound", "message": "Hola"},
            {"direction": "inbound", "message": "ok"},
        ],
        last_prospect_inbound=(
            "Dale, y el pricing? Cómo se cobra con un equipo chico de 3–4 SDRs y qué incluye?"
        ),
        prospect_substantive_questions=True,
    )
    assert subject
    low = body.lower()
    assert "usuario activo" not in low
    assert "licencia" not in low or "call" in low
    assert "call" in low or "números" in low or "numeros" in low
    assert "\n\n" in body
