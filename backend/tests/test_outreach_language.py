"""Idioma de outreach es|en."""

from app.services.outreach_language import (
    language_from_campaign_dict,
    language_prompt_block,
    normalize_outreach_language,
)


def test_normalize_outreach_language_spanish_default():
    assert normalize_outreach_language(None) == "es"
    assert normalize_outreach_language("") == "es"
    assert normalize_outreach_language("No importante") == "es"
    assert normalize_outreach_language("Español") == "es"
    assert normalize_outreach_language("spanish") == "es"


def test_normalize_outreach_language_english():
    assert normalize_outreach_language("Inglés") == "en"
    assert normalize_outreach_language("English") == "en"
    assert normalize_outreach_language("en") == "en"


def test_language_from_campaign_dict_prefers_outreach_language():
    assert language_from_campaign_dict({"outreach_language": "en"}) == "en"
    assert language_from_campaign_dict({"target_language": "Inglés"}) == "en"
    assert language_from_campaign_dict({}) == "es"


def test_language_prompt_block_en_mentions_english():
    block = language_prompt_block("en")
    assert "English" in block
    assert "Spanish" in block or "Do not use Spanish" in block


def test_dialect_from_mi_estilo_country():
    from app.services.outreach_language import dialect_from_country, localize_sdr_copy

    assert dialect_from_country(None) == "rioplatense"
    assert dialect_from_country("Argentina") == "rioplatense"
    assert dialect_from_country("España") == "es_es"
    assert dialect_from_country("México") == "es_latam"
    assert dialect_from_country("Estados Unidos") == "en"
    assert "prefieres" in localize_sdr_copy("¿preferís otro mail?", country="España")
    assert "pasas" in localize_sdr_copy("¿Me pasás tu mail?", country="México")
    assert "pasás" in localize_sdr_copy("¿Me pasás tu mail?", country="Argentina")


def test_english_not_interested_keyword():
    from app.services.conversation_intelligence import build_signals_from_keywords

    sig = build_signals_from_keywords("Not interested, please stop emailing me", "low")
    assert sig.objection_type == "not_interested"
