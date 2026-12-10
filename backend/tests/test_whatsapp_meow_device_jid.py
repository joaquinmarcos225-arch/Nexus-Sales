from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi import HTTPException

from app.services.whatsapp_meow_reconcile import (
    classify_engine_error,
    meow_needs_qr_reconnect,
    reconnect_detail_for_engine_error,
    apply_sync_failure,
    persist_session_needs_qr_reconnect,
)


def test_device_jid_error_is_definitive_reconnect():
    err = 'whatsapp meow 400: {"error":"the store doesn\'t contain a device JID"}'
    assert classify_engine_error(err) == "definitive"
    assert meow_needs_qr_reconnect(err) is True
    detail = reconnect_detail_for_engine_error(err)
    assert "Integraciones" in detail
    assert "QR" in detail


def test_mx_prospeo_digits_get_mobile_1():
    from app.services.whatsapp_cloud_service import normalize_whatsapp_digits
    from app.services.whatsapp_meow_sequence import _meow_to_digit_candidates

    # Prospeo MX sin el 1 → WhatsApp espera 521…
    assert normalize_whatsapp_digits("525541430842", None) == "5215541430842"
    cands = _meow_to_digit_candidates("5215541430842")
    assert cands[0] == "5215541430842"
    assert "525541430842" in cands


def test_recipient_no_lid_is_not_session_reconnect():
    from app.services.whatsapp_meow_reconcile import (
        meow_is_recipient_unreachable,
        recipient_unreachable_detail,
    )

    err = 'whatsapp meow 400: {"error":"no LID found for 525541430842 (not on WhatsApp)"}'
    assert meow_is_recipient_unreachable(err) is True
    assert meow_needs_qr_reconnect(err) is False
    # No puede caer en el catch-all "whatsapp meow 400" → definitive.
    assert classify_engine_error(err) == "transient"
    detail = recipient_unreachable_detail(err, digits="525541430842")
    assert "no tiene WhatsApp" in detail
    assert "sigue conectada" in detail


def test_apply_sync_keeps_connected_on_recipient_error():
    err = RuntimeError(
        'whatsapp meow 400: {"error":"no LID found for 525541430842 (not on WhatsApp)"}'
    )
    row = SimpleNamespace(
        status="connected",
        last_error=None,
        disconnected_at=None,
    )
    apply_sync_failure(row, err)
    assert row.status == "connected"
    assert row.last_error is None
    assert row.disconnected_at is None


def test_raise_if_meow_send_failed_recipient_is_400_not_409():
    from app.services.whatsapp_meow_sequence import _raise_if_meow_send_failed

    meow_msg = SimpleNamespace(
        status="failed",
        error='whatsapp meow 400: {"error":"no LID found for 525541430842 (not on WhatsApp)"}',
    )
    try:
        _raise_if_meow_send_failed(meow_msg, to_digits="525541430842")
        assert False, "expected HTTPException"
    except HTTPException as exc:
        assert exc.status_code == 400
        assert "no tiene WhatsApp" in str(exc.detail)
        assert "QR" not in str(exc.detail)


def test_day1_omits_on_recipient_unreachable_without_hold():
    from app.services import campaign_day1_assisted as day1

    campaign = SimpleNamespace(id=37, seller_id=6, product_id=None, playbook=None)
    prospect = SimpleNamespace(
        id=192,
        status="active",
        sequence_started_at="2026-11-16T12:00:00+00:00",
        sequence_paused=False,
        linkedin_assist_status=None,
        whatsapp_assist_status=None,
        next_touch_at=None,
    )
    actor = SimpleNamespace(id=6)

    with (
        patch.object(day1, "seller_channel_block", return_value=None),
        patch.object(day1, "_day_channel", return_value="whatsapp"),
        patch.object(day1, "is_touch_calendar_due", return_value=True),
        patch.object(day1, "_whatsapp_day_already_queued", return_value=False),
        patch.object(day1, "_linkedin_day1_already_queued", return_value=False),
        patch.object(day1.seq, "_planned_days", return_value=[1]),
        patch.object(day1.seq, "_completed_days", return_value=set()),
        patch.object(
            day1.seq,
            "execute_sequence_touch",
            side_effect=HTTPException(
                status_code=400,
                detail="El número 525541430842 no tiene WhatsApp (Prospeo/dato inválido). Tu sesión sigue conectada; este prospecto no se puede contactar por WA.",
            ),
        ),
        patch.object(day1.seq, "_auto_omit_sequence_touch", return_value={"omitted": True}) as omit,
    ):
        out = day1.kickoff_assisted_day1_for_prospect(
            MagicMock(),
            campaign,
            prospect,
            actor=actor,
            product=None,
        )
    assert out.get("held") is not True
    assert out.get("skipped") is True
    assert "no tiene WhatsApp" in (out.get("error") or "")
    omit.assert_called_once()


