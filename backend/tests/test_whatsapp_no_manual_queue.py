"""Cola manual WA off por defecto."""

from types import SimpleNamespace
from unittest.mock import MagicMock

from app.services.whatsapp_assisted_service import (
    build_campaign_queue,
    whatsapp_manual_queue_enabled,
)


def test_manual_queue_disabled_by_default():
    assert whatsapp_manual_queue_enabled() is False


def test_build_campaign_queue_empty_when_automation(monkeypatch):
    monkeypatch.delenv("NEXUS_WHATSAPP_ASSISTED_QUEUE", raising=False)
    db = MagicMock()
    out = build_campaign_queue(db, 9, viewer=None)
    assert out.total_pending == 0
    assert out.tasks == []
    assert out.automation_native is True
