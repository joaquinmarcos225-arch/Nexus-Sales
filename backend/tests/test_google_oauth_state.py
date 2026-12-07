"""Seguridad OAuth: state firmado y expiración (callback)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import time

import pytest

from app.services import google_oauth as go


@pytest.fixture(autouse=True)
def _oauth_secrets(monkeypatch):
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "123456789012-abc.apps.googleusercontent.com")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "GOCSPX-testsecret")
    monkeypatch.setenv("GOOGLE_REDIRECT_URI", "https://api.example.test/auth/google/callback")
    monkeypatch.setenv("GOOGLE_OAUTH_STATE_SECRET", "unit-test-state-secret")


def test_encode_decode_valid_state():
    state = go.encode_oauth_state(company_id=42, user_id=7)
    company_id, user_id = go.decode_oauth_state(state)
    assert company_id == 42
    assert user_id == 7


def test_decode_rejects_invalid_hmac():
    state = go.encode_oauth_state(1, 2)
    raw = base64.urlsafe_b64decode(state.encode("utf-8")).decode("utf-8")
    msg, _sig = raw.rsplit(":", 1)
    bad = f"{msg}:{'0' * 64}"
    tampered = base64.urlsafe_b64encode(bad.encode("utf-8")).decode("utf-8")
    with pytest.raises(ValueError, match="corrupto"):
        go.decode_oauth_state(tampered)


def test_decode_rejects_tampered_company_id():
    state = go.encode_oauth_state(1, 2)
    raw = base64.urlsafe_b64decode(state.encode("utf-8")).decode("utf-8")
    _msg, sig = raw.rsplit(":", 1)
    parts = _msg.split(":")
    parts[0] = "999"
    msg = ":".join(parts)
    expected = hmac.new(
        go._state_secret(),
        msg.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    assert expected != sig
    forged = base64.urlsafe_b64encode(f"{msg}:{sig}".encode("utf-8")).decode("utf-8")
    with pytest.raises(ValueError, match="corrupto"):
        go.decode_oauth_state(forged)


def test_decode_rejects_expired_state(monkeypatch):
    monkeypatch.setattr(time, "time", lambda: 1_000_000.0)
    state = go.encode_oauth_state(5, 6)
    monkeypatch.setattr(time, "time", lambda: 1_000_000.0 + 901)
    with pytest.raises(ValueError, match="expirado"):
        go.decode_oauth_state(state)


def test_decode_rejects_malformed_state():
    with pytest.raises(ValueError, match="inválido"):
        go.decode_oauth_state("not-valid-base64!!!")
    with pytest.raises(ValueError, match="inválido"):
        go.decode_oauth_state(base64.urlsafe_b64encode(b"1:2").decode("utf-8"))


def test_decode_custom_max_age():
    state = go.encode_oauth_state(1, 1)
    go.decode_oauth_state(state, max_age_sec=3600)
