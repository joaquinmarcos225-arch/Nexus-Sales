"""Parada de emergencia, no marcar enviado sin ID, kickoff sin doble crédito."""

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

from app.services.operational_safety import (
    assert_live_email_send_allowed,
    assert_prospect_may_receive_outreach,
    company_has_global_stop,
)
from app.services.sequence_touch_gmail import deliver_sequence_email_touch_via_gmail


def test_company_has_global_stop_true():
    db = MagicMock()
    db.get.return_value = SimpleNamespace(global_automation_stop=True)
    assert company_has_global_stop(db, 1) is True


def test_company_has_global_stop_false_and_missing():
    db = MagicMock()
    db.get.return_value = SimpleNamespace(global_automation_stop=False)
    assert company_has_global_stop(db, 1) is False
    db.get.return_value = None
    assert company_has_global_stop(db, 1) is False
    assert company_has_global_stop(db, None) is False


def test_assert_live_email_send_blocked():
    db = MagicMock()
    db.get.return_value = SimpleNamespace(global_automation_stop=True)
    with pytest.raises(HTTPException) as exc:
        assert_live_email_send_allowed(db, company_id=9)
    assert exc.value.status_code == 409


def test_assert_live_email_send_ok():
    db = MagicMock()
    db.get.return_value = SimpleNamespace(global_automation_stop=False)
    assert_live_email_send_allowed(db, company_id=9)


def test_suppressed_prospect_cannot_receive():
    from app.services.multichannel_sequence import SEQUENCE_GROUP_ENCAJONADO
    from app.services.prospect_opt_out import OPT_OUT_OBJECTION

    prospect = SimpleNamespace(
        objection_type=OPT_OUT_OBJECTION,
        sequence_group=SEQUENCE_GROUP_ENCAJONADO,
    )
    with pytest.raises(HTTPException) as exc:
        assert_prospect_may_receive_outreach(prospect)
    assert exc.value.status_code == 403


def test_active_prospect_may_receive():
    prospect = SimpleNamespace(objection_type=None, sequence_group="follow_ups")
    assert_prospect_may_receive_outreach(prospect)


def _auto_campaign():
    return MagicMock(company_id=1, seller_id=6, outreach_email_mode="auto_send")


def _real_prospect():
    return MagicMock(
        id=10,
        email="fernandezjoaquinjose@gmail.com",
        gmail_thread_id=None,
        owner_user_id=6,
    )


@patch("app.services.sequence_touch_gmail.om.is_real_mode", return_value=True)
def test_deliver_auto_send_honors_global_stop(_real, monkeypatch):
    monkeypatch.setenv("NEXUS_AUTO_SEND_ENABLED", "1")
    db = MagicMock()
    db.get.return_value = SimpleNamespace(global_automation_stop=True)
    with pytest.raises(HTTPException) as exc:
        deliver_sequence_email_touch_via_gmail(
            db,
            user=MagicMock(id=6),
            campaign=_auto_campaign(),
            prospect=_real_prospect(),
            day=1,
            subject="Hola",
            body="Cuerpo",
        )
    assert exc.value.status_code == 409
    db.add.assert_not_called()


@patch("app.services.daily_send_limits.can_send", return_value=True)
@patch("app.services.daily_send_limits.email_address_bounced", return_value=False)
@patch("app.services.sequence_touch_gmail.send_email_for_user")
@patch("app.services.sequence_touch_gmail.get_valid_gmail_connection")
@patch("app.services.sequence_touch_gmail.om.is_real_mode", return_value=True)
def test_deliver_auto_send_without_gmail_id_is_not_sent(
    _real, mock_conn, mock_send, _bounced, _can, monkeypatch
):
    monkeypatch.setenv("NEXUS_AUTO_SEND_ENABLED", "1")
    mock_conn.return_value = ("token", MagicMock(external_email="sdr@test.com"))
    mock_send.return_value = {
        "gmail_message_id": "",
        "message_id": "",
        "thread_id": "th-1",
        "gmail_web_link": "https://mail.google.com",
    }
    db = MagicMock()
    db.get.return_value = SimpleNamespace(global_automation_stop=False)

    with pytest.raises(HTTPException) as exc:
        deliver_sequence_email_touch_via_gmail(
            db,
            user=MagicMock(id=6),
            campaign=_auto_campaign(),
            prospect=_real_prospect(),
            day=1,
            subject="Hola",
            body="Cuerpo",
        )
    assert exc.value.status_code == 503
    db.add.assert_not_called()


