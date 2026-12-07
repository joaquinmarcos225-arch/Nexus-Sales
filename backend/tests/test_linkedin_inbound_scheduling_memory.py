"""LinkedIn inbound: orchestrador antes que copy genérico (mail+horario)."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

from app.services.commercial_conversation_state import sync_commercial_facts
from app.services.linkedin_assisted_service import ensure_linkedin_draft

FAKE_DB = object()
MAIL = "contacto@empresa.com"


def _campaign():
    return SimpleNamespace(
        id=9,
        company_id=1,
        seller_id=14,
        product_id=1,
        timezone="America/Argentina/Buenos_Aires",
        calendar_link=None,
        tone="profesional",
    )


def _prospect(**kw):
    base = dict(
        id=65,
        name="Ana",
        email=None,
        email_source=None,
        meeting_scheduling_state=None,
        linkedin_url="https://www.linkedin.com/in/ana-test/",
        linkedin_assisted_draft=None,
        interest_level="high",
        sequence_started_at=datetime.now(UTC) - timedelta(days=3),
    )
    base.update(kw)
    return SimpleNamespace(**base)


class _Hist:
    direction = "inbound"
    channel = "linkedin"
    message = "Mi mail es contacto@empresa.com, el martes 15 hs me viene bien"


@patch("app.services.linkedin_assisted_service._conversation_for_prospect", return_value=[_Hist()])
@patch("app.services.linkedin_assisted_service.campaign_education_blob", return_value="")
@patch("app.services.linkedin_assisted_service.is_real_linkedin_profile_url", return_value=True)
@patch("app.services.meeting_booking._active_meeting_row", return_value=None)
@patch("app.services.meeting_booking._book_with_calendar_availability")
def test_linkedin_inbound_email_and_slot_does_not_reask_mail(book_fn, _active, _real, _blob, _hist):
    p = _prospect()
    sync_commercial_facts(
        p,
        f"Mi mail es {MAIL}, el martes 15 hs",
        timezone="America/Argentina/Buenos_Aires",
    )
    book_fn.return_value = {
        "calendar_created": True,
        "google_calendar_event_id": "evt_li",
        "confirmation_reply": f"Listo Ana, te agendé. Invitación a {MAIL}.",
    }
    draft = ensure_linkedin_draft(FAKE_DB, p, _campaign())
    low = (draft or "").lower()
    assert "me pasás tu mail" not in low
    assert "me pasas tu mail" not in low
