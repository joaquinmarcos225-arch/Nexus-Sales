"""Hard stop: reunión agendada / pausa manual del SDR → Nexus no auto-contesta."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.services import meeting_scheduling_extras as extras
from app.services.meeting_scheduling_extras import auto_reply_silenced


def _prospect(**kw):
    base = dict(
        status="contacted",
        ai_paused=False,
        meeting_scheduling_state=None,
        sequence_paused=True,
    )
    base.update(kw)
    return SimpleNamespace(**base)


def test_auto_pause_by_inbound_does_not_silence():
    """Pausa automática por respuesta: la IA puede seguir conversando."""
    p = _prospect(sequence_paused=True)
    assert auto_reply_silenced(p) is None


def test_manual_pause_silences():
    p = _prospect()
    extras._save(p, {"manual_pause": True})
    assert auto_reply_silenced(p) == "manual_pause"


def test_meeting_booked_status_silences_inbound():
    """Status meeting_booked = reunión confirmada: no leer ni auto-contestar más."""
    p = _prospect(status="meeting_booked")
    assert extras.should_ignore_inbound_after_meeting(p) == "meeting_booked"
    assert auto_reply_silenced(p) == "meeting_booked"


def test_chat_closed_flag_silences():
    p = _prospect(status="meeting_booked")
    extras.close_chat_after_booking(p)
    assert auto_reply_silenced(p) == "meeting_booked"
    assert extras.should_ignore_inbound_after_meeting(p) == "meeting_booked"


def test_stale_commercial_reunion_agendada_alone_does_not_silence():
    """commercial_state pegado tras reiniciar secuencia no debe matar inbound (Mia)."""
    p = _prospect(status="interested", commercial_state="reunion_agendada")
    assert extras.should_ignore_inbound_after_meeting(p) is None
    assert auto_reply_silenced(p) is None


def test_ignore_inbound_when_sequence_group_reuniones():
    p = _prospect(status="interested", sequence_group="reuniones")
    assert extras.should_ignore_inbound_after_meeting(p) == "meeting_booked"


def test_pending_invite_still_allows_inbound_read():
    """Calendar OK pero sin cierre: todavía puede mandar el Te agendé."""
    p = _prospect(status="interested", commercial_state="reunion_pendiente")
    assert extras.should_ignore_inbound_after_meeting(p) is None
    assert auto_reply_silenced(p) is None


def test_looks_like_booking_closing_reply():
    assert extras.looks_like_booking_closing_reply(
        "Listo Mia, te agendé para el jueves.\n\n"
        "Te mandé la invitación a a@b.com (con Meet).\n\n"
        "Gracias Mia, nos vemos ahí."
    )
    assert not extras.looks_like_booking_closing_reply("¿Me pasás tu mail?")


def test_deliver_skips_on_manual_pause():
    from app.services.whatsapp_inbound_auto_reply import deliver_whatsapp_auto_reply_for_inbound

    prospect = _prospect(id=7, sequence_started_at=datetime.now(UTC))
    extras._save(prospect, {"manual_pause": True})
    campaign = SimpleNamespace(
        id=1,
        company_id=1,
        seller_id=1,
        automation_paused=False,
        allowed_channels=["whatsapp"],
    )
    db = MagicMock()
    db.get.return_value = None
    with patch(
        "app.services.inbound_auto_reply.inbound_auto_reply_enabled", return_value=True
    ), patch(
        "app.services.inbound_auto_reply.get_auto_reply_receipt", return_value=None
    ), patch(
        "app.services.inbound_auto_reply.record_auto_reply_receipt"
    ), patch(
        "app.services.inbound_auto_reply.log_auto_reply_outcome_to_activity"
    ):
        out = deliver_whatsapp_auto_reply_for_inbound(
            db,
            campaign=campaign,
            prospect=prospect,
            inbound_id="mid-1",
            inbound_plain="hola",
            allow_meow_send=True,
        )
    assert out == "skipped"
