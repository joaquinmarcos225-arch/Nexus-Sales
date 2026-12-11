"""Calidad de borradores LinkedIn: anti-stub, piso CRM, variantes de estructura."""

from unittest.mock import MagicMock

from app.models.prospect import Prospect
from app.services import linkedin_assisted_service as las


def _prospect(**kw) -> Prospect:
    base = dict(
        id=11,
        company_id=1,
        campaign_id=1,
        name="Ada Lovelace",
        company_name="Analytical Engines",
        role="CTO",
        linkedin_url="https://www.linkedin.com/in/ada-lovelace/",
        status="imported",
        compatibility_score=80,
        interest_probability=50,
    )
    base.update(kw)
    return Prospect(**base)


def test_generic_stub_detected():
    assert las._is_generic_linkedin_stub(
        "Hola Ada,\n\n¿Tenés 10 minutos para una llamada corta?"
    )
    assert las._is_generic_linkedin_stub("")
    good = (
        "Hola Ada,\n"
        "Soy Joaquin de CostGuard. ¿Cómo estás?\n\n"
        "Te escribo por tu rol como CTO en Analytical Engines.\n\n"
        "Con Nexus ayudamos a conseguir más reuniones con menos seguimiento manual.\n\n"
        "¿Te queda bien una llamada corta esta semana?"
    )
    assert not las._is_generic_linkedin_stub(good)


def test_stale_crm_floor_detects_repetitive_role_anchor():
    old = (
        "Hola Ada,\n"
        "Soy Joaquin de CostGuard. ¿Cómo estás?\n\n"
        "Te escribo por tu rol como CTO en Acme.\n\n"
        "Con Nexus ayudamos a conseguir más reuniones.\n\n"
        "¿Te queda bien una llamada?"
    )
    assert las._is_stale_linkedin_crm_floor(old)


def test_openai_vi_que_sos_con_nexus_is_not_stale_floor():
    """Copy IA libre típico: Hola → Soy → Vi que sos… con Nexus… → CTA.

    No debe pedirse «cómo estás»: ese check vaciaba prepare y trababa la cola.
    """
    good = (
        "Hola Diego,\n\n"
        "Soy Joaquin de CostGuard.\n\n"
        "Vi que sos Director Comercial en Wexler Sas, y con Nexus Sales "
        "simplificamos la prospección multicanal combinando LinkedIn, Gmail "
        "y WhatsApp para impulsar la generación de reuniones.\n\n"
        "¿Podemos agendar una llamada breve esta o la próxima semana?"
    )
    assert not las._is_stale_linkedin_crm_floor(good)
    assert not las._linkedin_template_draft_not_allowed(good)


def test_stale_crm_floor_detected():
    old = (
        "Hola Vanessa,\n"
        "Soy Joaquin de CostGuard.\n\n"
        "Te escribo porque con Nexus Sales ayudamos a conseguir más reuniones.\n\n"
        "Lo hacemos mediante Nexus Sales, que plataforma multicanal de outreach comercial "
        "que combina IA, automatización asistida y control humano.\n\n"
        "Esto les permite reducir el trabajo manual de prospección "
        "y dedicar más tiempo a conversaciones reales.\n\n"
        "¿Te interesaría coordinar una reunión breve para mostrarte cómo funciona?"
    )
    assert las._is_stale_linkedin_crm_floor(old)
    assert las._is_interim_linkedin_draft(old)


def test_crm_floor_has_human_structure():
    """Piso CRM deshabilitado: solo OpenAI."""
    campaign = MagicMock()
    campaign.id = 1
    campaign.sender_name = "Joaquin Perez"
    campaign.seller = None
    campaign.company = MagicMock(name="CostGuard Demo Client")
    campaign.company.name = "CostGuard Demo Client"
    product = MagicMock()
    product.name = "Plataforma Nexus"
    product.description = (
        "Automatiza la búsqueda y el contacto por Mail, WhatsApp y LinkedIn desde un solo lugar."
    )
    product.value_proposition = (
        "Consolida prospectos, campañas y reporting en un solo lugar."
    )
    campaign.product = product

    p = _prospect()
    assert las._crm_only_linkedin_draft(p, campaign) == ""


def test_crm_floor_feminizes_role_and_names_company():
    campaign = MagicMock()
    campaign.id = 2
    campaign.sender_name = "Joaquin"
    campaign.seller = None
    campaign.company = MagicMock(name="CostGuard")
    campaign.company.name = "CostGuard"
    product = MagicMock()
    product.name = "Nexus Sales"
    product.description = "Automatiza prospección outbound."
    product.value_proposition = (
        "Incrementamos reuniones comerciales centralizando la prospección "
        "y contacto multicanal con IA entrenada en el producto del cliente."
    )
    campaign.product = product

    p = _prospect(
        id=22,
        name="Vanessa López",
        role="Commercial & Business Development Director | FMCG & Spirits",
        company_name="Destileria16",
        email="vanessa@gmail.com",
        source_provider="prospeo",
    )
    assert las._crm_only_linkedin_draft(p, campaign) == ""


