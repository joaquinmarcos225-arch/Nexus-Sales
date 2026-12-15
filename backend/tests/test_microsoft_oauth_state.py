import os

from app.services import microsoft_oauth as mo


def test_microsoft_oauth_state_roundtrip(monkeypatch):
    monkeypatch.setenv("MICROSOFT_CLIENT_ID", "00000000-0000-0000-0000-000000000001")
    monkeypatch.setenv("MICROSOFT_CLIENT_SECRET", "secret-test")
    monkeypatch.setenv("MICROSOFT_REDIRECT_URI", "http://127.0.0.1:8002/auth/microsoft/callback")
    monkeypatch.setenv("MICROSOFT_OAUTH_STATE_SECRET", "state-secret-test")
    state = mo.encode_oauth_state(4, 9)
    company_id, user_id = mo.decode_oauth_state(state)
    assert company_id == 4
    assert user_id == 9
    assert mo.oauth_is_configured()