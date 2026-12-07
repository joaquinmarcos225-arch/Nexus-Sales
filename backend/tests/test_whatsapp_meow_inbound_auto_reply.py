"""Meow inbound → auto-reply nativo (sin Cloud API)."""

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.models.enums import InboundReplyMode
from app.services.whatsapp_inbound_auto_reply import deliver_whatsapp_auto_reply_for_inbound


def _brain_reply(body: str = "Gracias, te cuento en breve."):
    return SimpleNamespace(
        action="reply",
        reply_body=body,
        should_skip=False,
        skip_reason=None,
        used_agent=False,
        agent_trace=[],
    )


def _campaign(**kwargs):
    base = dict(
        id=5,
        company_id=1,
        seller_id=14,
        automation_paused=False,
        inbound_reply_mode=InboundReplyMode.auto_send.value,
        inbound_reply_delay_minutes=0,
        allowed_channels=["whatsapp", "email", "linkedin"],
        calendar_link="",
    )
    base.update(kwargs)
    return SimpleNamespace(**base)


def _prospect(**kwargs):
    base = dict(
        id=65,
        company_id=1,
        name="Odille",
        status="contacted",
        ai_paused=False,
        phone="5491158071674",
        whatsapp="5491158071674",
        interest_level="high",
        whatsapp_assisted_draft=None,
        sequence_paused=True,
        sequence_started_at=datetime(2026, 1, 1, tzinfo=UTC),
        meeting_scheduling_state=None,
    )
    base.update(kwargs)
    return SimpleNamespace(**base)


def _session(**kwargs):
    base = dict(
        session_uuid="sess-1",
        company_id=1,
        user_id=14,
        status="connected",
    )
    base.update(kwargs)
    return SimpleNamespace(**base)


def test_recover_skips_scheduled_receipts():
    from datetime import UTC, datetime, timedelta

    from app.services.whatsapp_inbound_auto_reply import _whatsapp_inbound_still_needs_reply

    db = MagicMock()
    inbound = SimpleNamespace(
        prospect_id=67,
        created_at=datetime.now(UTC) - timedelta(seconds=5),
        whatsapp_message_id="meow:WAIT",
    )
    rec = SimpleNamespace(outcome="scheduled")
    db.scalar.return_value = 0
    db.get.return_value = _prospect(name="Odille")
    with patch(
        "app.services.whatsapp_inbound_auto_reply.iar.get_auto_reply_receipt",
        return_value=rec,
    ):
        assert _whatsapp_inbound_still_needs_reply(db, inbound) is False


def test_recover_skips_scheduled_even_after_min_wait():
    from datetime import UTC, datetime, timedelta

    from app.services.whatsapp_inbound_auto_reply import _whatsapp_inbound_still_needs_reply

    db = MagicMock()
    inbound = SimpleNamespace(
        prospect_id=67,
        created_at=datetime.now(UTC) - timedelta(seconds=90),
        whatsapp_message_id="meow:WAIT90",
    )
    rec = SimpleNamespace(outcome="scheduled")
    db.scalar.return_value = 0
    db.get.return_value = _prospect(name="Odille")
    with patch(
        "app.services.whatsapp_inbound_auto_reply.iar.get_auto_reply_receipt",
        return_value=rec,
    ):
        assert _whatsapp_inbound_still_needs_reply(db, inbound) is False


def test_recover_skips_while_prospect_is_typing():
    from datetime import UTC, datetime, timedelta

    from app.services.whatsapp_inbound_auto_reply import _whatsapp_inbound_still_needs_reply

    db = MagicMock()
    inbound = SimpleNamespace(
        prospect_id=67,
        created_at=datetime.now(UTC) - timedelta(seconds=90),
        whatsapp_message_id="meow:TYPING",
    )
    rec = SimpleNamespace(outcome="failed")
    db.scalar.return_value = 0
    db.get.return_value = _prospect(name="Odille")
    with patch(
        "app.services.whatsapp_inbound_auto_reply.iar.get_auto_reply_receipt",
        return_value=rec,
    ), patch(
        "app.services.whatsapp_humanize.prospect_is_composing",
        return_value=True,
    ), patch(
        "app.services.whatsapp_assisted_service.prospect_whatsapp_digits",
        return_value="5491158071674",
    ):
        assert _whatsapp_inbound_still_needs_reply(db, inbound) is False


