import json
from types import SimpleNamespace

from app.services.lead_sourcing.sdr_playbook_outreach import generate_sdr_playbook_touch
from app.services.seller_style_templates import example_kind, prepare_seller_template

COLD = """Hola Patricio,
Soy Joaquín de CostGuard. ¿Cómo estás?

Te escribo por tu rol en Codini.

Nosotros ofrecemos Nexus Sales para que tengan más reuniones. Me pareció que les puede servir.

¿Tendrás algún espacio libre la semana próxima?"""

FOLLOW_UP = """Hola Patricio, ¿cómo va?
Te escribí la semana pasada por Nexus Sales. ¿Pudiste verlo?
Saludos,
Joaquín"""

CAMPAIGN = {"id": "7", "sender_name": "Joaquín", "brand_name": "CostGuard", "company_name": "CostGuard"}
PRODUCT = {"name": "Nexus Sales", "description": "Outbound multicanal con IA", "value_proposition": ""}


def _style(*examples: str):
    return SimpleNamespace(
        country="Argentina",
        examples_email=json.dumps(list(examples)),
        examples_linkedin="[]",
        examples_whatsapp="[]",
    )


def _prospect(pid: int, **extra):
    return {
        "id": str(pid),
        "name": "Laura Pérez",
        "company_name": "Acme Logística",
        "role": "Gerente Comercial",
        "email": "laura@acmelogistica.com",
        **extra,
    }


def _touch(prospect, *, style, prior=(), step_day=1, product=PRODUCT, campaign=CAMPAIGN):
    return generate_sdr_playbook_touch(
        channel="email",
        prospect=prospect,
        campaign=campaign,
        product=product,
        education="",
        step_day=step_day,
        step_objective="",
        prior_touches=list(prior),
        seller_style=style,
    )


def test_real_example_becomes_template():
    tpl = prepare_seller_template(COLD, sender="Joaquín", brand="CostGuard", product="Nexus Sales")
    assert tpl is not None
    assert tpl.body.startswith("Hola [Nombre],")
    assert "tu rol en [Empresa]" in tpl.body
    assert "Patricio" not in tpl.body and "Codini" not in tpl.body


def test_role_and_company_are_both_templated():
    tpl = prepare_seller_template(
        "Hola Ana, te escribo por tu rol como Gerente Comercial en Mercado Libre. ¿Charlamos?",
        sender="Joaquín",
        brand="CostGuard",
        product="Nexus Sales",
    )
    assert tpl is not None
    assert "[Rol]" in tpl.body and "[Empresa]" in tpl.body
    assert "Mercado Libre" not in tpl.body


def test_example_naming_another_product_is_not_used():
    assert prepare_seller_template(COLD, sender="Joaquín", brand="CostGuard", product="OPN Risk") is None


def test_email_subject_line_is_kept():
    tpl = prepare_seller_template(
        "Asunto: Idea para Codini\nHola Patricio,\nte escribo por tu rol en Codini. ¿Charlamos?",
        sender="Joaquín",
        brand="CostGuard",
        product="Nexus Sales",
    )
    assert tpl is not None
    assert tpl.subject == "Idea para [Empresa]"
    assert not tpl.body.lower().startswith("asunto")


def test_example_kinds():
    assert example_kind(COLD) == "cold"
    assert example_kind(FOLLOW_UP) == "fu"
    assert example_kind("Gracias por tu respuesta, Laura. ¿Te va el martes?") == "reply"


def test_nine_of_ten_literal_and_one_slight_variant():
    style = _style(COLD)
    literal_body = None
    ids: list[str] = []
    for pid in range(1, 201):
        _, body, reason = _touch(_prospect(pid), style=style)
        ids.append(reason.bank_template_id)
        assert body.startswith("Hola Laura,\nSoy Joaquín de CostGuard.")
        assert "tu rol en Acme Logística" in body
        assert "Codini" not in body and "Patricio" not in body
        if reason.bank_template_id == "seller-email-cold":
            literal_body = literal_body or body
            assert body == literal_body
        else:
            assert body != literal_body
            assert body.count("\n") == literal_body.count("\n")
    assert ids.count("seller-email-cold") == 180
    assert ids.count("seller-email-cold-v") == 20


def test_variant_changes_only_a_couple_of_phrases():
    from app.services.seller_style_templates import vary_seller_template

    tpl = prepare_seller_template(COLD, sender="Joaquín", brand="CostGuard", product="Nexus Sales")
    varied = vary_seller_template(tpl.body, "seed-1")
    assert varied != tpl.body
    changed = [a for a, b in zip(tpl.body.split("\n"), varied.split("\n")) if a != b]
    assert 1 <= len(changed) <= 2


def test_variant_without_known_phrases_swaps_only_the_question():
    from app.services.seller_style_templates import vary_seller_template

    body = "Hola [Nombre],\nTrabajamos con equipos como el tuyo.\n¿Lo vemos el martes?"
    varied = vary_seller_template(body, "x")
    assert varied.split("\n")[:2] == body.split("\n")[:2]
    assert varied.split("\n")[2] != "¿Lo vemos el martes?"


