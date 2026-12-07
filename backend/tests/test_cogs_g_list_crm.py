"""G: listas/CRM no gastan Prospeo buscando canales faltantes."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

from app.services.manual_channel_enrich_job import (
    STATUS_SKIPPED,
    begin_manual_channel_enrich,
    is_list_or_crm_source,
)
from app.services.manual_prospect_channel_enrichment import ensure_whatsapp_mobile


def test_is_list_or_crm_source():
    assert is_list_or_crm_source(SimpleNamespace(source_provider="manual")) is True
    assert is_list_or_crm_source(SimpleNamespace(source_provider="csv")) is True
    assert is_list_or_crm_source(SimpleNamespace(source_provider="prospeo")) is False
    assert (
        is_list_or_crm_source(
            SimpleNamespace(source_provider=None, hubspot_contact_id="hs1")
        )
        is True
    )


def test_begin_skips_prospeo_for_manual_list():
    prospect = SimpleNamespace(
        source_provider="manual",
        email="a@acme.com",
        linkedin_url=None,
        phone=None,
        whatsapp=None,
        name="Ana",
        company_name="Acme",
        channel_enrich_status="none",
        channel_enrich_deadline_at=None,
        channel_enrich_message=None,
    )
    plan = {
        "steps": [
            {"day": 1, "channel": "email"},
            {"day": 10, "channel": "whatsapp"},
        ]
    }
    out = begin_manual_channel_enrich(None, prospect, sequence_plan=plan)
    assert out["status"] == STATUS_SKIPPED
    assert out["enriching"] is False
    assert prospect.channel_enrich_status == STATUS_SKIPPED


def test_ensure_whatsapp_no_prospeo_for_list_source():
    prospect = SimpleNamespace(
        source_provider="manual",
        email="a@acme.com",
        whatsapp=None,
        phone=None,
        compatibility_score=80,
        last_inbound_at=None,
        interest_level="low",
        interest_probability=10,
    )
    camp = SimpleNamespace(
        allowed_channels=["email", "whatsapp"],
        sequence_plan={"steps": [{"day": 1, "channel": "whatsapp"}]},
    )
    with patch(
        "app.services.manual_prospect_channel_enrichment.enrich_missing_channels"
    ) as enrich:
        ok = ensure_whatsapp_mobile(None, prospect, camp)
    assert ok is False
    enrich.assert_not_called()
