from app.services.lead_sourcing.sdr_playbook_outreach import (
    generate_sdr_playbook_touch,
    parse_openai_whatsapp_bubbles,
    stabilize_openai_whatsapp_cold_bubbles,
    whatsapp_bubbles_from_body,
)
from app.schemas.mvp_outreach import SdrReasoningRead


def test_parse_openai_whatsapp_bubbles_prefers_array():
    data = {
        "body": "ignored",
        "whatsapp_bubbles": [
            "Hola Ivan,\nSoy Joaquin.",
            "Valor completo con email, LinkedIn y WhatsApp.",
            "¿Coordinamos?",
        ],
    }
    parts = parse_openai_whatsapp_bubbles(data, body="")
    assert len(parts) == 3
    assert "linkedin" in parts[1].lower()


def test_stabilize_openai_whatsapp_cold_bubbles_merges_email_linkedin_split():
    bad = [
        "Hola Ivan,\nSoy Joaquin de CostGuard.",
        "Vi que sos COO de CostGuard, y simplificamos la interacción combinando email.",
        "LinkedIn y WhatsApp en un único proceso apoyado por IA.",
        "¿Podemos organizar una llamada breve esta semana o la próxima?",
    ]
    fixed = stabilize_openai_whatsapp_cold_bubbles(bad)
    assert len(fixed) == 3
    mid = fixed[1].lower()
    assert "email" in mid and "linkedin" in mid and "whatsapp" in mid
    assert fixed[0].startswith("Hola")
    assert "?" in fixed[-1]


def test_whatsapp_bubbles_from_body_paragraphs_only():
    body = "Hola\n\nValor\n\n¿CTA?"
    assert whatsapp_bubbles_from_body(body) == ["Hola", "Valor", "¿CTA?"]


def test_openai_whatsapp_skips_post_guards(monkeypatch):
    from app.services.lead_sourcing import sdr_playbook_outreach as mod

    bubbles = ["Hola", "Oferta multicanal", "¿Vemos?"]
    monkeypatch.setattr(
        mod,
        "_try_openai_first_touch",
        lambda **kw: (
            None,
            "\n\n".join(bubbles),
            SdrReasoningRead(
                bank_template_id="openai_product_first_touch",
                whatsapp_bubbles=bubbles,
                sequence_guards_complete=True,
            ),
        ),
    )
    _, body, reason = generate_sdr_playbook_touch(
        channel="whatsapp",
        prospect={"id": "1", "name": "Ivan", "company_name": "CG", "role": "COO"},
        campaign={"id": "1", "sender_name": "Joaquin", "brand_name": "CostGuard"},
        product={"name": "Nexus Sales", "value_proposition": "Automatiza outbound multicanal."},
        education="",
        step_day=1,
        step_objective="whatsapp",
        prior_touches=[],
    )
    assert reason.whatsapp_bubbles == bubbles
    assert body == "\n\n".join(bubbles)