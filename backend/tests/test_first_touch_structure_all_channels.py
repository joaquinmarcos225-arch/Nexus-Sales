"""Primer toque: un CTA, párrafos claros — email / WhatsApp / LinkedIn."""

from app.services.calendar_cta import replace_meeting_question
from app.services.first_touch_polish import polish_first_touch
from app.services.outbound_text_normalize import normalize_outbound_email_body


BAD_EMAIL = (
    "Hola Cristián,\n\n"
    "¿cómo estás? Soy Joaquin de CostGuard. Vi que sos Gerente Comercial de Assetplan. "
    "La propuesta con Nexus Sales: incrementamos reuniones comerciales mediante "
    "prospección centralizada y IA entrenada en el producto del cliente. "
    "¿Te queda bien una llamada breve esta semana?\n\n"
    "Saludos,\nJoaquin"
)

SLOT_Q = (
    "¿Te queda bien el martes 17 a las 10:00 o el miércoles 18 a las 10:00 "
    "para una llamada breve?"
)


def test_calendar_replace_does_not_duplicate_cta():
    out = replace_meeting_question(BAD_EMAIL, SLOT_Q)
    assert "llamada breve esta semana" not in out
    assert SLOT_Q in out
    assert out.count(SLOT_Q) == 1
    assert "Soy Joaquin de CostGuard" in out
    assert "Saludos" in out
    assert "\n\n" in out


def test_polish_splits_wall_and_keeps_one_cta():
    jammed = (
        "Hola Cristián,\n\n"
        "¿cómo estás? Soy Joaquin de CostGuard. Vi que sos Gerente Comercial de Assetplan. "
        "Con Nexus Sales incrementamos reuniones comerciales. "
        f"¿Te queda bien una llamada breve esta semana? {SLOT_Q}\n\n"
        "Saludos,\nJoaquin"
    )
    out = polish_first_touch(jammed)
    assert "\n\n" in out
    meeting_qs = [
        q
        for q in __import__("re").findall(r"¿[^¿?]*\?", out)
        if "llamada" in q.lower() or "martes" in q.lower()
    ]
    assert len(meeting_qs) == 1
    assert "martes 17" in meeting_qs[0].lower() or "llamada" in meeting_qs[0].lower()
    # No muro: saludo y valor no van en el mismo bloque que el CTA.
    parts = [p for p in out.split("\n\n") if p.strip()]
    assert len(parts) >= 3


def test_normalize_email_does_not_join_two_ctas():
    body = (
        "Hola Cristián,\n\n"
        "Soy Joaquin de CostGuard. Vi que sos Gerente Comercial de Assetplan. "
        "Con Nexus Sales incrementamos reuniones.\n\n"
        "¿Te queda bien una llamada breve esta semana?\n\n"
        f"{SLOT_Q}\n\n"
        "Saludos,\nJoaquin"
    )
    out = normalize_outbound_email_body(body)
    assert out.count("¿Te queda bien") == 1
    assert "martes 17" in out