def test_kickoff_already_started_does_not_charge():
    from app.models.company import Company
    from app.models.user import User
    from app.services.manual_sequence_kickoff import kickoff_individual_sequence_for_prospect
    from tests.test_explorar import _campaign, _prospect, _session, _setup

    db = _session()
    cid, uid = _setup(db, credits=5)
    user = db.get(User, uid)
    camp = _campaign(db, cid, uid, prospect_count=1)
    p = _prospect(db, camp, name="Ana", owner_user_id=uid, sequence_started_at=datetime.now(UTC))
    db.commit()

    charged = {"n": 0}

    def _boom(*_a, **_k):
        charged["n"] += 1
        raise AssertionError("no debería descontar crédito")

    with patch(
        "app.services.manual_sequence_kickoff.consume_sequence_individual_credit",
        side_effect=_boom,
    ):
        out = kickoff_individual_sequence_for_prospect(
            db, actor=user, campaign=camp, prospect=p, wait_for_enrich=False
        )

    assert out["already_started"] is True
    assert out["credit_consumed"] == 0
    assert charged["n"] == 0
    company = db.get(Company, cid)
    assert company is not None


def test_execute_blocks_opted_out_even_if_unpaused():
    from app.models.user import User
    from app.services.multichannel_sequence import SEQUENCE_GROUP_ENCAJONADO
    from app.services.prospect_opt_out import OPT_OUT_OBJECTION
    from app.services.prospect_sequence import execute_sequence_touch
    from tests.test_explorar import _campaign, _prospect, _session, _setup

    db = _session()
    cid, uid = _setup(db)
    user = db.get(User, uid)
    camp = _campaign(db, cid, uid, prospect_count=1)
    p = _prospect(
        db,
        camp,
        name="Baja",
        email="baja@acme.com",
        owner_user_id=uid,
        sequence_started_at=datetime.now(UTC),
        sequence_paused=False,
        objection_type=OPT_OUT_OBJECTION,
        sequence_group=SEQUENCE_GROUP_ENCAJONADO,
    )
    db.commit()

    with pytest.raises(HTTPException) as exc:
        execute_sequence_touch(db, user=user, prospect=p, day=1, scheduled=False)
    assert exc.value.status_code == 403


def test_scheduled_execute_honors_global_stop():
    from app.models.company import Company
    from app.models.user import User
    from app.services.prospect_sequence import execute_sequence_touch
    from tests.test_explorar import _campaign, _prospect, _session, _setup

    db = _session()
    cid, uid = _setup(db)
    company = db.get(Company, cid)
    company.global_automation_stop = True
    user = db.get(User, uid)
    camp = _campaign(db, cid, uid, prospect_count=1)
    p = _prospect(
        db,
        camp,
        name="Stop",
        email="stop@acme.com",
        owner_user_id=uid,
        sequence_started_at=datetime.now(UTC),
        sequence_paused=False,
    )
    db.commit()

    with patch(
        "app.services.prospect_sequence.is_assisted_sequence_touch_due",
        return_value=True,
    ):
        with pytest.raises(HTTPException) as exc:
            execute_sequence_touch(db, user=user, prospect=p, day=1, scheduled=True)
    assert exc.value.status_code == 409


def test_followup_gmail_skips_when_global_stop():
    from app.services.real_followup_gmail import deliver_email_via_gmail

    db = MagicMock()
    db.get.return_value = SimpleNamespace(global_automation_stop=True)
    campaign = SimpleNamespace(
        company_id=1,
        seller_id=6,
        automation_paused=False,
        outreach_email_mode="auto_send",
        calendar_link="",
        allowed_channels=None,
    )
    prospect = SimpleNamespace(id=10, email="ana@acme.com", gmail_thread_id=None, status="contacted")
    assert deliver_email_via_gmail(
        db, campaign=campaign, prospect=prospect, subject="Hola", body="Cuerpo", draft_label="fu"
    ) == "skipped"


