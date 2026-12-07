import base64
from email import message_from_bytes
from unittest.mock import MagicMock, patch

import httpx

from app.services import gmail_drafts


def _decode(raw: str):
    pad = "=" * (-len(raw) % 4)
    return message_from_bytes(base64.urlsafe_b64decode(raw + pad))


def _fake_client(captured: list[dict], *, fail_thread: bool = False):
    client = MagicMock()

    def post(url, headers=None, json=None):
        captured.append(json)
        thread = (json or {}).get("message", {}).get("threadId")
        request = httpx.Request("POST", url)
        if fail_thread and thread:
            return httpx.Response(404, request=request, text="not found")
        return httpx.Response(
            200,
            request=request,
            json={"id": "d1", "message": {"id": "m1", "threadId": thread or "new-thread"}},
        )

    client.post.side_effect = post
    client.__enter__ = lambda self: client
    client.__exit__ = lambda self, *a: False
    return client


def _run(captured: list[dict], *, thread_id: str | None, fail_thread: bool = False):
    with (
        patch.object(gmail_drafts, "get_valid_gmail_connection", return_value=("tok", MagicMock())),
        patch.object(gmail_drafts.httpx, "Client", return_value=_fake_client(captured, fail_thread=fail_thread)),
        patch(
            "app.services.gmail_send.thread_reply_context",
            return_value=("<abc@mail.gmail.com>", "<root@x> <abc@mail.gmail.com>", "Re: Idea para Acme"),
        ),
    ):
        return gmail_drafts.create_draft_for_user(
            MagicMock(),
            company_id=1,
            user_id=1,
            to_addr="ana@acme.com",
            subject="Re: Idea",
            body="Hola Ana",
            thread_id=thread_id,
        )


def test_draft_stays_in_original_thread() -> None:
    captured: list[dict] = []
    out = _run(captured, thread_id="t-original")
    assert out["thread_id"] == "t-original"
    msg = captured[-1]["message"]
    assert msg["threadId"] == "t-original"
    mime = _decode(msg["raw"])
    assert mime["In-Reply-To"] == "<abc@mail.gmail.com>"
    assert "<root@x>" in mime["References"]
    assert mime["Subject"] == "Re: Idea para Acme"


def test_draft_without_thread_creates_new_one() -> None:
    captured: list[dict] = []
    out = _run(captured, thread_id=None)
    assert "threadId" not in captured[-1]["message"]
    assert _decode(captured[-1]["message"]["raw"])["Subject"] == "Re: Idea"
    assert out["thread_id"] == "new-thread"


def test_thread_reply_subject() -> None:
    from app.services.gmail_send import thread_reply_subject

    assert thread_reply_subject("Idea para Acme", "Gracias") == "Re: Idea para Acme"
    assert thread_reply_subject("RE: Re: Idea", "Gracias") == "Re: Idea"
    assert thread_reply_subject("", "Gracias por responder") == "Gracias por responder"


def test_missing_thread_falls_back_to_new_draft() -> None:
    captured: list[dict] = []
    out = _run(captured, thread_id="t-borrado", fail_thread=True)
    assert len(captured) == 2
    assert "threadId" not in captured[-1]["message"]
    assert out["thread_id"] == "new-thread"
