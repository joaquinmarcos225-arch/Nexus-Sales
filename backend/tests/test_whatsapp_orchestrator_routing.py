"""Orquestador no secuestra saludos / preguntas de producto por estado agenda stale."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from app.services.commercial_conversation_state import (
    inbound_requires_orchestrator,
    sync_commercial_facts,
)


def _prospect(**kw):
    base = dict(
        id=66,
        name="WA QA Clean",
        email=None,
        email_source=None,
        meeting_scheduling_state='{"commercial":{"meeting_intent":true,"status":"collecting_email","slot_at":"2026-11-04T18:00:00+00:00"}}',
    )
    base.update(kw)
    return SimpleNamespace(**base)


def test_saludo_does_not_require_orchestrator_with_stale_collecting_email():
    p = _prospect()
    assert (
        inbound_requires_orchestrator(p, "Hola, vi lo de Nexus y me interesa saber más")
        is False
    )


def test_hubspot_question_does_not_require_orchestrator_with_stale_state():
    p = _prospect()
    assert inbound_requires_orchestrator(p, "¿Integran con HubSpot?") is False


def test_volviendo_a_reunion_requires_orchestrator():
    p = _prospect()
    assert inbound_requires_orchestrator(p, "Volviendo a la reunión, el martes 15 hs") is True


def test_email_in_message_requires_orchestrator():
    p = _prospect()
    assert inbound_requires_orchestrator(p, "Mi mail es a@b.com") is True


def test_pending_slot_mail_confirm_requires_orchestrator():
    from app.services import meeting_scheduling_extras as extras

    p = _prospect(email="a@b.com")
    extras.remember_pending_slot(
        p, datetime.now(UTC) + timedelta(days=1), duration=30, is_reschedule=False
    )
    extras.mark_proposed_invite_email(p, "a@b.com")
    assert inbound_requires_orchestrator(p, "Si ese es el mail.") is True
