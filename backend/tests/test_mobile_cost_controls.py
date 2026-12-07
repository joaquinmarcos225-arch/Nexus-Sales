"""Ahorro en celulares: no pagar móvil en secuencias cerradas, desempate por celular gratis, uso razonable."""

from datetime import UTC, datetime
from types import SimpleNamespace

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.models.company import Company
from app.services.lead_sourcing.role_person_search import order_by_fit_with_free_mobile_tiebreak
from app.services.manual_prospect_channel_enrichment import prospect_sequence_closed_for_mobile
from app.services.mobile_fair_use import mobile_usage_status, record_mobile_paid


def _lead(name, score):
    return SimpleNamespace(name=name, compatibility_score=score)


def test_free_mobile_only_breaks_near_ties():
    ordered = order_by_fit_with_free_mobile_tiebreak(
        [
            (_lead("alto_sin_cel", 92), False),
            (_lead("medio_con_cel", 75), True),
            (_lead("casi_igual_con_cel", 89), True),
            (_lead("igual_sin_cel", 75), False),
        ]
    )
    assert [lead.name for lead, _ in ordered] == [
        "casi_igual_con_cel",
        "alto_sin_cel",
        "medio_con_cel",
        "igual_sin_cel",
    ]


def test_free_mobile_never_beats_five_points_or_more():
    ordered = order_by_fit_with_free_mobile_tiebreak([(_lead("con_cel", 80), True), (_lead("sin_cel", 85), False)])
    assert ordered[0][0].name == "sin_cel"


def test_closed_or_paused_sequences_do_not_pay_mobile():
    assert prospect_sequence_closed_for_mobile(SimpleNamespace(sequence_paused=True, status="contacted"))
    for status in ("meeting_booked", "not_interested", "failed", "not_compatible"):
        assert prospect_sequence_closed_for_mobile(SimpleNamespace(sequence_paused=False, status=status))
    assert not prospect_sequence_closed_for_mobile(SimpleNamespace(sequence_paused=False, status="contacted"))


def test_fair_use_counts_paid_mobiles_per_month():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    company = Company(name="Co", employee_count=5, plan="starter")
    db.add(company)
    db.flush()
    now = datetime(2026, 10, 2, tzinfo=UTC)
    for _ in range(3):
        record_mobile_paid(db, company.id, now=now)
    status = mobile_usage_status(db, company.id, now=now)
    assert status["mobile_paid"] == 3
    assert status["month"] == "2026-10"
    assert status["over_fair_use"] is False
