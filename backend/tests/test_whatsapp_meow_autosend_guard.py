"""Prueba controlada Meow — allowlist + guard (sin envío real)."""

from types import SimpleNamespace

from app.services.whatsapp_meow_autosend_guard import meow_autosend_allowed_for_peer
from app.services.whatsapp_meow_service import peer_is_session_self


def test_allowlist_blocks_other_number(monkeypatch):
    monkeypatch.setenv("NEXUS_MEOW_AUTOSEND_ALLOW_DIGITS", "5491154763730")
    ok, _ = meow_autosend_allowed_for_peer("5491128942875@s.whatsapp.net")
    assert not ok
    ok2, reason2 = meow_autosend_allowed_for_peer("5491154763730@s.whatsapp.net")
    assert ok2
    assert reason2 == "allowlist_match"


def test_no_allowlist_allows_any(monkeypatch):
    monkeypatch.delenv("NEXUS_MEOW_AUTOSEND_ALLOW_DIGITS", raising=False)
    ok, reason = meow_autosend_allowed_for_peer("5491999998888@s.whatsapp.net")
    assert ok
    assert reason == "allowlist_off"


def test_peer_is_session_self_detects_own_number():
    row = SimpleNamespace(phone_e164="5491154763730")
    assert peer_is_session_self(row, "5491154763730@s.whatsapp.net")
    assert peer_is_session_self(row, "+54 9 11 5476-3730")
    assert not peer_is_session_self(row, "5491128942875@s.whatsapp.net")
