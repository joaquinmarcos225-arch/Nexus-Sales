"""Banner global: Gmail cortado por Google → tone rojo (error), no ámbar."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.auth.deps import _connection_alerts
from app.models.enums import IntegrationStatus
from app.models.mailbox_health import MailboxHealth


def test_gmail_dropped_alert_uses_error_tone():
    user = SimpleNamespace(id=1, company_id=1, role="sdr")
    health = MailboxHealth(
        seller_id=1,
        company_id=1,
        gmail_down_since=datetime.now(UTC),
    )
    gmail = SimpleNamespace(
        provider="gmail",
        status=IntegrationStatus.connected.value,
    )
    calendar = SimpleNamespace(
        provider="google_calendar",
        status=IntegrationStatus.connected.value,
    )
    db = MagicMock()

    def _scalars(stmt):
        result = MagicMock()
        text = str(stmt).lower()
        if "mailbox" in text:
            result.first.return_value = health
            result.all.return_value = [health]
        elif "whatsapp" in text:
            result.first.return_value = SimpleNamespace(status="connected")
            result.all.return_value = []
        else:
            result.all.return_value = [gmail, calendar]
            result.first.return_value = gmail
        return result

    db.scalars.side_effect = _scalars
    with patch("app.auth.deps._plan_payment_alerts", return_value=[]):
        alerts = _connection_alerts(user, db)
    google = next(a for a in alerts if a.get("key") == "google_channels")
    assert google["tone"] == "error"
    assert "desconectó" in google["title"].lower()
