"""Tests unitarios de reconciliación de estado."""

from app.models.whatsapp_meow import WhatsappMeowSession
from app.services.whatsapp_meow_reconcile import apply_sync_failure, classify_engine_error


def test_classify_definitive_not_found():
    assert classify_engine_error(RuntimeError("whatsapp meow 404: session not found")) == "definitive"


def test_classify_transient_connect():
    assert classify_engine_error(RuntimeError("ConnectError refused")) == "transient"


def test_apply_definitive_connected_to_disconnected():
    row = WhatsappMeowSession(
        session_uuid="x",
        company_id=1,
        user_id=1,
        status="connected",
        phone_e164="+5491",
    )
    apply_sync_failure(row, RuntimeError("whatsapp meow 404: not found"))
    assert row.status == "disconnected"
    assert row.phone_e164 == "+5491"


def test_apply_transient_connected_to_error():
    row = WhatsappMeowSession(
        session_uuid="x",
        company_id=1,
        user_id=1,
        status="connected",
    )
    apply_sync_failure(row, RuntimeError("connect timeout"))
    assert row.status == "error"
    assert row.last_error
