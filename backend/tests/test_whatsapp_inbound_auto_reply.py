"""Auto-reply WhatsApp: programa envío Cloud API o deja borrador."""

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.models.enums import InboundReplyMode
from app.services.whatsapp_inbound_auto_reply import deliver_whatsapp_auto_reply_for_inbound


def _campaign(**kwargs):
    base = dict(
        id=4,
        company_id=1,
        seller_id=6,
        automation_paused=False,
        inbound_reply_mode=InboundReplyMode.auto_send.value,
        inbound_reply_delay_minutes=2,
        allowed_channels=["whatsapp", "email", "linkedin"],
        calendar_link="",
        product=SimpleNamespace(
            name="Nexus Sales",
            description="Outbound asistido",
            value_proposition="Más reuniones",
        ),
    )
    base.update(kwargs)
    return SimpleNamespace(**base)


def _prospect(**kwargs):
    base = dict(
        id=10,
        company_id=1,
        name="Ana",
        status="contacted",
        ai_paused=False,
        phone="5491112345678",
        whatsapp="5491112345678",
        interest_level="high",
        sequence_started_at=datetime.now(UTC),
        meeting_scheduling_state=None,
        sequence_paused=False,
        whatsapp_assisted_draft="Dale, te confirmo un horario.",
    )
    base.update(kwargs)
    return SimpleNamespace(**base)


def _brain_reply(body: str = "Dale Ana, el martes a las 15 te viene bien."):
    return SimpleNamespace(
        action="reply",
        reply_body=body,
        skip_reason=None,
        should_skip=False,
        used_agent=False,
        agent_trace=[],
        reply_objective="agendar",
        meeting_booking=None,
    )


def _db():
    db = MagicMock()
    db.get.return_value = SimpleNamespace(global_automation_stop=False)
    # Policy WA: ya hubo outbound Nexus; queries de historial vacías.
    db.scalar.return_value = 1
    db.scalars.return_value.first.return_value = None
    db.scalars.return_value.all.return_value = []
    return db


def test_whatsapp_auto_reply_schedules_when_cloud_and_auto_send(monkeypatch):
    monkeypatch.setenv("NEXUS_INBOUND_AUTO_REPLY", "1")
    monkeypatch.setenv("NEXUS_AUTO_SEND_ENABLED", "1")
    db = _db()
    campaign = _campaign()
    prospect = _prospect()

    with patch(
        "app.services.whatsapp_inbound_auto_reply.iar.already_auto_replied",
        return_value=False,
    ), patch(
        "app.services.whatsapp_inbound_auto_reply.iar.get_auto_reply_receipt",
        return_value=None,
    ), patch(
        "app.services.whatsapp_inbound_auto_reply.iar.record_auto_reply_receipt",
    ), patch(
        "app.services.whatsapp_inbound_auto_reply.is_whatsapp_cloud_api_enabled",
        return_value=True,
    ), patch(
        "app.services.whatsapp_inbound_auto_reply.iar.schedule_inbound_auto_send",
        return_value=77,
    ) as sched, patch(
        "app.services.whatsapp_inbound_auto_reply.iar.should_force_draft_only",
        return_value=False,
    ), patch(
        "app.services.whatsapp_inbound_auto_reply.park_draft_for_auto_send",
    ) as park, patch(
        "app.services.nexus_brain.run_inbound_brain_turn",
        return_value=_brain_reply(),
    ):
        out = deliver_whatsapp_auto_reply_for_inbound(
            db,
            campaign=campaign,
            prospect=prospect,
            inbound_id="wamid.ABC",
            inbound_plain="¿Pueden el martes 15hs?",
            allow_meta_send=True,
        )
    assert out == "scheduled"
    sched.assert_called_once()
    assert sched.call_args.kwargs["channel"] == "whatsapp"
    park.assert_called_once()


def test_whatsapp_auto_reply_draft_when_cloud_api_off(monkeypatch):
    monkeypatch.setenv("NEXUS_INBOUND_AUTO_REPLY", "1")
    monkeypatch.setenv("NEXUS_AUTO_SEND_ENABLED", "1")
    db = _db()
    campaign = _campaign()
    prospect = _prospect()

    with patch(
        "app.services.whatsapp_inbound_auto_reply.iar.already_auto_replied",
        return_value=False,
    ), patch(
        "app.services.whatsapp_inbound_auto_reply.iar.get_auto_reply_receipt",
        return_value=None,
    ), patch(
        "app.services.whatsapp_inbound_auto_reply.iar.record_auto_reply_receipt",
    ) as record, patch(
        "app.services.whatsapp_inbound_auto_reply.is_whatsapp_cloud_api_enabled",
        return_value=False,
    ), patch(
        "app.services.whatsapp_inbound_auto_reply.iar.schedule_inbound_auto_send",
    ) as sched, patch(
        "app.services.whatsapp_assisted_service.mark_draft_suggested",
    ) as mark, patch(
        "app.services.nexus_brain.run_inbound_brain_turn",
        return_value=_brain_reply("Hola Ana, me alegra el interés."),
    ):
        out = deliver_whatsapp_auto_reply_for_inbound(
            db,
            campaign=campaign,
            prospect=prospect,
            inbound_id="wamid.XYZ",
            inbound_plain="Hola, me interesa",
        )
    assert out == "draft"
    sched.assert_not_called()
    mark.assert_called_once()
    record.assert_called()


