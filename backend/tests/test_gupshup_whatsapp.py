"""Gupshup: envío, estados facturables, topes y que email/LinkedIn no se tocan."""

from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.models.campaign import Campaign
from app.models.company import Company
from app.models.enums import ProspectStatus, UserRole
from app.models.outreach import OutreachMessage
from app.models.product import Product
from app.models.prospect import Prospect
from app.models.user import User
from app.models.whatsapp_dispatch import WhatsAppDispatch
from app.services.gupshup_webhook import ingest_gupshup_webhook
from app.services.sequence_touch_whatsapp import (
    deliver_sequence_whatsapp_touch,
    sequence_whatsapp_touch_uses_api,
)
from app.services.whatsapp_commercial import (
    WhatsAppCommercialError,
    account_unique_24h_limit,
    assert_can_send_whatsapp,
    packet_committed,
    save_commercial,
    unique_destinations_24h,
)
from app.services.whatsapp_destination import country_from_digits, estimated_marketing_usd


def _session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def _bundle(db, *, packet=100, dests=None, spend_cap=None, unique=None):
    company = Company(name="Co", employee_count=5, plan="starter")
    db.add(company)
    db.flush()
    save_commercial(
        company,
        packet_units=packet,
        approved_destinations=dests,
        spend_cap_usd=spend_cap,
        unique_24h_limit=unique,
    )
    product = Product(
        company_id=company.id,
        name="Nexus",
        description="d",
        value_proposition="v",
        is_active=True,
    )
    sdr = User(
        company_id=company.id,
        email="sdr@test.com",
        first_name="S",
        last_name="D",
        name="SDR",
        role=UserRole.sdr.value,
        password_hash="x",
    )
    db.add_all([product, sdr])
    db.flush()
    campaign = Campaign(
        company_id=company.id,
        seller_id=sdr.id,
        product_id=product.id,
        name="Camp",
        prospect_count=5,
        calendar_link="",
        timezone="America/Argentina/Buenos_Aires",
        available_hours="9-18",
        tone="profesional",
        estimated_meetings_min=1,
        estimated_meetings_max=2,
        estimated_cost_min=1,
        estimated_cost_max=2,
        sender_name="SDR",
        post_sequence_followup_enabled=False,
    )
    db.add(campaign)
    db.flush()
    prospect = Prospect(
        company_id=company.id,
        campaign_id=campaign.id,
        name="Ana Test",
        company_name="Acme",
        role="CEO",
        status=ProspectStatus.contacted.value,
        commercial_state="prospeccion",
        compatibility_score=0,
        interest_probability=0,
        phone="+5491128942875",
        whatsapp="+5491128942875",
    )
    db.add(prospect)
    db.flush()
    db.add(
        OutreachMessage(
            prospect_id=prospect.id,
            campaign_id=campaign.id,
            sender_type="user",
            message="email previo",
            channel="email",
            direction="outbound",
        )
    )
    db.commit()
    db.refresh(company)
    db.refresh(campaign)
    db.refresh(prospect)
    db.refresh(sdr)
    return company, campaign, prospect, sdr


