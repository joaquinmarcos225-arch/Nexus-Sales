"""Cuidado de la casilla Gmail: arranque gradual, freno, ritmo, rebotes y dominio."""

from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from app.models.mailbox_health import EmailBounce
from app.services import daily_send_limits as dsl
from app.services import mailbox_health as mh
from tests.test_daily_send_limits import _msg, _seed


def test_ramp_starts_at_20_and_grows_20_per_day():
    db, uid, camp, prospect = _seed()
    now = datetime(2026, 10, 13, 15, 0, tzinfo=UTC)
    assert dsl.email_cap_today(db, uid, now=now)["cap"] == 20

    p = prospect(db, camp, name="Ana")
    _msg(db, camp, p, channel="email", at=now - timedelta(days=3, hours=1), gid="g1")
    info = dsl.email_cap_today(db, uid, now=now)
    assert info["cap"] == 80
    assert info["ramp_day"] == 4
    assert info["ramping"]

    later = now + timedelta(days=30)
    assert dsl.email_cap_today(db, uid, now=later)["cap"] == 400


def test_ramp_starts_higher_if_mailbox_already_sent_volume():
    db, uid, camp, _ = _seed()
    health = mh.get_or_create(db, uid)
    health.prior_daily_sent = 120
    db.flush()
    assert dsl.email_cap_today(db, uid)["cap"] == 120


def test_brake_level_cuts_the_cap(monkeypatch):
    monkeypatch.setenv("NEXUS_EMAIL_RAMP_ENABLED", "0")
    db, uid, _, _ = _seed()
    health = mh.get_or_create(db, uid)
    health.brake_level = 1
    health.brake_reason = "rebotes"
    db.flush()
    info = dsl.email_cap_today(db, uid)
    assert info["cap"] == 200
    assert info["brake_reason"] == "rebotes"
    health.brake_level = 3
    db.flush()
    assert dsl.email_cap_today(db, uid)["cap"] == 40


def test_pacing_spreads_sends_through_the_work_day(monkeypatch):
    monkeypatch.setenv("NEXUS_EMAIL_RAMP_ENABLED", "0")
    db, uid, camp, prospect = _seed()
    now = datetime(2026, 10, 13, 15, 0, tzinfo=UTC)
    assert dsl.email_pacing_wait_seconds(db, uid, now=now) == 0

    p = prospect(db, camp, name="Ana")
    _msg(db, camp, p, channel="email", at=now - timedelta(seconds=5), gid="g1")
    # 400 por día en 9 h laborales ≈ 81 s entre mails (±40 % jitter → ~49–113).
    wait = dsl.email_pacing_wait_seconds(db, uid, now=now)
    assert 40 <= wait <= 120
    assert not dsl.email_auto_send_ready(db, uid, now=now)
    assert dsl.can_send(db, uid, dsl.KIND_EMAIL, now=now)
    assert dsl.email_pacing_wait_seconds(db, uid, now=now + timedelta(minutes=3)) == 0


def test_bounce_is_recorded_and_blocks_the_address():
    db, uid, camp, prospect = _seed()
    p = prospect(db, camp, name="Rebota", email="nadie@empresa.com")
    row = mh.record_bounce(
        db, seller_id=uid, company_id=None, gmail_message_id="b1", recipients=["Nadie@Empresa.com"]
    )
    assert row is not None and row.prospect_id == p.id
    assert mh.record_bounce(db, seller_id=uid, company_id=None, gmail_message_id="b1", recipients=[]) is None
    assert dsl.email_address_bounced(db, "nadie@empresa.com")
    assert not dsl.email_address_bounced(db, "otro@empresa.com")
    assert any("rebotó" in (e.get("message") or "") for e in camp.outreach_activity_log or [])


def test_bounced_recipients_prefers_header():
    assert mh.bounced_recipients({"x-failed-recipients": "a@b.com, c@d.com"}, "x@y.com") == ["a@b.com", "c@d.com"]
    assert mh.bounced_recipients({}, "Your message wasn't delivered to z@w.com because") == ["z@w.com"]
    assert mh.is_temporary_delay("Delivery Status Notification (Delay)", "")
    assert not mh.is_temporary_delay("Delivery Status Notification (Failure)", "")


