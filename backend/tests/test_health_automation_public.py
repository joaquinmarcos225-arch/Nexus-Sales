"""GET /health/automation no expone PII de Calendar/Gmail en last_result_meta."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi.testclient import TestClient

from app.main import app
from app.services.health_automation_public import sanitize_automation_meta_for_public


def test_sanitize_removes_debug_tail_and_attendee_fields():
    meta = {
        "matched": 0,
        "per_seller": [
            {
                "company_id": 1,
                "user_id": 6,
                "matched": 0,
                "events_seen": 53,
                "debug_tail": [
                    {
                        "event_id": "0ud3m27ih08itdhqgcdgt9ja9n",
                        "summary": "Reunión confidencial",
                        "organizer_raw": "seller@example.com",
                        "all_attendees_normalized": ["guest@gmail.com", "seller@example.com"],
                        "attendee_comparisons": [{"email_raw": "a@b.com"}],
                    }
                ],
            }
        ],
    }
    clean = sanitize_automation_meta_for_public(meta)
    assert "debug_tail" not in str(clean)
    row = clean["per_seller"][0]
    assert row["events_seen"] == 53
    assert row["company_id"] == 1
    assert "summary" not in row
    assert "guest@gmail.com" not in str(clean)


def test_sanitize_redacts_emails_in_gmail_job_errors():
    meta = {
        "imported": 0,
        "errors": [
            "campaign=2: HTTPStatusError: Client error '403 Forbidden' for url "
            "'https://gmail.googleapis.com/gmail/v1/users/me/messages?q=from%3Aenrique.navarrete%40onum.com'"
        ],
    }
    clean = sanitize_automation_meta_for_public(meta)
    assert "enrique.navarrete" not in clean["errors"][0]
    assert "onum.com" not in clean["errors"][0]
    assert "campaign=2" in clean["errors"][0]


def test_health_automation_endpoint_strips_sensitive_meta(monkeypatch):
    sensitive_meta = {
        "per_seller": [
            {
                "company_id": 1,
                "user_id": 6,
                "events_seen": 10,
                "debug_tail": [
                    {
                        "event_id": "0ud3m27ih08itdhqgcdgt9ja9n",
                        "summary": "Reunión confidencial",
                        "all_attendees_normalized": ["guest@gmail.com"],
                    }
                ],
            }
        ],
        "errors": ["fail for user@secret.com"],
    }

    class _Job:
        job_key = "automation:tick_calendar_sync"
        last_started_at = datetime.now(UTC)
        last_finished_at = datetime.now(UTC)
        last_success_at = datetime.now(UTC)
        last_error = None
        run_count = 1
        last_result_meta = sensitive_meta

    class _FakeSession:
        def scalars(self, *_a, **_k):
            class _R:
                def all(self):
                    return [_Job()]

            return _R()

        def close(self):
            return None

    monkeypatch.setattr("app.database.session.SessionLocal", lambda: _FakeSession())
    monkeypatch.setattr(
        "app.services.inbound_auto_reply.count_inbound_auto_reply_tasks",
        lambda _db: {},
    )

    client = TestClient(app)
    res = client.get("/health/automation")
    assert res.status_code == 200
    data = res.json()
    assert "jobs" in data and len(data["jobs"]) == 1
    meta = data["jobs"][0]["last_result_meta"]
    assert meta is not None
    assert "debug_tail" not in str(meta)
    assert "guest@gmail.com" not in str(meta)
    assert "Reunión confidencial" not in str(meta)
    assert "secret.com" not in str(meta)
    assert meta["per_seller"][0]["events_seen"] == 10