def test_role_maps_business_development_not_sales_marketing():
    from app.services.outreach_display_names import prospect_role_for_outreach

    role = prospect_role_for_outreach(
        "Commercial & Business Development Director | FMCG & Spirits",
        "Vanessa López",
    )
    assert role == "Directora de desarrollo de negocios"
    assert "marketing" not in role.lower()


def test_old_draft_with_known_company_is_not_flagged_but_stale_floor_regens():
    p = _prospect(
        id=23,
        name="Vanessa López",
        company_name="Destileria16",
        source_provider="prospeo",
    )
    old = (
        "Hola Vanessa,\n"
        "Soy Joaquin de CostGuard. ¿Cómo estás?\n\n"
        "Te escribo por tu rol como Directora Comercial en Destileria16.\n\n"
        "Con Nexus Sales incrementamos reuniones con entrenada en el producto.\n\n"
        "¿Te queda bien una llamada?"
    )
    assert not las._draft_mentions_unverified_company(old, p)
    assert las._is_stale_linkedin_crm_floor(old)
    assert las._is_interim_linkedin_draft(old, p)


def test_queue_ready_never_plants_crm_floor():
    """Sin OpenAI el piso CRM ya no existe."""
    campaign = MagicMock()
    p = _prospect(id=48)
    assert las._crm_only_linkedin_draft(p, campaign) == ""


def test_queue_ready_never_calls_openai_on_poll(monkeypatch):
    """Poll de cola: jamás ensure_linkedin_draft (fuga de créditos)."""
    campaign = MagicMock()
    campaign.id = 1
    campaign.product_id = None
    campaign.product = None
    p = _prospect(id=65, linkedin_assisted_draft="")

    called = {"n": 0}

    def _boom(*_a, **_k):
        called["n"] += 1
        return "NO_OPENAI"

    monkeypatch.setattr(
        "app.services.openai_service.openai_configured",
        lambda: True,
    )
    monkeypatch.setattr(las, "ensure_linkedin_draft", _boom)
    out = las._queue_ready_linkedin_draft(MagicMock(), p, campaign, existing=None)
    assert called["n"] == 0
    assert out == ""


def test_crm_instant_floor_detected_for_regeneration():
    bad = (
        "Hola Ivan, ¿cómo andás?\nSoy Joaquin de CostGuard.\n\n"
        "Vi tu lugar como COO en CostGuard.\n\n"
        "La propuesta con Nexus Sales: automatizamos outbound.\n\n"
        "¿CTA?"
    )
    assert las._is_crm_instant_floor_draft(bad)
    assert las._is_interim_linkedin_draft(bad, _prospect())


def test_hola_como_andas_alone_is_not_crm_floor():
    """Saludo IA normal no debe forzar regeneración en loop."""
    ok = "Hola Gonzalo, ¿cómo andás?\n\nSoy Joaquín de Nexus Sales.\n\n¿Agendamos 10 minutos?"
    assert not las._is_crm_instant_floor_draft(ok)


def test_strip_subject_and_collapse_email_style_linkedin():
    from app.services.linkedin_copy_quality import (
        finalize_linkedin_openai_body,
        linkedin_body_looks_like_email,
    )

    raw = (
        "Hola Pablo,\n\nSoy Joaquin de CostGuard.\n\n"
        "Subject: Simplificá tu gestión documental\n\n"
        "Vi que sos COO en Bli, por lo que supongo que el flujo es clave.\n\n"
        "Párrafo largo de producto uno.\n\n"
        "Párrafo largo de producto dos.\n\n"
        "¿Podemos agendar esta semana o la próxima?"
    )
    assert linkedin_body_looks_like_email(raw)
    out = finalize_linkedin_openai_body(raw)
    assert "Subject:" not in out
    assert out.count("\n\n") == 3
    assert "¿Podemos agendar" in out


def test_store_linkedin_assisted_draft_blocks_template_overwrite(monkeypatch):
    monkeypatch.setattr(
        "app.services.openai_service.openai_configured",
        lambda: True,
    )
    ia = (
        "Hola Pablo,\nSoy Joaquin de CostGuard.\n\n"
        "Vi que sos COO en Bli, y con Contractia digitalizamos contratos.\n\n"
        "¿Te queda bien una llamada corta esta semana o la próxima?"
    )
    planilla = (
        "Hola mia, ¿cómo va?\nSoy Joaquin de CostGuard.\n\n"
        "Te escribo por tu rol como BDR en Humand. Para un rol como el tuyo, "
        "con Nexus Sales automatizamos outbound.\n\n"
        "¿Te parece bien si coordinamos una videollamada breve?"
    )
    p = _prospect(linkedin_assisted_draft=ia)
    kept = las._store_linkedin_assisted_draft(p, planilla)
    assert kept == ia
    assert p.linkedin_assisted_draft == ia


def test_bank_linkedin_copy_detected_as_template_not_ai():
    mia_style = (
        "Hola mia, ¿cómo va?\nSoy Joaquin de CostGuard.\n\n"
        "Te escribo por tu rol como BDR en Humand. Para un rol como el tuyo, "
        "con Nexus Sales automatizamos outbound.\n\n"
        "¿Te parece bien si coordinamos una videollamada breve para ver si aplica?"
    )
    assert las._linkedin_template_draft_not_allowed(mia_style)
