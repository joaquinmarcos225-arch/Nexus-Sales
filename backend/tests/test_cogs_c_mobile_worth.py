"""C: no pagar enrich móvil si el lead no vale (score/engagement)."""

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import patch

from app.services.lead_sourcing.prospeo_phone import (
    mobile_enrich_min_score,
    prospect_worth_mobile_enrich,
)
from app.services.manual_prospect_channel_enrichment import ensure_whatsapp_mobile


def test_mobile_enrich_min_score_default():
    assert mobile_enrich_min_score() == 70


def test_worth_by_score():
    p = SimpleNamespace(
        compatibility_score=75,
        last_inbound_at=None,
        interest_level="low",
        interest_probability=10,
    )
    assert prospect_worth_mobile_enrich(p, None) is True


def test_not_worth_low_score_no_engagement():
    p = SimpleNamespace(
        compatibility_score=40,
        last_inbound_at=None,
        interest_level="low",
        interest_probability=10,
    )
    assert prospect_worth_mobile_enrich(p, None) is False


def test_worth_by_inbound():
    p = SimpleNamespace(
        compatibility_score=40,
        last_inbound_at=datetime.now(UTC),
        interest_level="low",
        interest_probability=10,
    )
    assert prospect_worth_mobile_enrich(p, None) is True


def test_worth_wa_only_campaign():
    p = SimpleNamespace(
        compatibility_score=20,
        last_inbound_at=None,
        interest_level="low",
        interest_probability=0,
    )
    camp = SimpleNamespace(
        allowed_channels=["whatsapp"],
        sequence_plan={"steps": [{"day": 1, "channel": "whatsapp"}]},
    )
    assert prospect_worth_mobile_enrich(p, camp) is True


def test_ensure_whatsapp_skips_enrich_when_not_worth():
    prospect = SimpleNamespace(
        email="a@acme.com",
        whatsapp=None,
        phone=None,
        compatibility_score=35,
        last_inbound_at=None,
        interest_level="low",
        interest_probability=5,
    )
    camp = SimpleNamespace(
        allowed_channels=["email", "linkedin", "whatsapp"],
        sequence_plan={
            "mode": "fixed",
            "steps": [
                {"day": 1, "channel": "email"},
                {"day": 10, "channel": "whatsapp"},
            ],
        },
    )
    with patch(
        "app.services.manual_prospect_channel_enrichment.enrich_missing_channels"
    ) as enrich:
        ok = ensure_whatsapp_mobile(SimpleNamespace(), prospect, camp)
    assert ok is False
    enrich.assert_not_called()
