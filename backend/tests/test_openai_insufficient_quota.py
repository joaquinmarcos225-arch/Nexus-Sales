from app.services.openai_service import _is_insufficient_quota


class _Err(Exception):
    def __init__(self, msg, body=None, code=None):
        super().__init__(msg)
        self.body = body
        self.code = code


def test_detects_insufficient_quota():
    body = {"error": {"type": "insufficient_quota", "code": "insufficient_quota"}}
    assert _is_insufficient_quota(_Err("429", body=body))
    assert _is_insufficient_quota(_Err("x", code="insufficient_quota"))
    assert _is_insufficient_quota(_Err("Error code: 429 - {'type': 'insufficient_quota'}"))


def test_plain_rate_limit_still_retryable():
    body = {"error": {"type": "rate_limit_exceeded", "code": "rate_limit_exceeded"}}
    assert not _is_insufficient_quota(_Err("Rate limit reached", body=body))
