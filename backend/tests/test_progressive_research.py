"""Investigación progresiva: deep research solo en primer compose."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

from app.services.lead_sourcing import cogs_runtime_metrics as m
from app.services.outreach_prospect_research import (
    RESEARCH_END,
    RESEARCH_START,
    ensure_outreach_research,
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
    product_id = None


class _Product:
    name = "Nexus"


def test_resolve_research_depth_followup_without_brief_uses_crm():
    assert (
        resolve_research_depth(
            day=3,
            prior_touches=[{"day": 1, "channel": "email"}],
            has_stored_brief=False,
        )
        == "crm"
    )
    assert (
        resolve_research_depth(
            day=1,
            prior_touches=[{"day": 1, "channel": "email"}],
            has_stored_brief=False,
        )
        == "crm"
    )


def test_resolve_research_depth_first_compose_light_by_default():
    assert (
        resolve_research_depth(day=1, prior_touches=[], has_stored_brief=False)
        == "light"
    )
    assert (
        resolve_research_depth(
            day=1, prior_touches=[], has_stored_brief=False, force=True
        )
        == "full"
    )


def test_resolve_research_depth_env_skip_overrides_light(monkeypatch):
    monkeypatch.setenv("NEXUS_RESEARCH_DEPTH", "skip")
    assert (
        resolve_research_depth(day=1, prior_touches=[], has_stored_brief=False)
        == "skip"
    )


def test_resolve_research_depth_reuses_stored_brief():
    notes = f"{RESEARCH_START}\nprevio\n{RESEARCH_END}"
    assert (
        resolve_research_depth(day=1, prior_touches=[], has_stored_brief=True)
        == "skip"
    )
    _ = notes


def test_ensure_outreach_research_light_skips_brave(monkeypatch):
    m.reset_for_tests()
    monkeypatch.setenv("NEXUS_RESEARCH_ESCALATE_BRAVE", "0")

    calls = {"brave": 0}

    def _fake_collect(*args, **kwargs):
        if kwargs.get("allow_brave"):
            calls["brave"] += 1
        return ["Acme — software — https://acme.com"]

    db = SimpleNamespace(flush=lambda: None)
    prospect = _Prospect()

    with patch(
        "app.services.outreach_prospect_research._collect_web_snippets",
        side_effect=_fake_collect,
    ):
        with patch(
            "app.services.outreach_prospect_research._synthesize_brief",
            return_value="brief light",
        ):
            brief = ensure_outreach_research(
                db,  # type: ignore[arg-type]
                prospect=prospect,  # type: ignore[arg-type]
                campaign=_Campaign(),  # type: ignore[arg-type]
                product=_Product(),  # type: ignore[arg-type]
                depth="light",
            )

    assert calls["brave"] == 0
    assert brief == "brief light"
    assert RESEARCH_START in (prospect.notes or "")


def test_ensure_outreach_research_skip_records_metric():
    m.reset_for_tests()
    db = SimpleNamespace(flush=lambda: None)
    prospect = _Prospect()
    prospect.notes = f"{RESEARCH_START}\nok\n{RESEARCH_END}"

    out = ensure_outreach_research(
        db,  # type: ignore[arg-type]
        prospect=prospect,  # type: ignore[arg-type]
        campaign=_Campaign(),  # type: ignore[arg-type]
        product=_Product(),  # type: ignore[arg-type]
        depth="skip",
    )
    assert out == "ok"
    assert m.snapshot()["research_skipped"] == 1


def test_collect_web_snippets_uses_cache_without_brave_backend(monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.database.base import Base
    from app.services.nexus_research_cache import (
        KIND_OUTREACH_SNIPPETS,
        outreach_snippets_cache_key,
        set_research_payload,
    )
    from app.services.outreach_prospect_research import _collect_web_snippets

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()

    key = outreach_snippets_cache_key(mode="b2b", company_name="Acme", country="AR")
    assert key
    set_research_payload(
        db,
        cache_key=key,
        kind=KIND_OUTREACH_SNIPPETS,
        payload=["Acme — cached snippet — https://acme.com"],
    )
    db.commit()

    monkeypatch.setattr(
        "app.services.lead_sourcing.providers.web_search_backends.configured_backend",
        lambda: False,
    )

    prospect = _Prospect()
    prospect.company_name = "Acme"
    prospect.country = "AR"
    snippets = _collect_web_snippets(
        prospect,  # type: ignore[arg-type]
        _Campaign(),  # type: ignore[arg-type]
        _Product(),  # type: ignore[arg-type]
        db=db,
        allow_brave=False,
    )
    assert snippets == ["Acme — cached snippet — https://acme.com"]


def test_collect_web_snippets_light_never_calls_search_web(monkeypatch):
    from app.services.outreach_prospect_research import _collect_web_snippets

    calls = {"n": 0}

    def _track(*args, **kwargs):
        calls["n"] += 1
        return []

    monkeypatch.setattr(
        "app.services.lead_sourcing.providers.web_search_backends.configured_backend",
        lambda: True,
    )
    monkeypatch.setattr(
        "app.services.lead_sourcing.providers.web_search_backends.search_web",
        _track,
    )
    prospect = _Prospect()
    prospect.company_name = ""
    out = _collect_web_snippets(
        prospect,  # type: ignore[arg-type]
        _Campaign(),  # type: ignore[arg-type]
        _Product(),  # type: ignore[arg-type]
        allow_brave=False,
    )
    assert out == []
    assert calls["n"] == 0


def test_ensure_outreach_research_reuses_brief_without_collect(monkeypatch):
    db = SimpleNamespace(flush=lambda: None)
    prospect = _Prospect()
    prospect.notes = f"{RESEARCH_START}\nprevio guardado\n{RESEARCH_END}"

    def _collect_should_not_run(*args, **kwargs):
        raise AssertionError("_collect_web_snippets should not run when brief exists")

    with patch(
        "app.services.outreach_prospect_research._collect_web_snippets",
        side_effect=_collect_should_not_run,
    ):
        out = ensure_outreach_research(
            db,  # type: ignore[arg-type]
            prospect=prospect,  # type: ignore[arg-type]
            campaign=_Campaign(),  # type: ignore[arg-type]
            product=_Product(),  # type: ignore[arg-type]
            depth="light",
        )
    assert out == "previo guardado"


def test_research_openai_synth_off_by_default(monkeypatch):
    from app.services.outreach_prospect_research import _research_openai_synth_enabled

    monkeypatch.delenv("NEXUS_RESEARCH_OPENAI_SYNTH", raising=False)
    assert _research_openai_synth_enabled() is False
