"""No tratar mails citados del SDR como mail «dado» por el prospecto."""

from app.services.commercial_conversation_state import build_ask_time_only_reply
from app.services.meeting_scheduling_extras import extract_email, extract_email_from_inbound_reply


def test_extract_email_from_inbound_ignores_quoted_sender():
    body = (
        "Me interesa. Contame más porfavor.\n\n"
        "El dom, 13 dic 2026 a la(s) 9:30 p.m., Joaquin Fernandez "
        "(joaquin.costguard@outlook.com) escribió:\n"
        "> Hola, te contacto por Nexus Sales"
    )
    assert extract_email(body) == "joaquin.costguard@outlook.com"
    assert extract_email_from_inbound_reply(body) is None


def test_ask_time_reply_no_anoto_for_crm_mail_only():
    text = build_ask_time_only_reply(
        prospect_name="Joaquin",
        email="joaquin.costguard@outlook.com",
        email_just_stated=False,
    )
    assert "anoto" not in text.lower()
    assert "horario" in text.lower()


def test_ask_time_reply_ack_when_prospect_stated_email():
    text = build_ask_time_only_reply(
        prospect_name="Joaquin",
        email="prospecto@gmail.com",
        email_just_stated=True,
    )
    assert "prospecto@gmail.com" in text.lower()
    assert "anotado" in text.lower()