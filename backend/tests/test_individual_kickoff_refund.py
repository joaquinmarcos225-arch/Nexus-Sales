"""Secuencia individual que no pudo mandar nada: vuelve a 'sin arrancar' y devuelve el crédito."""

from datetime import UTC, datetime
from unittest.mock import patch

from app.models.seller_allocation import SellerCreditAllocation
from app.services.manual_sequence_kickoff import INDIVIDUAL_CAMPAIGN_NAME, _undo_failed_individual_start


def test_kickoff_whatsapp_native_sent_keeps_credit(db=None):
    """Meow/API devuelve whatsapp_sent (no whatsapp_assisted): no devolver crédito."""
    from app.models.user import User
    from app.services.manual_sequence_kickoff import kickoff_individual_sequence_for_prospect
    from tests.test_explorar import _campaign, _prospect, _session, _setup, _used

    db = _session()
    cid, uid = _setup(db, credits=5)
    user = db.get(User, uid)
    camp = _campaign(db, cid, uid, prospect_count=1)
    camp.name = INDIVIDUAL_CAMPAIGN_NAME
    camp.sequence_plan = {
        "mode": "fixed",
        "steps": [{"day": 1, "channel": "whatsapp"}],
    }
    camp.allowed_channels = ["whatsapp"]
    p = _prospect(
        db,
        camp,
        name="Ana",
        owner_user_id=uid,
        phone="5491100000000",
        whatsapp="5491100000000",
        channel_enrich_status="skipped",
    )
    db.commit()
    before = _used(db, cid, uid)

    touch = {
        "prospect_id": p.id,
        "day": 1,
        "channel": "whatsapp",
        "whatsapp_sent": True,
        "whatsapp_assisted": False,
        "gmail_sent": False,
        "message": "Día 1 enviado por WhatsApp real",
    }

    with patch(
        "app.services.manual_sequence_kickoff.seq.execute_sequence_touch",
        return_value=touch,
    ), patch(
        "app.services.manual_sequence_kickoff.seq.start_prospect_sequence",
    ), patch(
        "app.services.operational_safety.try_claim_sequence_start",
        return_value=True,
    ), patch(
        "app.services.manual_sequence_kickoff.is_touch_calendar_due",
        return_value=True,
    ), patch(
        "app.services.manual_sequence_kickoff._undo_failed_individual_start",
    ) as undo_mock:
        out = kickoff_individual_sequence_for_prospect(
            db, actor=user, campaign=camp, prospect=p, wait_for_enrich=False
        )
        db.commit()

    assert out["credit_consumed"] == 1
    assert out["first_delivered_day"] == 1
    assert out["whatsapp_sent"] is True
    undo_mock.assert_not_called()
    assert _used(db, cid, uid) == before + 1


def test_failed_start_resets_sequence_and_refunds():
    from tests.test_explorar import _campaign, _prospect, _session, _setup

    db = _session()
    cid, uid = _setup(db, credits=5)
    camp = _campaign(db, cid, uid, prospect_count=1)
    p = _prospect(db, camp, name="Ana")
    alloc = db.query(SellerCreditAllocation).filter_by(seller_id=uid).one()
    alloc.used_balance = 1
    p.sequence_started_at = datetime.now(UTC)
    p.sequence_touch_log = '{"1": {"status": "omitido"}}'
    db.commit()

    assert _undo_failed_individual_start(db, prospect_id=p.id, company_id=cid, actor_id=uid, charged=True)

    db.refresh(p)
    db.refresh(alloc)
    assert p.sequence_started_at is None
    assert p.sequence_touch_log is None
    assert alloc.used_balance == 0


def test_undo_keeps_credit_if_whatsapp_already_sent():
    """Outbound previo: no devolver crédito, pero sí liberar started_at para reintentar."""
    from app.models.outreach import OutreachMessage
    from tests.test_explorar import _campaign, _prospect, _session, _setup

    db = _session()
    cid, uid = _setup(db, credits=5)
    camp = _campaign(db, cid, uid, prospect_count=1)
    p = _prospect(db, camp, name="Mia")
    alloc = db.query(SellerCreditAllocation).filter_by(seller_id=uid).one()
    alloc.used_balance = 1
    p.sequence_started_at = datetime.now(UTC)
    p.sequence_touch_log = '{"1": {"status": "omitido", "skip_reason": "whatsapp_sin_dato"}}'
    db.add(
        OutreachMessage(
            prospect_id=p.id,
            campaign_id=camp.id,
            sender_type="user",
            message="[WhatsApp · secuencia · enviado al dispositivo — entrega no confirmada por Meta]\nHola",
            channel="whatsapp",
            direction="outbound",
            whatsapp_message_id="wamid-keep-credit",
        )
    )
    db.commit()

    assert not _undo_failed_individual_start(
        db, prospect_id=p.id, company_id=cid, actor_id=uid, charged=True
    )
    db.refresh(p)
    db.refresh(alloc)
    assert p.sequence_started_at is None
    assert alloc.used_balance == 1


