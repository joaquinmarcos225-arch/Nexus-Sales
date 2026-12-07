"""Topes de envío por canal por SDR (anti-bloqueo)."""

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch

from app.services import daily_send_limits as dsl


def test_default_limits():
    assert dsl.limit_for(dsl.KIND_EMAIL) == 400
    assert dsl.limit_for(dsl.KIND_LINKEDIN_INVITE) == 50
    assert dsl.limit_for(dsl.KIND_LINKEDIN_DM) == 50
    assert dsl.limit_for(dsl.KIND_WHATSAPP) == 45
    assert dsl.whatsapp_followup_limit() == 200
    assert dsl.weekly_linkedin_invite_limit() == 100
    assert dsl.monthly_whatsapp_unanswered_limit() == 150


def test_whatsapp_inbound_replies_are_unlimited():
    db = MagicMock()
    assert dsl.remaining(db, 7, dsl.KIND_WHATSAPP, cold=False) > 1000


def test_whatsapp_cold_remaining_uses_people_not_messages():
    db = MagicMock()
    seller_id = 7
    with (
        patch.object(dsl, "limit_for", return_value=45),
        patch.object(dsl, "whatsapp_cold_people_today", return_value=40),
        patch.object(dsl, "whatsapp_unanswered_this_month", return_value=0),
    ):
        assert dsl.remaining(db, seller_id, dsl.KIND_WHATSAPP) == 5


def test_env_override(monkeypatch):
    monkeypatch.setenv("NEXUS_DAILY_LIMIT_WHATSAPP", "3")
    assert dsl.limit_for(dsl.KIND_WHATSAPP) == 3
    monkeypatch.setenv("NEXUS_DAILY_LIMIT_LINKEDIN_INVITE", "0")
    assert dsl.limit_for(dsl.KIND_LINKEDIN_INVITE) == 0


def test_unknown_kind_is_zero():
    assert dsl.limit_for("inexistente") == 0


def _seed():
    from tests.test_explorar import _campaign, _prospect, _session, _setup

    db = _session()
    cid, uid = _setup(db)
    camp = _campaign(db, cid, uid, prospect_count=5)
    return db, uid, camp, _prospect


def _msg(db, camp, prospect, *, channel, direction="outbound", at, gid=None):
    from app.models.outreach import OutreachMessage

    db.add(
        OutreachMessage(
            prospect_id=prospect.id,
            campaign_id=camp.id,
            sender_type="ai" if direction == "outbound" else "prospect",
            message="x",
            channel=channel,
            direction=direction,
            gmail_message_id=gid,
            created_at=at,
        )
    )
    db.flush()


def test_email_counts_only_sent_mails_in_last_24h(monkeypatch):
    monkeypatch.setenv("NEXUS_EMAIL_RAMP_ENABLED", "0")
    db, uid, camp, prospect = _seed()
    p = prospect(db, camp, name="Ana")
    now = datetime(2026, 10, 13, 23, 30, tzinfo=UTC)
    _msg(db, camp, p, channel="email", at=now - timedelta(hours=2), gid="g1")
    _msg(db, camp, p, channel="email", at=now - timedelta(hours=20), gid="g2")
    _msg(db, camp, p, channel="email", at=now - timedelta(hours=1))  # borrador
    _msg(db, camp, p, channel="email", at=now - timedelta(hours=30), gid="g3")  # hace más de 24 h
    assert dsl.emails_sent_today(db, uid, now=now) == 2
    assert dsl.remaining(db, uid, dsl.KIND_EMAIL, now=now) == 398


def test_whatsapp_monthly_cap_counts_only_people_who_did_not_reply(monkeypatch):
    monkeypatch.setenv("NEXUS_MONTHLY_LIMIT_WHATSAPP_UNANSWERED", "3")
    db, uid, camp, prospect = _seed()
    now = datetime(2026, 10, 20, 15, 0, tzinfo=UTC)
    quiet = [prospect(db, camp, name=f"Silencio {i}") for i in range(3)]
    talker = prospect(db, camp, name="Responde")
    for p in quiet:
        _msg(db, camp, p, channel="whatsapp", at=now - timedelta(days=3))
    _msg(db, camp, talker, channel="whatsapp", at=now - timedelta(days=2))
    _msg(db, camp, talker, channel="whatsapp", direction="inbound", at=now - timedelta(days=1))
    old = prospect(db, camp, name="Mes pasado")
    _msg(db, camp, old, channel="whatsapp", at=datetime(2026, 9, 28, tzinfo=UTC))

    assert dsl.whatsapp_unanswered_this_month(db, uid, now=now) == 3
    assert dsl.whatsapp_monthly_cap_reached(db, uid, now=now)
    assert not dsl.can_send(db, uid, dsl.KIND_WHATSAPP, now=now)
    assert dsl.can_send(db, uid, dsl.KIND_WHATSAPP, now=now, cold=False)
    assert dsl.whatsapp_unanswered_this_month(db, uid, now=datetime(2026, 11, 1, 1, tzinfo=UTC)) == 0


def test_linkedin_invites_capped_per_week(monkeypatch):
    monkeypatch.setenv("NEXUS_WEEKLY_LIMIT_LINKEDIN_INVITE", "4")
    db, uid, camp, prospect = _seed()
    now = datetime(2026, 10, 13, 12, 0, tzinfo=UTC)
    for i in range(3):
        prospect(db, camp, name=f"Inv {i}", linkedin_invite_sent_at=now - timedelta(days=2 + i))
    prospect(db, camp, name="Vieja", linkedin_invite_sent_at=now - timedelta(days=9))
    assert dsl.linkedin_invites_last_7_days(db, uid, now=now) == 3
    assert dsl.remaining(db, uid, dsl.KIND_LINKEDIN_INVITE, now=now) == 1
