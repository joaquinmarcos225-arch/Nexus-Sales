import re

from app.services.cold_message_bank import _ensure_role_and_company, render_cold_bank_touch, strip_filler_phrases
from app.services.first_touch_polish import polish_first_touch
from app.services.message_structure_variants import _safe_linkedin_value_blurb
from app.services.outreach_display_names import prospect_role_for_outreach

CAMP = {"id": 9, "sender_name": "Joaquin", "brand_name": "CostGuard"}
PROD = {
    "name": "Nexus Sales",
    "value_proposition": "Con Nexus Sales, en pocas palabras, ayudamos a conseguir más reuniones comerciales.",
}


def test_email_first_touch_uses_nexus_structure():
    bodies = []
    for pid in range(1, 12):
        body = render_cold_bank_touch(
            channel="email",
            prospect={
                "id": pid,
                "name": "Jessica",
                "role": "Gerente comercial",
                "company_name": "ACHAI",
            },
            campaign=CAMP,
            product=PROD,
            first_touch=True,
        ).body
        bodies.append(body)
        low = body.lower()
        assert "vi que sos" in low
        assert "gerente comercial" in low
        assert "gerenta" not in low
        assert "achai" in low
        assert "soy joaquin de costguard" in low
        assert "nexus sales" in low
        assert not re.search(r"\bnosotros\s+(?:con|desde)\b", low)
        assert "no te escribo solo" not in low
        assert "sin forzar un encaje" not in low
        assert "conocer un poco el contexto" not in low
        assert "¿" in body
        assert "Saludos," in body
    assert len(set(bodies)) >= 3


def test_filler_phrases_are_removed():
    assert strip_filler_phrases("Con X, en pocas palabras, ayudamos a vender.") == "Con X ayudamos a vender."
    assert strip_filler_phrases("Básicamente, ayudamos a vender.") == "Ayudamos a vender."
    assert strip_filler_phrases("Ayudamos a vender.") == "Ayudamos a vender."


def test_english_roles_are_kept():
    assert prospect_role_for_outreach("Head of Sales", "Ana Paz") == "Head of Sales"
    assert prospect_role_for_outreach("CEO & Founder", "Ivan") == "CEO y Fundador"
    assert (
        prospect_role_for_outreach(
            "Regional Sales Manager Intelligent Security Systems ISS",
            "Andrés",
            company_name="ISS - Intelligent Security Systems",
        )
        == "Gerente comercial regional"
    )


def test_whatsapp_first_message_has_reason_and_no_filler():
    bodies = set()
    for pid in range(1, 25):
        p = {"id": pid, "name": "Ivan", "role": "COO", "company_name": "Costguard"}
        body = render_cold_bank_touch(channel="whatsapp", prospect=p, campaign=CAMP, product=PROD).body
        bodies.add(body)
        assert "pocas palabras" not in body
        assert "(CostGuard)" not in body
        assert "COO" in body and "Costguard" in body
        assert body.count("Nexus Sales") == 1
        for m in re.finditer(r"Pensé en [^.?!]*[.?!]", body):
            assert "porque" in m.group(0), m.group(0)
    assert len(bodies) >= 4


def test_polish_moves_meeting_ask_after_the_pitch():
    raw = (
        "Hola mia, ¿Te queda bien el viernes 16 a las 09:00 o el lunes 19 a las 09:00 para una llamada breve?\n\n"
        "Soy Joaquin. Te escribo por tu lugar como SDR en Humand.\n\n"
        "Con Nexus Sales, en pocas palabras, ayudamos a conseguir más reuniones comerciales con menos seguimiento manual.\n\n"
        "Si querés lo vemos rápido en una llamada."
    )
    out = polish_first_touch(raw)
    lines = [ln for ln in out.split("\n") if ln.strip()]
    assert lines[0] == "Hola Mia,"
    assert lines[-1].startswith("¿Te queda bien el viernes 16")
    assert out.count("¿Te queda bien") == 1
    assert "pocas palabras" not in out
    assert polish_first_touch(out) == out


def test_polish_fixes_name_in_parens_and_dangling_pense_en():
    raw = (
        "Hola Ivan, ¿cómo estás?\n\nJoaquin (CostGuard). Pensé en Costguard.\n\n"
        "Con Nexus Sales ayudamos a conseguir más reuniones comerciales.\n\n¿Coordinamos una llamada breve?"
    )
    out = polish_first_touch(raw)
    assert "(CostGuard)" not in out
    assert "Soy Joaquin, de CostGuard." in out
    assert "Pensé en Costguard ya que con Nexus Sales ayudamos" in out
    assert out.rstrip().endswith("¿Coordinamos una llamada breve?")


def test_polish_keeps_greeting_small_talk():
    raw = "Hola Ana, ¿cómo estás?\n\nSoy Joaquin, de CostGuard. Con Nexus Sales ayudamos a conseguir más reuniones comerciales.\n\n¿Coordinamos una llamada?"
    out = polish_first_touch(raw)
    assert "Hola Ana, ¿cómo estás?" in out
    assert "Soy Joaquin, de CostGuard." in out
    assert "Nexus Sales" in out
    assert out.count("¿Coordinamos una llamada?") == 1
    assert "\n\n" in out


def test_role_detection_is_word_based():
    body = "Hola Ivan,\n\nSoy Joaquin de CostGuard.\n\nMe pareció que esto le podría servir a Costguard.\n\n¿Coordinamos una reunión?"
    out = _ensure_role_and_company(body, slots={"empresa": "Costguard", "rol": "COO", "marca": "CostGuard"})
    assert "Vi que sos COO" in out


def test_linkedin_value_uses_the_real_product():
    product = {
        "name": "ButtereX",
        "description": "Software de gestión de inventario para distribuidoras.",
        "value_proposition": "Reducimos quiebres de stock y pedidos perdidos con alertas automáticas.",
    }
    for seed in ("1", "2", "3", "4"):
        blurb = _safe_linkedin_value_blurb(product, product_name="ButtereX", seed=seed)
        assert "reuniones comerciales" not in blurb
        assert "ofrecemos reducimos" not in blurb
        assert "quiebres de stock" in blurb
