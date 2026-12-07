from unittest.mock import patch

from app.services.sequence_touch_whatsapp import sequence_whatsapp_touch_uses_api


def test_sequence_whatsapp_default_is_assisted_not_cloud_api(monkeypatch):
    monkeypatch.delenv("WHATSAPP_USE_CLOUD_API", raising=False)
    with patch("app.services.sequence_touch_whatsapp.om.is_real_mode", return_value=True):
        with patch(
            "app.services.whatsapp_cloud_service.whatsapp_config",
            return_value={
                "use_cloud_api": False,
                "dry_run": False,
                "access_token": "",
                "phone_number_id": "",
            },
        ):
            assert sequence_whatsapp_touch_uses_api(day=7, channel="whatsapp") is False
            assert sequence_whatsapp_touch_uses_api(day=10, channel="whatsapp") is False


def test_sequence_whatsapp_touch_uses_api_with_cloud_tokens():
    with patch("app.services.sequence_touch_whatsapp.om.is_real_mode", return_value=True):
        with patch(
            "app.services.whatsapp_cloud_service.whatsapp_config",
            return_value={
                "use_cloud_api": True,
                "dry_run": False,
                "access_token": "tok",
                "phone_number_id": "123",
            },
        ):
            assert sequence_whatsapp_touch_uses_api(day=7, channel="whatsapp") is True
            assert sequence_whatsapp_touch_uses_api(day=10, channel="whatsapp") is True
            assert sequence_whatsapp_touch_uses_api(day=4, channel="linkedin") is False
            assert sequence_whatsapp_touch_uses_api(day=1, channel="email") is False


def test_sequence_whatsapp_touch_uses_api_with_cloud_dry_run():
    """Dry-run + Cloud opt-in = envío server-side simulado (no cola asistida)."""
    with patch("app.services.sequence_touch_whatsapp.om.is_real_mode", return_value=True):
        with patch(
            "app.services.whatsapp_cloud_service.whatsapp_config",
            return_value={
                "use_cloud_api": True,
                "dry_run": True,
                "access_token": "",
                "phone_number_id": "",
            },
        ):
            assert sequence_whatsapp_touch_uses_api(day=7, channel="whatsapp") is True


def test_sequence_whatsapp_not_api_when_not_real_mode():
    with patch("app.services.sequence_touch_whatsapp.om.is_real_mode", return_value=False):
        with patch(
            "app.services.whatsapp_cloud_service.whatsapp_config",
            return_value={
                "use_cloud_api": True,
                "dry_run": True,
                "access_token": "tok",
                "phone_number_id": "123",
            },
        ):
            assert sequence_whatsapp_touch_uses_api(day=7, channel="whatsapp") is False
