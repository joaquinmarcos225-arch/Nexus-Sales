from datetime import UTC, datetime
from types import SimpleNamespace

from app.services import calendar_cta

BODY = (
    "Hola Laura, ¿cómo estás?\n"
    "Soy Joaquín de CostGuard. Te escribo por tu rol como Gerente Comercial en Acme.\n\n"
    "Con Nexus Sales incrementamos reuniones comerciales.\n\n"
    "¿Te gustaría una reunión breve para ver si les sirve?\n\n"
    "Saludos,\nJoaquín"
)

# Martes 20/10/2026 10:00 y 10:30, miércoles 21/10 15:00 (hora Buenos Aires = UTC-3)
SLOTS = [
    datetime(2026, 10, 20, 13, 0, tzinfo=UTC),
    datetime(2026, 10, 20, 13, 30, tzinfo=UTC),
    datetime(2026, 10, 21, 18, 0, tzinfo=UTC),
]


def test_whatsapp_first_touch_drops_email_signoff():
    from app.services.whatsapp_reply_compose import strip_whatsapp_email_signature

    q = "¿Te queda bien el martes 20 a las 10:00 o el miércoles 21 a las 15:00 para una llamada breve?"
    out = calendar_cta.replace_meeting_question(BODY, q)
    cleaned = strip_whatsapp_email_signature(out)
    assert "Saludos" not in cleaned
    assert not cleaned.rstrip().endswith("Joaquín")
    assert q in cleaned


def test_question_offers_two_different_days():
    q = calendar_cta.slots_question(SLOTS, "America/Argentina/Buenos_Aires")
    assert q == "¿Te queda bien el martes 20 a las 10:00 o el miércoles 21 a las 15:00 para una llamada breve?"


def test_prefers_mid_morning_over_first_nine():
    nine_and_ten = [
        datetime(2026, 10, 20, 12, 0, tzinfo=UTC),  # mar 9:00
        datetime(2026, 10, 20, 13, 0, tzinfo=UTC),  # mar 10:00
        datetime(2026, 10, 21, 12, 0, tzinfo=UTC),  # mié 9:00
        datetime(2026, 10, 21, 18, 0, tzinfo=UTC),  # mié 15:00
    ]
    q = calendar_cta.slots_question(nine_and_ten, "America/Argentina/Buenos_Aires")
    assert "10:00" in q
    assert "15:00" in q
    assert "9:00" not in q


def test_same_day_slots_are_spread_apart():
    same_day = [datetime(2026, 10, 15, 20, 0, tzinfo=UTC), datetime(2026, 10, 15, 20, 30, tzinfo=UTC),
                datetime(2026, 10, 15, 21, 0, tzinfo=UTC), datetime(2026, 10, 15, 13, 0, tzinfo=UTC)]
    q = calendar_cta.slots_question(same_day, "America/Argentina/Buenos_Aires")
    assert q == "¿Te queda bien el jueves 15 a las 10:00 o el jueves 15 a las 17:00 para una llamada breve?"


def test_replaces_only_the_meeting_question():
    q = "¿Te queda bien el martes 20 a las 10:00?"
    out = calendar_cta.replace_meeting_question(BODY, q)
    assert "¿Te gustaría una reunión breve" not in out
    assert q in out
    assert out.startswith("Hola Laura, ¿cómo estás?")
    assert out.endswith("Saludos,\nJoaquín")


Q = "¿Te queda bien el viernes 16 a las 09:00 o el lunes 19 a las 09:00 para una llamada breve?"


def test_greeting_question_is_never_replaced():
    body = (
        "Hola Mia, ¿cómo estás?\n\n"
        "Soy Joaquin. Te escribo por tu lugar como SDR en Humand.\n\n"
        "Con Nexus Sales ayudamos a conseguir más reuniones.\n\n"
        "Si querés lo vemos rápido en una llamada corta."
    )
    out = calendar_cta.replace_meeting_question(body, Q)
    assert out.startswith("Hola Mia, ¿cómo estás?\n\nSoy Joaquin.")
    assert out.endswith(Q)
    assert "Si querés lo vemos" not in out


