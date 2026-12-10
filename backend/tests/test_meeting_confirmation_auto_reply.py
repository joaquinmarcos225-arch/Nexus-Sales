"""Confirmación post-agenda: no cancelar el mail «te agendé» por silence meeting_booked."""

from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

from app.services import inbound_auto_reply as iar


def test_allow_meeting_confirmation_despite_silence():
    planned = {
        "subject": "Nexus Sales",
        "body": "Listo Eduardo, te agendé…",
        "is_meeting_confirmation": True,
    }
    assert iar._allow_meeting_confirmation_despite_silence("meeting_booked", planned)
    assert iar._allow_meeting_confirmation_despite_silence("meeting_done", planned)
    assert not iar._allow_meeting_confirmation_despite_silence(
        "meeting_booked",
        {"body": "hola", "is_meeting_confirmation": False},
    )
    assert not iar._allow_meeting_confirmation_despite_silence("meeting_booked", None)
    assert not iar._allow_meeting_confirmation_despite_silence("manual_pause", planned)
    assert not iar._allow_meeting_confirmation_despite_silence(None, planned)


def test_whatsapp_closing_reply_detected_for_silence_bypass():
    """WA: el texto de confirmación se reconoce para no abortar el send Meow."""
    from app.services.meeting_scheduling_extras import looks_like_booking_closing_reply

    assert looks_like_booking_closing_reply(
        "Listo Ivan, te agendé para el martes 1/12 a las 11:00.\n\nTe mandé la invitación a bragaivan788@gmail.com"
    )
    assert not looks_like_booking_closing_reply("Genial, ¿me pasás tu mail?")
    # Pedir mail ≠ cierre: no marcar meeting_booked (regresión Ivan 12:19).
    assert not looks_like_booking_closing_reply(
        "Genial, hoy a las 16:00 entonces.\n\n"
        "¿Te mando la invitación a bragaivan788@gmail.com o preferís otro mail?"
    )


def test_si_a_ese_recovers_slot_from_ask_email_outbound(monkeypatch):
    """Sin pending: «si a ese» retoma el horario del ask-email y bookea (regresión Ivan)."""
    from datetime import datetime, timezone

    from app.services import commercial_conversation_state as ccs
    from app.services import meeting_scheduling_extras as extras

    monkeypatch.setattr(extras, "chat_channel_active", lambda: True)
    booked_slots: list[datetime] = []

    def _fake_book(db, **kwargs):
        booked_slots.append(kwargs["slot"])
        return {
            "calendar_created": True,
            "google_calendar_event_id": "evt-ivan-si-a-ese",
            "confirmation_reply": "Listo Ivan, te agendé.\n\nTe mandé la invitación a bragaivan788@gmail.com\n\nGracias Ivan, nos vemos ahí.",
        }

    monkeypatch.setattr(
        "app.services.meeting_booking._book_with_calendar_availability",
        _fake_book,
    )
    monkeypatch.setattr(
        "app.services.meeting_booking._active_meeting_row",
        lambda *_a, **_k: None,
    )

    ask = (
        "Genial, el miércoles 2/12 a las 15:00 entonces.\n\n"
        "¿Te mando la invitación a bragaivan788@gmail.com o preferís otro mail?"
    )
    outbound = SimpleNamespace(id=99, message=ask, direction="outbound", channel="whatsapp")
    prospect = SimpleNamespace(
        id=180,
        name="Ivan Braga",
        email="bragaivan788@gmail.com",
        status="contacted",
        meeting_scheduling_state=None,
        email_source=None,
    )
    extras.mark_proposed_invite_email(prospect, "bragaivan788@gmail.com")
    # Sin pending_slot a propósito (estado pisado entre ask-email y confirm).
    campaign = SimpleNamespace(
        id=1,
        company_id=1,
        seller_id=6,
        timezone="America/Argentina/Buenos_Aires",
        calendar_link=None,
        available_hours=None,
        seller=None,
    )
    db = MagicMock()
    db.scalars.return_value.all.return_value = [outbound]
    db.get.return_value = None

    decision = ccs.try_advance_meeting_booking(
        db,
        campaign=campaign,
        prospect=prospect,
        inbound_text="si a ese",
        testing=True,
    )
    assert decision is not None
    assert decision.action == "booked", (decision.action, decision.notes, decision.reply_body)
    assert booked_slots
    local = booked_slots[0].astimezone(timezone.utc)
    assert local.month == 12 and local.day == 2


def test_chat_agendemos_does_not_book_without_slot_and_email(monkeypatch):
    """Chat: «agendemos» / «semana que viene» no agenda; pide día/hora concreto."""
    from app.services import commercial_conversation_state as ccs
    from app.services import meeting_scheduling_extras as extras

    monkeypatch.setattr(extras, "chat_channel_active", lambda: True)
    prospect = SimpleNamespace(
        id=180,
        name="Ivan Braga",
        email="bragaivan788@gmail.com",
        status="contacted",
        meeting_scheduling_state=None,
    )
    campaign = SimpleNamespace(
        id=1,
        company_id=1,
        seller_id=6,
        timezone="America/Argentina/Buenos_Aires",
        calendar_link=None,
        available_hours=None,
        seller=None,
    )
    db = MagicMock()
    db.scalars.return_value.all.return_value = []
    db.get.return_value = None

    for text in ("agendemos", "De la semana próxima", "Semana que viene"):
        decision = ccs.try_advance_meeting_booking(
            db, campaign=campaign, prospect=prospect, inbound_text=text, testing=True
        )
        assert decision is not None, text
        assert decision.action == "ask_slot", (text, decision.action, decision.notes)
        assert decision.action != "booked"


