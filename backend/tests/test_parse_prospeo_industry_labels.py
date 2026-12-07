from app.services.lead_sourcing.industry_aliases import parse_prospeo_industry_labels
from app.services.lead_sourcing.role_person_search import build_role_first_filter_variants


def test_software_saas_maps_to_valid_prospeo_labels():
    labels = parse_prospeo_industry_labels("Software / SaaS")
    assert "Software Development" in labels
    assert "Computer Software" not in labels
    assert "Internet" not in labels


def test_legacy_computer_software_never_emitted():
    labels = parse_prospeo_industry_labels("Computer Software, Internet")
    assert "Computer Software" not in labels
    assert "Internet" not in labels
    assert labels  # debe caer a labels válidos vía alias/fallback


def test_keeps_technology_information_and_internet_intact():
    blob = (
        "Software Development, IT Services and IT Consulting, "
        "Technology, Information and Internet"
    )
    labels = parse_prospeo_industry_labels(blob)
    assert "Technology, Information and Internet" in labels
    assert "Software Development" in labels
    assert "IT Services and IT Consulting" in labels
    assert "Technology" not in labels
    assert "Information and Internet" not in labels


def test_role_first_variants_use_valid_prospeo_industries():
    from types import SimpleNamespace

    campaign = SimpleNamespace(
        target_country="España",
        target_role="Founder, Head of Sales",
        target_industry=(
            "Software Development, IT Services and IT Consulting, "
            "Technology, Information and Internet"
        ),
    )
    _variants, meta = build_role_first_filter_variants(campaign)
    keywords = meta["industry_keywords"]
    assert "Technology, Information and Internet" in keywords
    assert "Technology" not in keywords