def test_undo_skips_when_touch_already_delivered():
    from tests.test_explorar import _campaign, _prospect, _session, _setup

    db = _session()
    cid, uid = _setup(db, credits=5)
    camp = _campaign(db, cid, uid, prospect_count=1)
    p = _prospect(db, camp, name="Mia")
    alloc = db.query(SellerCreditAllocation).filter_by(seller_id=uid).one()
    alloc.used_balance = 1
    started = datetime.now(UTC)
    p.sequence_started_at = started
    p.sequence_touch_log = '{"1": {"status": "enviado", "channel": "whatsapp"}}'
    db.commit()

    assert not _undo_failed_individual_start(
        db, prospect_id=p.id, company_id=cid, actor_id=uid, charged=True
    )
    db.refresh(p)
    db.refresh(alloc)
    assert p.sequence_started_at is not None
    assert alloc.used_balance == 1


def test_individual_kickoff_skips_empty_channels_and_sends_whatsapp_now():
    """Sin LinkedIn/email: no se queda 'en calendario'; manda WhatsApp ya."""
    from app.models.user import User
    from app.services.manual_sequence_kickoff import kickoff_individual_sequence_for_prospect
    from tests.test_explorar import _campaign, _prospect, _session, _setup

    db = _session()
    cid, uid = _setup(db, credits=5)
    user = db.get(User, uid)
    camp = _campaign(db, cid, uid, prospect_count=1)
    camp.name = INDIVIDUAL_CAMPAIGN_NAME
    camp.sequence_plan = {
        "template_id": "nexus_3_li_email_wa",
        "mode": "fixed",
        "steps": [
            {"day": 1, "channel": "linkedin"},
            {"day": 4, "channel": "email"},
            {"day": 7, "channel": "linkedin"},
            {"day": 10, "channel": "whatsapp"},
        ],
    }
    camp.allowed_channels = ["linkedin", "email", "whatsapp"]
    p = _prospect(
        db,
        camp,
        name="Odille",
        owner_user_id=uid,
        phone="5491158071674",
        whatsapp="5491158071674",
        email=None,
        linkedin_url=None,
        channel_enrich_status="skipped",
    )
    db.commit()

    executed: list[int] = []

    def _fake_execute(db, *, user, prospect, day, scheduled=False, channel_override=None):
        executed.append(int(day))
        return {
            "prospect_id": prospect.id,
            "day": day,
            "channel": channel_override or "whatsapp",
            "whatsapp_sent": True,
            "gmail_sent": False,
            "linkedin_assisted": False,
            "message": "Día 10 enviado por WhatsApp",
        }

    with patch(
        "app.services.manual_sequence_kickoff.seq.execute_sequence_touch",
        side_effect=_fake_execute,
    ), patch(
        "app.services.manual_sequence_kickoff.seq.start_prospect_sequence",
    ), patch(
        "app.services.operational_safety.try_claim_sequence_start",
        return_value=True,
    ), patch(
        "app.services.manual_sequence_kickoff.is_touch_calendar_due",
        return_value=False,
    ):
        out = kickoff_individual_sequence_for_prospect(
            db, actor=user, campaign=camp, prospect=p, wait_for_enrich=False
        )
        db.commit()

    assert executed == [10]
    assert out["whatsapp_sent"] is True
    assert out["first_delivered_day"] == 10
    assert out.get("waiting_calendar") is False


