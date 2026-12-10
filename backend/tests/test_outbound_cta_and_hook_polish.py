"""CTA sin minutos / sin «viene bien»; ganchos inventados fuera."""

from app.services.first_touch_polish import strip_invented_observation_hooks
from app.services.sequence_cta_guard import polish_outbound_meeting_cta


def test_polish_cta_replaces_viene_bien_and_strips_minutes():
    body = (
        "Hola Ana,\n\n"
        "Soy J de CostGuard.\n\n"
        "Con Contractia unificamos firmas.\n\n"
        "¿Te viene bien una llamada de 10 o 15 minutos esta semana o la próxima?"
    )
    out = polish_outbound_meeting_cta(body)
    low = out.lower()
    assert "viene bien" not in low
    assert "queda bien" in low
    assert "10" not in out
    assert "15" not in out
    assert "minuto" not in low


def test_strip_invented_how_they_manage_hook():
    body = (
        "Hola Eduardo,\n\n"
        "Soy Joaquin de CostGuard.\n\n"
        "Vi que sos Director en Revista Prescribe y me llamó la atención "
        "cómo manejan sus documentos internos.\n\n"
        "Con Contractia unificamos el ciclo documental.\n\n"
        "¿Te queda bien una llamada esta semana?"
    )
    out = strip_invented_observation_hooks(body)
    low = out.lower()
    assert "llamó la atención" not in low
    assert "manejan sus documentos" not in low
    assert "vi que sos director" in low
    assert "contractia" in low
