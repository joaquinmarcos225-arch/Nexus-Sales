from app.services.meeting_slot_parser import (
    sanitize_email_body_for_send,
    strip_email_reply_quotes,
)


def test_strip_outlook_from_sent_on_one_line():
    raw = (
        "Me interesa, contame más sobre Nexus. "
        "From: JJFerni <fernandezjoaquinjose@gmail.com> "
        "Sent: Monday, 14 December 2026 03:23:22 "
        "To: Joaquin Fernandez <joaquin.costguard@outlook.com>"
    )
    out = strip_email_reply_quotes(raw)
    assert out.lower().startswith("me interesa")
    assert "sent:" not in out.lower()
    assert "from:" not in out.lower()


def test_sanitize_outbound_strips_trailing_outlook_headers():
    raw = (
        "Hola Joaquin, Nexus Sales centraliza prospección con IA.\n\n"
        "Saludos, Joaquin, CostGuard\n"
        "From: JJFerni <fernandezjoaquinjose@gmail.com>\n"
        "Sent: Monday, 14 December 2026 03:40:16\n"
        "To: Joaquin Fernandez <joaquin.costguard@outlook.com>"
    )
    out = sanitize_email_body_for_send(raw)
    assert "Nexus Sales" in out
    assert "from:" not in out.lower()
    assert "sent:" not in out.lower()