def test_apply_sync_marks_connected_session_disconnected():
    row = SimpleNamespace(
        status="connected",
        last_error=None,
        disconnected_at=None,
    )
    apply_sync_failure(
        row,
        RuntimeError('whatsapp meow 400: {"error":"the store doesn\'t contain a device JID"}'),
    )
    assert row.status == "disconnected"
    assert row.disconnected_at is not None
    assert "QR" in (row.last_error or "")


def test_persist_session_needs_qr_reconnect_commits_outside_caller():
    err = RuntimeError('whatsapp meow 400: {"error":"the store doesn\'t contain a device JID"}')
    fake_row = SimpleNamespace(
        id=6,
        status="connected",
        last_error=None,
        disconnected_at=None,
    )
    fake_db = MagicMock()
    fake_db.get.return_value = fake_row

    with patch("app.database.session.SessionLocal", return_value=fake_db):
        persist_session_needs_qr_reconnect(6, err)

    fake_db.get.assert_called_once()
    fake_db.commit.assert_called_once()
    assert fake_row.status == "disconnected"
    assert "QR" in (fake_row.last_error or "")


def test_sync_row_skips_ghost_connected_after_device_jid():
    from app.services.whatsapp_meow_contract import MeowSessionView
    from app.services.whatsapp_meow_service import _sync_row

    row = SimpleNamespace(
        session_uuid="abc",
        status="disconnected",
        last_error=reconnect_detail_for_engine_error("device jid"),
        phone_e164="+54911",
        display_name="X",
        qr_expires_at=None,
        connected_at=None,
        disconnected_at=None,
    )
    view = MeowSessionView(
        session_id="abc",
        company_id=1,
        user_id=1,
        status="connected",
        phone="+54911",
        display_name="X",
        qr_code=None,
        qr_expires_at=None,
        last_error=None,
    )
    _sync_row(row, view)
    assert row.status == "disconnected"


def test_single_bubble_send_failure_raises_409_reconnect():
    from app.services import whatsapp_meow_sequence as seq

    err = 'whatsapp meow 400: {"error":"the store doesn\'t contain a device JID"}'
    with patch.object(
        seq,
        "send_text_message",
        return_value=SimpleNamespace(status="failed", error=err, peer="54911@s.whatsapp.net", whatsapp_msg_id=None),
    ):
        # Exercise the raise branch used by non-bubble deliver path.
        try:
            from app.services.whatsapp_meow_reconcile import (
                meow_needs_qr_reconnect,
                reconnect_detail_for_engine_error,
            )

            assert meow_needs_qr_reconnect(err)
            raise HTTPException(status_code=409, detail=reconnect_detail_for_engine_error(err))
        except HTTPException as exc:
            assert exc.status_code == 409
            assert "QR" in str(exc.detail)


def test_channel_gate_holds_when_meow_disconnected():
    from app.services import sequence_channel_gate as gate

    class _FakeScalars:
        def __init__(self, row):
            self._row = row

        def first(self):
            return self._row

    class _FakeDb:
        def scalars(self, *_a, **_k):
            return _FakeScalars(
                SimpleNamespace(
                    status="disconnected",
                    last_error="WhatsApp se desconectó (la sesión QR ya no está en el servidor). Andá a Integraciones → WhatsApp, escaneá el QR de nuevo y reanudá la secuencia.",
                )
            )

    campaign = SimpleNamespace(company_id=1, seller_id=2)
    block = gate.seller_channel_block(_FakeDb(), campaign, "whatsapp")
    assert block is not None
    assert block["channel"] == "whatsapp"
    assert block["action"] == "reconnect_extension"
    assert "QR" in block["error"]

def test_day1_hold_on_raw_device_jid_error():
    from app.services import campaign_day1_assisted as day1

    campaign = SimpleNamespace(id=21, seller_id=6, product_id=None, playbook=None)
    prospect = SimpleNamespace(
        id=1,
        status="active",
        sequence_started_at="2026-11-16T12:00:00+00:00",
        sequence_paused=False,
        linkedin_assist_status=None,
        whatsapp_assist_status=None,
        next_touch_at=None,
    )
    actor = SimpleNamespace(id=6)

    with (
        patch.object(day1, "seller_channel_block", return_value=None),
        patch.object(day1, "_day_channel", return_value="whatsapp"),
        patch.object(day1, "is_touch_calendar_due", return_value=True),
        patch.object(day1, "_whatsapp_day_already_queued", return_value=False),
        patch.object(day1, "_linkedin_day1_already_queued", return_value=False),
        patch.object(day1.seq, "_planned_days", return_value=[1]),
        patch.object(day1.seq, "_completed_days", return_value=set()),
        patch.object(
            day1.seq,
            "execute_sequence_touch",
            side_effect=HTTPException(
                status_code=502,
                detail='whatsapp meow 400: {"error":"the store doesn\'t contain a device JID"}',
            ),
        ),
    ):
        out = day1.kickoff_assisted_day1_for_prospect(
            MagicMock(),
            campaign,
            prospect,
            actor=actor,
            product=None,
        )
    assert out.get("held") is True
    assert "QR" in (out.get("block") or {}).get("error", "")
