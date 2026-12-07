"""Timezone / payload local para create_calendar_event."""

from datetime import datetime
from zoneinfo import ZoneInfo

from app.services.google_calendar_create import (
    format_google_local_datetime,
    to_campaign_local,
)


def test_to_campaign_local_keeps_wall_clock_in_buenos_aires():
    # 18:00 UTC = 15:00 en Argentina (UTC-3)
    utc = datetime(2026, 7, 28, 18, 0, tzinfo=ZoneInfo("UTC"))
    local = to_campaign_local(utc, "America/Argentina/Buenos_Aires")
    assert local.hour == 15
    assert local.minute == 0
    assert format_google_local_datetime(local) == "2026-07-28T15:00:00"


def test_naive_datetime_treated_as_campaign_local():
    naive = datetime(2026, 7, 28, 15, 30, 0)
    local = to_campaign_local(naive, "America/Argentina/Buenos_Aires")
    assert local.hour == 15
    assert local.minute == 30
    assert format_google_local_datetime(local) == "2026-07-28T15:30:00"


def test_create_calendar_event_body_uses_local_datetime(monkeypatch):
    """El body a Google no debe mandar UTC+Z con timeZone local."""
    captured = {}

    class FakeResp:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {"id": "evt-1", "htmlLink": "https://cal/evt-1"}

    class FakeGetResp:
        status_code = 200

        def json(self):
            return {
                "id": "evt-1",
                "htmlLink": "https://cal/evt-1",
                "conferenceData": {
                    "entryPoints": [
                        {
                            "entryPointType": "hangoutsMeet",
                            "uri": "https://meet.google.com/aaa-bbbb-ccc",
                        }
                    ]
                },
            }

    class FakeClient:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, url, headers=None, params=None, json=None):
            captured["json"] = json
            captured["params"] = params
            return FakeResp()

        def get(self, url, headers=None, params=None):
            captured["got"] = url
            return FakeGetResp()

    monkeypatch.setattr(
        "app.services.google_calendar_create.get_valid_google_calendar_connection",
        lambda *a, **k: ("token", object()),
    )
    monkeypatch.setattr("app.services.google_calendar_create.httpx.Client", FakeClient)

    from app.services.google_calendar_create import create_calendar_event

    start = datetime(2026, 7, 28, 18, 0, tzinfo=ZoneInfo("UTC"))  # 15:00 ART
    out = create_calendar_event(
        db=None,  # type: ignore[arg-type]
        company_id=1,
        seller_user_id=1,
        title="Demo",
        description=None,
        start_at=start,
        duration_minutes=30,
        timezone="America/Argentina/Buenos_Aires",
    )
    body = captured["json"]
    assert body["start"]["dateTime"] == "2026-07-28T15:00:00"
    assert body["start"]["timeZone"] == "America/Argentina/Buenos_Aires"
    assert body["end"]["dateTime"] == "2026-07-28T15:30:00"
    assert not body["start"]["dateTime"].endswith("Z")
    assert body.get("conferenceData", {}).get("createRequest")
    assert captured["params"].get("conferenceDataVersion") == 1
    assert out["event_id"] == "evt-1"
    assert out["meet_link"] == "https://meet.google.com/aaa-bbbb-ccc"


def test_create_calendar_event_puts_prospect_in_attendees(monkeypatch):
    captured = {}

    class FakeResp:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {
                "id": "evt-guest",
                "htmlLink": "https://cal/evt-guest",
                "hangoutLink": "https://meet.google.com/aaa-bbbb-ccc",
                "attendees": [{"email": "ana@acme.com", "displayName": "Ana Paz"}],
            }

    class FakeClient:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, url, headers=None, params=None, json=None):
            captured["json"] = json
            captured["params"] = params
            return FakeResp()

        def patch(self, url, headers=None, params=None, json=None):
            captured["patch"] = json
            return FakeResp()

    monkeypatch.setattr(
        "app.services.google_calendar_create.get_valid_google_calendar_connection",
        lambda *a, **k: ("token", object()),
    )
    monkeypatch.setattr("app.services.google_calendar_create.httpx.Client", FakeClient)

    from app.services.google_calendar_create import create_calendar_event

    create_calendar_event(
        db=None,  # type: ignore[arg-type]
        company_id=1,
        seller_user_id=1,
        title="Demo",
        description=None,
        start_at=datetime(2026, 7, 28, 18, 0, tzinfo=ZoneInfo("UTC")),
        duration_minutes=30,
        attendee_email="ana@acme.com",
        attendee_name="Ana Paz",
        timezone="America/Argentina/Buenos_Aires",
    )
    guests = captured["json"]["attendees"]
    assert guests[0]["email"] == "ana@acme.com"
    assert guests[0]["displayName"] == "Ana Paz"
    assert captured["params"].get("sendUpdates") == "all"
    assert "ana@acme.com" in (captured["json"].get("description") or "")
    assert "patch" not in captured


