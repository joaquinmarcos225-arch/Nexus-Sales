import pytest

from app.services.lead_sourcing.icp_region import score_region_alignment
from app.services.lead_sourcing.icp_score_audit import _score_industry
from app.services.lead_sourcing.industry_aliases import equivalent_industry
from app.services.prospect_scoring import score_prospect_against_campaign


@pytest.mark.parametrize(
    "region,country",
    [
        ("Buenos Aires", "Argentina"),
        ("CABA", "Argentina"),
        ("Argentina", "Buenos Aires"),
        ("Europa", "Spain"),
        ("España", "Spain"),
        ("Chile y Perú", "Peru"),
        ("Chile y Perú", "Chile"),
        ("Sudamérica", "Colombia"),
        ("Estados Unidos", "United States"),
        ("NA", "Miami, Florida"),
        ("AR", "Argentina"),
        ("LATAM (sin Brasil)", "Argentina"),
    ],
)
def test_region_matches(region, country):
    score, _ = score_region_alignment(region, country)
    assert score >= 85, (region, country, score)


@pytest.mark.parametrize(
    "region,country",
    [
        ("Buenos Aires", "Mexico"),
        ("Europa", "Argentina"),
        ("Chile y Perú", "Colombia"),
        ("LATAM - Brasil", "Brazil"),
        ("LATAM - Brasil", "São Paulo, Brazil"),
    ],
)
def test_region_mismatches(region, country):
    score, _ = score_region_alignment(region, country)
    assert score == 0, (region, country, score)


def test_industry_equivalents():
    assert equivalent_industry("SaaS", "Software Development")
    assert equivalent_industry("SaaS B2B", "IT Services and IT Consulting")
    assert equivalent_industry("Logística", "Transportation, Logistics, Supply Chain and Storage")
    assert equivalent_industry("Inmobiliaria", "Real Estate")
    assert not equivalent_industry("SaaS", "Hospitals and Health Care")
    assert not equivalent_industry("Salud", "Software Development")


def test_audit_industry_scores_equivalent_high():
    score, note = _score_industry("Software Development", "SaaS", origin="prospeo")
    assert score == 90 and "equivalente" in note.lower()
    assert _score_industry("Software Development", "Software Development", origin="prospeo")[0] == 100
    assert _score_industry("Hospitals and Health Care", "SaaS", origin="prospeo")[0] == 0
    similar, _ = _score_industry("IT Services and IT Consulting", "SaaS", origin="prospeo")
    assert similar == 70
    assert similar < 90
    stamped, _ = _score_industry("SaaS", "SaaS", origin="icp")
    assert stamped < 90


def test_saas_contact_in_buenos_aires_is_compatible():
    compat, _, _ = score_prospect_against_campaign(
        {
            "industry": "Software Development",
            "industry_origin": "prospeo",
            "country": "Argentina",
            "role": "CEO",
            "email": "a@b.com",
        },
        campaign_country="Buenos Aires",
        campaign_industry="SaaS",
        campaign_role="CEO",
    )
    assert compat >= 70
