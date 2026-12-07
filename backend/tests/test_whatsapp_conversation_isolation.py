"""Un teléfono / un hilo: no mezclar fichas ni chats @lid ajenos."""

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock

from app.services.whatsapp_meow_authorization import (
    find_prospect_exact_whatsapp_match,
    find_prospect_for_meow_inbound,
)
from app.services.whatsapp_reply_compose import (
    draft_off_topic_for_inbound,
    whatsapp_inbound_offline_draft,
)


def _p(**kw):
    base = dict(
        id=1,
        company_id=1,
        campaign_id=1,
        name="A",
        whatsapp="5491111111111",
        phone="5491111111111",
        sequence_started_at=datetime(2026, 11, 1, tzinfo=UTC),
        meeting_scheduling_state=None,
    )
    base.update(kw)
    return SimpleNamespace(**base)


def test_ambiguous_same_phone_two_live_prospects():
    db = MagicMock()
    camp = SimpleNamespace(id=1, seller_id=14)
    a = _p(id=65, name="Mia")
    b = _p(id=68, name="Otra ficha")
    db.scalars.return_value.all.return_value = [b, a]
    db.get.return_value = camp
    hit = find_prospect_exact_whatsapp_match(
        db, company_id=1, from_digits="5491111111111", seller_user_id=14
    )
    assert hit is None


def test_qa_leftover_does_not_block_real_prospect():
    db = MagicMock()
    camp = SimpleNamespace(id=1, seller_id=14)
    real = _p(id=65, name="Mia")
    qa = _p(id=66, name="WA QA Clean")
    db.scalars.return_value.all.return_value = [qa, real]
    db.get.return_value = camp
    hit = find_prospect_exact_whatsapp_match(
        db, company_id=1, from_digits="5491111111111", seller_user_id=14
    )
    assert hit is real


def test_qa_leftover_alone_does_not_own_the_phone():
    db = MagicMock()
    camp = SimpleNamespace(id=9, seller_id=14)
    qa = _p(id=66, name="WA QA Clean", email="wa.qa.clean@costguard.com.ar")
    db.scalars.return_value.all.return_value = [qa]
    db.get.return_value = camp
    hit = find_prospect_exact_whatsapp_match(
        db, company_id=1, from_digits="5491111111111", seller_user_id=14
    )
    assert hit is None


def test_lid_without_mapping_is_none():
    db = MagicMock()
    db.scalars.return_value.all.return_value = [_p()]
    hit = find_prospect_for_meow_inbound(
        db,
        company_id=1,
        session_uuid="s",
        from_peer="999@lid",
        seller_user_id=14,
    )
    assert hit is None


def test_generic_week_is_off_topic_for_product_question():
    assert draft_off_topic_for_inbound(
        "¿Integran con HubSpot?",
        "Genial WA! ¿Te parece si coordinamos un espacio esta semana para verlo juntos?",
    )


def test_booked_pending_does_not_reask_slot():
    import json

    p = _p(
        name="WA QA Clean",
        meeting_scheduling_state=json.dumps(
            {
                "commercial": {
                    "status": "booked",
                    "calendar_event_id": "testing-meeting-1",
                    "email": "wa.qa.clean@costguard.com.ar",
                    "slot_at": "2026-11-03T18:00:00+00:00",
                }
            }
        ),
        email="wa.qa.clean@costguard.com.ar",
        email_source="prospect",
    )
    camp = SimpleNamespace(timezone="America/Argentina/Buenos_Aires", name="C", product=None)
    draft = whatsapp_inbound_offline_draft(
        p,
        camp,
        inbound_text="Volviendo a la reunión, ¿quedó algo pendiente?",
    )
    assert (draft or "").strip() == ""
