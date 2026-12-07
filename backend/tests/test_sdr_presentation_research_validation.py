"""Validación de ganchos en presentación vs brief de investigación (3B veracidad)."""

from __future__ import annotations

from app.services.lead_sourcing.sdr_playbook_outreach import _validate_presentation_line

_BRIEF_SOFTWARE = (
    "Hallazgos web:\n"
    "- Acme Corp — Software de ventas — https://acme.com"
)


def _acc_issues(text: str, **kwargs):
    return _validate_presentation_line(
        text,
        "sections.presentation",
        **kwargs,
    ).issues


def _reject_fact_hook(**kwargs):
    issues = _acc_issues(**kwargs)
    assert any(
        "no inventes ganchos" in i or "hecho concreto del brief" in i for i in issues
    )


def test_presentation_rejects_invented_growth_without_brief():
    text = "Soy Joaquin. Vi que Acme sigue creciendo este trimestre."
    _reject_fact_hook(
        text=text,
        sender_name="Joaquin",
        brand_name="CostGuard",
        research_brief="",
        prospect_company="Acme SA",
    )


def test_presentation_rejects_linkedin_growth_when_only_company_name_matches_brief():
    text = "Soy Joaquin. Vi en LinkedIn que Acme SA sigue creciendo fuerte."
    _reject_fact_hook(
        text=text,
        sender_name="Joaquin",
        brand_name="CostGuard",
        research_brief=_BRIEF_SOFTWARE,
        prospect_company="Acme SA",
    )


def test_presentation_rejects_investment_claim_without_brief_evidence():
    text = "Soy Joaquin. Me enteré que Acme cerró una ronda de inversión Serie B."
    _reject_fact_hook(
        text=text,
        sender_name="Joaquin",
        brand_name="CostGuard",
        research_brief=_BRIEF_SOFTWARE,
        prospect_company="Acme SA",
    )


def test_presentation_rejects_hiring_claim_not_in_brief():
    text = "Soy Joaquin. Vi que Acme contrataron un director comercial este mes."
    _reject_fact_hook(
        text=text,
        sender_name="Joaquin",
        brand_name="CostGuard",
        research_brief=_BRIEF_SOFTWARE,
        prospect_company="Acme SA",
    )


def test_presentation_rejects_invented_hook_when_brief_says_unconfirmed():
    text = "Soy Joaquin. Me enteré que Acme cerró una ronda de inversión."
    brief = (
        "Contacto Ana (CEO) @ Acme. Producto Nexus. Personalizá con rol/empresa sin inventar. "
        "dato no confirmado"
    )
    _reject_fact_hook(
        text=text,
        sender_name="Joaquin",
        brand_name="CostGuard",
        research_brief=brief,
        prospect_company="Acme SA",
    )


def test_presentation_allows_crm_hook_when_brief_unconfirmed():
    text = "Soy Joaquin. Te escribo por tu rol como CEO en Acme SA."
    brief = "Gancho: dato no confirmado (usar rol/empresa CRM)."
    issues = _acc_issues(
        text,
        sender_name="Joaquin",
        brand_name="CostGuard",
        research_brief=brief,
        prospect_company="Acme SA",
    )
    assert not any("no inventes ganchos" in i or "hecho concreto del brief" in i for i in issues)


def test_presentation_allows_hook_when_brief_backs_claim():
    text = "Soy Joaquin. Vi en LinkedIn que Acme automatiza prospección B2B."
    brief = (
        "Hallazgos web:\n"
        "- Acme Corp — Automatizamos prospección B2B para equipos SaaS — https://acme.com"
    )
    issues = _acc_issues(
        text,
        sender_name="Joaquin",
        brand_name="CostGuard",
        research_brief=brief,
        prospect_company="Acme SA",
    )
    assert not any("no inventes ganchos" in i or "hecho concreto del brief" in i for i in issues)


def test_presentation_rejects_news_claim_not_in_brief():
    text = "Soy Joaquin. Me enteré que planean duplicar headcount este año."
    issues = _acc_issues(
        text,
        sender_name="Joaquin",
        brand_name="CostGuard",
        research_brief=_BRIEF_SOFTWARE,
        prospect_company="Acme Logística SA",
    )
    assert any("hecho concreto del brief" in i for i in issues)
