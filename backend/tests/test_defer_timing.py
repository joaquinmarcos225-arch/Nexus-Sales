from datetime import UTC, datetime

import pytest

from app.services import defer_timing as dt

# Lunes 5 de octubre de 2026, 13:00 UTC.
NOW = datetime(2026, 10, 5, 13, 0, tzinfo=UTC)


def _days(decision: dt.DeferDecision) -> int:
    return (decision.resume_at.date() - NOW.date()).days


@pytest.mark.parametrize(
    "text,kind,days",
    [
        ("Escribime después", dt.KIND_SOON, 3),
        ("hablamos luego", dt.KIND_SOON, 3),
        ("escribime más tarde", dt.KIND_SOON, 1),
        ("Escribime otro día", dt.KIND_NEXT_WEEK, 7),
        ("esta semana estoy a full", dt.KIND_NEXT_WEEK, 7),
        ("Por ahora no, gracias", dt.KIND_NOT_NOW, 90),
        ("no es el momento", dt.KIND_NOT_NOW, 90),
        ("más adelante", dt.KIND_LATER, 30),
    ],
)
def test_vague_phrases_by_situation(text, kind, days):
    d = dt.resolve_defer(text, now=NOW)
    assert d.kind == kind
    assert days <= _days(d) <= days + 2  # fin de semana → lunes


def test_explicit_month_next_year():
    d = dt.resolve_defer("Ahora no, escribime en marzo", now=NOW)
    assert d.kind == dt.KIND_EXPLICIT
    assert d.label == "en marzo"
    assert d.resume_at.date() == datetime(2027, 3, 2).date()


def test_explicit_month_later_this_year_and_fin_de():
    d = dt.resolve_defer("hablemos a fin de noviembre", now=NOW)
    assert d.label == "a fin de noviembre"
    assert d.resume_at.date() == datetime(2026, 11, 25).date()


def test_last_month_mentioned_wins():
    d = dt.resolve_defer("En octubre arrancamos un proyecto, escribime en diciembre", now=NOW)
    assert d.label == "en diciembre"


def test_relative_periods():
    assert dt.resolve_defer("escribime la semana que viene", now=NOW).resume_at.date() == datetime(2026, 10, 12).date()
    assert _days(dt.resolve_defer("en 2 semanas", now=NOW)) == 14
    assert _days(dt.resolve_defer("dentro de tres meses", now=NOW)) in (90, 91, 92)
    assert dt.resolve_defer("después de las fiestas", now=NOW).resume_at.date() == datetime(2027, 1, 12).date()
    assert dt.resolve_defer("el año que viene", now=NOW).resume_at.date() == datetime(2027, 2, 2).date()
    assert dt.resolve_defer("escribime mañana", now=NOW).label == "mañana"
    assert dt.resolve_defer("escribime el jueves", now=NOW).resume_at.date() == datetime(2026, 10, 8).date()


def test_por_la_manana_is_not_tomorrow():
    d = dt.resolve_defer("por ahora no, a la mañana estoy complicado", now=NOW)
    assert d.kind == dt.KIND_NOT_NOW


def test_weekend_moves_to_monday():
    sat_eve = datetime(2026, 10, 9, 13, 0, tzinfo=UTC)  # viernes
    d = dt.resolve_defer("escribime mañana", now=sat_eve)
    assert d.resume_at.weekday() == 0


def test_llm_date_only_when_situation_is_unclear():
    iso = "2026-11-20T14:00:00+00:00"
    d = dt.resolve_defer("cuando cerremos el balance hablamos", llm_iso=iso, now=NOW)
    assert d.kind == dt.KIND_LLM
    d2 = dt.resolve_defer("por ahora no", llm_iso="2026-10-12T14:00:00+00:00", now=NOW)
    assert d2.kind == dt.KIND_NOT_NOW


