from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

from app.services import meeting_confirmation as mconf
from app.services import meeting_scheduling_extras as extras
from app.services.inbound_turn_orchestrator import resolve_inbound_scheduling_reply

TZ = "America/Argentina/Buenos_Aires"
NOW = datetime(2026, 10, 16, 11, 0, tzinfo=UTC)


def _prospect(**kw):
    base = dict(
        id=1,
        name="Odille Marcos",
        email="odille@acme.com",
        meeting_scheduling_state=None,
        sequence_paused=True,
        sequence_started_at=NOW - timedelta(days=2),
        status="meeting_booked",
        sequence_group="reuniones",
        pipeline_stage="interesado",
        whatsapp_assisted_draft="Hola, confirmo",
        whatsapp_assist_status="suggested",
        whatsapp_assist_session_id="sess",
        linkedin_assisted_draft=None,
        linkedin_assist_status=None,
        linkedin_assist_session_id=None,
    )
    base.update(kw)
    return SimpleNamespace(**base)


def _campaign():
    return SimpleNamespace(id=1, company_id=1, seller_id=1, timezone=TZ, calendar_link=None)


def _meeting(start, **kw):
    base = dict(id=7, prospect_id=1, campaign_id=1, scheduled_for=start, meeting_status="pending",
                google_calendar_event_id="evt1", timezone=TZ)
    base.update(kw)
    return SimpleNamespace(**base)


class _DB:
    def __init__(self, prospect, campaign):
        self.p, self.c = prospect, campaign

    def get(self, model, _id):
        return self.p if model.__name__ == "Prospect" else self.c

    def scalar(self, *a, **k):
        return None


def _run(meeting, prospect, *, status=None):
    db = _DB(prospect, _campaign())
    with patch.object(mconf, "_attendee_status", return_value=status), \
         patch.object(mconf, "_send_ping", return_value="whatsapp_draft") as ping, \
         patch("app.services.followup_engine.cancel_pending_followup_tasks"), \
         patch("app.services.followup_engine.cancel_deferred_resume_tasks"), \
         patch("app.services.multichannel_sequence._append_log") as log:
        res = mconf.process_meeting(db, meeting, now=NOW)
    return res, ping, log


def test_accepted_invite_finishes_sequence_now():
    p = _prospect()
    m = _meeting(NOW + timedelta(days=1))
    res, ping, log = _run(m, p, status="accepted")
    assert res == "finished_accepted" and not ping.called
    assert mconf.sequence_done_for(p, 7) and m.meeting_status == "confirmed"
    assert p.sequence_group == "encajonado"
    assert p.pipeline_stage == "reunion_agendada"
    assert p.whatsapp_assisted_draft is None
    assert "aceptó la invitación" in log.call_args.args[1]


def test_not_accepted_waits_until_one_hour_before():
    p = _prospect()
    res, ping, _ = _run(_meeting(NOW + timedelta(hours=3)), p, status="needsAction")
    assert res == "waiting" and not ping.called


def test_one_hour_before_sends_confirmation_once():
    p = _prospect()
    m = _meeting(NOW + timedelta(minutes=50))
    res, ping, _ = _run(m, p, status="needsAction")
    assert res.startswith("pinged") and ping.called
    res2, ping2, _ = _run(m, p, status="needsAction")
    assert res2 == "waiting" and not ping2.called


def test_meeting_time_finishes_sequence():
    p = _prospect()
    m = _meeting(NOW - timedelta(minutes=1))
    res, _, log = _run(m, p)
    assert res == "finished_time" and mconf.sequence_done_for(p, 7)
    assert m.meeting_status == "completed"
    assert p.sequence_group == "encajonado"
    assert p.pipeline_stage == "reunion_agendada"
    assert p.whatsapp_assisted_draft is None
    assert "horario de la reunión" in log.call_args.args[1]


def test_whatsapp_only_meeting_finishes_at_time():
    """Reunión agendada por WA sin evento de Google también debe cerrar."""
    p = _prospect()
    m = _meeting(NOW - timedelta(minutes=5), google_calendar_event_id=None)
    res, ping, _ = _run(m, p)
    assert res == "finished_time" and not ping.called
    assert mconf.sequence_done_for(p, 7)
    assert p.sequence_group == "encajonado"


def test_yes_after_ping_finishes_sequence_and_replies():
    p = _prospect()
    m = _meeting(datetime.now(UTC) + timedelta(minutes=50))
    data = extras._state(p)
    data["confirm_ping_id"] = 7
    extras._save(p, data)
    with patch("app.services.meeting_booking._active_meeting_row", return_value=m), \
         patch("app.services.followup_engine.cancel_pending_followup_tasks"), \
         patch("app.services.followup_engine.cancel_deferred_resume_tasks"), \
         patch("app.services.multichannel_sequence._append_log"):
        d = resolve_inbound_scheduling_reply(
            SimpleNamespace(scalar=lambda *a, **k: None), campaign=_campaign(), prospect=p,
            inbound_text="Sí, seguimos en pie", reply_objective=None, sig=None, channel="whatsapp",
        )
    assert d.action == "booked" and d.reply_body.startswith("Genial Odille, nos vemos a las")
    assert mconf.sequence_done_for(p, 7)


def test_confirm_detection():
    for yes in ("Sí, seguimos en pie", "confirmado!", "ahí estaré", "dale", "sí"):
        assert mconf.inbound_confirms_meeting(yes), yes
    for no in ("al final no puedo", "¿la podemos pasar a mañana?", "¿cuánto sale?"):
        assert not mconf.inbound_confirms_meeting(no), no
