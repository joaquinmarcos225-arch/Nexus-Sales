"""FU sin facet genérico suelto; LI párrafos; WA FU sin coma colgante."""

from __future__ import annotations

from app.services.first_touch_polish import (
    fix_con_product_before_role_anchor,
    polish_whatsapp_follow_up_body,
)
from app.services.first_touch_polish import polish_first_touch, strip_unattested_company_claims
from app.services.linkedin_copy_quality import polish_linkedin_outbound, split_linkedin_paragraphs_if_muro
from app.services.sequence_anchor_bridge_guard import (
    enforce_anchor_value_bridge,
    has_disconnected_anchor_value,
)
from app.services.sequence_followup_value_guard import enforce_followup_value_angle
from app.services.sequence_structure_order_guard import enforce_outbound_structure_order

_PRODUCT = {
    "name": "Nexus Sales",
    "value_proposition": (
        "Automatizamos hasta el 90% de las tareas manuales de prospección outbound "
        "y centralizamos email, LinkedIn y WhatsApp."
    ),
}

_PRIOR = [
    {
        "day": 1,
        "channel": "email",
        "body": (
            "Hola Ivan. Automatizamos prospección outbound multicanal con Nexus Sales. "
            "¿Coordinamos?"
        ),
    }
]


def test_fu_openai_body_skips_generic_automatizamos_line():
    body = (
        "Retomo el contacto para contarte que manejar campañas multicanal en un único "
        "sistema baja tareas repetitivas y mejora el seguimiento.\n\n"
        "¿Te gustaría agendar una llamada esta semana?"
    )
    out = enforce_followup_value_angle(
        body=body,
        product=_PRODUCT,
        prior_touches=_PRIOR,
        sequence_first_touch=False,
        step_day=4,
    )
    assert "Automatizamos buena parte del trabajo manual" not in out


def test_fix_con_product_before_vi_que():
    raw = (
        "Hola Ivan. Con Nexus Sales, Vi que sos COO, y ofrecemos automatización outbound. "
        "¿Agendamos?"
    )
    out = fix_con_product_before_role_anchor(raw)
    assert "Con Nexus Sales, Vi que" not in out
    assert "Vi que sos" in out


def test_split_linkedin_muro():
    muro = (
        "Hola Ivan, ¿qué tal? Soy Joaquín de CostGuard. Vi que sos COO en CostGuard. "
        "Ofrecemos automatización outbound multicanal. "
        "¿Podemos agendar una llamada breve esta semana o la próxima?"
    )
    out = split_linkedin_paragraphs_if_muro(muro)
    assert "\n\n" in out
    assert out.strip().endswith("?")


def test_whatsapp_fu_comma_lo_que():
    raw = (
        "Hola Ivan, retomo el hilo, lo que mejora la eficiencia del equipo.\n\n"
        "¿Te calza una charla?"
    )
    out = polish_whatsapp_follow_up_body(raw)
    assert ", lo que" not in out.lower()


def test_li_d1_inline_anchor_con_gets_comma_bridge():
    """Mismo párrafo: «Vi que sos…. Con Nexus…» → puente «, y con…»."""
    raw = (
        "Hola Ivan.\n\nSoy Joaquín.\n\n"
        "Vi que sos COO en CostGuard, una empresa del sector fintech rogue. "
        "Con Nexus Sales automatizamos prospección outbound multicanal.\n\n"
        "¿Agendamos?"
    )
    assert has_disconnected_anchor_value(raw)
    out = enforce_anchor_value_bridge(
        body=raw, sequence_first_touch=True, seed="test-li-inline"
    )
    assert not has_disconnected_anchor_value(out)
    assert ", y con Nexus Sales" in out
    assert "\n\nCon Nexus Sales" not in out


def test_li_d1_full_pipeline_stays_bridged_after_structure_and_polish():
    disconnected = (
        "Hola Ivan, ¿qué tal?\n\nSoy Joaquín de CostGuard.\n\n"
        "Vi que sos Chief Operating Officer en CostGuard, una empresa del sector software.\n\n"
        "Con Nexus Sales, nosotros automatizamos hasta el 90% en prospección outbound.\n\n"
        "¿Podemos agendar una llamada breve esta semana o la próxima?"
    )
    b = enforce_anchor_value_bridge(
        body=disconnected, sequence_first_touch=True, seed="pipe"
    )
    b = enforce_outbound_structure_order(b)
    b = polish_linkedin_outbound(
        b,
        company="CostGuard",
        product="Nexus Sales",
        sequence_first_touch=True,
        anchor_bridge_seed="pipe-li",
    )
    assert not has_disconnected_anchor_value(b)
    assert ", y con Nexus Sales" in b or ", y nosotros" in b.lower()


def test_sector_stripped_without_crm_industry():
    body = (
        "Vi que sos COO en Acme, una empresa del sector aerolíneas premium.\n\n"
        "¿Agendamos?"
    )
    out = strip_unattested_company_claims(body, industry=None, country=None)
    assert "sector aerolíneas" not in out.lower()