def test_stale_mail_ask_lock_dropped_on_curious():
    from app.services.whatsapp_inbound_auto_reply import _usable_locked_reply

    assert _usable_locked_reply(
        "Genial, mañana a las 11:00 entonces.\n\n¿Me pasás tu mail así te mando la invitación?",
        inbound_plain="Esta bien, era para saber nada mas.",
    ) == ""


def test_recover_skips_qa_and_stale_inbounds():
    from datetime import UTC, datetime, timedelta

    from app.services.inbound_reply_limits import leftover_qa_inbound_id, leftover_qa_whatsapp_prospect
    from app.services.whatsapp_inbound_auto_reply import _whatsapp_inbound_still_needs_reply

    assert leftover_qa_whatsapp_prospect(_prospect(name="WA QA Clean"))
    assert leftover_qa_inbound_id("meow:qa-10-recuperar-f47f62c0")
    db = MagicMock()
    inbound = SimpleNamespace(
        prospect_id=66,
        created_at=datetime.now(UTC) - timedelta(hours=3),
        whatsapp_message_id="meow:qa-10-recuperar-x",
    )
    db.scalar.return_value = 0
    db.get.return_value = _prospect(name="WA QA Clean", email="wa.qa.clean@costguard.com.ar")
    assert _whatsapp_inbound_still_needs_reply(db, inbound) is False


def test_recover_sends_failed_unanswered_inbound(monkeypatch):
    from app.services.whatsapp_inbound_auto_reply import recover_unanswered_whatsapp_inbounds

    inbound = SimpleNamespace(
        id=63,
        prospect_id=67,
        campaign_id=5,
        direction="inbound",
        channel="whatsapp",
        created_at=__import__("datetime").datetime.now(__import__("datetime").UTC),
        whatsapp_message_id="meow:NEED",
        message="[WhatsApp · respuesta real]\nAntes de agendar, como funciona?",
    )
    db = MagicMock()
    db.scalars.return_value.all.return_value = [inbound]
    db.get.side_effect = lambda model, pk: (
        _prospect() if getattr(model, "__name__", "") == "Prospect" else _campaign()
    )
    monkeypatch.setattr(
        "app.services.whatsapp_inbound_auto_reply._whatsapp_inbound_still_needs_reply",
        lambda *a, **k: True,
    )
    monkeypatch.setattr(
        "app.services.whatsapp_meow_sequence.seller_connected_meow_session",
        lambda *a, **k: _session(),
    )
    monkeypatch.setattr(
        "app.services.whatsapp_inbound_auto_reply.deliver_whatsapp_auto_reply_for_inbound",
        lambda *a, **k: "sent",
    )
    assert recover_unanswered_whatsapp_inbounds(db) == 1


def test_stale_helpdesk_locked_reply_is_discarded():
    from app.services.whatsapp_inbound_auto_reply import _usable_locked_reply

    assert _usable_locked_reply(
        "Jaj no Odille, te escribo yo, Joaquin. ¿En qué te puedo ayudar?",
        inbound_plain="Sos una IA?",
    ) == ""
    assert "horario" in _usable_locked_reply(
        "Jaj no Odille, te escribo yo, Joaquín. ¿Qué día y horario te quedan cómodos para una charla corta?",
        inbound_plain="Sos una IA?",
    ).lower()


