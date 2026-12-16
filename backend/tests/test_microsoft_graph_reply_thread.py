from unittest.mock import MagicMock, patch

from app.services.microsoft_graph_send import send_email_for_user


@patch("app.services.microsoft_graph_send.get_valid_microsoft_mail_connection")
def test_send_email_thread_uses_create_reply_html_then_send(mock_conn):
    mock_row = MagicMock()
    mock_row.external_email = "sdr@outlook.com"
    mock_conn.return_value = ("token", mock_row)

    class FakeResp:
        def __init__(self, *, json_data=None, status_code=201):
            self.status_code = status_code
            self._json = json_data or {}

        def raise_for_status(self):
            return None

        def json(self):
            return self._json

    posts: list[dict] = []

    class FakeClient:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, url, **kwargs):
            posts.append({"method": "POST", "url": url, "json": kwargs.get("json")})
            if url.endswith("/createReply"):
                return FakeResp(json_data={"id": "draft-abc-123"})
            return FakeResp(status_code=202)

        def patch(self, url, **kwargs):
            posts.append({"method": "PATCH", "url": url, "json": kwargs.get("json")})
            return FakeResp(status_code=200)

    mock_db = MagicMock()
    body = "Línea uno.\n\nLínea dos.\n\nSaludos,\nJoaquin"
    with patch("app.services.microsoft_graph_send.httpx.Client", FakeClient):
        out = send_email_for_user(
            mock_db,
            company_id=1,
            user_id=2,
            to_addr="prospect@gmail.com",
            subject="Re:",
            body=body,
            reply_to_message_id="AQMkADAwATM3ZmYBLWMw",
        )
    assert len(posts) == 3
    assert posts[0]["url"].endswith("/createReply")
    assert posts[0]["json"]["message"]["body"]["contentType"] == "HTML"
    assert "<p" in posts[0]["json"]["message"]["body"]["content"]
    assert posts[1]["method"] == "PATCH"
    assert posts[1]["json"]["body"]["contentType"] == "HTML"
    assert posts[2]["url"].endswith("/draft-abc-123/send")
    assert out.get("in_thread") is True