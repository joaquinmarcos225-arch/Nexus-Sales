"""
Gate de producción: inbound IA libre multi-cliente (producto/info).
Agenda pura nunca entra en passthrough.
"""

from unittest.mock import MagicMock, patch

import pytest

from app.services.openai_inbound_free import (
    email_inbound_product_passthrough,
    whatsapp_inbound_bubbles_from_text,
)
from app.services.openai_service import generate_gmail_draft_email
from app.services.openai_inbound_free import INBOUND_PRODUCT_FINAL_BANNER
from types import SimpleNamespace

from app.services.whatsapp_reply_compose import (
    compose_whatsapp_inbound_reply,
    draft_claims_unverified_booking,
)


def _prospect():
    return SimpleNamespace(
        id=1,
        company_id=1,
        campaign_id=1,
        name="Mia Alvarez",
        company_name="Acme",
        role="BDR",
        industry="Software",
        country="AR",
        whatsapp="+5491128942875",
        phone=None,
        interest_level="medium",
        status="compatible",
        email=None,
    )


def _campaign():
    return SimpleNamespace(
        id=1,
        company_id=1,
        name="Demo",
        tone="profesional",
        seller_id=None,
        sender_name="Christian",
        target_role="",
        target_industry="",
        target_country="",
        target_company_hq="",
        target_interests="",
        allowed_channels=["whatsapp", "email", "linkedin"],
        outreach_mode="b2b",
        product=SimpleNamespace(
            name="Nexus Sales",
            value_proposition="automatiza prospección outbound multicanal",
            description="",
        ),
        calendar_link=None,
    )


class TestEmailPassthroughGating:
    @pytest.mark.parametrize(
        "kwargs,expected",
        [
            (
                dict(
                    inbound_raw="¿Cómo funciona?",
                    substantive=True,
                    prospect_timing_soft=False,
                    prospect_booking_priority=False,
                    meeting_already_booked=False,
                ),
                True,
            ),
            (
                dict(
                    inbound_raw="¿Cómo funciona?",
                    substantive=True,
                    prospect_timing_soft=False,
                    prospect_booking_priority=True,
                    meeting_already_booked=False,
                ),
                False,
            ),
            (
                dict(
                    inbound_raw="¿Martes 10?",
                    substantive=False,
                    prospect_timing_soft=False,
                    prospect_booking_priority=True,
                    meeting_already_booked=False,
                ),
                False,
            ),
            (
                dict(
                    inbound_raw="Avísame en marzo",
                    substantive=True,
                    prospect_timing_soft=True,
                    prospect_booking_priority=False,
                    meeting_already_booked=False,
                ),
                False,
            ),
            (
                dict(
                    inbound_raw="¿Qué incluye?",
                    substantive=True,
                    prospect_timing_soft=False,
                    prospect_booking_priority=False,
                    meeting_already_booked=True,
                ),
                False,
            ),
        ],
    )
    def test_email_inbound_product_passthrough_matrix(self, kwargs, expected):
        assert email_inbound_product_passthrough(**kwargs) is expected

    @patch("app.services.openai_service._raw_chat")
    def test_gmail_booking_priority_no_free_banner(self, raw_chat):
        raw_chat.return_value = (
            '{"subject":"Reunión","body":"Hola Ana,\\n\\n¿Te viene el jueves 10:00?"}'
        )
        generate_gmail_draft_email(
            prospect={"name": "Ana", "company_name": "Acme", "role": "CEO"},
            campaign={"name": "T", "tone": "pro", "calendar_link": "https://cal.test/x"},
            product={"name": "P", "value_proposition": "VP"},
            tone="pro",
            education="",
            conversation_history=[{"direction": "inbound", "message": "dale coordinemos"}],
            last_prospect_inbound="dale coordinemos",
            prospect_booking_priority=True,
        )
        system = raw_chat.call_args[0][0]
        assert INBOUND_PRODUCT_FINAL_BANNER.splitlines()[0] not in system


def test_whatsapp_inbound_respects_model_paragraphs():
    text = (
        "Centralizamos pedidos y stock para talleres en un solo panel.\n\n"
        "Conectamos con tu ERP sin reemplazarlo.\n\n"
        "¿Te va una call de 15 min esta semana?"
    )
    bub = whatsapp_inbound_bubbles_from_text(text)
    assert bub is not None
    assert len(bub) == 3
    assert "ERP" in bub[1]


def test_compose_wa_product_qa_passthrough_verbatim(monkeypatch):
    p = _prospect()
    c = _campaign()
    db = MagicMock()
    verbatim = (
        "Automatizamos la firma de contratos con trazabilidad por rol.\n\n"
        "No reemplaza tu gestor documental; lo complementa.\n\n"
        "¿Coordinamos una demo corta?"
    )
    monkeypatch.setattr("app.services.openai_service.openai_configured", lambda: True)
    monkeypatch.setattr(
        "app.services.ai_instruction_context.campaign_education_blob",
        lambda *_a, **_k: "",
    )
    monkeypatch.setattr(
        "app.services.openai_service.generate_linkedin_inbound_reply",
        lambda **_k: verbatim,
    )

    draft = compose_whatsapp_inbound_reply(
        db,
        prospect=p,
        campaign=c,
        inbound_text="¿Cómo funciona Contractia con documentos legales?",
        history=[],
    )
    assert "Automatizamos la firma" in draft
    assert "¿Coordinamos una demo corta?" in draft
    assert "Contractia: en Contractia" not in draft


def test_compose_wa_free_still_blocks_fake_booking(monkeypatch):
    p = _prospect()
    c = _campaign()
    db = MagicMock()
    fake = (
        "Perfecto, quedó agendada la reunión el martes a las 15:00.\n\n"
        "Te mando la invitación en un rato."
    )
    monkeypatch.setattr("app.services.openai_service.openai_configured", lambda: True)
    monkeypatch.setattr(
        "app.services.ai_instruction_context.campaign_education_blob",
        lambda *_a, **_k: "",
    )
    monkeypatch.setattr(
        "app.services.openai_service.generate_linkedin_inbound_reply",
        lambda **_k: fake,
    )
    assert draft_claims_unverified_booking(fake)
    draft = compose_whatsapp_inbound_reply(
        db,
        prospect=p,
        campaign=c,
        inbound_text="¿Cómo integran con SAP?",
        history=[],
    )
    assert not draft_claims_unverified_booking(draft)