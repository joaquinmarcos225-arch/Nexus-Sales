"""Follow-up con OpenAI: retomo + ángulo; WA sin compact de 1.er toque."""

from __future__ import annotations

import json

from app.services.lead_sourcing import sdr_playbook_outreach as sdr_pb
from app.services.lead_sourcing.sdr_playbook_outreach import (
    _normalize_openai_follow_up_body,
    generate_sdr_playbook_touch,
)


_PRIOR = [
    {
        "day": 1,
        "channel": "email",
        "subject": "Automatizá tu outbound",
        "body": "Hola Carla, primer mail con oferta clara de Nexus.",
    }
]

_FU_JSON = {
    "internal": {
        "why_it_matters": "Día 4: nuevo ángulo de secuencias multicanal",
        "response_question": "¿Coordinamos una llamada esta semana o la próxima?",
        "selling_to_role": "Compras",
    },
    "subject": None,
    "body": (
        "Hola Carla,\n\n"
        "Retomo el mail que te envié la semana pasada.\n\n"
        "Un dato que suele resonar: las secuencias unifican mail, LinkedIn y WhatsApp "
        "sin duplicar tareas manuales en el equipo.\n\n"
        "¿Te queda bien una llamada breve esta semana o la próxima?"
    ),
}


def test_normalize_follow_up_whatsapp_does_not_call_first_touch_compact(monkeypatch):
    calls: list[str] = []

    def _boom(_text):
        calls.append("compact")
        raise AssertionError("FU no debe usar compact_whatsapp_first_touch_body")

    monkeypatch.setattr(sdr_pb, "compact_whatsapp_first_touch_body", _boom)
    raw = "Hola Ana,\n\nRetomo por WhatsApp.\n\n¿Coordinamos?"
    out = _normalize_openai_follow_up_body(raw, channel="whatsapp")
    assert "Retomo" in out
    assert calls == []


def test_generate_follow_up_uses_openai_when_configured(monkeypatch):
    monkeypatch.setattr(sdr_pb.oai, "openai_configured", lambda: True)

    def _fake_chat(system, user, **kwargs):
        del system, user, kwargs
        return json.dumps(_FU_JSON, ensure_ascii=False)

    monkeypatch.setattr(sdr_pb.oai, "_chat", _fake_chat)

    subject, body, reason = generate_sdr_playbook_touch(
        channel="email",
        prospect={
            "id": "42",
            "name": "Carla",
            "company_name": "Gamma SA",
            "role": "Compras",
        },
        campaign={
            "id": "5",
            "sender_name": "Joaquin",
            "brand_name": "Nexus Sales",
            "outreach_mode": "b2b",
        },
        product={
            "name": "Nexus Sales",
            "value_proposition": "Automatizamos prospección outbound multicanal.",
        },
        education="",
        step_day=4,
        step_objective="Seguimiento email",
        prior_touches=_PRIOR,
    )
    assert reason.bank_template_id == "openai_product_follow_up"
    assert reason.sequence_guards_complete is True
    assert "retomo" in body.lower()
    assert subject and subject.lower().startswith("re:")
    assert "Vi que sos" not in body


def test_openai_follow_up_falls_back_to_bank_on_failure(monkeypatch):
    monkeypatch.setattr(sdr_pb, "_try_openai_first_touch", lambda **kw: None)
    monkeypatch.setattr(sdr_pb, "_try_openai_follow_up", lambda **kw: None)

    _, body, reason = generate_sdr_playbook_touch(
        channel="linkedin",
        prospect={
            "id": "12",
            "name": "Carla",
            "company_name": "Gamma SA",
            "role": "Compras",
        },
        campaign={
            "id": "5",
            "sender_name": "Joaquin",
            "brand_name": "AutoParts",
            "outreach_mode": "b2b",
        },
        product={
            "name": "Repuestos Pro",
            "value_proposition": "Centralizamos pedidos.",
        },
        education="",
        step_day=4,
        step_objective="linkedin",
        prior_touches=_PRIOR,
    )
    tid = (reason.bank_template_id or "").lower()
    assert "openai_product_follow_up" not in tid
    assert "Carla" in body