@patch("app.services.real_followup_gmail.count_campaign_real_email_outbounds_last_hour", return_value=0)
@patch("app.services.daily_send_limits.can_send", return_value=True)
@patch("app.services.daily_send_limits.email_address_bounced", return_value=False)
@patch("app.services.real_followup_gmail.send_email_for_user")
@patch("app.services.real_followup_gmail.get_valid_gmail_connection")
def test_followup_gmail_not_sent_without_id(mock_conn, mock_send, _bounced, _can, _hourly, monkeypatch):
    from app.services import real_followup_gmail as rfg

    monkeypatch.setenv("NEXUS_AUTO_SEND_ENABLED", "1")
    monkeypatch.setattr(
        rfg,
        "_truthy_env",
        lambda name: name == "NEXUS_AUTO_SEND_ENABLED",
    )
    mock_conn.return_value = ("token", MagicMock(external_email="sdr@test.com"))
    mock_send.return_value = {"gmail_message_id": "", "thread_id": "th"}
    db = MagicMock()
    db.get.return_value = SimpleNamespace(global_automation_stop=False)
    campaign = SimpleNamespace(
        company_id=1,
        seller_id=6,
        id=3,
        automation_paused=False,
        outreach_email_mode="auto_send",
        calendar_link="",
        allowed_channels=None,
    )
    prospect = SimpleNamespace(
        id=10, email="ana@acme.com", gmail_thread_id=None, status="contacted", preferred_channel=None
    )
    with pytest.raises(RuntimeError, match="No se marca como enviado"):
        rfg.deliver_email_via_gmail(
            db, campaign=campaign, prospect=prospect, subject="Hola", body="Cuerpo", draft_label="fu"
        )
    db.add.assert_not_called()


def test_initial_outreach_skips_when_global_stop():
    from app.services.real_initial_outreach import deliver_initial_outreach_via_gmail

    db = MagicMock()
    db.get.return_value = SimpleNamespace(global_automation_stop=True)
    campaign = SimpleNamespace(automation_paused=False, company_id=1)
    prospect = SimpleNamespace(id=1, email="ana@acme.com")
    assert deliver_initial_outreach_via_gmail(db, campaign=campaign, prospect=prospect, education="") == "skipped"


def test_initial_batch_skips_when_global_stop():
    from app.services.real_initial_outreach import process_campaign_initial_outreach

    db = MagicMock()
    db.get.return_value = SimpleNamespace(global_automation_stop=True)
    campaign = SimpleNamespace(automation_paused=False, company_id=1, outreach_email_mode="auto_send")
    out = process_campaign_initial_outreach(db, campaign, education="")
    assert out["sent"] == 0
    assert out["drafts"] == 0


def test_campaigns_for_initial_outreach_honor_global_stop():
    from app.models.company import Company
    from app.models.outreach import OutreachSequence
    from app.services.automation_runner import _campaigns_for_initial_outreach
    from tests.test_explorar import _campaign, _session, _setup

    db = _session()
    cid, uid = _setup(db)
    company = db.get(Company, cid)
    company.global_automation_stop = True
    camp = _campaign(db, cid, uid, prospect_count=1)
    camp.status = "running"
    camp.automation_paused = False
    db.add(OutreachSequence(campaign_id=camp.id, is_running=True, current_step=0))
    db.commit()
    assert _campaigns_for_initial_outreach(db) == []


def test_kickoff_does_not_unpause_during_global_stop():
    from app.services.operational_safety import maybe_unpause_campaign_for_kickoff
    from tests.test_explorar import _campaign, _session, _setup
    from app.models.company import Company

    db = _session()
    cid, uid = _setup(db)
    company = db.get(Company, cid)
    company.global_automation_stop = True
    camp = _campaign(db, cid, uid, prospect_count=1)
    camp.automation_paused = True
    db.commit()
    maybe_unpause_campaign_for_kickoff(db, camp, cid)
    assert camp.automation_paused is True
    company.global_automation_stop = False
    db.commit()
    maybe_unpause_campaign_for_kickoff(db, camp, cid)
    assert camp.automation_paused is False


def test_claim_sequence_start_is_single_winner():
    from app.services.operational_safety import try_claim_sequence_start
    from tests.test_explorar import _campaign, _prospect, _session, _setup

    db = _session()
    cid, uid = _setup(db)
    camp = _campaign(db, cid, uid, prospect_count=1)
    p = _prospect(db, camp, name="Ana")
    db.commit()
    assert try_claim_sequence_start(db, p) is True
    assert p.sequence_started_at is not None
    assert try_claim_sequence_start(db, p) is False