def test_brake_goes_up_on_bounces_and_recovers_after_two_days(monkeypatch):
    monkeypatch.setenv("NEXUS_EMAIL_RAMP_ENABLED", "0")
    db, uid, camp, prospect = _seed()
    camp.status = "running"
    now = datetime(2026, 10, 13, 15, 0, tzinfo=UTC)
    people = [prospect(db, camp, name=f"P{i}", email=f"p{i}@empresa.com") for i in range(30)]
    for i, p in enumerate(people):
        _msg(db, camp, p, channel="email", at=now - timedelta(hours=3), gid=f"g{i}")
    for i in range(2):
        db.add(EmailBounce(seller_id=uid, prospect_id=people[i].id, email=people[i].email,
                           gmail_message_id=f"b{i}", bounced_at=now - timedelta(hours=1)))
    db.flush()

    health = mh.get_or_create(db, uid)
    assert mh.evaluate_brake(db, health, now=now) == "up"
    assert health.brake_level == 1
    assert "rebotaron 2 de 30" in health.brake_reason
    assert any("Cuidamos tu casilla" in (e.get("message") or "") for e in camp.outreach_activity_log)

    # Al día siguiente sin rebotes nuevos no baja todavía (espera 2 días).
    assert mh.evaluate_brake(db, health, now=now + timedelta(days=1, hours=2)) is None
    assert mh.evaluate_brake(db, health, now=now + timedelta(days=2, hours=1)) == "down"
    assert health.brake_level == 0
    assert health.brake_reason is None


def test_domain_check_flags_missing_records():
    records = {
        "empresa.com": ["v=spf1 include:mailgun.org ~all"],
        "_dmarc.empresa.com": [],
        "google._domainkey.empresa.com": ["v=DKIM1; k=rsa; p=MIIB"],
    }
    with patch.object(mh, "_txt_records", side_effect=lambda name: records.get(name, [])):
        res = mh.check_domain("ana@empresa.com")
    keys = {i["key"] for i in res["issues"]}
    assert keys == {"spf", "dmarc"}
    assert not res["ok"]

    assert mh.check_domain("ana@gmail.com")["personal"]


def test_mail_queue_includes_mailbox_status():
    from app.services.mail_queue_service import build_campaign_mail_queue

    db, uid, camp, _ = _seed()
    out = build_campaign_mail_queue(db, camp.id)
    assert out.mailbox is not None
    assert out.mailbox.cap_today == 20
    assert out.mailbox.ramping
    assert not out.mailbox.gmail_disconnected


def test_gmail_disconnect_error_ignores_temporary_failures():
    assert mh.is_gmail_disconnect_error(
        RuntimeError("Google revocó el acceso (invalid_grant). Hay que volver a conectar Google.")
    )
    assert mh.is_gmail_disconnect_error(ValueError("Gmail no está conectado para este usuario."))
    assert not mh.is_gmail_disconnect_error(
        RuntimeError("Google OAuth refresh falló temporalmente (HTTP 503). Reintentá más tarde.")
    )
    assert not mh.is_gmail_disconnect_error(RuntimeError("Gmail OAuth refresh: error de red"))


def test_gmail_down_alerts_once_a_day_and_clears_on_reconnect():
    db, uid, camp, _ = _seed()
    camp.status = "running"
    health = mh.get_or_create(db, uid)
    now = datetime(2026, 10, 14, 12, 0, tzinfo=UTC)

    with patch.object(mh, "_send_gmail_down_alert") as alert:
        assert mh.note_gmail_down(db, health, "ana@empresa.com", now=now)
        assert not mh.note_gmail_down(db, health, "ana@empresa.com", now=now + timedelta(hours=2))
        assert mh.note_gmail_down(db, health, "ana@empresa.com", now=now + timedelta(hours=25))
    assert alert.call_count == 2
    assert mh.mailbox_status(db, uid)["gmail_disconnected"]
    assert any("Gmail desconectado" in (e.get("message") or "") for e in camp.outreach_activity_log or [])

    assert mh.note_gmail_back(db, health)
    assert not mh.mailbox_status(db, uid)["gmail_disconnected"]
    assert not mh.note_gmail_back(db, health)
    assert any("Gmail reconectado" in (e.get("message") or "") for e in camp.outreach_activity_log or [])
