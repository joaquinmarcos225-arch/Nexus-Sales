"""Ajuste fino del Fit ICP: más granularidad sin cruzar el umbral de import."""

from app.services.lead_sourcing.fit_refinement import FIT_GATE, refine_fit_score


def test_refinement_never_crosses_gate():
    above, _ = refine_fit_score(70, prospect_role="Pasante de ventas", campaign_role="CEO")
    assert above >= FIT_GATE
    below, _ = refine_fit_score(
        65,
        prospect_role="CEO",
        campaign_role="CEO",
        email="ceo@acme.com",
        linkedin_url="https://linkedin.com/in/x",
        phone="+54911",
    )
    assert below < FIT_GATE


def test_seniority_and_channels_spread_scores():
    base = 93
    senior, _ = refine_fit_score(
        base,
        prospect_role="Director Comercial",
        campaign_role="Director Comercial",
        email="ana@acme.com",
        linkedin_url="https://linkedin.com/in/ana",
    )
    junior, _ = refine_fit_score(base, prospect_role="Asistente comercial", campaign_role="Director Comercial")
    assert senior > junior
    assert senior != base or junior != base


def test_only_perfect_base_can_reach_100():
    score, _ = refine_fit_score(
        99,
        prospect_role="CEO",
        campaign_role="CEO",
        prospect_industry="SaaS",
        campaign_industry="SaaS",
        email="ceo@acme.com",
        linkedin_url="https://linkedin.com/in/x",
        phone="+54911",
    )
    assert score == 99


def test_score_stays_in_1_100():
    low, _ = refine_fit_score(0, prospect_role="Pasante", campaign_role="CEO")
    assert low >= 1
