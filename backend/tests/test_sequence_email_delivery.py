"""Enrutamiento Gmail vs Microsoft en toques de email."""

from unittest.mock import MagicMock, patch

from app.services.sequence_email_delivery import (
    _has_microsoft_for_sequence_mail,
    _prefer_gmail_for_sequence_mail,
    deliver_sequence_email_touch,
)


def test_prefer_gmail_when_google_connected():
    db = MagicMock()
    with patch(
        "app.services.sequence_email_delivery.get_valid_gmail_connection",
        return_value=("tok", MagicMock()),
    ):
        assert _prefer_gmail_for_sequence_mail(db, company_id=1, candidate_user_ids=[6]) is True


def test_microsoft_only_when_no_gmail():
    db = MagicMock()
    with patch(
        "app.services.sequence_email_delivery.get_valid_gmail_connection",
        side_effect=ValueError("no gmail"),
    ), patch(
        "app.services.sequence_email_delivery.user_has_microsoft_mail_connection",
        return_value=True,
    ):
        assert _prefer_gmail_for_sequence_mail(db, company_id=1, candidate_user_ids=[6]) is False
        assert _has_microsoft_for_sequence_mail(db, company_id=1, candidate_user_ids=[6]) is True


def test_deliver_routes_to_gmail_unchanged():
    db = MagicMock()
    user = MagicMock(id=6)
    campaign = MagicMock(company_id=1, seller_id=6)
    prospect = MagicMock(id=9)
    with patch(
        "app.services.sequence_email_delivery._prefer_gmail_for_sequence_mail",
        return_value=True,
    ), patch(
        "app.services.sequence_email_delivery.deliver_sequence_email_touch_via_gmail",
        return_value={"sent": True},
    ) as mock_gmail, patch(
        "app.services.sequence_email_delivery.deliver_sequence_email_touch_via_microsoft",
    ) as mock_ms:
        out = deliver_sequence_email_touch(
            db,
            user=user,
            campaign=campaign,
            prospect=prospect,
            day=1,
            subject="Hola",
            body="Cuerpo",
        )
        assert out == {"sent": True}
        mock_gmail.assert_called_once()
        mock_ms.assert_not_called()


def test_deliver_routes_to_microsoft_without_gmail():
    db = MagicMock()
    user = MagicMock(id=6)
    campaign = MagicMock(company_id=1, seller_id=6)
    prospect = MagicMock(id=9)
    with patch(
        "app.services.sequence_email_delivery._prefer_gmail_for_sequence_mail",
        return_value=False,
    ), patch(
        "app.services.sequence_email_delivery._has_microsoft_for_sequence_mail",
        return_value=True,
    ), patch(
        "app.services.sequence_email_delivery.deliver_sequence_email_touch_via_microsoft",
        return_value={"sent": True},
    ) as mock_ms, patch(
        "app.services.sequence_email_delivery.deliver_sequence_email_touch_via_gmail",
    ) as mock_gmail:
        out = deliver_sequence_email_touch(
            db,
            user=user,
            campaign=campaign,
            prospect=prospect,
            day=1,
            subject="Hola",
            body="Cuerpo",
        )
        assert out == {"sent": True}
        mock_ms.assert_called_once()
        mock_gmail.assert_not_called()