def test_meow_auto_reply_schedules_human_wait(monkeypatch):
    monkeypatch.setenv("NEXUS_INBOUND_AUTO_REPLY", "1")
    monkeypatch.delenv("NEXUS_AUTO_SEND_ENABLED", raising=False)
    monkeypatch.setenv("NEXUS_MEOW_INBOUND_AUTO_SEND", "1")
    db = MagicMock()
    db.get.return_value = SimpleNamespace(global_automation_stop=False)
    campaign = _campaign()
    prospect = _prospect()
    meow = _session()

    with patch(
        "app.services.whatsapp_inbound_auto_reply.iar.already_auto_replied",
        return_value=False,
    ), patch(
        "app.services.whatsapp_inbound_auto_reply.iar.get_auto_reply_receipt",
        return_value=None,
    ), patch(
        "app.services.whatsapp_inbound_auto_reply._outbound_auto_reply_exists",
        return_value=False,
    ), patch(
        "app.services.whatsapp_inbound_auto_reply.load_whatsapp_inbound_window",
        return_value="",
    ), patch(
        "app.services.inbound_reply_limits.sequence_ai_reply_cap_reached",
        return_value=(False, 0, 10),
    ), patch(
        "app.services.nexus_brain.run_inbound_brain_turn",
        return_value=_brain_reply(),
    ), patch(
        "app.services.whatsapp_inbound_auto_reply.iar.should_force_draft_only",
        return_value=False,
    ), patch(
        "app.services.whatsapp_inbound_auto_reply._scheduling_reply",
        return_value=None,
    ), patch(
        "app.services.whatsapp_inbound_auto_reply.iar.schedule_inbound_auto_send",
        return_value=88,
    ) as sched, patch(
        "app.services.whatsapp_inbound_auto_reply.park_draft_for_auto_send",
    ), patch(
        "app.services.whatsapp_inbound_auto_reply._execute_meow_auto_reply_delivery",
        return_value="sent",
    ) as send_meow:
        out = deliver_whatsapp_auto_reply_for_inbound(
            db,
            campaign=campaign,
            prospect=prospect,
            inbound_id="meow:in-1",
            inbound_plain="Contame más",
            allow_meow_send=True,
            meow_session_row=meow,
        )
    assert out == "scheduled"
    sched.assert_called_once()
    send_meow.assert_not_called()


def test_meow_auto_reply_sends_when_worker_due(monkeypatch):
    monkeypatch.setenv("NEXUS_INBOUND_AUTO_REPLY", "1")
    monkeypatch.setenv("NEXUS_MEOW_INBOUND_AUTO_SEND", "1")
    db = MagicMock()
    db.get.return_value = SimpleNamespace(global_automation_stop=False)
    campaign = _campaign()
    prospect = _prospect()
    meow = _session()

    with patch(
        "app.services.whatsapp_inbound_auto_reply.iar.already_auto_replied",
        return_value=False,
    ), patch(
        "app.services.whatsapp_inbound_auto_reply.iar.get_auto_reply_receipt",
        return_value=None,
    ), patch(
        "app.services.whatsapp_inbound_auto_reply._outbound_auto_reply_exists",
        return_value=False,
    ), patch(
        "app.services.whatsapp_inbound_auto_reply.load_whatsapp_inbound_window",
        return_value="",
    ), patch(
        "app.services.inbound_reply_limits.sequence_ai_reply_cap_reached",
        return_value=(False, 0, 10),
    ), patch(
        "app.services.nexus_brain.run_inbound_brain_turn",
        return_value=_brain_reply(),
    ), patch(
        "app.services.whatsapp_inbound_auto_reply.iar.should_force_draft_only",
        return_value=False,
    ), patch(
        "app.services.whatsapp_inbound_auto_reply._scheduling_reply",
        return_value=None,
    ), patch(
        "app.services.whatsapp_inbound_auto_reply._execute_meow_auto_reply_delivery",
        return_value="sent",
    ) as send_meow:
        out = deliver_whatsapp_auto_reply_for_inbound(
            db,
            campaign=campaign,
            prospect=prospect,
            inbound_id="meow:in-due",
            inbound_plain="Contame más",
            allow_meow_send=True,
            meow_session_row=meow,
            force_immediate=True,
        )
    assert out == "sent"
    send_meow.assert_called_once()