def test_follow_up_uses_follow_up_example_and_keeps_line_breaks():
    style = _style(COLD, FOLLOW_UP)
    prior = [{"day": 1, "channel": "email", "body": "x"}]
    for pid in range(1, 41):
        _, body, reason = _touch(_prospect(pid), style=style, prior=prior, step_day=4)
        assert reason.bank_template_id.startswith("seller-email-fu")
        if reason.bank_template_id == "seller-email-fu":
            assert body.startswith("Hola Laura, ¿cómo va?\nTe escribí la semana pasada")


def test_missing_company_keeps_seller_style_and_drops_that_sentence():
    style = _style(COLD)
    for pid in range(1, 21):
        _, body, reason = _touch(_prospect(pid, company_name="", email="laura@gmail.com"), style=style)
        assert reason.bank_template_id.startswith("seller-")
        assert body.startswith("Hola Laura,\nSoy Joaquín de CostGuard.")
        assert "Te escribo por tu rol" not in body
        assert "tu equipo" not in body and "[" not in body
        assert "Nexus Sales" in body


SELLER_LITERALS = """Hola Nicolas, ¿cómo estás?
Soy Joaquín de CostGuard. Te escribo porque sos Director comercial en X.

Vi X y pensé que Nexus Sales les puede servir.

¿Tenés 15 minutos la semana que viene?"""


def test_literal_name_role_and_company_are_understood():
    tpl = prepare_seller_template(SELLER_LITERALS, sender="Joaquín", brand="CostGuard", product="Nexus Sales")
    assert tpl is not None
    assert tpl.body.startswith("Hola [Nombre], ¿cómo estás?")
    assert "sos [Rol] en [Empresa]." in tpl.body
    assert "Vi [Empresa] y pensé" in tpl.body
    assert "Nicolas" not in tpl.body and "Director comercial" not in tpl.body
    assert " X" not in tpl.body


def test_literals_replaced_with_prospect_data():
    style = _style(SELLER_LITERALS)
    _, body, reason = _touch(_prospect(1), style=style)
    assert reason.bank_template_id.startswith("seller-")
    assert body.startswith("Hola Laura, ¿cómo estás?")
    assert "Acme Logística" in body
    assert "Nicolas" not in body and "Director comercial" not in body and " X" not in body


def test_missing_data_rewrites_sentences():
    from app.services.seller_style_templates import omit_missing_markers

    tpl = (
        "Hola [Nombre], ¿cómo estás?\n"
        "Soy Joaquín de CostGuard. Te escribo porque sos [Rol] en [Empresa].\n\n"
        "Vi [Empresa] y pensé que Nexus Sales les puede servir.\n\n"
        "¿Tenés 15 minutos?"
    )
    no_company = omit_missing_markers(tpl, {"empresa"})
    assert "Te escribo porque sos [Rol]." in no_company
    assert "Pensé que Nexus Sales les puede servir." in no_company
    assert "[Empresa]" not in no_company

    no_role = omit_missing_markers(tpl, {"rol"})
    assert "[Rol]" not in no_role
    assert "Te escribo porque sos" not in no_role
    assert "Vi [Empresa] y pensé" in no_role

    nothing = omit_missing_markers(tpl, {"nombre", "empresa", "rol"})
    assert nothing.startswith("Hola, ¿cómo estás?\nSoy Joaquín de CostGuard.")
    assert "[" not in nothing
    assert "Te escribo porque sos" not in nothing
    assert "¿Tenés 15 minutos?" in nothing


def test_ai_template_is_used_when_saved():
    from app.services.seller_style_ai import example_key

    raw = "Hola Nicolas,\nTe escribo por lo que hacen ustedes, los de Pepito.\n¿Charlamos?"
    style = _style(raw)
    style.templates_json = json.dumps(
        {example_key(raw): "Hola [Nombre],\nTe escribo por lo que hacen ustedes, los de [Empresa].\n¿Charlamos?"}
    )
    _, body, reason = _touch(_prospect(1), style=style)
    assert reason.bank_template_id.startswith("seller-")
    assert "los de Acme Logística" in body and "Pepito" not in body


def test_ai_output_that_invents_words_is_rejected():
    from app.services.seller_style_ai import _template_is_faithful

    raw = "Hola Nicolas,\nVi lo de Pepito.\n¿Charlamos?"
    assert _template_is_faithful(raw, "Hola [Nombre],\nVi lo de [Empresa].\n¿Charlamos?")
    assert not _template_is_faithful(raw, "Hola [Nombre],\nVi lo de [Empresa], genial.\n¿Charlamos?")


def test_other_product_campaign_never_leaks_example_product():
    style = _style(COLD, FOLLOW_UP)
    product = {"name": "OPN Risk", "description": "Gestión de riesgo humano", "value_proposition": ""}
    for pid in range(1, 21):
        _, body, reason = _touch(_prospect(pid), style=style, product=product, campaign={**CAMPAIGN, "id": "9"})
        assert not reason.bank_template_id.startswith("seller-")
        assert "Nexus Sales" not in body