def test_ack_reply_never_proposes_or_asks_a_date():
    assert dt.build_defer_ack_reply("Juan Pérez", "escribime en marzo") == "Dale Juan, te escribo en marzo entonces. ¡Gracias!"
    assert "en estos días" in dt.build_defer_ack_reply("Juan", "escribime después")
    for txt in ("escribime después", "otro día", "por ahora no", "más adelante"):
        reply = dt.build_defer_ack_reply("Juan", txt)
        assert "?" not in reply


def test_postponed_on_whatsapp_gets_recontact_draft_when_due():
    from datetime import timedelta

    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import sessionmaker

    from app.database.base import Base
    from app.models.campaign import Campaign
    from app.models.company import Company
    from app.models.enums import UserRole
    from app.models.outreach_task import OutreachTask
    from app.models.prospect import Prospect
    from app.models.user import User
    from app.services import followup_engine
    from app.services import multichannel_sequence as mseq
    from app.services.outreach_simulation import make_message

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    company = Company(name="Co", employee_count=5, plan="starter")
    db.add(company)
    db.flush()
    user = User(company_id=company.id, email="sdr@test.com", first_name="S", last_name="T", name="S T",
                role=UserRole.sdr.value, password_hash="x")
    db.add(user)
    db.flush()
    campaign = Campaign(company_id=company.id, seller_id=user.id, product_id=1, name="Test", prospect_count=10,
                        calendar_link="", timezone="UTC", available_hours="9-18", tone="profesional",
                        estimated_meetings_min=0, estimated_meetings_max=0, estimated_cost_min=0,
                        estimated_cost_max=0, prospects_found_total=0)
    db.add(campaign)
    db.flush()
    p = Prospect(company_id=company.id, campaign_id=campaign.id, name="Juan Pérez", company_name="Acme",
                 role="CEO", phone="+5491155554444", status="replied",
                 compatibility_score=80, interest_probability=60)
    db.add(p)
    db.flush()
    db.add(make_message(prospect_id=p.id, campaign_id=campaign.id, sender_type="prospect",
                        message="escribime en marzo", channel="whatsapp", direction="inbound"))
    p.last_inbound_at = datetime.now(UTC) - timedelta(days=1)
    db.flush()

    mseq.apply_prospect_timing_deferral(
        db, p, campaign,
        defer_resume_at=dt.resolve_defer("escribime en marzo").resume_at,
        inbound_snippet="escribime en marzo",
    )
    task = db.scalars(select(OutreachTask).where(OutreachTask.task_kind == "deferred_sequence_resume")).one()
    assert "[defer kind=explicit label=en marzo]" in task.notes
    assert p.sequence_group == mseq.SEQUENCE_GROUP_POSTERGADO

    task.due_at = datetime.now(UTC) - timedelta(minutes=1)
    db.flush()
    postergados = db.get(Campaign, p.campaign_id)
    assert postergados.kind == "postergados" and p.origin_campaign_id == campaign.id
    assert mseq.process_due_deferred_resume_tasks(db, postergados) == 1
    assert p.whatsapp_assisted_draft.startswith("Hola Juan") and "Como quedamos" in p.whatsapp_assisted_draft
    # En Postergados sigue la reactivación corta por tareas, no la secuencia original.
    assert p.sequence_group == mseq.SEQUENCE_GROUP_FOLLOW_UPS and p.sequence_paused is True
    assert followup_engine.followup_status_allowed(p)


def test_note_roundtrip_and_recontact_message():
    d = dt.resolve_defer("escribime en marzo", now=NOW)
    kind, label = dt.parse_defer_note("x " + dt.defer_note(d) + "\nSnippet")
    assert (kind, label) == (dt.KIND_EXPLICIT, "en marzo")
    asked = dt.build_recontact_message(prospect_name="Juan Pérez", product_name="Nexus", kind=kind)
    assert asked.startswith("Hola Juan") and "Como quedamos" in asked and "lo de Nexus" in asked
    not_now = dt.build_recontact_message(prospect_name="Juan", product_name="", kind=dt.KIND_NOT_NOW)
    assert "no era el momento" in not_now and "lo que habíamos hablado" in not_now