def test_meow_worker_loads_inbound_text_when_plain_missing(monkeypatch):
    """El worker no manda inbound_plain; no puede skipear por cuerpo vacío."""
    monkeypatch.setenv("NEXUS_INBOUND_AUTO_REPLY", "1")
    monkeypatch.setenv("NEXUS_MEOW_INBOUND_AUTO_SEND", "1")
    db = MagicMock()
    db.get.return_value = SimpleNamespace(global_automation_stop=False)
    campaign = _campaign()
    prospect = _prospect()
    meow = _session()

    with patch(
        "app.services.whatsapp_inbound_auto_reply.iar.already_auto_replied",
        return_value=False,
    ), patch(
        "app.services.whatsapp_inbound_auto_reply.iar.get_auto_reply_receipt",
        return_value=None,
    ), patch(
        "app.services.whatsapp_inbound_auto_reply.load_whatsapp_inbound_plain",
        return_value="Dale",
    ), patch(
        "app.services.whatsapp_inbound_auto_reply._locked_reply_body_for_worker",
        return_value="¡Perfecto Odille! ¿Qué día te queda?",
    ), patch(
        "app.services.whatsapp_inbound_auto_reply.iar.should_force_draft_only",
        return_value=False,
    ), patch(
        "app.services.whatsapp_inbound_auto_reply._scheduling_reply",
        return_value=None,
    ), patch(
        "app.services.whatsapp_inbound_auto_reply._execute_meow_auto_reply_delivery",
        return_value="sent",
    ) as send_meow:
        out = deliver_whatsapp_auto_reply_for_inbound(
            db,
            campaign=campaign,
            prospect=prospect,
            inbound_id="meow:ACF7B417381B708F345834E4B6C20E2F",
            inbound_plain="",
            allow_meow_send=True,
            meow_session_row=meow,
            force_immediate=True,
        )
    assert out == "sent"
    send_meow.assert_called_once()


def test_meow_inbound_default_enqueues_draft_not_auto_send(monkeypatch):
    monkeypatch.delenv("NEXUS_MEOW_INBOUND_AUTO_SEND", raising=False)
    monkeypatch.setenv("NEXUS_INBOUND_AUTO_REPLY", "1")
    monkeypatch.setenv("NEXUS_AUTO_SEND_ENABLED", "1")
    db = MagicMock()
    db.get.return_value = SimpleNamespace(global_automation_stop=False)
    campaign = _campaign()
    prospect = _prospect()
    meow = _session()

    with patch(
        "app.services.whatsapp_inbound_auto_reply.iar.already_auto_replied",
        return_value=False,
    ), patch(
        "app.services.whatsapp_inbound_auto_reply.iar.get_auto_reply_receipt",
        return_value=None,
    ), patch(
        "app.services.whatsapp_inbound_auto_reply._outbound_auto_reply_exists",
        return_value=False,
    ), patch(
        "app.services.whatsapp_inbound_auto_reply.load_whatsapp_inbound_window",
        return_value="",
    ), patch(
        "app.services.inbound_reply_limits.sequence_ai_reply_cap_reached",
        return_value=(False, 0, 10),
    ), patch(
        "app.services.nexus_brain.run_inbound_brain_turn",
        return_value=_brain_reply(),
    ), patch(
        "app.services.whatsapp_inbound_auto_reply.iar.should_force_draft_only",
        return_value=False,
    ), patch(
        "app.services.whatsapp_inbound_auto_reply._scheduling_reply",
        return_value=None,
    ), patch(
        "app.services.whatsapp_inbound_auto_reply._execute_meow_auto_reply_delivery",
    ) as send_meow, patch(
        "app.services.whatsapp_inbound_auto_reply._execute_whatsapp_delivery",
        return_value="draft",
    ) as deliver:
        out = deliver_whatsapp_auto_reply_for_inbound(
            db,
            campaign=campaign,
            prospect=prospect,
            inbound_id="meow:in-2",
            inbound_plain="Contame más",
            allow_meow_send=True,
            meow_session_row=meow,
        )
    assert out == "draft"
    send_meow.assert_not_called()
    deliver.assert_called_once()
    assert deliver.call_args.kwargs.get("delivery") == "draft"


