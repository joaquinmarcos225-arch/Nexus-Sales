from app.schemas.mvp_outreach import SdrReasoningRead
from app.services.openai_outbound_free import (
    is_openai_outbound_passthrough,
    openai_json_output_instruction,
)
from app.services.lead_sourcing.sdr_playbook_outreach import (
    generate_sdr_playbook_touch,
    is_openai_outbound_passthrough_reasoning,
)


def test_openai_passthrough_flags():
    assert not is_openai_outbound_passthrough(None)
    assert not is_openai_outbound_passthrough(
        SdrReasoningRead(bank_template_id="email-cold-1")
    )
    ok = SdrReasoningRead(
        bank_template_id="openai_product_follow_up",
        sequence_guards_complete=True,
    )
    assert is_openai_outbound_passthrough(ok)
    assert is_openai_outbound_passthrough_reasoning(ok)


def test_json_spec_mentions_bubbles_for_wa_fu():
    spec = openai_json_output_instruction("whatsapp", first_touch=False)
    assert "whatsapp_bubbles" in spec


def test_json_spec_linkedin_four_paragraph_structure():
    spec = openai_json_output_instruction("linkedin", first_touch=True)
    assert "A | B | C | D" in spec
    assert "FORMATO POR CANAL" in spec
    assert "tres \\n\\n" in spec or "cuatro" in spec.lower() or "4 párrafos" in spec


def test_json_spec_whatsapp_shorter_than_linkedin():
    spec = openai_json_output_instruction("whatsapp", first_touch=True)
    assert "MÁS CORTO" in spec or "CONDENSADO" in spec
    assert "110 palabras" in spec or "condensad" in spec.lower()


def test_playbook_openai_runs_before_seller_template(monkeypatch):
    """Con Mi estilo cargado, OpenAI sigue siendo el 1º intento."""
    from app.services.lead_sourcing import sdr_playbook_outreach as mod

    style = object()
    import app.services.cold_message_bank as bank_mod
    import app.services.seller_style_compose as style_mod

    monkeypatch.setattr(
        style_mod,
        "seller_template_for_channel",
        lambda *a, **k: "seller-template-id",
    )
    monkeypatch.setattr(
        bank_mod,
        "render_cold_bank_touch",
        lambda **kw: (_ for _ in ()).throw(AssertionError("banco no debe ir antes")),
    )
    monkeypatch.setattr(
        mod,
        "_try_openai_first_touch",
        lambda **kw: (
            None,
            "Hola Ada,\n\nValor IA.\n\n¿CTA?",
            SdrReasoningRead(
                bank_template_id="openai_product_first_touch",
                sequence_guards_complete=True,
            ),
        ),
    )

    _, body, reason = mod.generate_sdr_playbook_touch(
        channel="linkedin",
        prospect={"id": "9", "name": "Ada", "company_name": "Acme", "role": "CEO"},
        campaign={"id": "1", "sender_name": "Joaquin", "brand_name": "CostGuard"},
        product={"name": "Nexus", "value_proposition": "Automatiza outbound."},
        education="",
        step_day=1,
        step_objective="linkedin",
        prior_touches=[],
        seller_style=style,
    )
    assert reason.bank_template_id == "openai_product_first_touch"
    assert "Valor IA" in body


def test_openai_configured_blocks_cold_bank_fallback(monkeypatch):
    from fastapi import HTTPException
    from app.services.lead_sourcing import sdr_playbook_outreach as mod

    monkeypatch.setattr(mod.oai, "openai_configured", lambda: True)
    monkeypatch.setattr(mod, "_try_openai_first_touch", lambda **kw: None)
    monkeypatch.setattr(mod, "_try_openai_follow_up", lambda **kw: None)
    try:
        mod.generate_sdr_playbook_touch(
            channel="linkedin",
            prospect={"id": "1", "name": "Ada", "company_name": "Acme", "role": "CEO"},
            campaign={"id": "1", "sender_name": "J", "brand_name": "B"},
            product={"name": "P", "value_proposition": "v"},
            education="",
            step_day=1,
            step_objective="linkedin",
            prior_touches=[],
        )
        raised = False
    except HTTPException as exc:
        raised = True
        assert exc.status_code == 503
    assert raised


def test_generate_openai_email_skips_guards(monkeypatch):
    from app.services.lead_sourcing import sdr_playbook_outreach as mod

    body = (
        "Hola Carla,\n\nSoy Joaquin de AutoParts. "
        "Centralizamos pedidos de repuestos para talleres.\n\n"
        "¿Coordinamos esta semana o la próxima?"
    )
    monkeypatch.setattr(
        mod,
        "_try_openai_first_touch",
        lambda **kw: (
            "Pedidos centralizados",
            body,
            SdrReasoningRead(
                bank_template_id="openai_product_first_touch",
                sequence_guards_complete=True,
            ),
        ),
    )

    _, out_body, reason = generate_sdr_playbook_touch(
        channel="email",
        prospect={"id": "1", "name": "Carla", "company_name": "Taller", "role": "Dueño"},
        campaign={"id": "1", "sender_name": "Joaquin", "brand_name": "AutoParts"},
        product={"name": "Repuestos Pro", "value_proposition": "Centralizá pedidos."},
        education="",
        step_day=1,
        step_objective="email",
        prior_touches=[],
    )
    assert reason.sequence_guards_complete
    assert out_body == body