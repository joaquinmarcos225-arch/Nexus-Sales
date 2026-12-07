"""Contraste educado vs «ya usamos X» / diferencia con X."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

from app.services import competitor_contrast as cc


def _campaign(**kw):
    product = SimpleNamespace(
        name=kw.pop("product_name", "HR Soft"),
        value_proposition=kw.pop(
            "vp",
            "Automatiza altas, liquidaciones y onboarding sin planillas sueltas.",
        ),
        description="",
        target_notes=kw.pop("notes", "Beneficios:\nAhorro de horas en RRHH.\n"),
    )
    return SimpleNamespace(
        name="Camp RRHH",
        product=product,
        product_id=1,
        **kw,
    )


def _nexus_campaign():
    return _campaign(
        product_name="Nexus Sales",
        vp=(
            "Automatiza entre 60% y 90% de tareas manuales de prospección outbound "
            "integrando email, LinkedIn y WhatsApp en un flujo único con IA, "
            "permitiendo que el SDR solo intervenga cuando el prospecto muestra interés real."
        ),
        notes="Beneficios principales\nReducción del 60-90% en carga manual.\n",
    )


def test_extract_competitor_from_ya_usamos():
    assert cc.extract_competitor_name("Ya usamos BambooHR para el equipo") == "BambooHR"
    assert cc.extract_competitor_name("estamos con Lusha").lower() == "lusha"
    assert cc.extract_competitor_name("Dale, agendemos mañana") == ""


def test_integran_con_hubspot_is_not_competitor_contrast():
    assert cc.extract_competitor_name("¿Integran con HubSpot?") == ""
    block = cc.competitor_context_for_education("¿Integran con HubSpot?", _nexus_campaign())
    low = block.lower()
    assert "pregunta de integración" in low
    assert "comparación:" not in low
    assert "objeción competidor" not in low


def test_own_product_adoption_question_is_not_competitor():
    """«¿Nexus ya está en uso con equipos…?» no es «ya usamos un competidor»."""
    q = (
        "Hola Joaquin, gracias por el mensaje.\n\n"
        "Antes: ¿Nexus ya está en uso con equipos de outbound o todavía es piloto?"
    )
    assert cc.extract_competitor_name(q) == ""
    assert cc.inbound_claims_using_competitor(q) is False
    assert cc.is_own_product_name("Nexus Sales uso en equipos") is True
    assert cc._clean_competitor_token("con equipos") == ""
    assert cc.sanitize_competitor_hint("Nexus Sales uso en equipos") == ""


def test_extract_competitor_from_same_as_phrasing():
    assert cc.extract_competitor_name("pero ustedes hacen lo mismo que lusha?").lower() == "lusha"
    assert "apollo" in cc.extract_competitor_name("es igual que Apollo").lower()
    assert cc.extract_competitor_name("cual es la diferencia con lusha?").lower() == "lusha"


def test_extract_apollo_io_and_bare_name():
    assert "apollo" in cc.extract_competitor_name("que diferencia hay con Apollo.io?").lower()
    assert "apollo" in cc.extract_competitor_name("diferencia apollo").lower()
    assert "apollo" in cc.extract_competitor_name("y apollo?").lower()


def test_extract_sales_navigator_multiword():
    name = cc.extract_competitor_name("Cual es la diferencia con Sales Navigator?")
    assert name.lower() == "sales navigator"
    assert cc.extract_competitor_name("🎤 Audio: Iqules su differenzia con Apollo.").lower().startswith(
        "apollo"
    )
    assert cc.extract_competitor_name("E cales su diferencia co un apolo?").lower().startswith(
        "apollo"
    )


def test_sales_navigator_contrast_compares_both_sides():
    camp = _nexus_campaign()
    with patch.object(cc, "_llm_contrast", return_value=None):
        text = cc.build_competitor_contrast_reply(
            camp,
            "Cual es la diferencia con Sales Navigator?",
            close="¿Lo comparamos en una call corta?",
        )
    low = text.lower()
    assert "sales navigator" in low
    assert "nexus" in low
    assert "decime contra qué" not in low and "decime contra que" not in low
    assert "linkedin" in low
    assert "mirá la diferencia" in low or "mira la diferencia" in low


def test_polish_fixes_bad_diferencia_con_comma():
    raw = (
        "Mirá la diferencia con Kaspr, Nexus Sales automatiza la prospección "
        "combinando email, LinkedIn y WhatsApp en un solo flujo. "
        "Por lo que conocemos, Kaspr tiene otra propuesta."
    )
    out = cc._polish_contrast_text(raw)
    assert out.startswith("Mirá la diferencia: Nexus Sales")
    assert "diferencia con Kaspr," not in out


def test_spoken_our_edge_splits_jammed_benefit():
    product = {
        "name": "Nexus Sales",
        "value": (
            "Automatiza entre 60% y 90% de tareas manuales de prospección outbound "
            "integrando email, LinkedIn y WhatsApp en un flujo único con IA, "
            "permitiendo que el SDR solo intervenga cuando el prospecto muestra "
            "interés real Reducción del 60-90% en carga manual."
        ),
        "description": "",
        "benefits": "",
    }
    spoken = cc._spoken_our_edge(product)
    assert "real Reducción" not in spoken
    assert spoken.endswith(".")
    assert len(spoken) <= 185


def test_spoken_our_edge_works_for_hr_product():
    product = {
        "name": "HR Soft",
        "value": (
            "Automatiza altas, liquidaciones y onboarding sin planillas sueltas "
            "para equipos de RRHH que crecen rápido."
        ),
        "description": "",
        "benefits": "Ahorro de horas en RRHH.",
    }
    spoken = cc._spoken_our_edge(product)
    assert "prospección outbound" not in spoken.lower()
    assert "liquidaciones" in spoken.lower() or "onboarding" in spoken.lower()


def test_template_contrast_acknowledges_tool():
    camp = _campaign()
    with patch.object(cc, "brief_competitor_facts", return_value=[]), patch.object(
        cc, "_llm_contrast", return_value=None
    ):
        text = cc.build_competitor_contrast_reply(
            camp,
            "Ya usamos BambooHR",
            close="¿Lo vemos en una call corta?",
        )
    assert "BambooHR" in text
    assert "HR Soft" in text or "aport" in text.lower() or "diferenc" in text.lower()
    assert "¿Lo vemos" in text


def test_comparison_question_does_not_claim_they_use_it():
    camp = _campaign()
    with patch.object(
        cc,
        "brief_competitor_facts",
        return_value=["Apollo.io — sales engagement / sequencing platform"],
    ), patch.object(cc, "_llm_contrast", return_value=None):
        text = cc.build_competitor_contrast_reply(
            camp,
            "cual es la diferencia con Apollo?",
            close="¿Lo vemos en una call corta?",
        )
    low = text.lower()
    assert "apollo" in low
    assert "ya usan" not in low
    assert "sé que" not in low
    assert "familiarizados" not in low
    assert "hr soft" in low or "automatiza" in low
    # Comparación real: nombra ambos lados / hecho público
    assert "en lo público" in low or "sales engagement" in low


def test_apollo_uses_curated_fact_when_ddg_empty():
    camp = _nexus_campaign()
    with patch.object(cc, "brief_competitor_facts", return_value=[]), patch.object(
        cc, "_llm_contrast", return_value=None
    ):
        text = cc.build_competitor_contrast_reply(
            camp,
            "cual es la diferencia con Apollo?",
            close="¿Lo comparamos en una call corta?",
        )
    low = text.lower()
    assert "apollo" in low
    assert "nexus" in low
    assert "mirá la diferencia" in low or "mira la diferencia" in low
    assert "la diferencia está en esto:" not in low
    # No pegote sin puntuación
    assert "interés real reducción" not in low
    assert "en lo público" in low or "sales intelligence" in low or "contactos" in low


def test_unnamed_difference_asks_which_tool():
    camp = _nexus_campaign()
    with patch.object(cc, "_llm_contrast", return_value=None):
        text = cc.build_competitor_contrast_reply(
            camp,
            "cual es la diferencia?",
            close="¿Lo comparamos en una call corta?",
        )
    low = text.lower()
    assert "contra qué" in low or "contra que" in low
    assert "la diferencia está en esto:" not in low


def test_research_failure_falls_open():
    camp = _campaign()
    with patch.object(cc, "brief_competitor_facts", side_effect=RuntimeError("down")), patch.object(
        cc, "_llm_contrast", return_value=None
    ):
        text = cc.build_competitor_contrast_reply(camp, "ya usamos Apollo")
    assert "Apollo" in text
    assert len(text) > 20


def test_llm_path_used_when_facts_present():
    camp = _campaign()
    with patch.object(
        cc, "brief_competitor_facts", return_value=["BambooHR — HRIS for SMBs"]
    ), patch.object(
        cc, "_llm_contrast", return_value="Entiendo que usan BambooHR. HR Soft suma liquidaciones. ¿Call?"
    ) as llm:
        text = cc.build_competitor_contrast_reply(camp, "ya usamos BambooHR")
    assert llm.called
    assert "BambooHR" in text
    assert "liquidaciones" in text


def test_llm_still_tried_without_ddg_facts():
    """Si DDG no trae snippets, igual intentamos LLM (sin inventar features del competidor)."""
    camp = _campaign()
    with patch.object(cc, "brief_competitor_facts", return_value=[]), patch.object(
        cc,
        "_llm_contrast",
        return_value="Entiendo que usan Lusha. HR Soft se apoya en el flujo completo. ¿Call?",
    ) as llm:
        text = cc.build_competitor_contrast_reply(
            camp, "pero ustedes hacen lo mismo que lusha?"
        )
    assert llm.called
    assert "Lusha" in text


def test_llm_rejects_verbatim_value_prop_paste():
    camp = _nexus_campaign()
    product = cc._product_brief(camp)
    pasted = (
        "La diferencia está en esto: "
        + product["value"]
        + " ¿Lo comparamos en una call corta?"
    )
    with patch("app.services.openai_service.openai_configured", return_value=True), patch(
        "app.services.openai_service._chat", return_value=pasted
    ):
        out = cc._llm_contrast(
            product=product,
            other="Apollo",
            facts=cc._curated_facts("Apollo"),
            they_use=False,
            close="¿Call?",
        )
    assert out is None


def test_brief_facts_uses_ddg_not_brave():
    with patch(
        "app.services.lead_sourcing.providers.web_search_backends._search_ddg_html",
        return_value=[("https://x", "BambooHR HRIS", "HR software")],
    ) as ddg, patch(
        "app.services.lead_sourcing.providers.web_search_backends.search_web",
        side_effect=AssertionError("no debe usar Brave/search_web"),
    ), patch.object(cc, "_wiki_facts", return_value=[]):
        cc._CACHE.clear()
        out = cc.brief_competitor_facts("BambooHR")
    assert ddg.called
    assert out
    assert "BambooHR" in out[0]


def test_brief_facts_falls_to_curated_when_ddg_empty():
    with patch(
        "app.services.lead_sourcing.providers.web_search_backends._search_ddg_html",
        return_value=[],
    ), patch.object(cc, "_wiki_facts", return_value=[]):
        cc._CACHE.clear()
        out = cc.brief_competitor_facts("Apollo")
    assert out
    assert "sales intelligence" in out[0].lower() or "contactos" in out[0].lower()


def test_angle_marks_competitor_as_differentiation():
    from app.services.linkedin_reply_compose import _inbound_reply_angle

    assert _inbound_reply_angle("Ya usamos Apollo para prospección") == "differentiation"
    assert _inbound_reply_angle("pero ustedes hacen lo mismo que lusha?") == "differentiation"


def test_product_value_pitch_keeps_sentence_break():
    from app.services.linkedin_reply_compose import product_value_pitch

    camp = _nexus_campaign()
    pitch = product_value_pitch(camp, max_chars=220)
    assert "interés real Reducción" not in pitch
    assert "interés real. Reducción" in pitch or "interes real. Reduccion" in pitch.lower() or "Reducción" not in pitch
