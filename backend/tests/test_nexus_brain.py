"""Nexus Brain: orquestador + especialistas (sin depender de OpenAI live)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.models.campaign import Campaign
from app.models.company import Company
from app.models.enums import CampaignStatus, ProspectStatus, UserRole
from app.models.product import Product
from app.models.outreach import OutreachMessage
from app.models.prospect import Prospect
from app.models.user import User
from app.services.nexus_brain.agent_loop import brain_agent_enabled
from app.services.nexus_brain.finalize import merge_turn, sanitize_action, scrub_reply
from app.services.nexus_brain.orchestrator import run_inbound_brain_turn
from app.services.nexus_brain.router import plan_specialists
from app.services.nexus_brain.specialists.policy import run_policy
from app.services.nexus_brain.specialists.research import run_research
from app.services.whatsapp_commercial import save_commercial


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    company = Company(name="Co", plan="starter", employee_count=5)
    session.add(company)
    session.flush()
    save_commercial(company, packet_units=50, spend_cap_usd=100.0)
    user = User(
        company_id=company.id,
        email="sdr@test.com",
        first_name="SDR",
        last_name="T",
        name="SDR T",
        role=UserRole.sdr.value,
        password_hash="x",
    )
    product = Product(
        company_id=company.id,
        name="Nexus",
        description="Outbound multicanal con IA",
        is_active=True,
    )
    session.add_all([user, product])
    session.flush()
    campaign = Campaign(
        company_id=company.id,
        seller_id=user.id,
        product_id=product.id,
        name="Camp",
        prospect_count=5,
        calendar_link="https://cal.test/x",
        timezone="America/Argentina/Buenos_Aires",
        available_hours="9-18",
        tone="profesional",
        estimated_meetings_min=1,
        estimated_meetings_max=2,
        estimated_cost_min=1,
        estimated_cost_max=2,
        status=CampaignStatus.running.value,
    )
    session.add(campaign)
    session.flush()
    prospect = Prospect(
        company_id=company.id,
        campaign_id=campaign.id,
        name="Ana",
        company_name="Acme",
        role="Head of Sales",
        email="ana@acme.test",
        compatibility_score=80,
        interest_probability=50,
        status=ProspectStatus.replied.value,
        whatsapp="+5491128942875",
        sequence_started_at=datetime(2026, 11, 1, 12, 0, tzinfo=UTC),
    )
    session.add(prospect)
    session.flush()
    # Hilo Nexus: outbound previo (perímetro Policy mail / WA).
    session.add_all(
        [
            OutreachMessage(
                prospect_id=prospect.id,
                campaign_id=campaign.id,
                sender_type="ai",
                message="Hola Ana, te escribo desde Nexus.",
                channel="email",
                direction="outbound",
            ),
            OutreachMessage(
                prospect_id=prospect.id,
                campaign_id=campaign.id,
                sender_type="ai",
                message="Hola Ana, te escribo por WhatsApp.",
                channel="whatsapp",
                direction="outbound",
            ),
        ]
    )
    session.commit()
    yield session, company, user, campaign, prospect
    session.close()


def test_brain_agent_flag_defaults_on(monkeypatch):
    monkeypatch.delenv("NEXUS_BRAIN_AGENT", raising=False)
    assert brain_agent_enabled() is True
    monkeypatch.setenv("NEXUS_BRAIN_AGENT", "0")
    assert brain_agent_enabled() is False


def test_policy_ok_and_empty(db):
    session, _, _, campaign, prospect = db
    ok = run_policy(
        session, campaign=campaign, prospect=prospect, inbound_text="Hola", channel="email"
    )
    assert ok["ok"] is True
    empty = run_policy(
        session, campaign=campaign, prospect=prospect, inbound_text="  ", channel="email"
    )
    assert empty["ok"] is False


def test_policy_blocks_without_sequence_start(db):
    session, _, _, campaign, prospect = db
    prospect.sequence_started_at = None
    session.commit()
    out = run_policy(
        session, campaign=campaign, prospect=prospect, inbound_text="Hola", channel="email"
    )
    assert out["ok"] is False
    assert out.get("silence_code") == "sin_secuencia"


def test_policy_blocks_manual_pause(db):
    from app.services import meeting_scheduling_extras as extras

    session, _, _, campaign, prospect = db
    extras._save(prospect, {"manual_pause": True})
    session.commit()
    out = run_policy(
        session, campaign=campaign, prospect=prospect, inbound_text="Hola", channel="email"
    )
    assert out["ok"] is False
    assert out.get("silence_code") == "manual_pause"


def test_policy_blocks_without_nexus_email_thread(db):
    session, _, _, campaign, prospect = db
    session.query(OutreachMessage).delete()
    session.commit()
    out = run_policy(
        session, campaign=campaign, prospect=prospect, inbound_text="Hola", channel="email"
    )
    assert out["ok"] is False
    assert out.get("silence_code") == "sin_conversacion_nexus"


def test_brain_drops_focus_when_meeting_booked(db, monkeypatch):
    """Post-agendar: Policy corta antes del agente — cero research/draft."""
    from app.models.enums import ProspectStatus

    session, _, _, campaign, prospect = db
    prospect.status = ProspectStatus.meeting_booked.value
    session.commit()

    def _agent_must_not_run(**_kwargs):
        raise AssertionError("agent must not run after meeting booked")

    monkeypatch.setattr(
        "app.services.nexus_brain.orchestrator.run_orchestrator_agent_loop",
        _agent_must_not_run,
    )
    result = run_inbound_brain_turn(
        session,
        campaign=campaign,
        prospect=prospect,
        inbound_text="¿Cuánto sale? Necesito el número antes de agendar",
        channel="email",
    )
    assert result.should_skip is True
    assert result.used_agent is False
    assert result.reply_body is None
    assert "foco" in (result.skip_reason or "").lower() or "agendada" in (
        result.skip_reason or ""
    ).lower()


def test_router_competitor_and_schedule():
    comp = plan_specialists("Ya usamos Apollo.io para prospecting")
    assert comp.need_research is True
    assert comp.intent == "competitor"
    sched = plan_specialists("¿Mañana a las 15 te queda?")
    assert sched.need_booker is True
    assert sched.intent in {"schedule", "followup"}


def test_router_integran_hubspot_is_integration_not_competitor():
    plan = plan_specialists("¿Integran con HubSpot?")
    assert plan.intent == "integration"
    assert plan.need_research is False
    assert plan.need_writer is True


def test_router_product_question_skips_booker():
    from types import SimpleNamespace

    q = (
        "Dale, pero la pregunta era otra: ¿Nexus ya lo usan equipos de outbound? "
        "O todavía es piloto?"
    )
    sig = SimpleNamespace(
        asks_concrete_questions=True,
        prospect_wants_meeting=False,
        explicit_meeting_commitment=False,
        objection_type="other",
    )
    plan = plan_specialists(q, sig=sig, reply_objective="informar")
    assert plan.intent == "question"
    assert plan.need_booker is False
    assert plan.need_writer is True


def test_merge_prefers_writer_over_bare_ask_slot():
    merged = merge_turn(
        channel="email",
        finish={
            "action": "normal_reply",
            "reply_body": "",
            "reply_objective": "informar",
            "response_class": "answer",
        },
        state={
            "booker": {
                "action": "ask_slot",
                "reply_body": "Perfecto. ¿Qué día y horario te quedarían cómodos?",
                "reply_objective": "agendar",
                "response_class": "interesado",
            },
            "writer": {
                "reply_body": (
                    "Hoy Nexus ya lo usan equipos de outbound en producción; "
                    "no es un piloto cerrado."
                ),
                "subject": "Re:",
            },
            "research": {},
        },
        reply_objective="informar",
        used_agent=True,
        trace=[],
    )
    assert merged is not None
    assert merged.action == "normal_reply"
    assert "piloto" in (merged.reply_body or "").lower() or "outbound" in (
        merged.reply_body or ""
    ).lower()
    assert "horario" not in (merged.reply_body or "").lower()


def test_merge_prefers_booker_offer_hours_over_writer_pitch():
    merged = merge_turn(
        channel="email",
        finish={
            "action": "normal_reply",
            "reply_body": "",
            "reply_objective": "informar",
            "response_class": "answer",
        },
        state={
            "booker": {
                "action": "offer_hours",
                "reply_body": "Estos horarios me quedan libres:\n• Lunes 09:00",
                "reply_objective": "agendar",
                "response_class": "interesado",
            },
            "writer": {
                "reply_body": (
                    "La implementación con 3–4 SDRs suele tomar 1–2 semanas. "
                    "Si querés, te cuento cómo lo adaptamos."
                ),
                "subject": "Re:",
            },
            "research": {},
        },
        reply_objective="informar",
        used_agent=True,
        trace=[],
        inbound_text="Decime vos en que horarios podes.",
    )
    assert merged is not None
    assert merged.action == "offer_hours"
    assert "horarios" in (merged.reply_body or "").lower()
    assert "semanas" not in (merged.reply_body or "").lower()


def test_sanitize_and_scrub():
    assert sanitize_action("BOOKED") == "booked"
    assert sanitize_action("nope") == "normal_reply"
    assert "ia" not in scrub_reply("Hola soy una IA útil").lower() or "útil" in scrub_reply(
        "Hola soy una IA útil"
    )


def test_merge_prefers_booker_over_finish_text():
    merged = merge_turn(
        channel="email",
        finish={
            "action": "normal_reply",
            "reply_body": "texto inventado del modelo",
            "reply_objective": "seguimiento",
        },
        state={
            "booker": {
                "action": "offer_hours",
                "reply_body": "Estos horarios me quedan libres:\n• lun 15",
                "reply_objective": "agendar",
                "response_class": "interesado",
                "meeting_booking": {"ok": True},
            },
            "writer": {"reply_body": "writer", "subject": "Re:"},
            "research": {},
        },
        reply_objective="agendar",
        used_agent=True,
        trace=[],
    )
    assert merged is not None
    assert merged.action == "offer_hours"
    assert "horarios" in (merged.reply_body or "").lower()
    assert merged.meeting_booking == {"ok": True}


def test_research_competitor_specialist(db, monkeypatch):
    session, _, _, campaign, prospect = db
    monkeypatch.setattr(
        "app.services.competitor_contrast.brief_competitor_facts",
        lambda *a, **k: ["Apollo ayuda a encontrar leads B2B."],
    )
    monkeypatch.setattr(
        "app.services.competitor_contrast.build_competitor_contrast_reply",
        lambda *a, **k: "Apollo busca contactos; Nexus secuencia mail+WA+LI.",
    )
    out = run_research(
        session,
        campaign=campaign,
        prospect=prospect,
        inbound_text="Ya usamos Apollo para eso",
    )
    assert out["found"] is True
    assert out["competitor"]
    assert out["contrast_reply"]


def test_brain_turn_price_insist_skips_agent_and_agendar(db, monkeypatch):
    """«Necesito el número antes de agendar» ≠ competidor Agendar; sin agente."""
    session, _, _, campaign, prospect = db
    monkeypatch.setenv("NEXUS_BRAIN_AGENT", "1")

    def _agent_should_not_run(**_kwargs):
        raise AssertionError("agent must not run on price-unknown short-circuit")

    monkeypatch.setattr(
        "app.services.nexus_brain.orchestrator.run_orchestrator_agent_loop",
        _agent_should_not_run,
    )
    result = run_inbound_brain_turn(
        session,
        campaign=campaign,
        prospect=prospect,
        inbound_text="Necesito el numero antes de agendar",
        channel="email",
    )
    assert result.action == "normal_reply"
    assert result.used_agent is False
    assert result.notes == "price_unknown_short_circuit"
    low = (result.reply_body or "").lower()
    assert "agendar se centra" not in low
    assert "observá esto" not in low and "observa esto" not in low
    assert "cifra" in low or "precio cerrado" in low or "números" in low or "numeros" in low
    assert any(t.get("event") == "price_unknown_short_circuit" for t in result.agent_trace)


def test_brain_turn_gapfill_without_agent(db, monkeypatch):
    session, _, _, campaign, prospect = db
    monkeypatch.setenv("NEXUS_BRAIN_AGENT", "0")
    monkeypatch.setattr(
        "app.services.nexus_brain.orchestrator.run_writer",
        lambda *a, **k: {
            "reply_body": "Dale, ¿te parece una llamada corta mañana?",
            "subject": "Re:",
            "source": "test",
            "intent": "followup",
        },
    )
    monkeypatch.setattr(
        "app.services.nexus_brain.orchestrator.run_booker",
        lambda *a, **k: {
            "action": "normal_reply",
            "reply_body": None,
            "meeting_booking": None,
            "reply_objective": "seguimiento",
            "response_class": "interesado",
            "skip_reason": None,
            "offered_slots": [],
            "notes": "test_booker",
        },
    )
    result = run_inbound_brain_turn(
        session,
        campaign=campaign,
        prospect=prospect,
        inbound_text="Me interesa, contame más",
        channel="email",
        force_fallback=True,
    )
    assert result.action == "normal_reply"
    assert "llamada" in (result.reply_body or "").lower()
    assert any(
        t.get("event") in {"gapfill_writer", "route_plan"} for t in result.agent_trace
    )


def test_brain_turn_agent_finish_merged(db, monkeypatch):
    session, _, _, campaign, prospect = db

    def _fake_agent(**kwargs):
        handlers = kwargs["tool_handlers"]
        handlers["research_competitor"]({"competitor_hint": "Lusha"})
        handlers["draft_reply"]({"intent": "competitor", "research_contrast": "contrast"})
        return (
            {
                "action": "normal_reply",
                "reply_body": "ignore inventado",
                "reply_objective": "objecion",
                "response_class": "pedir_mas_info",
                "notes": "agent_test",
                "handoff_reason": "",
            },
            [{"event": "finish"}],
        )

    monkeypatch.setattr(
        "app.services.nexus_brain.orchestrator.run_orchestrator_agent_loop",
        _fake_agent,
    )
    monkeypatch.setattr(
        "app.services.nexus_brain.orchestrator.run_research",
        lambda *a, **k: {
            "found": True,
            "competitor": "Lusha",
            "facts": ["data"],
            "contrast_reply": "Lusha revela datos; Nexus ejecuta la secuencia.",
            "they_use": True,
        },
    )
    monkeypatch.setattr(
        "app.services.nexus_brain.orchestrator.run_writer",
        lambda *a, **k: {
            "reply_body": "Lusha revela datos; Nexus ejecuta la secuencia.",
            "subject": None,
            "source": "research_contrast",
            "intent": "competitor",
        },
    )
    monkeypatch.setattr(
        "app.services.nexus_brain.orchestrator.run_booker",
        lambda *a, **k: {
            "action": "normal_reply",
            "reply_body": None,
            "meeting_booking": None,
            "reply_objective": "seguimiento",
            "response_class": "otro",
            "skip_reason": None,
            "offered_slots": [],
            "notes": "",
        },
    )
    result = run_inbound_brain_turn(
        session,
        campaign=campaign,
        prospect=prospect,
        inbound_text="Usamos Lusha",
        channel="whatsapp",
    )
    assert result.used_agent is True
    assert result.action == "normal_reply"
    assert "Nexus" in (result.reply_body or "")
    assert "ignore inventado" not in (result.reply_body or "")