def test_create_calendar_event_adds_nexus_user_as_guest(monkeypatch):
    captured = {}

    class FakeResp:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {
                "id": "evt-host",
                "htmlLink": "https://cal/evt-host",
                "hangoutLink": "https://meet.google.com/aaa-bbbb-ccc",
                "attendees": [
                    {"email": "ana@acme.com"},
                    {"email": "joaquin@costguard.com.ar"},
                ],
            }

    class FakeClient:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, url, headers=None, params=None, json=None):
            captured["json"] = json
            return FakeResp()

        def patch(self, url, headers=None, params=None, json=None):
            captured["patch"] = json
            return FakeResp()

    monkeypatch.setattr(
        "app.services.google_calendar_create.get_valid_google_calendar_connection",
        lambda *a, **k: ("token", object()),
    )
    monkeypatch.setattr("app.services.google_calendar_create.httpx.Client", FakeClient)

    from app.services.google_calendar_create import create_calendar_event

    create_calendar_event(
        db=None,  # type: ignore[arg-type]
        company_id=1,
        seller_user_id=1,
        title="Demo",
        description=None,
        start_at=datetime(2026, 7, 28, 18, 0, tzinfo=ZoneInfo("UTC")),
        duration_minutes=30,
        attendee_email="ana@acme.com",
        host_email="joaquin@costguard.com.ar",
        timezone="America/Argentina/Buenos_Aires",
    )
    mails = [a["email"] for a in captured["json"]["attendees"]]
    assert "ana@acme.com" in mails
    assert "joaquin@costguard.com.ar" in mails
    assert "patch" not in captured


def test_create_calendar_event_patches_guest_if_google_drops_attendees(monkeypatch):
    captured = {}

    class FakePost:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {
                "id": "evt-noguest",
                "htmlLink": "https://cal/evt-noguest",
                "hangoutLink": "https://meet.google.com/aaa-bbbb-ccc",
            }

    class FakeGet:
        status_code = 200

        def json(self):
            return {
                "id": "evt-noguest",
                "htmlLink": "https://cal/evt-noguest",
                "hangoutLink": "https://meet.google.com/aaa-bbbb-ccc",
            }

    class FakePatch:
        status_code = 200

        def json(self):
            return {
                "id": "evt-noguest",
                "htmlLink": "https://cal/evt-noguest",
                "hangoutLink": "https://meet.google.com/aaa-bbbb-ccc",
                "attendees": [{"email": "ana@acme.com"}],
            }

    class FakeClient:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, url, headers=None, params=None, json=None):
            captured["json"] = json
            return FakePost()

        def get(self, url, headers=None, params=None):
            return FakeGet()

        def patch(self, url, headers=None, params=None, json=None):
            captured["patch"] = json
            captured["patch_params"] = params
            return FakePatch()

    monkeypatch.setattr(
        "app.services.google_calendar_create.get_valid_google_calendar_connection",
        lambda *a, **k: ("token", object()),
    )
    monkeypatch.setattr("app.services.google_calendar_create.httpx.Client", FakeClient)

    from app.services.google_calendar_create import create_calendar_event

    create_calendar_event(
        db=None,  # type: ignore[arg-type]
        company_id=1,
        seller_user_id=1,
        title="Demo",
        description=None,
        start_at=datetime(2026, 7, 28, 18, 0, tzinfo=ZoneInfo("UTC")),
        duration_minutes=30,
        attendee_email="ana@acme.com",
        timezone="America/Argentina/Buenos_Aires",
    )
    assert captured["json"]["attendees"][0]["email"] == "ana@acme.com"
    assert captured["patch"]["attendees"][0]["email"] == "ana@acme.com"
    assert captured["patch_params"].get("sendUpdates") == "all"


def test_create_calendar_event_keeps_test_gmail_as_guest(monkeypatch):
    """Mails tipados tipo test@gmail.com deben ir a Invitados (no filtrarlos)."""
    captured = {}

    class FakeResp:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {
                "id": "evt-test",
                "htmlLink": "https://cal/evt-test",
                "hangoutLink": "https://meet.google.com/tes-tmeet-lnk",
                "attendees": [{"email": "test@gmail.com"}],
            }

    class FakeClient:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, url, headers=None, params=None, json=None):
            captured["json"] = json
            captured["params"] = params
            return FakeResp()

        def get(self, url, headers=None, params=None):
            return FakeResp()

        def patch(self, *a, **k):
            raise AssertionError("no patch expected")

    monkeypatch.setattr(
        "app.services.google_calendar_create.get_valid_google_calendar_connection",
        lambda *a, **k: ("token", object()),
    )
    monkeypatch.setattr("app.services.google_calendar_create.httpx.Client", FakeClient)

    from app.services.google_calendar_create import create_calendar_event

    out = create_calendar_event(
        db=None,  # type: ignore[arg-type]
        company_id=1,
        seller_user_id=1,
        title="Demo",
        description=None,
        start_at=datetime(2026, 7, 28, 18, 0, tzinfo=ZoneInfo("UTC")),
        duration_minutes=30,
        attendee_email="test@gmail.com",
        timezone="America/Argentina/Buenos_Aires",
        require_guest=True,
        require_meet=True,
    )
    assert captured["json"]["attendees"][0]["email"] == "test@gmail.com"
    assert captured["params"].get("sendUpdates") == "all"
    assert out["meet_link"]
    assert out["attendee_email"] == "test@gmail.com"


def test_meet_link_from_event_reads_conference_entry_points():
    from app.services.google_calendar_create import meet_link_from_event

    assert meet_link_from_event({"hangoutLink": "https://meet.google.com/hang"}) == (
        "https://meet.google.com/hang"
    )
    assert meet_link_from_event(
        {
            "conferenceData": {
                "entryPoints": [
                    {"entryPointType": "video", "uri": "https://other"},
                    {"entryPointType": "hangoutsMeet", "uri": "https://meet.google.com/xyz-abcd-efg"},
                ]
            }
        }
    ) == "https://meet.google.com/xyz-abcd-efg"
    assert meet_link_from_event({}) is None
