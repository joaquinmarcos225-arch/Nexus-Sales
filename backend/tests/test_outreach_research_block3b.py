"""Cierre Bloque 3B: flujos de research light, skip, caché, Brave opt-in, veracidad."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.services import followup_engine
from app.services.lead_sourcing import cogs_runtime_metrics as m
from app.services.lead_sourcing.sdr_playbook_outreach import (
    _validate_presentation_line,
    generate_sdr_playbook_touch,
)
from app.services.outreach_prospect_research import (
    RESEARCH_END,
    RESEARCH_START,
    _research_openai_synth_enabled,
    ensure_outreach_research,
    extract_stored_research,
    resolve_research_depth,
)


class _Prospect:
    name = "Ana"
    role = "CEO"
    company_name = "Acme"
    industry = "SaaS"
    country = "AR"
    company_website = "https://acme.com"
    linkedin_url = ""
    notes = ""
    compatibility_score = 80


class _Campaign:
    outreach_mode = "b2b"
    target_country = "Argentina"
    product_id = 1
    target_language = "es"


class _Product:
    name = "Nexus"
    value_proposition = "Automatizamos prospección"
    description = "Desc"


def _session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def test_resolve_first_compose_light_without_env():
    assert (
        resolve_research_depth(day=1, prior_touches=[], has_stored_brief=False) == "light"
    )


def test_resolve_followup_reuses_brief_skips_research():
    assert (
        resolve_research_depth(day=3, prior_touches=[{"day": 1}], has_stored_brief=True)
        == "skip"
    )


def test_resolve_followup_without_brief_uses_crm_not_light():
    assert (
        resolve_research_depth(
            day=3,
            prior_touches=[{"day": 1, "channel": "email"}],
            has_stored_brief=False,
        )
        == "crm"
    )


def test_env_skip_overrides_light(monkeypatch):
    monkeypatch.setenv("NEXUS_RESEARCH_DEPTH", "skip")
    assert (
        resolve_research_depth(day=1, prior_touches=[], has_stored_brief=False) == "skip"
    )


def test_ensure_light_stores_brief_without_brave(monkeypatch):
    m.reset_for_tests()
    monkeypatch.setenv("NEXUS_RESEARCH_ESCALATE_BRAVE", "0")
    brave_calls = {"n": 0}

    def _collect(*args, **kwargs):
        if kwargs.get("allow_brave"):
            brave_calls["n"] += 1
        return ["Acme — software B2B — https://acme.com"]

    db = SimpleNamespace(flush=lambda: None)
    prospect = _Prospect()

    with patch(
        "app.services.outreach_prospect_research._collect_web_snippets",
        side_effect=_collect,
    ):
        with patch(
            "app.services.outreach_prospect_research._synthesize_brief",
            return_value="brief con evidencia software B2B",
        ):
            brief = ensure_outreach_research(
                db,  # type: ignore[arg-type]
                prospect=prospect,  # type: ignore[arg-type]
                campaign=_Campaign(),  # type: ignore[arg-type]
                product=_Product(),  # type: ignore[arg-type]
                depth="light",
            )
    assert brave_calls["n"] == 0
    assert "brief" in brief
    assert RESEARCH_START in (prospect.notes or "")


def test_ensure_light_escalates_brave_only_when_opt_in(monkeypatch):
    m.reset_for_tests()
    monkeypatch.setenv("NEXUS_RESEARCH_ESCALATE_BRAVE", "1")
    calls = []

    def _collect(*args, **kwargs):
        calls.append(bool(kwargs.get("allow_brave")))
        if kwargs.get("allow_brave"):
            return ["hit from brave"]
        return []

    db = SimpleNamespace(flush=lambda: None)
    prospect = _Prospect()

    with patch(
        "app.services.outreach_prospect_research._collect_web_snippets",
        side_effect=_collect,
    ):
        with patch(
            "app.services.outreach_prospect_research._synthesize_brief",
            return_value="b",
        ):
            ensure_outreach_research(
                db,  # type: ignore[arg-type]
                prospect=prospect,  # type: ignore[arg-type]
                campaign=_Campaign(),  # type: ignore[arg-type]
                product=_Product(),  # type: ignore[arg-type]
                depth="light",
            )
    assert calls == [False, True]


def test_openai_synthesis_disabled_by_default(monkeypatch):
    monkeypatch.delenv("NEXUS_RESEARCH_OPENAI_SYNTH", raising=False)
    assert _research_openai_synth_enabled() is False


def test_collect_cache_hit_without_brave_backend(monkeypatch):
    from app.services.nexus_research_cache import (
        KIND_OUTREACH_SNIPPETS,
        outreach_snippets_cache_key,
        set_research_payload,
    )
    from app.services.outreach_prospect_research import _collect_web_snippets

    db = _session()
    key = outreach_snippets_cache_key(mode="b2b", company_name="Acme", country="AR")
    assert key
    set_research_payload(
        db,
        cache_key=key,
        kind=KIND_OUTREACH_SNIPPETS,
        payload=["cached line"],
    )
    db.commit()
    monkeypatch.setattr(
        "app.services.lead_sourcing.providers.web_search_backends.configured_backend",
        lambda: False,
    )
    prospect = _Prospect()
    prospect.company_name = "Acme"
    prospect.country = "AR"
    out = _collect_web_snippets(
        prospect,  # type: ignore[arg-type]
        _Campaign(),  # type: ignore[arg-type]
        _Product(),  # type: ignore[arg-type]
        db=db,
        allow_brave=False,
    )
    assert out == ["cached line"]


def test_stored_brief_reused_on_second_ensure():
    db = SimpleNamespace(flush=lambda: None)
    prospect = _Prospect()
    stored = "Hallazgos web:\n- Acme — SaaS — https://acme.com"
    prospect.notes = f"{RESEARCH_START}\n{stored}\n{RESEARCH_END}"

    with patch(
        "app.services.outreach_prospect_research._collect_web_snippets",
    ) as mock_collect:
        out = ensure_outreach_research(
            db,  # type: ignore[arg-type]
            prospect=prospect,  # type: ignore[arg-type]
            campaign=_Campaign(),  # type: ignore[arg-type]
            product=_Product(),  # type: ignore[arg-type]
            depth="light",
        )
    mock_collect.assert_not_called()
    assert out == stored
    assert extract_stored_research(prospect.notes) == stored


def test_presentation_crm_role_hook_not_fact_claim():
    text = "Soy Joaquin. Te escribo por tu rol como CEO en Acme SA."
    issues = _validate_presentation_line(
        text,
        "sections.presentation",
        sender_name="Joaquin",
        brand_name="CostGuard",
        research_brief="dato no confirmado",
        prospect_company="Acme SA",
    ).issues
    assert not any("hecho concreto del brief" in i or "no inventes ganchos" in i for i in issues)


def test_cold_bank_crm_hook_passes_validator():
    """Vi que sos {rol} no activa gancho factual (distinto de crecimiento/news)."""
    text = "Soy Joaquin de CostGuard. Vi que sos CEO de Acme SA."
    issues = _validate_presentation_line(
        text,
        "p",
        sender_name="Joaquin",
        brand_name="CostGuard",
        research_brief="",
        prospect_company="Acme SA",
    ).issues
    assert not issues


@pytest.mark.parametrize("channel", ["email", "linkedin", "whatsapp"])
def test_generate_first_touch_cold_bank_per_channel(channel, monkeypatch):
    # Sin OpenAI: ejercita el banco (OpenAI-first se cubre en test_product_first_touch_openai).
    monkeypatch.setattr(
        "app.services.openai_service.openai_configured", lambda: False
    )
    prospect = {
        "id": 901,
        "name": "Ana Lopez",
        "company_name": "Acme SA",
        "role": "CEO",
        "research_brief": "",
        "prospecting_context": "",
    }
    campaign = {
        "id": 9,
        "sender_name": "Joaquin",
        "brand_name": "CostGuard",
        "outreach_mode": "b2b",
        "target_language": "es",
    }
    product = {
        "name": "Nexus Sales",
        "value_proposition": "Automatizamos outreach multicanal",
        "description": "Plataforma",
    }
    subject, body, _reason = generate_sdr_playbook_touch(
        channel=channel,
        prospect=prospect,
        campaign=campaign,
        product=product,
        education="",
        step_day=1,
        step_objective="first",
        prior_touches=[],
    )
    assert body.strip()
    if channel == "email":
        assert subject
    else:
        assert subject is None or subject == ""


def test_generate_followup_linkedin_still_works():
    prior = [{"day": 1, "channel": "linkedin", "body": "Hola"}]
    _, body, _ = generate_sdr_playbook_touch(
        channel="linkedin",
        prospect={
            "id": 902,
            "name": "Ana",
            "company_name": "Acme",
            "role": "CEO",
        },
        campaign={
            "id": 9,
            "sender_name": "Joaquin",
            "brand_name": "CostGuard",
            "outreach_mode": "b2b",
        },
        product={"name": "Nexus", "value_proposition": "VP", "description": ""},
        education="INVESTIGACIÓN PREVIA:\nHallazgos web software",
        step_day=13,
        step_objective="follow",
        prior_touches=prior,
    )
    assert body.strip()
    assert "Ana" in body