def test_assisted_path_never_autosends_even_with_cloud_api(monkeypatch):
    """WhatsApp Web / extensión: generar borrador en Nexus, nunca enviar solo."""
    monkeypatch.setenv("NEXUS_INBOUND_AUTO_REPLY", "1")
    monkeypatch.setenv("NEXUS_AUTO_SEND_ENABLED", "1")
    db = _db()
    campaign = _campaign()
    prospect = _prospect()

    with patch(
        "app.services.whatsapp_inbound_auto_reply.iar.already_auto_replied",
        return_value=False,
    ), patch(
        "app.services.whatsapp_inbound_auto_reply.iar.get_auto_reply_receipt",
        return_value=None,
    ), patch(
        "app.services.whatsapp_inbound_auto_reply.iar.record_auto_reply_receipt",
    ), patch(
        "app.services.whatsapp_inbound_auto_reply.is_whatsapp_cloud_api_enabled",
        return_value=True,
    ), patch(
        "app.services.whatsapp_inbound_auto_reply.iar.schedule_inbound_auto_send",
    ) as sched, patch(
        "app.services.whatsapp_inbound_auto_reply.send_text_message",
    ) as send, patch(
        "app.services.whatsapp_assisted_service.mark_draft_suggested",
    ), patch(
        "app.services.nexus_brain.run_inbound_brain_turn",
        return_value=_brain_reply("Me alegra el interés, Ana."),
    ):
        out = deliver_whatsapp_auto_reply_for_inbound(
            db,
            campaign=campaign,
            prospect=prospect,
            inbound_id="wa-hash:abc",
            inbound_plain="Me interesa",
            allow_meta_send=False,
        )
    assert out == "draft"
    sched.assert_not_called()
    send.assert_not_called()


def test_whatsapp_auto_send_immediate_uses_cloud_api(monkeypatch):
    monkeypatch.setenv("NEXUS_INBOUND_AUTO_REPLY", "1")
    monkeypatch.setenv("NEXUS_AUTO_SEND_ENABLED", "1")
    db = _db()
    campaign = _campaign()
    prospect = _prospect()

    with patch(
        "app.services.whatsapp_inbound_auto_reply.iar.already_auto_replied",
        return_value=False,
    ), patch(
        "app.services.whatsapp_inbound_auto_reply.iar.get_auto_reply_receipt",
        return_value=None,
    ), patch(
        "app.services.whatsapp_inbound_auto_reply.iar.record_auto_reply_receipt",
    ), patch(
        "app.services.whatsapp_inbound_auto_reply.is_whatsapp_cloud_api_enabled",
        return_value=True,
    ), patch(
        "app.services.whatsapp_inbound_auto_reply.iar.should_force_draft_only",
        return_value=False,
    ), patch(
        "app.services.whatsapp_inbound_auto_reply.dsl.can_send",
        return_value=True,
    ), patch(
        "app.services.whatsapp_inbound_auto_reply.normalize_whatsapp_digits",
        return_value="5491112345678",
    ), patch(
        "app.services.whatsapp_inbound_auto_reply.send_text_message",
        return_value={"whatsapp_message_id": "wamid.OUT"},
    ) as send, patch(
        "app.services.whatsapp_inbound_auto_reply.followup_engine.record_ai_outbound",
    ), patch(
        "app.services.whatsapp_inbound_auto_reply.mseq._append_log",
    ), patch(
        "app.services.nexus_brain.run_inbound_brain_turn",
        return_value=_brain_reply("Perfecto Ana, te agendo."),
    ):
        out = deliver_whatsapp_auto_reply_for_inbound(
            db,
            campaign=campaign,
            prospect=prospect,
            inbound_id="wamid.IN",
            inbound_plain="Perfecto, agendemos",
            force_immediate=True,
            allow_meta_send=True,
        )
    assert out == "sent"
    send.assert_called_once()
