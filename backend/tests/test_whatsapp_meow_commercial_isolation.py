"""Aislamiento comercial Meow: grupos, personales, históricos, autorizados."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.models.campaign import Campaign
from app.models.company import Company
from app.models.enums import CampaignStatus, ProspectStatus, UserRole
from app.models.outreach import OutreachMessage
from app.models.product import Product
from app.models.prospect import Prospect
from app.models.user import User
from app.models.whatsapp_meow import WhatsappMeowMessage
from app.routes.whatsapp_meow_internal import process_meow_inbound_event
from app.schemas.whatsapp_meow import WhatsappMeowInboundEvent
from app.services import whatsapp_meow_service as svc
from app.services.whatsapp_commercial import save_commercial
from app.services.whatsapp_meow_authorization import authorize_meow_inbound_commercial
from app.services.whatsapp_meow_commercial_isolation import (
    gate_meow_inbound_commercial,
    is_pre_connection_historical_sync,
    is_pre_outbound_whatsapp_history,
    peer_blocks_commercial,
)
from app.services.whatsapp_meow_inbound_bridge import process_meow_inbound_after_store
from app.services.whatsapp_meow_simulate import reset_local_simulate_engine_for_tests
from app.services.multichannel_sequence import SEQUENCE_GROUP_ENCAJONADO

NOW = datetime(2026, 11, 1, 12, 0, tzinfo=UTC)
PHONE = "+5491128942875"
PEER = "5491128942875@s.whatsapp.net"
GROUP_PEER = "120363042588012345@g.us"


@pytest.fixture(autouse=True)
def _simulate_env(monkeypatch):
    monkeypatch.delenv("NEXUS_WHATSAPP_MEOW_URL", raising=False)
    monkeypatch.setenv("NEXUS_WHATSAPP_SIMULATE", "1")
    monkeypatch.setenv("NEXUS_WHATSAPP_INTERNAL_TOKEN", "test-internal-token")
    reset_local_simulate_engine_for_tests()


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
    product = Product(company_id=company.id, name="P", description="d", is_active=True)
    session.add_all([user, product])
    session.flush()
    campaign = Campaign(
        company_id=company.id,
        seller_id=user.id,
        product_id=product.id,
        name="Camp",
        prospect_count=5,
        calendar_link="https://cal.test",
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
    yield session, company, user, campaign
    session.close()


def _prospect(db, campaign, *, phone=PHONE, sequence_started=True, opt_out=False):
    p = Prospect(
        company_id=campaign.company_id,
        campaign_id=campaign.id,
        name="Ana",
        company_name="Acme",
        compatibility_score=80,
        interest_probability=50,
        status=ProspectStatus.contacted.value,
        whatsapp=phone,
        sequence_started_at=NOW - timedelta(days=5) if sequence_started else None,
        objection_type="opt_out" if opt_out else None,
        sequence_group=SEQUENCE_GROUP_ENCAJONADO if opt_out else None,
    )
    db.add(p)
    db.flush()
    if sequence_started:
        db.add(
            OutreachMessage(
                prospect_id=p.id,
                campaign_id=campaign.id,
                sender_type="user",
                message="mail previo",
                channel="email",
                direction="outbound",
                created_at=NOW - timedelta(days=6),
            )
        )
        db.flush()
    return p


def _connected_session(db, company, user):
    row = svc.create_pairing_session(db, company_id=company.id, user_id=user.id)
    svc.simulate_pair_for_tests(db, row)
    return row


def test_authorized_individual_processed_via_internal_handler(db):
    session, company, user, campaign = db
    row = _connected_session(session, company, user)
    _prospect(session, campaign)
    session.commit()
    payload = WhatsappMeowInboundEvent(
        session_id=row.session_uuid,
        company_id=company.id,
        user_id=user.id,
        **{"from": PEER},
        body="sí, contame",
        whatsapp_msg_id="iso-auth-1",
    )
    out = process_meow_inbound_event(payload, session)
    session.commit()
    assert out is not None
    assert out.status == "received"
    n = session.scalar(select(func.count(WhatsappMeowMessage.id)))
    assert int(n or 0) == 1


def test_group_message_excluded(db):
    session, company, user, campaign = db
    row = _connected_session(session, company, user)
    _prospect(session, campaign)
    session.commit()
    auth = authorize_meow_inbound_commercial(
        session, session_row=row, from_peer=GROUP_PEER, body="mensaje familiar"
    )
    assert not auth.allowed
    assert auth.reason == "group_chat"
    payload = WhatsappMeowInboundEvent(
        session_id=row.session_uuid,
        company_id=company.id,
        user_id=user.id,
        **{"from": GROUP_PEER},
        body="mensaje familiar",
        whatsapp_msg_id="iso-grp-1",
    )
    out = process_meow_inbound_event(payload, session)
    session.commit()
    assert out is None
    assert session.scalar(select(func.count(WhatsappMeowMessage.id))) == 0


def test_group_with_prospect_participant_still_excluded(db):
    session, company, user, campaign = db
    row = _connected_session(session, company, user)
    _prospect(session, campaign)
    session.commit()
    assert peer_blocks_commercial(GROUP_PEER) == "group_chat"
    gate = gate_meow_inbound_commercial(
        session,
        session_row=row,
        from_peer=GROUP_PEER,
        body="hola equipo",
    )
    assert not gate.accept
    assert gate.reason == "group_chat"


def test_personal_contact_excluded(db):
    session, company, user, _ = db
    row = _connected_session(session, company, user)
    session.commit()
    gate = gate_meow_inbound_commercial(
        session,
        session_row=row,
        from_peer=PEER,
        body="hola mamá",
    )
    assert not gate.accept
    assert gate.reason == "unknown_contact"


def test_unknown_number_excluded(db):
    session, company, user, _ = db
    row = _connected_session(session, company, user)
    session.commit()
    unknown = "5491199998888@s.whatsapp.net"
    gate = gate_meow_inbound_commercial(
        session,
        session_row=row,
        from_peer=unknown,
        body="quién sos",
    )
    assert not gate.accept
    assert gate.reason == "unknown_contact"


def test_prospect_without_active_sequence_excluded(db):
    session, company, user, campaign = db
    row = _connected_session(session, company, user)
    _prospect(session, campaign, sequence_started=False)
    session.commit()
    gate = gate_meow_inbound_commercial(
        session,
        session_row=row,
        from_peer=PEER,
        body="hola",
    )
    assert not gate.accept
    assert gate.reason == "no_active_sequence"


def test_opt_out_excluded(db):
    session, company, user, campaign = db
    row = _connected_session(session, company, user)
    _prospect(session, campaign, opt_out=True)
    session.commit()
    gate = gate_meow_inbound_commercial(
        session,
        session_row=row,
        from_peer=PEER,
        body="hola",
    )
    assert not gate.accept
    assert gate.reason == "opt_out"


def test_authorized_individual_can_invoke_auto_reply_path(db, monkeypatch):
    monkeypatch.setenv("NEXUS_INBOUND_AUTO_REPLY", "1")
    session, company, user, campaign = db
    row = _connected_session(session, company, user)
    prospect = _prospect(session, campaign)
    session.commit()
    payload = WhatsappMeowInboundEvent(
        session_id=row.session_uuid,
        company_id=company.id,
        user_id=user.id,
        **{"from": PEER},
        body="sí",
        whatsapp_msg_id="iso-ai-1",
    )
    meow = svc.record_inbound_message(
        session,
        session_uuid=row.session_uuid,
        company_id=company.id,
        user_id=user.id,
        peer=PEER,
        body=payload.body,
        whatsapp_msg_id=payload.whatsapp_msg_id,
    )
    with patch(
        "app.services.whatsapp_meow_inbound_bridge._maybe_auto_reply_meow_inbound",
        return_value="draft",
    ) as auto_reply:
        ok = process_meow_inbound_after_store(
            session, payload=payload, session_row=row, meow_row=meow
        )
    assert ok
    auto_reply.assert_called_once()
    assert prospect.id is not None


def test_duplicate_callback_deduped(db):
    session, company, user, campaign = db
    row = _connected_session(session, company, user)
    _prospect(session, campaign)
    session.commit()
    payload = WhatsappMeowInboundEvent(
        session_id=row.session_uuid,
        company_id=company.id,
        user_id=user.id,
        **{"from": PEER},
        body="dup",
        whatsapp_msg_id="iso-dup-1",
    )
    first = process_meow_inbound_event(payload, session)
    second = process_meow_inbound_event(payload, session)
    session.commit()
    assert first is not None
    assert second is None
    assert session.scalar(select(func.count(WhatsappMeowMessage.id))) == 1


def test_historical_sync_helper_still_detects_old_stamps(db):
    """Helper de historial sigue existiendo; el webhook live ya no lo usa como hard-drop."""
    session, company, user, campaign = db
    row = _connected_session(session, company, user)
    _prospect(session, campaign)
    session.commit()
    old_ts = (NOW - timedelta(days=30)).isoformat()
    assert is_pre_connection_historical_sync(
        row, inbound_timestamp=old_ts, received_at=NOW
    )
    # Gate live: acepta igual (stamps WA no confiables).
    gate = gate_meow_inbound_commercial(
        session,
        session_row=row,
        from_peer=PEER,
        body="mensaje viejo",
        inbound_timestamp=old_ts,
        received_at=NOW,
    )
    assert gate.accept


def test_pre_outbound_helper_does_not_block_live_gate(db):
    """pre_outbound helper puede marcar historial; el gate live no bloquea por stamp."""
    session, company, user, campaign = db
    row = _connected_session(session, company, user)
    row.connected_at = NOW - timedelta(hours=1)
    prospect = _prospect(session, campaign)
    first_wa = NOW + timedelta(hours=2)
    session.add(
        OutreachMessage(
            prospect_id=prospect.id,
            campaign_id=campaign.id,
            sender_type="ai",
            message="Hola por WA",
            channel="whatsapp",
            direction="outbound",
            created_at=first_wa,
        )
    )
    session.commit()
    between = (NOW + timedelta(minutes=30)).isoformat()
    recv = first_wa + timedelta(days=2)
    assert is_pre_outbound_whatsapp_history(
        session,
        prospect_id=prospect.id,
        inbound_timestamp=between,
        received_at=recv,
    )
    gate = gate_meow_inbound_commercial(
        session,
        session_row=row,
        from_peer=PEER,
        body="mensaje de antes",
        inbound_timestamp=between,
        received_at=recv,
    )
    assert gate.accept
    assert gate.reason == "ok"


def test_live_local_utc_skew_not_treated_as_historical(db):
    """Stamp = hora local ART etiquetada Z (cae 'antes' de connected_at) pero webhook vivo."""
    session, company, user, campaign = db
    row = _connected_session(session, company, user)
    # Conectado 23:45 UTC; inbound vivo ~00:18 ART (=03:18 UTC) mal mandado como 21:18Z.
    row.connected_at = datetime(2026, 11, 13, 23, 45, 52, tzinfo=UTC)
    prospect = _prospect(session, campaign)
    session.add(
        OutreachMessage(
            prospect_id=prospect.id,
            campaign_id=campaign.id,
            sender_type="ai",
            message="Hola por WA",
            channel="whatsapp",
            direction="outbound",
            created_at=datetime(2026, 11, 14, 0, 17, 32, tzinfo=UTC),
        )
    )
    session.commit()
    skewed = "2026-11-13T21:18:40Z"
    recv = datetime(2026, 11, 14, 0, 18, 40, tzinfo=UTC)
    assert not is_pre_connection_historical_sync(
        row, inbound_timestamp=skewed, received_at=recv
    )
    assert not is_pre_outbound_whatsapp_history(
        session,
        prospect_id=prospect.id,
        inbound_timestamp=skewed,
        received_at=recv,
    )
    gate = gate_meow_inbound_commercial(
        session,
        session_row=row,
        from_peer=PEER,
        body="respuesta viva con skew",
        inbound_timestamp=skewed,
        received_at=recv,
    )
    assert gate.accept
    assert gate.reason == "ok"


def test_live_skew_still_ok_with_wide_art_offset(db):
    """Sesgo ~3h ART + demora outbox: stamp 'ayer' local vs recv nocturno."""
    session, company, user, campaign = db
    row = _connected_session(session, company, user)
    row.connected_at = datetime(2026, 11, 13, 23, 45, 52, tzinfo=UTC)
    _prospect(session, campaign)
    session.commit()
    skewed = "2026-11-13T22:02:25Z"
    recv = datetime(2026, 11, 14, 1, 2, 25, tzinfo=UTC)
    assert not is_pre_connection_historical_sync(
        row, inbound_timestamp=skewed, received_at=recv
    )


def test_bridge_never_runs_for_group_even_if_row_exists(db):
    session, company, user, campaign = db
    row = _connected_session(session, company, user)
    _prospect(session, campaign)
    session.commit()
    payload = WhatsappMeowInboundEvent(
        session_id=row.session_uuid,
        company_id=company.id,
        user_id=user.id,
        **{"from": GROUP_PEER},
        body="grupo",
        whatsapp_msg_id="iso-bridge-grp",
    )
    meow_row = WhatsappMeowMessage(
        session_uuid=row.session_uuid,
        company_id=company.id,
        user_id=user.id,
        direction="in",
        peer=GROUP_PEER,
        body="grupo",
        status="received",
        whatsapp_msg_id="legacy-grp",
    )
    session.add(meow_row)
    session.flush()
    with patch(
        "app.services.whatsapp_meow_inbound_bridge.process_whatsapp_inbound_for_prospect",
    ) as proc, patch(
        "app.services.whatsapp_meow_inbound_bridge._maybe_auto_reply_meow_inbound",
    ) as ar:
        ok = process_meow_inbound_after_store(
            session, payload=payload, session_row=row, meow_row=meow_row
        )
    assert ok is False
    proc.assert_not_called()
    ar.assert_not_called()
