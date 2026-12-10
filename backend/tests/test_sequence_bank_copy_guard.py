"""Banco cold: sin hooks legacy ni CTAs débiles."""

from __future__ import annotations

from app.services.cold_message_bank import render_cold_bank_touch
from app.services.sequence_bank_copy_guard import enforce_bank_outbound_quality

_NEXUS = {
    "name": "Nexus Sales",
    "value_proposition": (
        "Automatiza entre 60% y 90% de tareas manuales de prospección outbound "
        "integrando email, LinkedIn y WhatsApp en un flujo único con IA, "
        "permitiendo que el SDR solo intervenga cuando el prospecto muestra interés real."
    ),
}

_BAD = (
    "Holo Joaquin,\n\n"
    "Soy Joaquin de CostGuard. Vi que sos CTO. ¿Cómo estás? "
    "Te escribo porque me interesa entender el día a día de CostGuard y ver si desde "
    "Nexus Sales podemos facilitarles algo concreto. "
    "con esto automatizamos entre 60% y 90% de tareas manuales.\n\n"
    "Si te parece, ¿podemos charlar un rato para ver en qué les ayudaría de verdad?"
)


def test_enforce_bank_strips_legacy_hooks_and_fixes_bridge():
    out = enforce_bank_outbound_quality(_BAD)
    low = out.lower()
    assert "me interesa entender" not in low
    assert "cómo estás" not in low
    assert "charlar un rato" not in low
    assert ", y con esto automatiz" in low or "automatiz" in low


def test_email_cold_bank_no_legacy_phrases():
    r = render_cold_bank_touch(
        channel="email",
        prospect={
            "id": 777,
            "name": "Joaquin Test",
            "company_name": "CostGuard",
            "role": "CTO",
        },
        campaign={
            "id": 1,
            "sender_name": "Joaquin",
            "brand_name": "CostGuard",
            "outreach_mode": "b2b",
        },
        product=_NEXUS,
        prior_touches=[],
        first_touch=True,
        step_day=1,
    )
    low = r.body.lower()
    assert "me interesa entender" not in low
    assert "cómo estás" not in low
    assert "charlar un rato" not in low
    assert "¿podemos agendar" in low or "esta semana o la próxima" in low


def test_mandatory_polish_fixes_propuesta_breve_subject():
    from app.services.sequence_bank_copy_guard import mandatory_outbound_polish

    subj, body = mandatory_outbound_polish(
        subject="Propuesta breve",
        body=_BAD,
        channel="email",
        product=_NEXUS,
        company="CostGuard",
        seed="t",
        sequence_first_touch=True,
    )
    assert subj and subj.strip().lower() != "propuesta breve"
    assert "propuesta breve" not in (subj or "").lower() or "automatiz" in (subj or "").lower()