def test_individual_kickoff_resumes_if_started_but_nothing_sent():
    from app.models.user import User
    from app.services.manual_sequence_kickoff import kickoff_individual_sequence_for_prospect
    from tests.test_explorar import _campaign, _prospect, _session, _setup

    db = _session()
    cid, uid = _setup(db, credits=5)
    user = db.get(User, uid)
    camp = _campaign(db, cid, uid, prospect_count=1)
    camp.name = INDIVIDUAL_CAMPAIGN_NAME
    camp.sequence_plan = {
        "mode": "fixed",
        "steps": [
            {"day": 1, "channel": "linkedin"},
            {"day": 10, "channel": "whatsapp"},
        ],
    }
    camp.allowed_channels = ["linkedin", "whatsapp"]
    p = _prospect(
        db,
        camp,
        name="Odille",
        owner_user_id=uid,
        phone="5491158071674",
        whatsapp="5491158071674",
        email=None,
        linkedin_url=None,
        channel_enrich_status="skipped",
    )
    p.sequence_started_at = datetime.now(UTC)
    p.sequence_touch_log = (
        '{"1": {"status": "omitido", "skip_reason": "linkedin_sin_dato", "channel": "linkedin"},'
        ' "10": {"status": "pendiente"}}'
    )
    db.commit()
    before = db.query(SellerCreditAllocation).filter_by(seller_id=uid).one().used_balance

    with patch(
        "app.services.manual_sequence_kickoff.seq.execute_sequence_touch",
        return_value={
            "day": 10,
            "channel": "whatsapp",
            "whatsapp_sent": True,
            "gmail_sent": False,
            "linkedin_assisted": False,
        },
    ), patch(
        "app.services.manual_sequence_kickoff.seq.start_prospect_sequence",
    ), patch(
        "app.services.manual_sequence_kickoff.is_touch_calendar_due",
        return_value=False,
    ):
        out = kickoff_individual_sequence_for_prospect(
            db, actor=user, campaign=camp, prospect=p, wait_for_enrich=False
        )
        db.commit()

    after = db.query(SellerCreditAllocation).filter_by(seller_id=uid).one().used_balance
    assert out["whatsapp_sent"] is True
    assert out["credit_consumed"] == 0
    assert after == before


def test_individual_kickoff_whatsapp_despite_stale_allowed_channels():
    """Contenedor viejo (LI+email) + plan WA + teléfono: arranca WhatsApp, no 'ningún toque'."""
    from app.models.user import User
    from app.services.campaign_sequence_channels import effective_channel_for_day
    from app.services.manual_sequence_kickoff import (
        ensure_individual_allowed_channels,
        kickoff_individual_sequence_for_prospect,
    )
    from tests.test_explorar import _campaign, _prospect, _session, _setup

    db = _session()
    cid, uid = _setup(db, credits=5)
    user = db.get(User, uid)
    camp = _campaign(db, cid, uid, prospect_count=1)
    camp.name = INDIVIDUAL_CAMPAIGN_NAME
    camp.sequence_plan = {"mode": "fixed", "steps": [{"day": 1, "channel": "whatsapp"}]}
    camp.allowed_channels = ["linkedin", "email"]
    ensure_individual_allowed_channels(camp, camp.sequence_plan)
    assert "whatsapp" in (camp.allowed_channels or [])
    assert effective_channel_for_day(camp, 1) == "whatsapp"
    p = _prospect(
        db,
        camp,
        name="Odille",
        owner_user_id=uid,
        phone="5491158071674",
        whatsapp="5491158071674",
        email=None,
        linkedin_url=None,
        channel_enrich_status="skipped",
    )
    db.commit()
    executed: list[tuple[int, str | None]] = []

    def _fake_execute(db, *, user, prospect, day, scheduled=False, channel_override=None):
        executed.append((int(day), channel_override))
        return {
            "prospect_id": prospect.id,
            "day": day,
            "channel": "whatsapp",
            "whatsapp_sent": True,
            "gmail_sent": False,
            "linkedin_assisted": False,
        }

    with patch(
        "app.services.manual_sequence_kickoff.seq.execute_sequence_touch",
        side_effect=_fake_execute,
    ), patch(
        "app.services.manual_sequence_kickoff.seq.start_prospect_sequence",
    ), patch(
        "app.services.operational_safety.try_claim_sequence_start",
        return_value=True,
    ), patch(
        "app.services.manual_sequence_kickoff.is_touch_calendar_due",
        return_value=True,
    ):
        out = kickoff_individual_sequence_for_prospect(
            db, actor=user, campaign=camp, prospect=p, wait_for_enrich=False
        )
        db.commit()

    assert executed
    assert executed[0][0] == 1
    assert out["whatsapp_sent"] is True
    assert out["credit_consumed"] == 1


