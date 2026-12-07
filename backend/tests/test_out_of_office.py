"""Respuestas de "fuera de la oficina": no frenan la secuencia y la corren hasta la vuelta."""

from datetime import UTC, date, datetime, timedelta

from app.services import out_of_office as ooo
from app.services import prospect_sequence as seq
from tests.test_daily_send_limits import _seed

NOW = datetime(2026, 10, 14, 15, 0, tzinfo=UTC)


def test_detects_auto_replies_by_subject_or_body():
    assert ooo.is_out_of_office("Respuesta automática: Propuesta", "Gracias por tu mensaje.")
    assert ooo.is_out_of_office("Automatic reply: hello", "")
    assert ooo.is_out_of_office("Re: Propuesta", "Hola, estoy fuera de la oficina hasta el 20 de octubre.")
    assert not ooo.is_out_of_office("Re: Propuesta", "Me interesa, ¿hablamos el jueves?")


def test_reads_the_return_date():
    rd = lambda text: ooo.return_date(text, now=NOW)  # noqa: E731
    assert rd("Estoy fuera de la oficina hasta el 20 de octubre.") == date(2026, 10, 21)
    assert rd("Vuelvo el lunes 26 de octubre.") == date(2026, 10, 26)
    assert rd("Estaré de vacaciones del 10 al 24/10.") == date(2026, 10, 25)
    assert rd("Regreso a la oficina el 3/11, con acceso limitado al correo.") == date(2026, 11, 3)
    assert rd("I'm out of the office until October 27.") == date(2026, 10, 28)
    assert rd("Estoy de vacaciones, respondo apenas pueda.") is None
    assert rd("Fuera de la oficina hasta el 20 de octubre de 2027") is None


def _started(db, camp, prospect, *, days_ago):
    p = prospect(db, camp, name="Ana", email="ana@empresa.com")
    p.sequence_started_at = NOW - timedelta(days=days_ago)
    db.flush()
    return p


def test_shifts_the_remaining_touches_to_the_return_date():
    db, _, camp, prospect = _seed()
    p = _started(db, camp, prospect, days_ago=1)
    before, _ = seq.compute_next_touch(p, camp)

    out = ooo.apply_out_of_office(
        db, prospect=p, campaign=camp, body="Fuera de la oficina hasta el 30 de octubre.", now=NOW
    )
    assert out == datetime(2026, 11, 2, 14, 0, tzinfo=UTC)  # 31/10 es sábado → lunes
    assert out > before.replace(tzinfo=UTC)
    assert not p.sequence_paused
    assert any("vuelve el 31/10" in (e.get("message") or "") for e in camp.outreach_activity_log)


def test_without_a_date_the_sequence_just_continues():
    db, _, camp, prospect = _seed()
    p = _started(db, camp, prospect, days_ago=1)
    start = p.sequence_started_at
    ooo.apply_out_of_office(db, prospect=p, campaign=camp, body="Estoy de vacaciones.", now=NOW)
    assert p.sequence_started_at == start
    assert any("secuencia sigue normal" in (e.get("message") or "") for e in camp.outreach_activity_log)


def test_auto_reply_is_stored_but_not_counted_as_a_reply():
    from app.models.outreach import OutreachMessage
    from app.services.gmail_inbound_sync import process_gmail_inbound_for_prospect

    db, _, camp, prospect = _seed()
    p = _started(db, camp, prospect, days_ago=1)
    status = p.status
    assert process_gmail_inbound_for_prospect(
        db,
        prospect=p,
        campaign=camp,
        inbound_plain="Estoy fuera de la oficina hasta el 30 de octubre.",
        gmail_message_id="ooo1",
        subject="Respuesta automática: Propuesta",
    )
    row = db.query(OutreachMessage).filter_by(gmail_message_id="ooo1").one()
    assert row.direction == ooo.DIRECTION
    assert p.status == status
    assert not p.sequence_paused
