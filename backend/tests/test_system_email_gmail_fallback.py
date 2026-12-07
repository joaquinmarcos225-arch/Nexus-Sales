"""System email: SMTP primero; si no, Gmail Ops."""

from __future__ import annotations

from types import SimpleNamespace

from app.services import system_email as se


def test_send_system_email_uses_gmail_when_smtp_missing(monkeypatch):
    monkeypatch.delenv("NEXUS_SMTP_HOST", raising=False)
    monkeypatch.delenv("NEXUS_SMTP_USER", raising=False)
    monkeypatch.delenv("NEXUS_SMTP_PASSWORD", raising=False)

    calls: list[dict] = []

    def fake_resolve(_db):
        return (1, 14, "ops@costguard.com.ar")

    def fake_send(db, **kwargs):
        calls.append(kwargs)
        return {"gmail_message_id": "x"}

    monkeypatch.setattr(se, "resolve_system_gmail_sender", fake_resolve)
    monkeypatch.setattr(
        "app.services.gmail_send.send_email_for_user",
        fake_send,
    )

    ok = se.send_system_email(
        to="user@acme.com",
        subject="Código",
        text_body="hola",
        db=SimpleNamespace(),
    )
    assert ok is True
    assert calls and calls[0]["to_addr"] == "user@acme.com"
    assert calls[0]["from_addr"] == "ops@costguard.com.ar"


def test_send_system_email_false_without_smtp_or_db(monkeypatch):
    monkeypatch.delenv("NEXUS_SMTP_HOST", raising=False)
    monkeypatch.delenv("NEXUS_SMTP_USER", raising=False)
    monkeypatch.delenv("NEXUS_SMTP_PASSWORD", raising=False)
    assert se.send_system_email(to="a@b.com", subject="x", text_body="y") is False
