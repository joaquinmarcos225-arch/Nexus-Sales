"""Nexus no inventa ni hereda mails de baterías QA en un prospecto real."""

from types import SimpleNamespace

from app.services.commercial_conversation_state import (
    apply_stated_email,
    clear_commercial_conversation,
    clear_stated_email,
    persistable_stated_email,
    prospect_booking_email,
    sync_commercial_facts,
)


def _prospect(**kw):
    base = dict(
        id=65,
        name="mia alvarez",
        company_name="Humand",
        email=None,
        email_source=None,
        meeting_scheduling_state=None,
        commercial_state_is_testing=False,
    )
    base.update(kw)
    return SimpleNamespace(**base)


def test_fixture_email_does_not_stick_to_real_prospect():
    p = _prospect()
    assert persistable_stated_email("prueba.controlada@costguard.com.ar", p) is None
    assert apply_stated_email(p, "prueba.controlada@costguard.com.ar") is None
    assert p.email is None
    assert p.email_source is None


def test_real_person_email_is_not_blocked():
    p = _prospect()
    assert apply_stated_email(p, "ana@acme.com") == "ana@acme.com"
    assert p.email == "ana@acme.com"


def test_real_inbound_email_still_persists():
    p = _prospect()
    sync_commercial_facts(p, "Mi mail es ana@acme.com", timezone="America/Argentina/Buenos_Aires")
    assert p.email == "ana@acme.com"
    assert p.email_source == "prospect"
    assert prospect_booking_email(p) == "ana@acme.com"


def test_sync_ignores_controlled_fixture_on_real_prospect():
    p = _prospect()
    sync_commercial_facts(
        p,
        "Mi email es prueba.controlada@costguard.com.ar",
        timezone="America/Argentina/Buenos_Aires",
    )
    assert p.email is None
    assert prospect_booking_email(p) is None


def test_clear_stated_email_drops_leftover_and_commercial():
    p = _prospect(
        email="prueba.controlada@costguard.com.ar",
        email_source="prospect",
        meeting_scheduling_state=(
            '{"commercial":{"email":"prueba.controlada@costguard.com.ar",'
            '"status":"ready_to_book"}}'
        ),
    )
    clear_stated_email(p)
    clear_commercial_conversation(p)
    assert p.email is None
    assert p.email_source is None
    assert p.meeting_scheduling_state in (None, "{}")
    assert prospect_booking_email(p) is None