def test_undo_keeps_sequence_if_gmail_already_confirmed():
    from app.models.outreach import OutreachMessage
    from app.models.seller_allocation import SellerCreditAllocation
    from app.services.manual_sequence_kickoff import _undo_failed_individual_start
    from tests.test_explorar import _campaign, _prospect, _session, _setup

    db = _session()
    cid, uid = _setup(db, credits=5)
    camp = _campaign(db, cid, uid, prospect_count=1)
    p = _prospect(db, camp, name="Ana")
    alloc = db.query(SellerCreditAllocation).filter_by(seller_id=uid).one()
    alloc.used_balance = 1
    p.sequence_started_at = datetime.now(UTC)
    db.add(
        OutreachMessage(
            prospect_id=p.id,
            campaign_id=camp.id,
            sender_type="system",
            message="[Gmail enviado · secuencia Día 1]\nHola",
            channel="email",
            direction="outbound",
            gmail_message_id="gm-already",
        )
    )
    db.commit()

    assert not _undo_failed_individual_start(
        db, prospect_id=p.id, company_id=cid, actor_id=uid, charged=True
    )
    db.refresh(p)
    db.refresh(alloc)
    assert p.sequence_started_at is not None
    assert alloc.used_balance == 1


@patch("app.services.daily_send_limits.can_send", return_value=True)
@patch("app.services.daily_send_limits.email_address_bounced", return_value=False)
@patch("app.services.sequence_touch_gmail.send_email_for_user")
@patch("app.services.sequence_touch_gmail.get_valid_gmail_connection")
@patch("app.services.sequence_touch_gmail.om.is_real_mode", return_value=True)
def test_sequence_gmail_does_not_resend_if_id_already_saved(
    _real, mock_conn, mock_send, _bounced, _can, monkeypatch
):
    from app.models.outreach import OutreachMessage
    from app.models.user import User
    from app.services.operational_safety import sequence_gmail_sent_prefix
    from app.services.sequence_touch_gmail import deliver_sequence_email_touch_via_gmail
    from tests.test_explorar import _campaign, _prospect, _session, _setup

    monkeypatch.setenv("NEXUS_AUTO_SEND_ENABLED", "1")
    db = _session()
    cid, uid = _setup(db)
    user = db.get(User, uid)
    camp = _campaign(db, cid, uid, prospect_count=1)
    camp.outreach_email_mode = "auto_send"
    p = _prospect(
        db,
        camp,
        name="Ana",
        email="fernandezjoaquinjose@gmail.com",
        owner_user_id=uid,
    )
    db.add(
        OutreachMessage(
            prospect_id=p.id,
            campaign_id=camp.id,
            sender_type="system",
            message=f"{sequence_gmail_sent_prefix(1)}\nAsunto: Hola\n\nCuerpo",
            channel="email",
            direction="outbound",
            gmail_message_id="gm-saved",
        )
    )
    db.commit()

    out = deliver_sequence_email_touch_via_gmail(
        db,
        user=user,
        campaign=camp,
        prospect=p,
        day=1,
        subject="Hola",
        body="Cuerpo",
    )
    assert out["already_sent"] is True
    assert out["gmail_message_id"] == "gm-saved"
    mock_send.assert_not_called()


