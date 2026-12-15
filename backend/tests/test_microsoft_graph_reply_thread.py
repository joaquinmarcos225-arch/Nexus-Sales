from unittest.mock import MagicMock, patch

from app.services.microsoft_graph_send import send_email_for_user


@patch("app.services.microsoft_graph_send.get_valid_microsoft_mail_connection")
def test_send_email_uses_reply_when_inbound_id(mock_conn):
    mock_row = MagicMock()
    mock_row.external_email = "sdr@outlook.com"
    mock_conn.return_value = ("token", mock_row)

    class FakeResp:
        status_code = 202

        def raise_for_status(self):
            return None

    captured: dict = {}

    class FakeClient:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, url, **kwargs):
            captured["url"] = url
            captured["json"] = kwargs.get("json")
            return FakeResp()

    mock_db = MagicMock()
    with patch("app.services.microsoft_graph_send.httpx.Client", FakeClient):
        out = send_email_for_user(
            mock_db,
            company_id=1,
            user_id=2,
            to_addr="prospect@gmail.com",
            subject="Wrong standalone subject",
            body="Hola, sigo el hilo.",
            reply_to_message_id="AQMkADAwATM3ZmYBLWMw",
        )
    assert "/reply" in captured["url"]
    assert captured["json"]["comment"] == "Hola, sigo el hilo."
    assert out.get("in_thread") is True