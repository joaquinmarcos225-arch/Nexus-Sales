"""Anti-ráfaga WA + texto planificado en worker."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.models.enums import InboundReplyMode
from app.services.inbound_auto_reply import (
    _task_notes,
    cancel_superseded_pending_auto_reply_tasks,
    schedule_inbound_auto_send,
)
from app.services.inbound_reply_limits import whatsapp_auto_reply_burst_blocks
from app.services.whatsapp_inbound_auto_reply import deliver_whatsapp_auto_reply_for_inbound


def _campaign(**kw):
    base = dict(
        id=5,
        company_id=1,
        seller_id=14,
        automation_paused=False,
        inbound_reply_mode=InboundReplyMode.auto_send.value,
        inbound_reply_delay_minutes=5,
        allowed_channels=["whatsapp"],
    )
    base.update(kw)
    return SimpleNamespace(**base)


def _prospect(**kw):
    base = dict(
        id=66,
        company_id=1,
        name="WA QA Clean",
        status="replied",
        ai_paused=False,
        phone="5491154763730",
        whatsapp="5491154763730",
        interest_level="medium",
        whatsapp_assisted_draft=None,
        sequence_started_at=None,
    )
    base.update(kw)
    return SimpleNamespace(**kw)


def test_cancel_superseded_pending_wa_tasks():
    db = MagicMock()
    old = SimpleNamespace(
        id=1,
        status="pending",
        notes=_task_notes("old-inbound", channel="whatsapp"),
    )
    keep = SimpleNamespace(
        id=2,
        status="pending",
        notes=_task_notes("keep-inbound", channel="whatsapp"),
    )
    db.scalars.return_value.all.return_value = [old, keep]
    n = cancel_superseded_pending_auto_reply_tasks(
        db, prospect_id=66, keep_inbound_gmail_message_id="keep-inbound", channel="whatsapp"
    )
    assert n == 1
    assert old.status == "cancelled"
    assert keep.status == "pending"


@patch("app.services.whatsapp_inbound_auto_reply._execute_whatsapp_delivery", return_value="draft")
@patch("app.services.inbound_reply_limits.sequence_ai_reply_cap_reached", return_value=(False, 0, 12))
@patch("app.services.inbound_auto_reply.inbound_auto_reply_enabled", return_value=True)
@patch("app.services.inbound_auto_reply.get_auto_reply_receipt", return_value=None)
@patch("app.services.inbound_auto_reply.already_auto_replied", return_value=False)
@patch("app.services.inbound_auto_reply.get_pending_send_task")
@patch("app.services.whatsapp_inbound_auto_reply._scheduling_reply", return_value=None)
@patch("app.services.whatsapp_inbound_auto_reply._compose_reply", return_value="NO DEBERIA USARSE")
def test_force_immediate_uses_planned_body_not_recompose(
    _compose, _sched, mock_task, _already, _receipt, _enabled, _cap, send_fn
):
    planned_text = "Texto fijado al programar — una sola vez."
    task = SimpleNamespace(notes=_task_notes("in-1", channel="whatsapp", planned={"body": planned_text}))
    mock_task.return_value = task
    db = MagicMock()
    db.get.return_value = SimpleNamespace(global_automation_stop=False)
    prospect = SimpleNamespace(
        id=67,
        company_id=1,
        name="Odille Marcos",
        status="replied",
        ai_paused=False,
        phone="5491158071674",
        whatsapp="5491158071674",
        interest_level="medium",
        whatsapp_assisted_draft=None,
        sequence_started_at=None,
    )
    campaign = _campaign()
    out = deliver_whatsapp_auto_reply_for_inbound(
        db,
        campaign=campaign,
        prospect=prospect,
        inbound_id="in-1",
        inbound_plain="hola",
        force_immediate=True,
        allow_meta_send=False,
        allow_meow_send=False,
    )
    assert out == "draft"
    assert send_fn.called
    assert send_fn.call_args.kwargs["reply_body"] == planned_text


def test_burst_blocks_after_one_recent_send():
    from datetime import UTC, datetime

    db = MagicMock()
    db.scalars.return_value.first.return_value = SimpleNamespace(created_at=datetime.now(UTC))
    db.scalar.return_value = 0
    blocked, detail = whatsapp_auto_reply_burst_blocks(db, prospect_id=66)
    assert blocked is True
    assert "inbound" in detail


def test_burst_allows_when_prospect_replied_after_last_ai():
    from datetime import UTC, datetime

    db = MagicMock()
    db.scalars.return_value.first.return_value = SimpleNamespace(created_at=datetime.now(UTC))
    db.scalar.return_value = 1
    blocked, _ = whatsapp_auto_reply_burst_blocks(db, prospect_id=66)
    assert blocked is False