def test_individual_kickoff_wa_only_without_phone_resets_and_does_not_try_email():
    """Plan solo WA + sin número: error claro, sin compose de email, started_at limpio."""
    from fastapi import HTTPException
    from app.models.user import User
    from app.services.manual_sequence_kickoff import kickoff_individual_sequence_for_prospect
    from tests.test_explorar import _campaign, _prospect, _session, _setup

    db = _session()
    cid, uid = _setup(db, credits=5)
    user = db.get(User, uid)
    camp = _campaign(db, cid, uid, prospect_count=1)
    camp.name = INDIVIDUAL_CAMPAIGN_NAME
    camp.sequence_plan = {"mode": "fixed", "steps": [{"day": 1, "channel": "whatsapp"}]}
    camp.allowed_channels = ["whatsapp"]
    p = _prospect(
        db,
        camp,
        name="Mia",
        owner_user_id=uid,
        phone=None,
        whatsapp=None,
        email="mia@example.com",
        linkedin_url=None,
        channel_enrich_status="skipped",
    )
    db.commit()
    executed: list[str | None] = []

    def _fake_execute(db, *, user, prospect, day, scheduled=False, channel_override=None):
        executed.append(channel_override or "whatsapp")
        raise AssertionError("no debería ejecutar toque sin número WA")

    with patch(
        "app.services.manual_sequence_kickoff.seq.execute_sequence_touch",
        side_effect=_fake_execute,
    ), patch(
        "app.services.manual_sequence_kickoff.seq.start_prospect_sequence",
    ), patch(
        "app.services.operational_safety.try_claim_sequence_start",
        return_value=True,
    ), patch(
        "app.services.manual_sequence_kickoff.is_touch_calendar_due",
        return_value=True,
    ):
        try:
            kickoff_individual_sequence_for_prospect(
                db, actor=user, campaign=camp, prospect=p, wait_for_enrich=False
            )
            assert False, "debía fallar"
        except HTTPException as exc:
            detail = str(exc.detail).lower()
            assert "whatsapp" in detail or "número" in detail or "numero" in detail
            assert "asunto" not in detail

    db.refresh(p)
    assert p.sequence_started_at is None
    assert executed == []


def test_individual_kickoff_falls_back_to_whatsapp_if_plan_is_linkedin_only():
    from app.models.user import User
    from app.services.manual_sequence_kickoff import kickoff_individual_sequence_for_prospect
    from tests.test_explorar import _campaign, _prospect, _session, _setup

    db = _session()
    cid, uid = _setup(db, credits=5)
    user = db.get(User, uid)
    camp = _campaign(db, cid, uid, prospect_count=1)
    camp.name = INDIVIDUAL_CAMPAIGN_NAME
    camp.sequence_plan = {"mode": "fixed", "steps": [{"day": 1, "channel": "linkedin"}]}
    camp.allowed_channels = ["linkedin"]
    p = _prospect(
        db,
        camp,
        name="Odille",
        owner_user_id=uid,
        phone="5491158071674",
        whatsapp="5491158071674",
        email=None,
        linkedin_url=None,
        channel_enrich_status="skipped",
    )
    db.commit()
    overrides: list[str | None] = []

    def _fake_execute(db, *, user, prospect, day, scheduled=False, channel_override=None):
        overrides.append(channel_override)
        return {
            "prospect_id": prospect.id,
            "day": day,
            "channel": channel_override or "linkedin",
            "whatsapp_sent": channel_override == "whatsapp",
            "gmail_sent": False,
            "linkedin_assisted": False,
        }

    with patch(
        "app.services.manual_sequence_kickoff.seq.execute_sequence_touch",
        side_effect=_fake_execute,
    ), patch(
        "app.services.manual_sequence_kickoff.seq.start_prospect_sequence",
    ), patch(
        "app.services.operational_safety.try_claim_sequence_start",
        return_value=True,
    ), patch(
        "app.services.manual_sequence_kickoff.is_touch_calendar_due",
        return_value=True,
    ):
        out = kickoff_individual_sequence_for_prospect(
            db, actor=user, campaign=camp, prospect=p, wait_for_enrich=False
        )
        db.commit()

    assert "whatsapp" in overrides
    assert out["whatsapp_sent"] is True


def test_failed_start_in_normal_campaign_does_not_refund():
    from tests.test_explorar import _campaign, _prospect, _session, _setup

    db = _session()
    cid, uid = _setup(db, credits=5)
    camp = _campaign(db, cid, uid, prospect_count=1)
    p = _prospect(db, camp, name="Leo")
    alloc = db.query(SellerCreditAllocation).filter_by(seller_id=uid).one()
    alloc.used_balance = 1
    db.commit()

    assert not _undo_failed_individual_start(db, prospect_id=p.id, company_id=cid, actor_id=uid, charged=False)
    db.refresh(alloc)
    assert alloc.used_balance == 1
