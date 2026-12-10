from app.services.outbound_channel_contract import (
    finalize_outbound_channel_body,
    outbound_channel_body_invalid,
    strip_subject_lines_from_body,
)


def test_subject_stripped_from_linkedin_and_wa():
    raw = "Hola\n\nSubject: Test\n\nCuerpo"
    assert "Subject:" not in strip_subject_lines_from_body(raw)
    assert outbound_channel_body_invalid(
        "linkedin",
        raw,
        first_touch=True,
    )


def test_email_rejects_whatsapp_bubbles():
    assert outbound_channel_body_invalid(
        "email",
        "Hola\n\nSoy Ana.\n\nValor largo del producto explicado bien.\n\n¿CTA?",
        whatsapp_bubbles=["a", "b", "c"],
        first_touch=True,
    )


def test_whatsapp_requires_three_bubbles_first_touch():
    body = (
        "Hola Pablo,\n\nSoy Ana de Acme.\n\n"
        "Vi que sos CTO; con Contractia digitalizamos firmas.\n\n"
        "¿Charlamos esta semana?"
    )
    assert outbound_channel_body_invalid(
        "whatsapp",
        body,
        whatsapp_bubbles=["solo uno"],
        first_touch=True,
    )
    assert not outbound_channel_body_invalid(
        "whatsapp",
        body,
        whatsapp_bubbles=["hola", "valor", "cta"],
        first_touch=True,
    )


def test_finalize_linkedin_drops_subject():
    out = finalize_outbound_channel_body(
        "linkedin",
        "Hola\n\nSoy J.\n\nSubject: X\n\nVi que sos CTO.\n\n¿CTA?",
    )
    assert "Subject:" not in out