def test_pending_slot_semana_proxima_asks_concrete_day(monkeypatch):
    """Con pending de hoy: «semana próxima» limpia pending y pide día/hora (no bookea)."""
    from datetime import datetime, timedelta, timezone

    from app.services import meeting_scheduling_extras as extras
    from app.services.inbound_turn_orchestrator import _scheduling_extras_turn

    monkeypatch.setattr(extras, "chat_channel_active", lambda: True)
    monkeypatch.setattr(
        "app.services.meeting_booking._active_meeting_row",
        lambda *_a, **_k: None,
    )
    monkeypatch.setattr(
        "app.services.commercial_conversation_state.try_advance_meeting_booking",
        lambda *_a, **_k: None,
    )
    prospect = SimpleNamespace(
        id=180,
        name="Ivan Braga",
        email="bragaivan788@gmail.com",
        status="contacted",
        meeting_scheduling_state=None,
    )
    future_slot = datetime.now(timezone.utc) + timedelta(days=3)
    extras.remember_pending_slot(
        prospect,
        future_slot,
        duration=30,
        is_reschedule=False,
    )
    campaign = SimpleNamespace(
        id=1,
        company_id=1,
        seller_id=6,
        timezone="America/Argentina/Buenos_Aires",
        calendar_link=None,
        available_hours=None,
        seller=None,
    )
    db = MagicMock()
    db.get.return_value = None
    decision = _scheduling_extras_turn(
        db,
        campaign=campaign,
        prospect=prospect,
        body="De la semana próxima",
        testing=True,
    )
    assert decision is not None
    assert decision.action == "ask_slot"
    assert extras.pending_slot(prospect) is None


def test_email_window_keeps_parked_booking_confirmation_lock():
    """Regresión Ivan: window=mail no debe descartar el «te agendé» parkado."""
    from app.services.meeting_scheduling_extras import looks_like_booking_closing_reply

    window = "bragaivan788@gmail.com"
    locked = (
        "Listo Ivan, te agendé para el martes 1/12 a las 11:00.\n\n"
        "Te mandé la invitación a bragaivan788@gmail.com"
    )
    allow_meeting_confirmation = True
    kept = locked
    if (
        window
        and locked
        and not (
            allow_meeting_confirmation
            or looks_like_booking_closing_reply(locked)
        )
    ):
        kept = ""
    assert kept == locked

    # FU normal con window: sí se descarta un lock que no es confirmación.
    normal_lock = "¿Te queda bien esta semana?"
    kept2 = normal_lock
    if (
        window
        and normal_lock
        and not (
            False
            or looks_like_booking_closing_reply(normal_lock)
        )
    ):
        kept2 = ""
    assert kept2 == ""


def test_whatsapp_assist_status_accepts_auto_pending():
    from app.schemas.whatsapp_assisted import WhatsAppAssistTaskRead

    row = WhatsAppAssistTaskRead(
        prospect_id=1,
        prospect_name="Ivan",
        company_name=None,
        phone_digits="5491100000000",
        message="Listo",
        assist_status="auto_pending",
    )
    assert row.assist_status == "auto_pending"


def test_planned_reply_reads_in_progress_task():
    """Tras claim pending→in_progress el worker aún debe ver el body planificado."""
    mid = "1a1fe7186e8c05c0"
    notes = json.dumps(
        {
            "inbound_gmail_message_id": mid,
            "channel": "email",
            "v": 1,
            "planned": {
                "subject": "Nexus Sales",
                "body": "Te agendé para el lunes.",
                "is_meeting_confirmation": True,
            },
        }
    )
    task = SimpleNamespace(
        prospect_id=177,
        task_kind=iar.TASK_KIND_INBOUND_AUTO_REPLY,
        status="in_progress",
        notes=notes,
    )
    db = MagicMock()
    db.scalars.return_value.all.return_value = [task]
    planned = iar._planned_reply(db, 177, mid)
    assert planned is not None
    assert planned["is_meeting_confirmation"] is True
    assert "Te agendé" in planned["body"]


def test_planned_reply_ignores_other_inbound_mid():
    notes = json.dumps(
        {
            "inbound_gmail_message_id": "other-mid",
            "planned": {"body": "otro", "is_meeting_confirmation": True},
        }
    )
    task = SimpleNamespace(
        prospect_id=1,
        task_kind=iar.TASK_KIND_INBOUND_AUTO_REPLY,
        status="pending",
        notes=notes,
    )
    db = MagicMock()
    db.scalars.return_value.all.return_value = [task]
    assert iar._planned_reply(db, 1, "wanted-mid") is None
