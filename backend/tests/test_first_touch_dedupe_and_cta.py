"""1º toque sin oferta duplicada; FU sin doble CTA."""

from __future__ import annotations

from app.services.first_touch_polish import drop_redundant_product_offer_paragraph
from app.services.lead_sourcing.sdr_playbook_outreach import _ensure_short_product_named_once
from app.services.sequence_close_guard import ensure_meeting_cta
from app.services.sequence_cta_guard import enforce_one_meeting_cta_per_message, extract_meeting_ctas

_DUP_BODY = (
    "Hola Ivan,\n\n"
    "Soy Joaquín. Vi que sos COO en CostGuard, y facilitamos hasta un 90% de las "
    "tareas manuales en prospección outbound, integrando email, LinkedIn y WhatsApp.\n\n"
    "Con Nexus Sales automatizamos entre 90% del trabajo manual de prospección y "
    "contacto por email, LinkedIn, WhatsApp.\n\n"
    "¿Coordinamos una llamada breve esta semana o la próxima?"
)

_PRODUCT = {
    "name": "Nexus Sales",
    "value_proposition": "Automatizamos prospección outbound multicanal.",
}


def test_drop_redundant_con_product_paragraph():
    out = drop_redundant_product_offer_paragraph(_DUP_BODY)
    assert out.count("automatiz") <= 1 or "entre 90%" not in out
    assert "Con Nexus Sales automatizamos entre 90%" not in out


def test_ensure_short_product_named_once_skips_second_vp_block():
    body = (
        "Hola Ivan,\n\n"
        "Soy Joaquín de CostGuard.\n\n"
        "Facilitamos hasta un 90% de las tareas manuales de prospección outbound "
        "con email, LinkedIn y WhatsApp en un flujo único.\n\n"
        "¿Coordinamos una llamada?"
    )
    out = _ensure_short_product_named_once(
        body, product_name="Nexus Sales", product=_PRODUCT
    )
    assert "Con Nexus Sales automatizamos entre" not in out
    assert out.count("Facilitamos") == 1


def test_conversar_question_counts_as_meeting_cta():
    body = "Retomo el contacto.\n\n¿Te queda bien conversar rápido esta semana o la que viene?"
    assert len(extract_meeting_ctas(body)) == 1
    out = ensure_meeting_cta(body)
    assert out.count("?") == 1
    assert "Te viene mejor esta semana" not in out


def test_enforce_one_meeting_cta_strips_second_question():
    body = (
        "Retomo.\n\n"
        "¿Te queda bien conversar rápido esta semana o la que viene?\n\n"
        "¿Te viene mejor esta semana o la próxima para una llamada breve?"
    )
    out = enforce_one_meeting_cta_per_message(body)
    assert len(extract_meeting_ctas(out)) == 1


def test_charlamos_question_is_meeting_cta_no_duplicate_append():
    """LinkedIn FU: «charlamos» + CTA banco no deben convivir."""
    solo_charlamos = (
        "Retomo por LinkedIn.\n\n"
        "¿Te parece si charlamos brevemente esta semana o la próxima para ver si encaja?"
    )
    assert len(extract_meeting_ctas(solo_charlamos)) == 1
    out = ensure_meeting_cta(solo_charlamos)
    assert "Te viene mejor esta semana" not in out
    assert out.count("?") == 1

    doble = (
        "Retomo.\n\n"
        "¿Te parece si charlamos brevemente esta semana o la próxima para ver cómo aliviar las tareas?\n\n"
        "¿Te viene mejor esta semana o la próxima para una llamada breve?"
    )
    assert len(extract_meeting_ctas(doble)) == 2
    out = enforce_one_meeting_cta_per_message(doble)
    assert len(extract_meeting_ctas(out)) == 1