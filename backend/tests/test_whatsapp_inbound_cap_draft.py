"""Tope IA por secuencia + borrador asistido cuando hay cap."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.services.inbound_reply_limits import (
    sequence_ai_reply_cap_exempt,
    sequence_ai_reply_cap_reached,
)
from app.services.whatsapp_inbound_auto_reply import deliver_whatsapp_auto_reply_for_inbound


def test_testing_prospect_exempt_from_cap():
    p = SimpleNamespace(id=1, sequence_started_at=None, commercial_state_is_testing=True, name="x")
    assert sequence_ai_reply_cap_exempt(p) is True
    capped, n, cap = sequence_ai_reply_cap_reached(MagicMock(), p)
    assert capped is False


def test_cap_with_assisted_draft_records_draft_not_skipped(monkeypatch):
    monkeypatch.setenv("NEXUS_INBOUND_AUTO_REPLY", "1")
    monkeypatch.delenv("NEXUS_MEOW_INBOUND_AUTO_SEND", raising=False)
    db = MagicMock()
    db.get.return_value = SimpleNamespace(global_automation_stop=False)
    campaign = SimpleNamespace(
        id=1,
        company_id=1,
        seller_id=14,
        automation_paused=False,
        allowed_channels=None,
        inbound_reply_mode="auto_send",
    )
    prospect = SimpleNamespace(
        id=99,
        company_id=1,
        campaign_id=1,
        name="Cap Test",
        phone="+5491122334455",
        whatsapp="+5491122334455",
        interest_level="medium",
        ai_paused=False,
        sequence_started_at=None,
        commercial_state_is_testing=False,
        whatsapp_assisted_draft="Borrador ya preparado en cola.",
    )
    meow = SimpleNamespace(id=1, session_uuid="s1", company_id=1, user_id=14, status="connected")

    with patch(
        "app.services.whatsapp_inbound_auto_reply.iar.already_auto_replied",
        return_value=False,
    ), patch(
        "app.services.whatsapp_inbound_auto_reply.iar.get_auto_reply_receipt",
        return_value=None,
    ), patch(
        "app.services.inbound_reply_limits.sequence_ai_reply_cap_reached",
        return_value=(True, 12, 12),
    ), patch(
        "app.services.whatsapp_inbound_auto_reply.iar.record_auto_reply_receipt",
    ) as record, patch(
        "app.services.whatsapp_inbound_auto_reply._compose_reply",
    ) as compose:
        out = deliver_whatsapp_auto_reply_for_inbound(
            db,
            campaign=campaign,
            prospect=prospect,
            inbound_id="meow:cap-1",
            inbound_plain="Hola",
            allow_meow_send=True,
            meow_session_row=meow,
        )
    assert out == "draft"
    compose.assert_not_called()
    record.assert_called_once()
    assert record.call_args.kwargs.get("outcome") == "draft"
