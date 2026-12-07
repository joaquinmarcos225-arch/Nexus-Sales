"""Tests de conteo fijo de prospectos encontrados por campaña."""

from unittest.mock import MagicMock

from app.models.campaign import Campaign
from app.services.campaign_prospects import (
    get_campaign_prospects_found_total,
    record_campaign_prospect_found,
)


def test_record_and_get_found_total_increments_without_delete_effect():
    campaign = Campaign(
        id=1,
        company_id=1,
        seller_id=1,
        product_id=1,
        name="Test",
        prospect_count=10,
        calendar_link="",
        timezone="UTC",
        available_hours="9-18",
        tone="profesional",
        estimated_meetings_min=0,
        estimated_meetings_max=0,
        estimated_cost_min=0,
        estimated_cost_max=0,
        prospects_found_total=0,
    )
    db = MagicMock()
    campaign.prospects_found_total = 2
    db.scalar.side_effect = lambda _stmt: 3

    record_campaign_prospect_found(db, campaign)
    assert campaign.prospects_found_total == 3

    campaign.prospects_found_total = 10
    found = get_campaign_prospects_found_total(db, 1, campaign=campaign)
    assert found == 10
