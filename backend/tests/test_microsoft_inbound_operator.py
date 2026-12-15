"""Outlook inbound: operador solo cuando no hay Gmail."""

from unittest.mock import MagicMock, patch

from fastapi import HTTPException

from app.services.manual_sequence_kickoff import (
    _humanize_kickoff_failure,
    _kickoff_failure_detail,
    find_sequence_mail_operator,
    try_find_gmail_operator,
    try_find_outlook_operator,
)


def test_kickoff_failure_detail_from_dict():
    exc = HTTPException(
        status_code=502,
        detail={
            "message": "OpenAI en modo fallback — no se envió el toque real.",
            "summary": "Reintentá en unos segundos.",
            "retryable": True,
        },
    )
    text = _kickoff_failure_detail(exc)
    assert "OpenAI en modo fallback" in text
    human = _humanize_kickoff_failure(text)
    assert "OpenAI" in human
    assert "Revisá el contacto" not in human


def test_outlook_operator_none_when_gmail_exists():
    db = MagicMock()
    user = MagicMock()
    user.company_id = 1
    user.id = 10
    user.is_active = True
    with patch(
        "app.services.manual_sequence_kickoff.try_find_gmail_operator",
        return_value=user,
    ):
        assert try_find_outlook_operator(db, company_id=1, preferred=user) is None


def test_outlook_operator_when_no_gmail():
    db = MagicMock()
    user = MagicMock()
    user.company_id = 1
    user.id = 10
    user.is_active = True
    with patch(
        "app.services.manual_sequence_kickoff.try_find_gmail_operator",
        return_value=None,
    ), patch(
        "app.services.manual_sequence_kickoff._user_has_microsoft_mail",
        return_value=True,
    ):
        out = try_find_outlook_operator(db, company_id=1, preferred=user)
        assert out is user


def test_sequence_mail_operator_prefers_gmail():
    db = MagicMock()
    user = MagicMock()
    user.company_id = 1
    user.id = 10
    with patch(
        "app.services.manual_sequence_kickoff.try_find_gmail_operator",
        return_value=user,
    ), patch(
        "app.services.manual_sequence_kickoff.try_find_microsoft_mail_operator",
    ) as mock_ms:
        assert find_sequence_mail_operator(db, company_id=1, preferred=user) is user
        mock_ms.assert_not_called()


def test_sequence_mail_operator_falls_back_to_microsoft():
    db = MagicMock()
    user = MagicMock()
    user.company_id = 1
    user.id = 10
    with patch(
        "app.services.manual_sequence_kickoff.try_find_gmail_operator",
        return_value=None,
    ), patch(
        "app.services.manual_sequence_kickoff.try_find_microsoft_mail_operator",
        return_value=user,
    ):
        assert find_sequence_mail_operator(db, company_id=1, preferred=user) is user