@patch("app.services.daily_send_limits.can_send", return_value=True)
@patch("app.services.daily_send_limits.email_address_bounced", return_value=False)
@patch("app.services.sequence_touch_gmail.send_email_for_user")
@patch("app.services.sequence_touch_gmail.get_valid_gmail_connection")
@patch("app.services.sequence_touch_gmail.om.is_real_mode", return_value=True)
def test_sequence_gmail_day1_skips_if_initial_blast_already_sent(
    _real, mock_conn, mock_send, _bounced, _can, monkeypatch
):
    """Kickoff no re-manda Día 1 si el blast 'primer contacto automático' ya salió."""
    from app.models.outreach import OutreachMessage
    from app.models.user import User
    from app.services.sequence_touch_gmail import deliver_sequence_email_touch_via_gmail
    from tests.test_explorar import _campaign, _prospect, _session, _setup

    monkeypatch.setenv("NEXUS_AUTO_SEND_ENABLED", "1")
    db = _session()
    cid, uid = _setup(db)
    user = db.get(User, uid)
    camp = _campaign(db, cid, uid, prospect_count=1)
    camp.outreach_email_mode = "auto_send"
    p = _prospect(
        db,
        camp,
        name="Eduardo",
        email="fernandezjoaquinjose@gmail.com",
        owner_user_id=uid,
    )
    db.add(
        OutreachMessage(
            prospect_id=p.id,
            campaign_id=camp.id,
            sender_type="ai",
            message="[Gmail · primer contacto automático Nexus]\nAsunto: Hola\n\nCuerpo",
            channel="email",
            direction="outbound",
            gmail_message_id="gm-initial-blast",
        )
    )
    db.commit()

    out = deliver_sequence_email_touch_via_gmail(
        db,
        user=user,
        campaign=camp,
        prospect=p,
        day=1,
        subject="Hola otra vez",
        body="No debería salir",
    )
    assert out["already_sent"] is True
    assert out["gmail_message_id"] == "gm-initial-blast"
    mock_send.assert_not_called()


@patch("app.services.daily_send_limits.can_send", return_value=True)
@patch("app.services.daily_send_limits.email_address_bounced", return_value=False)
@patch("app.services.sequence_touch_gmail.send_email_for_user")
@patch("app.services.sequence_touch_gmail.get_valid_gmail_connection")
@patch("app.services.sequence_touch_gmail.om.is_real_mode", return_value=True)
def test_sequence_gmail_day1_still_sends_after_draft_only_log(
    _real, mock_conn, mock_send, _bounced, _can, monkeypatch
):
    """Un borrador previo no debe marcarse como 'enviado' ni saltear el auto-send."""
    from app.models.outreach import OutreachMessage
    from app.models.user import User
    from app.services.operational_safety import prospect_has_confirmed_gmail_outbound
    from app.services.sequence_touch_gmail import deliver_sequence_email_touch_via_gmail
    from tests.test_explorar import _campaign, _prospect, _session, _setup

    monkeypatch.setenv("NEXUS_AUTO_SEND_ENABLED", "1")
    mock_conn.return_value = ("token", SimpleNamespace(external_email="sdr@test.com"))
    mock_send.return_value = {
        "gmail_message_id": "gm-real",
        "thread_id": "th1",
        "gmail_web_link": "https://mail.google.com/",
    }
    db = _session()
    cid, uid = _setup(db)
    user = db.get(User, uid)
    camp = _campaign(db, cid, uid, prospect_count=1)
    camp.outreach_email_mode = "auto_send"
    p = _prospect(
        db,
        camp,
        name="Joaquin Fernandez",
        email="fernandezjoaquinjose@gmail.com",
        owner_user_id=uid,
    )
    db.add(
        OutreachMessage(
            prospect_id=p.id,
            campaign_id=camp.id,
            sender_type="system",
            message="[Borrador Gmail · secuencia Día 1]\nAsunto: Hola\n\nCuerpo",
            channel="email",
            direction="outbound",
            gmail_message_id="draft-only-id",
        )
    )
    db.commit()
    assert prospect_has_confirmed_gmail_outbound(db, p.id) is False

    out = deliver_sequence_email_touch_via_gmail(
        db,
        user=user,
        campaign=camp,
        prospect=p,
        day=1,
        subject="Hola",
        body="Cuerpo real",
    )
    assert out.get("already_sent") is not True
    assert out["sent"] is True
    mock_send.assert_called_once()


def test_initial_outreach_skips_when_sequence_already_claimed(monkeypatch):
    from app.services.real_initial_outreach import deliver_initial_outreach_via_gmail

    monkeypatch.setenv("NEXUS_REAL_MODE", "1")
    db = MagicMock()
    db.get.return_value = SimpleNamespace(global_automation_stop=False)
    campaign = SimpleNamespace(automation_paused=False, company_id=1)
    prospect = SimpleNamespace(
        id=1,
        email="ana@acme.com",
        sequence_started_at=datetime.now(UTC),
    )
    assert deliver_initial_outreach_via_gmail(db, campaign=campaign, prospect=prospect, education="") == "skipped"