def test_execute_meow_delivery_blocked_when_inbound_auto_send_off(monkeypatch):
    monkeypatch.delenv("NEXUS_MEOW_INBOUND_AUTO_SEND", raising=False)
    db = MagicMock()
    campaign = _campaign()
    prospect = _prospect()
    meow = _session()
    with patch(
        "app.services.whatsapp_inbound_auto_reply._execute_whatsapp_delivery",
        return_value="draft",
    ) as deliver:
        from app.services.whatsapp_inbound_auto_reply import _execute_meow_auto_reply_delivery

        out = _execute_meow_auto_reply_delivery(
            db,
            campaign=campaign,
            prospect=prospect,
            session_row=meow,
            inbound_id="meow:in-guard",
            reply_body="Hola",
        )
    assert out == "draft"
    deliver.assert_called_once()
    assert deliver.call_args.kwargs.get("delivery") == "draft"


def test_meow_bridge_schedules_without_deliver(monkeypatch):
    """Webhook no debe correr brain/deliver: solo agenda task."""
    monkeypatch.setenv("NEXUS_INBOUND_AUTO_REPLY", "1")
    from app.services.whatsapp_meow_inbound_bridge import _maybe_auto_reply_meow_inbound

    db = MagicMock()
    prospect = _prospect()
    campaign = _campaign()
    with patch(
        "app.services.inbound_auto_reply.inbound_auto_reply_enabled",
        return_value=True,
    ), patch(
        "app.services.prospect_opt_out.is_suppressed",
        return_value=False,
    ), patch(
        "app.services.meeting_scheduling_extras.auto_reply_silenced",
        return_value=None,
    ), patch(
        "app.services.inbound_auto_reply.schedule_inbound_auto_send",
        return_value=42,
    ) as sched, patch(
        "app.services.whatsapp_inbound_auto_reply.deliver_whatsapp_auto_reply_for_inbound",
    ) as deliver:
        out = _maybe_auto_reply_meow_inbound(
            db,
            prospect=prospect,
            campaign=campaign,
            session_row=_session(),
            inbound_plain="Tienen integración con CRMs?",
            whatsapp_message_id="meow:abc",
        )
    assert out == "scheduled"
    sched.assert_called_once()
    deliver.assert_not_called()


def test_meow_bridge_does_not_auto_reply_unauthorized(monkeypatch):
    monkeypatch.setenv("NEXUS_INBOUND_AUTO_REPLY", "1")
    from app.services.whatsapp_meow_inbound_bridge import process_meow_inbound_after_store
    from app.schemas.whatsapp_meow import WhatsappMeowInboundEvent

    db = MagicMock()
    payload = WhatsappMeowInboundEvent(
        session_id="s1",
        company_id=1,
        user_id=14,
        **{"from": "999@lid"},
        body="hola",
        whatsapp_msg_id="x1",
    )
    session_row = _session()
    meow_row = SimpleNamespace(id=1)
    with patch(
        "app.services.whatsapp_meow_inbound_bridge.authorize_meow_inbound_commercial",
        return_value=SimpleNamespace(
            allowed=False, reason="unknown_contact", prospect=None, campaign=None
        ),
    ), patch(
        "app.services.whatsapp_meow_inbound_bridge.process_whatsapp_inbound_for_prospect",
    ) as proc, patch(
        "app.services.whatsapp_meow_inbound_bridge._maybe_auto_reply_meow_inbound",
    ) as ar:
        ok = process_meow_inbound_after_store(
            db, payload=payload, session_row=session_row, meow_row=meow_row
        )
    assert ok is False
    proc.assert_not_called()
    ar.assert_not_called()