def _dispatch(db, company, campaign, prospect, *, digits, gs_id, reserved=1, billed=0):
    row = WhatsAppDispatch(
        company_id=company.id,
        prospect_id=prospect.id,
        campaign_id=campaign.id,
        destination_digits=digits,
        dest_country=country_from_digits(digits),
        provider="gupshup",
        gupshup_message_id=gs_id,
        submit_status="submitted",
        last_event="submitted",
        reserved_units=reserved,
        billed_units=billed,
        estimated_cost_usd=estimated_marketing_usd(country_from_digits(digits)),
        dry_run=False,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def test_country_from_latam_and_not_brazil_default():
    assert country_from_digits("5491128942875") == "AR"
    assert country_from_digits("56912345678") == "CL"
    assert country_from_digits("5511999999999") == "BR"


def test_unique_24h_limit_is_configurable_not_hardcoded(monkeypatch):
    monkeypatch.setenv("GUPSHUP_UNIQUE_24H_LIMIT", "2000")
    assert account_unique_24h_limit() == 2000
    monkeypatch.setenv("GUPSHUP_UNIQUE_24H_LIMIT", "250")
    assert account_unique_24h_limit() == 250


def test_brazil_destination_blocked():
    db = _session()
    company, _, _, _ = _bundle(db)
    try:
        assert_can_send_whatsapp(db, company, digits="5511999999999")
        raise AssertionError("expected dest_not_approved")
    except WhatsAppCommercialError as exc:
        assert exc.code == "dest_not_approved"


def test_packet_not_assigned_blocks_live_send():
    db = _session()
    company, _, _, _ = _bundle(db, packet=0)
    try:
        assert_can_send_whatsapp(db, company, digits="5491128942875")
        raise AssertionError("expected packet_unassigned")
    except WhatsAppCommercialError as exc:
        assert exc.code == "packet_unassigned"


def test_failed_event_does_not_consume_packet():
    db = _session()
    company, campaign, prospect, _ = _bundle(db, packet=5)
    row = _dispatch(db, company, campaign, prospect, digits="5491128942875", gs_id="gs-fail-1")
    assert packet_committed(db, company.id) == 1

    ingest_gupshup_webhook(
        db,
        {
            "type": "message-event",
            "payload": {
                "id": "gs-fail-1",
                "type": "failed",
                "destination": "5491128942875",
                "payload": {"code": 1002, "reason": "Number Does Not Exist On WhatsApp"},
            },
        },
    )
    db.commit()
    db.refresh(row)
    assert row.reserved_units == 0
    assert row.billed_units == 0
    assert row.billable is False
    assert packet_committed(db, company.id) == 0


def test_billable_event_consumes_packet_once():
    db = _session()
    company, campaign, prospect, _ = _bundle(db, packet=5)
    row = _dispatch(db, company, campaign, prospect, digits="5491128942875", gs_id="gs-ok-1")
    billing = {
        "type": "billing-event",
        "payload": {
            "deductions": {"billable": True, "type": "marketing", "model": "PMP"},
            "references": {"gsId": "gs-ok-1", "id": "wamid.ABC"},
        },
    }
    first = ingest_gupshup_webhook(db, billing)
    db.commit()
    second = ingest_gupshup_webhook(db, billing)
    db.commit()
    db.refresh(row)
    assert first.get("duplicate") is not True
    assert second.get("duplicate") is True
    assert row.billed_units == 1
    assert row.reserved_units == 0
    assert row.billable is True
    assert packet_committed(db, company.id) == 1


def test_non_billable_billing_event_releases_reserve():
    db = _session()
    company, campaign, prospect, _ = _bundle(db, packet=5)
    row = _dispatch(db, company, campaign, prospect, digits="5491128942875", gs_id="gs-free-1")
    ingest_gupshup_webhook(
        db,
        {
            "type": "billing-event",
            "payload": {
                "deductions": {"billable": False, "type": "service"},
                "references": {"gsId": "gs-free-1", "id": "wamid.FREE"},
            },
        },
    )
    db.commit()
    db.refresh(row)
    assert row.billed_units == 0
    assert row.reserved_units == 0
    assert packet_committed(db, company.id) == 0


def test_unique_24h_account_cap(monkeypatch):
    monkeypatch.setenv("GUPSHUP_UNIQUE_24H_LIMIT", "1")
    db = _session()
    company, campaign, prospect, _ = _bundle(db, packet=50)
    _dispatch(db, company, campaign, prospect, digits="5491100000001", gs_id="gs-u1")
    assert unique_destinations_24h(db) == 1
    try:
        assert_can_send_whatsapp(db, company, digits="5491100000002")
        raise AssertionError("expected unique_24h_account")
    except WhatsAppCommercialError as exc:
        assert exc.code == "unique_24h_account"


def test_spend_cap_blocks_expensive_mix():
    db = _session()
    company, campaign, prospect, _ = _bundle(db, packet=50, spend_cap=0.05)
    _dispatch(db, company, campaign, prospect, digits="5491128942875", gs_id="gs-sp1")
    try:
        assert_can_send_whatsapp(db, company, digits="56912345678")
        raise AssertionError("expected spend_cap")
    except WhatsAppCommercialError as exc:
        assert exc.code == "spend_cap"
    assert commercial_config_paused(company)


def commercial_config_paused(company: Company) -> bool:
    raw = company.whatsapp_commercial or {}
    return bool(raw.get("auto_paused"))


def test_sequence_uses_gupshup_when_provider_set(monkeypatch):
    monkeypatch.setenv("WHATSAPP_PROVIDER", "gupshup")
    monkeypatch.setenv("WHATSAPP_DRY_RUN", "1")
    with patch("app.services.sequence_touch_whatsapp.om.is_real_mode", return_value=True):
        assert sequence_whatsapp_touch_uses_api(day=7, channel="whatsapp") is True
        assert sequence_whatsapp_touch_uses_api(day=1, channel="email") is False
        assert sequence_whatsapp_touch_uses_api(day=4, channel="linkedin") is False


def test_sequence_default_stays_assisted_without_provider(monkeypatch):
    monkeypatch.delenv("WHATSAPP_PROVIDER", raising=False)
    monkeypatch.delenv("WHATSAPP_USE_CLOUD_API", raising=False)
    with patch("app.services.sequence_touch_whatsapp.om.is_real_mode", return_value=True):
        with patch(
            "app.services.whatsapp_cloud_service.whatsapp_config",
            return_value={
                "use_cloud_api": False,
                "dry_run": False,
                "access_token": "",
                "phone_number_id": "",
            },
        ):
            assert sequence_whatsapp_touch_uses_api(day=7, channel="whatsapp") is False


def test_deliver_gupshup_dry_run_records_ids(monkeypatch):
    monkeypatch.setenv("WHATSAPP_PROVIDER", "gupshup")
    monkeypatch.setenv("WHATSAPP_DRY_RUN", "1")
    monkeypatch.setenv("NEXUS_REAL_MODE", "1")
    db = _session()
    company, campaign, prospect, sdr = _bundle(db, packet=10)
    with patch("app.services.sequence_touch_whatsapp.om.is_real_mode", return_value=True):
        out = deliver_sequence_whatsapp_touch(
            db,
            user=sdr,
            campaign=campaign,
            prospect=prospect,
            day=7,
            body="Hola Ana, te escribo de Nexus.",
        )
    db.commit()
    assert out["gupshup_message_id"]
    assert out["whatsapp_dry_run"] is True
    row = db.get(WhatsAppDispatch, out["dispatch_id"])
    assert row is not None
    assert row.provider == "gupshup"
    assert row.gupshup_message_id
    msg = db.get(OutreachMessage, out["message_id"])
    assert msg is not None
    assert msg.channel == "whatsapp"
    assert msg.direction == "outbound"


def test_deliver_live_gupshup_success_and_failed(monkeypatch):
    monkeypatch.setenv("WHATSAPP_PROVIDER", "gupshup")
    monkeypatch.setenv("WHATSAPP_DRY_RUN", "0")
    monkeypatch.setenv("GUPSHUP_API_KEY", "test-key")
    monkeypatch.setenv("GUPSHUP_SOURCE", "5491100000000")
    monkeypatch.setenv("GUPSHUP_TEMPLATE_ID", "tpl-1")
    db = _session()
    company, campaign, prospect, sdr = _bundle(db, packet=10)
    with patch("app.services.sequence_touch_whatsapp.om.is_real_mode", return_value=True):
        with patch(
            "app.services.gupshup_whatsapp_service.send_sequence_whatsapp_via_gupshup",
            return_value={
                "gupshup_message_id": "gs-live-1",
                "whatsapp_message_id": None,
                "dry_run": False,
                "raw": {"status": "submitted"},
            },
        ):
            out = deliver_sequence_whatsapp_touch(
                db,
                user=sdr,
                campaign=campaign,
                prospect=prospect,
                day=7,
                body="Hola Ana",
            )
    db.commit()
    assert out["gupshup_message_id"] == "gs-live-1"
    row = db.get(WhatsAppDispatch, out["dispatch_id"])
    assert row.reserved_units == 1
    assert packet_committed(db, company.id) == 1

    ingest_gupshup_webhook(
        db,
        {
            "type": "message-event",
            "payload": {
                "gsId": "gs-live-1",
                "id": "wamid.SENT1",
                "type": "sent",
                "destination": "5491128942875",
            },
        },
    )
    db.commit()
    db.refresh(row)
    assert row.last_event == "sent"
    assert row.whatsapp_message_id == "wamid.SENT1"

    ingest_gupshup_webhook(
        db,
        {
            "type": "billing-event",
            "payload": {
                "deductions": {"billable": True, "type": "marketing"},
                "references": {"gsId": "gs-live-1", "id": "wamid.SENT1"},
            },
        },
    )
    db.commit()
    db.refresh(row)
    assert row.billed_units == 1
    assert packet_committed(db, company.id) == 1


def test_packet_exhausted_pauses():
    db = _session()
    company, campaign, prospect, _ = _bundle(db, packet=1)
    _dispatch(db, company, campaign, prospect, digits="5491128942875", gs_id="gs-full")
    try:
        assert_can_send_whatsapp(db, company, digits="56912345678")
        raise AssertionError("expected packet_exhausted")
    except WhatsAppCommercialError as exc:
        assert exc.code == "packet_exhausted"


def test_email_and_linkedin_limits_unaffected_by_wa_pause():
    from app.services.daily_send_limits import KIND_EMAIL, KIND_LINKEDIN_DM, remaining

    db = _session()
    company, campaign, _, sdr = _bundle(db, packet=1, spend_cap=0.001)
    save_commercial(company, auto_paused=True, paused_reason="tope")
    db.commit()
    assert remaining(db, sdr.id, KIND_EMAIL) > 0
    assert remaining(db, sdr.id, KIND_LINKEDIN_DM) > 0
    assert campaign.seller_id == sdr.id