def test_closing_without_meeting_ask_keeps_it_and_adds_question():
    body = "Hola Mia, ¿cómo estás?\n\nCon Nexus Sales ayudamos a conseguir más reuniones.\n\nSaludos,\nJoaquin"
    out = calendar_cta.replace_meeting_question(body, Q)
    assert out == (
        "Hola Mia, ¿cómo estás?\n\nCon Nexus Sales ayudamos a conseguir más reuniones.\n\n"
        f"{Q}\n\nSaludos,\nJoaquin"
    )


def test_whatsapp_message_without_signature():
    body = "Hola Ivan, ¿cómo estás?\n\nSoy Joaquin, de CostGuard.\n\n¿Te sirve una llamada de 15 minutos?"
    out = calendar_cta.replace_meeting_question(body, Q)
    assert out == f"Hola Ivan, ¿cómo estás?\n\nSoy Joaquin, de CostGuard.\n\n{Q}"


def test_without_calendar_message_is_untouched(monkeypatch):
    monkeypatch.setattr(calendar_cta, "free_slots_for_campaign", lambda db, campaign, count=8: [])
    camp = SimpleNamespace(id=1, timezone=None)
    assert calendar_cta.with_calendar_slots(None, campaign=camp, body=BODY) == BODY


def test_seller_style_whatsapp_still_gets_calendar_slots(monkeypatch):
    """Mi estilo no debe saltarse los horarios reales."""
    monkeypatch.setattr(calendar_cta, "free_slots_for_campaign", lambda db, campaign, count=8: SLOTS)
    camp = SimpleNamespace(id=1, timezone="America/Argentina/Buenos_Aires")
    body = (
        "Hola [Nombre], soy [SDR] de [Tuempresa].\n\n"
        "Trabajamos con equipos como [Empresa] para conseguir más reuniones.\n\n"
        "¿Tenés 15 minutos esta semana?"
    )
    out = calendar_cta.with_calendar_slots(None, campaign=camp, body=body)
    assert "el martes 20 a las 10:00 o el miércoles 21 a las 15:00" in out
    assert "¿Tenés 15 minutos esta semana?" not in out


def test_with_calendar_uses_free_slots(monkeypatch):
    monkeypatch.setattr(calendar_cta, "free_slots_for_campaign", lambda db, campaign, count=8: SLOTS)
    camp = SimpleNamespace(id=1, timezone="America/Argentina/Buenos_Aires")
    out = calendar_cta.with_calendar_slots(None, campaign=camp, body=BODY)
    assert "el martes 20 a las 10:00 o el miércoles 21 a las 15:00" in out


def test_with_calendar_remembers_offered_slots_on_prospect(monkeypatch):
    from datetime import timedelta

    from app.services import meeting_scheduling_extras as extras

    # Futuros relativos a ahora: offered_slots descarta horarios pasados.
    base = datetime.now(UTC).replace(minute=0, second=0, microsecond=0) + timedelta(days=2)
    # Empujar a martes / miércoles locales AR para el pick por nombre de día.
    from zoneinfo import ZoneInfo

    tz = ZoneInfo("America/Argentina/Buenos_Aires")
    local = base.astimezone(tz)
    days_to_tue = (1 - local.weekday()) % 7
    if days_to_tue == 0:
        days_to_tue = 7
    tue = (local + timedelta(days=days_to_tue)).replace(hour=10, minute=0)
    wed = (tue + timedelta(days=1)).replace(hour=15, minute=0)
    future = [tue.astimezone(UTC), wed.astimezone(UTC)]
    monkeypatch.setattr(calendar_cta, "free_slots_for_campaign", lambda db, campaign, count=8: future)
    camp = SimpleNamespace(id=1, timezone="America/Argentina/Buenos_Aires")
    prospect = SimpleNamespace(meeting_scheduling_state=None)
    calendar_cta.with_calendar_slots(None, campaign=camp, body=BODY, prospect=prospect)
    offered = extras.offered_slots(prospect)
    assert len(offered) == 2
    picked = extras.pick_offered_slot(
        "El martes a esa hr esta bien.",
        offered,
        timezone="America/Argentina/Buenos_Aires",
    )
    assert picked == offered[0]
