"""Auto-reply debe anclarse al threadId del inbound, no a un hilo viejo."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.services.inbound_auto_reply import _anchor_reply_thread_id


def test_anchor_reply_uses_inbound_thread_over_stored():
    prospect = SimpleNamespace(id=181, gmail_thread_id="thread-stale-calendar")
    with (
        patch(
            "app.services.inbound_auto_reply.get_valid_gmail_connection",
            return_value=("token", SimpleNamespace()),
        ),
        patch("httpx.Client") as mock_client,
        patch(
            "app.services.gmail_threads.fetch_message_metadata",
            return_value={"threadId": "thread-from-inbound"},
        ),
    ):
        mock_client.return_value.__enter__.return_value = MagicMock()
        tid = _anchor_reply_thread_id(
            MagicMock(),
            company_id=1,
            user_id=6,
            prospect=prospect,
            inbound_gmail_message_id="mid-abc",
        )
    assert tid == "thread-from-inbound"
    assert prospect.gmail_thread_id == "thread-from-inbound"


def test_anchor_reply_falls_back_to_stored():
    prospect = SimpleNamespace(id=181, gmail_thread_id="thread-stored")
    with patch(
        "app.services.inbound_auto_reply.get_valid_gmail_connection",
        side_effect=RuntimeError("no gmail"),
    ):
        tid = _anchor_reply_thread_id(
            MagicMock(),
            company_id=1,
            user_id=6,
            prospect=prospect,
            inbound_gmail_message_id="mid-abc",
        )
    assert tid == "thread-stored"
