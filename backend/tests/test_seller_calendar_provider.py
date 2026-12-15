from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.services.seller_calendar_provider import resolve_seller_calendar_provider


def test_outlook_mail_without_google_uses_microsoft():
    db = MagicMock()
    with patch(
        "app.services.seller_calendar_provider.user_has_microsoft_mail_connection",
        return_value=True,
    ), patch(
        "app.services.seller_calendar_provider.get_valid_google_calendar_connection",
        side_effect=RuntimeError("no google"),
    ):
        assert resolve_seller_calendar_provider(db, company_id=1, seller_user_id=6) == "microsoft"


def test_both_connected_prefers_outlook_address_for_personal():
    db = MagicMock()
    row = SimpleNamespace(external_email="joaquin.costguard@outlook.com")
    with patch(
        "app.services.seller_calendar_provider.user_has_microsoft_mail_connection",
        return_value=True,
    ), patch(
        "app.services.seller_calendar_provider.get_valid_google_calendar_connection",
        return_value=None,
    ), patch(
        "app.services.seller_calendar_provider.get_valid_microsoft_mail_connection",
        return_value=(None, row),
    ):
        assert resolve_seller_calendar_provider(db, company_id=1, seller_user_id=6) == "microsoft"