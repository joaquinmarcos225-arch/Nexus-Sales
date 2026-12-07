"""Skip de search-person si la misma campaña ya obtuvo NO_RESULTS en dominio+cargo."""

from unittest.mock import MagicMock, patch

from app.schemas.lead_sourcing import CompanyCandidateRead
from app.services.lead_sourcing.mvp_enrichment import (
    clear_empty_domain_search,
    empty_search_skip_key,
    is_definitive_empty_prospeo_search,
    record_empty_domain_search,
    run_mvp_company_enrichment,
    should_skip_empty_domain_search,
)
from app.services.lead_sourcing.prospeo_api_health import (
    SEARCH_OUTCOME_BLOCKED_RATE_LIMIT,
    SEARCH_OUTCOME_NO_RESULTS,
    ProspeoHealth,
)


def test_only_no_results_is_definitive_empty():
    assert is_definitive_empty_prospeo_search(search_outcome=SEARCH_OUTCOME_NO_RESULTS)
    assert not is_definitive_empty_prospeo_search(
        search_outcome=SEARCH_OUTCOME_NO_RESULTS,
        error_code="RATE_LIMITED",
    )
    assert not is_definitive_empty_prospeo_search(
        search_outcome=SEARCH_OUTCOME_BLOCKED_RATE_LIMIT,
    )
    assert not is_definitive_empty_prospeo_search(
        search_outcome=SEARCH_OUTCOME_NO_RESULTS,
        error_code="INSUFFICIENT_CREDITS",
    )
    assert not is_definitive_empty_prospeo_search(
        search_outcome=SEARCH_OUTCOME_NO_RESULTS,
        search_blocked=True,
    )


def test_skip_is_scoped_to_domain_and_role():
    recorded = record_empty_domain_search(
        {},
        domain="acme.com",
        role="CEO",
        search_outcome=SEARCH_OUTCOME_NO_RESULTS,
    )
    assert should_skip_empty_domain_search(recorded, domain="acme.com", role="CEO")
    assert should_skip_empty_domain_search(recorded, domain="acme.com", role=" ceo ")
    assert not should_skip_empty_domain_search(recorded, domain="acme.com", role="CFO")
    assert not should_skip_empty_domain_search(recorded, domain="other.com", role="CEO")
    other_campaign = {}
    assert not should_skip_empty_domain_search(other_campaign, domain="acme.com", role="CEO")


def test_429_is_not_stored_as_empty():
    out = record_empty_domain_search(
        {},
        domain="acme.com",
        role="CEO",
        search_outcome=SEARCH_OUTCOME_BLOCKED_RATE_LIMIT,
        error_code="RATE_LIMITED",
    )
    assert out == {}
    assert not should_skip_empty_domain_search(out, domain="acme.com", role="CEO")


def test_finding_people_clears_empty_skip():
    prior = record_empty_domain_search(
        {},
        domain="acme.com",
        role="CEO",
        search_outcome=SEARCH_OUTCOME_NO_RESULTS,
    )
    cleared = clear_empty_domain_search(prior, domain="acme.com", role="CEO")
    assert empty_search_skip_key("acme.com", "CEO") not in cleared
    assert not should_skip_empty_domain_search(cleared, domain="acme.com", role="CEO")


def _company():
    return CompanyCandidateRead(
        external_id="co1",
        provider="web_search",
        name="Acme SA",
        company_domain="acme.com",
        website_url="https://acme.com",
        domain_trust="verified",
        icp_relevance_score=80,
        result_kind="company",
        country="Argentina",
        industry="SaaS",
    )


def test_enrichment_skips_prospeo_on_prior_no_results():
    campaign = MagicMock()
    campaign.id = 9
    campaign.company_id = 1
    campaign.target_role = "CEO"
    campaign.target_country = "Argentina"
    campaign.target_industry = "SaaS"
    campaign.target_company_size = None

    mock_prospeo = MagicMock()
    mock_prospeo.is_configured.return_value = True
    prior = record_empty_domain_search(
        {},
        domain="acme.com",
        role="CEO",
        search_outcome=SEARCH_OUTCOME_NO_RESULTS,
    )

    with patch(
        "app.services.lead_sourcing.mvp_enrichment.get_contact_enrichment_provider",
        return_value=mock_prospeo,
    ), patch(
        "app.services.lead_sourcing.prospeo_api_health.fetch_prospeo_account_health",
        return_value=ProspeoHealth(configured=True),
    ), patch(
        "app.services.lead_sourcing.mvp_enrichment.search_people_at_company_with_diagnostic",
    ) as mock_search:
        _, _, stats = run_mvp_company_enrichment(
            companies=[_company()],
            people=[],
            campaign=campaign,
            fit_threshold=70,
            skip_company_firmographics=True,
            prior_empty_searches=prior,
        )
        mock_search.assert_not_called()

    assert int(stats.get("companies_skipped_empty_search") or 0) == 1


def test_enrichment_searches_again_if_role_changed():
    campaign = MagicMock()
    campaign.id = 9
    campaign.company_id = 1
    campaign.target_role = "CFO"
    campaign.target_country = "Argentina"
    campaign.target_industry = "SaaS"
    campaign.target_company_size = None

    mock_prospeo = MagicMock()
    mock_prospeo.is_configured.return_value = True
    prior = record_empty_domain_search(
        {},
        domain="acme.com",
        role="CEO",
        search_outcome=SEARCH_OUTCOME_NO_RESULTS,
    )

    with patch(
        "app.services.lead_sourcing.mvp_enrichment.get_contact_enrichment_provider",
        return_value=mock_prospeo,
    ), patch(
        "app.services.lead_sourcing.prospeo_api_health.fetch_prospeo_account_health",
        return_value=ProspeoHealth(configured=True),
    ), patch(
        "app.services.lead_sourcing.mvp_enrichment.search_people_at_company_with_diagnostic",
        return_value=([], {"search_outcome": SEARCH_OUTCOME_NO_RESULTS, "request_executed": True}),
    ) as mock_search:
        run_mvp_company_enrichment(
            companies=[_company()],
            people=[],
            campaign=campaign,
            fit_threshold=70,
            skip_company_firmographics=True,
            prior_empty_searches=prior,
        )
        mock_search.assert_called_once()
