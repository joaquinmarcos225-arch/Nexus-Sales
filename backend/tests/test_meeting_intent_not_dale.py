"""La intención se decide por el mensaje entero, no por la 1ª palabra."""

from types import SimpleNamespace

from app.services.commercial_conversation_state import (
    inbound_has_meeting_intent,
    substantive_inbound_body,
    sync_commercial_facts,
)
from app.services.whatsapp_reply_compose import inbound_is_product_aside


def test_dale_with_product_question_is_not_meeting_intent():
    q = (
        "Dale, pero la pregunta era otra: ¿Nexus ya lo usan equipos de outbound? "
        "O todavía es piloto?"
    )
    assert inbound_has_meeting_intent(q) is False
    assert inbound_is_product_aside(q) is True
    assert "piloto" in substantive_inbound_body(q).lower()


def test_soft_ack_alone_vs_soft_ack_plus_meeting():
    assert inbound_has_meeting_intent("Dale") is False
    assert inbound_has_meeting_intent("Perfecto, agendemos el martes a las 10") is True


def test_sync_does_not_set_meeting_intent_on_product_question():
    prospect = SimpleNamespace(
        email="a@b.com",
        name="Test",
        meeting_scheduling_state=None,
    )
    block = sync_commercial_facts(
        prospect,
        "Dale, pero la pregunta era otra: ¿Nexus ya lo usan? O todavía es piloto?",
        timezone="America/Argentina/Buenos_Aires",
    )
    assert not block.get("meeting_intent")
