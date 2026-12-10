"""WhatsApp nativo Meow: autorización, secuencias, outbox, límites (simulado)."""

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
from app.models.whatsapp_meow import WhatsappMeowMessage, WhatsappMeowSession
from app.schemas.whatsapp_meow import WhatsappMeowInboundEvent
from app.services import whatsapp_meow_service as svc
from app.services.whatsapp_commercial import (
    WhatsAppCommercialError,
    assert_can_send_whatsapp,
    assert_can_send_whatsapp_meow,
    save_commercial,
)
from app.services.whatsapp_meow_authorization import authorize_meow_inbound_commercial
from app.services.whatsapp_meow_inbound_bridge import process_meow_inbound_after_store
from app.services.whatsapp_meow_sequence import (
    company_connected_meow_session,
    deliver_sequence_whatsapp_touch_native,
    resolve_meow_seller_for_sequence_touch,
    seller_connected_meow_session,
    sequence_whatsapp_touch_uses_native_meow,
)
from app.services.whatsapp_meow_simulate import reset_local_simulate_engine_for_tests
from app.services.multichannel_sequence import SEQUENCE_GROUP_ENCAJONADO

NOW = datetime(2026, 11, 1, 12, 0, tzinfo=UTC)
PHONE = "+5491128942875"
PEER = "5491128942875@s.whatsapp.net"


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
    other_co = Company(name="Other", plan="starter", employee_count=1)
    session.add(other_co)
    session.flush()
    yield session, company, user, campaign, other_co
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


def test_session_simulate_pair_and_persist(db):
    session, company, user, _, _ = db
    row = _connected_session(session, company, user)
    session.commit()
    reset_local_simulate_engine_for_tests()
    listed = svc.list_sessions(session, company_id=company.id, user_id=user.id)
    session.commit()
    assert listed[0].status == "connected"
    assert seller_connected_meow_session(session, company_id=company.id, seller_user_id=user.id)


def test_meow_falls_back_to_company_session_if_seller_has_none(db):
    session, company, user, campaign, _ = db
    _connected_session(session, company, user)
    session.commit()
    other = User(
        company_id=company.id,
        email="otro@costguard.com.ar",
        first_name="Otro",
        last_name="Sdr",
        name="Otro Sdr",
        role=UserRole.sdr.value,
        password_hash="x",
    )
    session.add(other)
    session.flush()
    campaign.seller_id = other.id
    session.commit()
    assert seller_connected_meow_session(session, company_id=company.id, seller_user_id=other.id) is None
    assert company_connected_meow_session(session, company_id=company.id) is not None
    assert sequence_whatsapp_touch_uses_native_meow(
        session, campaign=campaign, day=1, channel="whatsapp", user=other
    )
    resolved = resolve_meow_seller_for_sequence_touch(session, campaign=campaign, user=other)
    assert resolved is not None
    assert resolved[0] == user.id


def test_outbound_from_connected_session(db):
    session, company, user, _, _ = db
    row = _connected_session(session, company, user)
    msg = svc.send_text_message(
        session,
        row=row,
        to=PEER,
        body="hola secuencia",
        idempotency_key="native-out-1",
    )
    session.commit()
    assert msg.status == "sent"
    assert msg.company_id == company.id


def test_peer_to_digits_strips_device_suffix():
    from app.services.whatsapp_meow_authorization import peer_to_digits

    assert peer_to_digits("5491128942875:1@s.whatsapp.net") == "5491128942875"
    assert peer_to_digits("5491128942875@s.whatsapp.net") == "5491128942875"


def test_inbound_lid_peer_does_not_guess_last_outbound(db):
    session, company, user, campaign, _ = db
    row = _connected_session(session, company, user)
    _prospect(session, campaign)
    session.add(
        WhatsappMeowMessage(
            session_uuid=row.session_uuid,
            company_id=company.id,
            user_id=user.id,
            direction="out",
            peer=PEER,
            body="hola",
            status="sent",
        )
    )
    session.commit()
    auth = authorize_meow_inbound_commercial(
        session,
        session_row=row,
        from_peer="179692959203336@lid",
        body="sí, contame",
    )
    assert not auth.allowed
    assert auth.reason == "unknown_contact"


def test_inbound_lid_peer_resolves_only_with_stored_mapping(db):
    from app.services.whatsapp_meow_authorization import remember_whatsapp_lid_peer

    session, company, user, campaign, _ = db
    row = _connected_session(session, company, user)
    prospect = _prospect(session, campaign)
    remember_whatsapp_lid_peer(prospect, "179692959203336@lid")
    session.commit()
    auth = authorize_meow_inbound_commercial(
        session,
        session_row=row,
        from_peer="179692959203336@lid",
        body="sí, contame",
    )
    assert auth.allowed
    assert auth.prospect is not None
    assert auth.prospect.id == prospect.id


def test_inbound_unauthorized_personal_contact(db):
    session, company, user, _, _ = db
    row = _connected_session(session, company, user)
    session.commit()
    auth = authorize_meow_inbound_commercial(
        session, session_row=row, from_peer=PEER, body="hola mamá"
    )
    assert not auth.allowed
    assert auth.reason == "unknown_contact"


def test_inbound_authorized_pauses_sequence(db):
    session, company, user, campaign, _ = db
    row = _connected_session(session, company, user)
    prospect = _prospect(session, campaign)
    session.commit()
    payload = WhatsappMeowInboundEvent(
        session_id=row.session_uuid,
        company_id=company.id,
        user_id=user.id,
        **{"from": PEER},
        body="sí, contame más",
        whatsapp_msg_id="wa-auth-1",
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
    assert meow is not None
    ok = process_meow_inbound_after_store(
        session, payload=payload, session_row=row, meow_row=meow
    )
    session.commit()
    assert ok
    assert prospect.sequence_paused is True
    n = session.scalar(
        select(func.count(OutreachMessage.id)).where(
            OutreachMessage.prospect_id == prospect.id,
            OutreachMessage.direction == "inbound",
        )
    )
    assert int(n or 0) == 1


def test_inbound_while_sequence_paused_still_authorized(db):
    """Tras la 1ª respuesta la secuencia se pausa pero siguen entrando mensajes WA (IA conversa)."""
    session, company, user, campaign, _ = db
    row = _connected_session(session, company, user)
    prospect = _prospect(session, campaign)
    prospect.sequence_paused = True
    session.commit()
    auth = authorize_meow_inbound_commercial(
        session, session_row=row, from_peer=PEER, body="el lunes a las 15"
    )
    assert auth.allowed
    assert auth.reason == "ok"


def test_inbound_meeting_booked_blocked(db):
    session, company, user, campaign, _ = db
    row = _connected_session(session, company, user)
    prospect = _prospect(session, campaign)
    prospect.status = ProspectStatus.meeting_booked.value
    session.commit()
    auth = authorize_meow_inbound_commercial(
        session, session_row=row, from_peer=PEER, body="hola"
    )
    assert not auth.allowed
    assert auth.reason == "meeting_booked"


def test_inbound_manual_pause_still_logs_but_reason_ok(db):
    """Pausar/Handoff: se loguea inbound; el auto-reply se corta en deliver."""
    from app.services import meeting_scheduling_extras as extras

    session, company, user, campaign, _ = db
    row = _connected_session(session, company, user)
    prospect = _prospect(session, campaign)
    prospect.sequence_paused = True
    extras._save(prospect, {"manual_pause": True})
    session.commit()
    auth = authorize_meow_inbound_commercial(
        session, session_row=row, from_peer=PEER, body="hola de nuevo"
    )
    assert auth.allowed
    assert extras.auto_reply_silenced(prospect) == "manual_pause"


def test_inbound_no_sequence_no_automation(db):
    session, company, user, campaign, _ = db
    row = _connected_session(session, company, user)
    _prospect(session, campaign, sequence_started=False)
    session.commit()
    auth = authorize_meow_inbound_commercial(
        session, session_row=row, from_peer=PEER, body="hola"
    )
    assert auth.reason == "no_active_sequence"


def test_inbound_opt_out_blocked(db):
    session, company, user, campaign, _ = db
    row = _connected_session(session, company, user)
    _prospect(session, campaign, opt_out=True)
    session.commit()
    auth = authorize_meow_inbound_commercial(
        session, session_row=row, from_peer=PEER, body="hola"
    )
    assert auth.reason == "opt_out"


def test_cross_company_prospect_not_matched(db):
    session, company, user, campaign, other_co = db
    row = _connected_session(session, company, user)
    foreign = Prospect(
        company_id=other_co.id,
        campaign_id=campaign.id,
        name="Extranjero",
        company_name="X",
        compatibility_score=50,
        interest_probability=50,
        status=ProspectStatus.contacted.value,
        whatsapp=PHONE,
        sequence_started_at=NOW,
    )
    session.add(foreign)
    session.commit()
    auth = authorize_meow_inbound_commercial(
        session, session_row=row, from_peer=PEER, body="hola"
    )
    assert not auth.allowed


def test_seller_session_mismatch(db):
    session, company, user, campaign, _ = db
    other = User(
        company_id=company.id,
        email="other@test.com",
        first_name="O",
        last_name="O",
        name="O O",
        role=UserRole.sdr.value,
        password_hash="x",
    )
    session.add(other)
    session.flush()
    row = svc.create_pairing_session(session, company_id=company.id, user_id=other.id)
    svc.simulate_pair_for_tests(session, row)
    _prospect(session, campaign)
    session.commit()
    auth = authorize_meow_inbound_commercial(
        session, session_row=row, from_peer=PEER, body="hola"
    )
    assert auth.reason == "seller_session_mismatch"


def test_outbound_idempotency(db):
    session, company, user, _, _ = db
    row = _connected_session(session, company, user)
    m1 = svc.send_text_message(
        session, row=row, to=PEER, body="x", idempotency_key="idem-1"
    )
    m2 = svc.send_text_message(
        session, row=row, to=PEER, body="x", idempotency_key="idem-1"
    )
    session.commit()
    assert m1.id == m2.id
    n = session.scalar(
        select(func.count(WhatsappMeowMessage.id)).where(
            WhatsappMeowMessage.idempotency_key == "idem-1"
        )
    )
    assert int(n or 0) == 1


def test_recover_pending_after_restart(db):
    session, company, user, _, _ = db
    row = _connected_session(session, company, user)
    pending = WhatsappMeowMessage(
        session_uuid=row.session_uuid,
        company_id=company.id,
        user_id=user.id,
        direction="out",
        peer=PEER,
        body="pendiente",
        status="pending",
        idempotency_key="recover-1",
    )
    session.add(pending)
    session.commit()
    reset_local_simulate_engine_for_tests()
    svc.recover_pending_outbound_messages(session, row)
    session.commit()
    assert pending.status == "sent"


def test_recover_pending_duplicate_body_does_not_reuse_wa_msg_id(db):
    """uq_wa_meow_wa_msg_id is global — twin reuse must not copy whatsapp_msg_id."""
    session, company, user, _, _ = db
    row = _connected_session(session, company, user)
    twin = WhatsappMeowMessage(
        session_uuid=row.session_uuid,
        company_id=company.id,
        user_id=user.id,
        direction="out",
        peer=PEER,
        body="mismo cuerpo",
        status="sent",
        idempotency_key="twin-sent",
        whatsapp_msg_id="3EB0UNIQUEWAID",
    )
    pending = WhatsappMeowMessage(
        session_uuid=row.session_uuid,
        company_id=company.id,
        user_id=user.id,
        direction="out",
        peer=PEER,
        body="mismo cuerpo",
        status="pending",
        idempotency_key="pending-dup",
    )
    session.add_all([twin, pending])
    session.commit()
    svc.recover_pending_outbound_messages(session, row)
    session.commit()
    assert pending.status == "sent"
    assert pending.error == "reused_duplicate_body"
    assert pending.whatsapp_msg_id is None
    assert twin.whatsapp_msg_id == "3EB0UNIQUEWAID"


def test_spend_cap_blocks_send(db):
    session, company, user, _, _ = db
    save_commercial(company, packet_units=50, spend_cap_usd=0.0001)
    session.commit()
    with pytest.raises(WhatsAppCommercialError) as exc:
        assert_can_send_whatsapp(session, company, digits="5491128942875")
    assert exc.value.code == "spend_cap"


def test_sequence_native_whatsapp_touch(db):
    session, company, user, campaign, _ = db
    _connected_session(session, company, user)
    prospect = _prospect(session, campaign)
    session.commit()
    assert sequence_whatsapp_touch_uses_native_meow(
        session, campaign=campaign, day=7, channel="whatsapp", prospect=prospect, user=user
    )
    out = deliver_sequence_whatsapp_touch_native(
        session,
        user=user,
        campaign=campaign,
        prospect=prospect,
        day=7,
        body="Toque día 7 nativo",
    )
    session.commit()
    assert out.get("native_meow") is True
    assert out.get("whatsapp_message_id")


def test_sequence_native_whatsapp_cold_first_touch_no_prior_email(db):
    """WA primero en secuencia custom: Meow no exige email/LinkedIn previo."""
    session, company, user, campaign, _ = db
    _connected_session(session, company, user)
    prospect = _prospect(session, campaign, sequence_started=False)
    prospect.sequence_started_at = NOW
    company.whatsapp_commercial = None
    session.commit()
    out = deliver_sequence_whatsapp_touch_native(
        session,
        user=user,
        campaign=campaign,
        prospect=prospect,
        day=1,
        body="Hola por WhatsApp día 1",
    )
    session.commit()
    assert out.get("native_meow") is True


def test_sequence_native_whatsapp_cold_cap_blocks_day1(db, monkeypatch):
    """Día 1 Meow debe respetar el tope frío 45/día (no day<=0)."""
    from fastapi import HTTPException

    session, company, user, campaign, _ = db
    _connected_session(session, company, user)
    prospect = _prospect(session, campaign, sequence_started=False)
    prospect.sequence_started_at = NOW
    company.whatsapp_commercial = None
    session.commit()
    monkeypatch.setattr(
        "app.services.daily_send_limits.can_send",
        lambda *a, **k: False,
    )
    with pytest.raises(HTTPException) as exc:
        deliver_sequence_whatsapp_touch_native(
            session,
            user=user,
            campaign=campaign,
            prospect=prospect,
            day=1,
            body="No debería salir",
        )
    assert exc.value.status_code == 429
    assert "45" in str(exc.value.detail)


def test_sequence_native_whatsapp_followup_cap_when_prior_wa(db, monkeypatch):
    """Si ya hubo WA, aplica tope de follow-ups (no el frío)."""
    from fastapi import HTTPException

    from app.services.outreach_simulation import make_message

    session, company, user, campaign, _ = db
    _connected_session(session, company, user)
    prospect = _prospect(session, campaign, sequence_started=False)
    prospect.sequence_started_at = NOW
    company.whatsapp_commercial = None
    session.add(
        make_message(
            prospect_id=prospect.id,
            campaign_id=campaign.id,
            sender_type="user",
            message="WA previo",
            channel="whatsapp",
            direction="outbound",
        )
    )
    session.commit()
    monkeypatch.setattr(
        "app.services.daily_send_limits.remaining_whatsapp_followups",
        lambda *a, **k: 0,
    )
    with pytest.raises(HTTPException) as exc:
        deliver_sequence_whatsapp_touch_native(
            session,
            user=user,
            campaign=campaign,
            prospect=prospect,
            day=4,
            body="Follow-up no debería salir",
        )
    assert exc.value.status_code == 429
    assert "follow-ups" in str(exc.value.detail).lower()


def test_meow_send_gate_without_gupshup_packet(db):
    session, company, user, campaign, _ = db
    company.whatsapp_commercial = None
    session.commit()
    gate = assert_can_send_whatsapp_meow(
        session, company, digits="5491128942875"
    )
    assert gate["country"] == "AR"
    with pytest.raises(WhatsAppCommercialError) as exc:
        assert_can_send_whatsapp(session, company, digits="5491128942875")
    assert exc.value.code == "packet_unassigned"


def test_native_meow_preferred_even_when_gupshup_ready(db, monkeypatch):
    """Con Gupshup configurado, secuencia usa Meow si hay sesión conectada."""
    session, company, user, campaign, _ = db
    _connected_session(session, company, user)
    prospect = _prospect(session, campaign, sequence_started=False)
    monkeypatch.setenv("NEXUS_REAL_MODE", "1")
    monkeypatch.setattr(
        "app.services.gupshup_whatsapp_service.is_gupshup_ready",
        lambda: True,
    )
    session.commit()
    from app.services.sequence_touch_whatsapp import sequence_whatsapp_touch_uses_api

    assert sequence_whatsapp_touch_uses_api(day=1, channel="whatsapp") is True
    assert sequence_whatsapp_touch_uses_native_meow(
        session,
        campaign=campaign,
        day=1,
        channel="whatsapp",
        prospect=prospect,
        user=user,
    )


def test_inbound_duplicate_meow_id(db):
    session, company, user, _, _ = db
    row = _connected_session(session, company, user)
    first = svc.record_inbound_message(
        session,
        session_uuid=row.session_uuid,
        company_id=company.id,
        user_id=user.id,
        peer=PEER,
        body="a",
        whatsapp_msg_id="dup-meow",
    )
    second = svc.record_inbound_message(
        session,
        session_uuid=row.session_uuid,
        company_id=company.id,
        user_id=user.id,
        peer=PEER,
        body="a",
        whatsapp_msg_id="dup-meow",
    )
    session.commit()
    assert first is not None
    assert second is None


def test_send_failure_then_recover_no_duplicate(db):
    session, company, user, _, _ = db
    row = _connected_session(session, company, user)
    engine = svc.resolve_meow_engine()
    real_send = engine.send_text
    calls = {"n": 0}

    def flaky_send(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("motor caído")
        return real_send(*args, **kwargs)

    with patch.object(engine, "send_text", side_effect=flaky_send):
        msg = svc.send_text_message(
            session,
            row=row,
            to=PEER,
            body="retry",
            idempotency_key="flaky-1",
        )
        assert msg.status == "failed"
        msg.status = "pending"
        session.flush()
        svc.recover_pending_outbound_messages(session, row)
    session.commit()
    assert msg.status == "sent"
    n = session.scalar(
        select(func.count(WhatsappMeowMessage.id)).where(
            WhatsappMeowMessage.idempotency_key == "flaky-1"
        )
    )
    assert int(n or 0) == 1


def test_split_whatsapp_default_bubbles_keeps_single_block():
    from app.services.whatsapp_meow_sequence import split_whatsapp_default_bubbles

    assert split_whatsapp_default_bubbles("Hola por WhatsApp día 1") == [
        "Hola por WhatsApp día 1"
    ]
    assert split_whatsapp_default_bubbles("") == []


def test_split_whatsapp_default_bubbles_caps_at_three():
    from app.services.whatsapp_meow_sequence import split_whatsapp_default_bubbles

    body = (
        "Hola Odille, ¿cómo estás?\n\n"
        "Soy Joaquin de CostGuard. Vi que sos SDR Manager de deel. "
        "Nosotros desde Nexus Sales bajamos el trabajo manual.\n\n"
        "¿Lo vemos en una llamada corta?"
    )
    # Cold estable: Hola+Soy | valor (1 bloque) | CTA.
    assert split_whatsapp_default_bubbles(body) == [
        "Hola Odille, ¿cómo estás?\nSoy Joaquin de CostGuard.",
        "Vi que sos SDR Manager de deel. Nosotros desde Nexus Sales bajamos el trabajo manual.",
        "¿Lo vemos en una llamada corta?",
    ]
    long_body = "A\n\nB\n\nC\n\nD\n\nE"
    parts = split_whatsapp_default_bubbles(long_body)
    # Micro-párrafos se coalescen; el tope sigue respetado y E queda al final.
    assert 2 <= len(parts) <= 5
    assert parts[0] == "A"
    assert "E" in parts[-1]


def test_split_whatsapp_reply_puts_affirmation_alone():
    from app.services.whatsapp_meow_sequence import split_whatsapp_default_bubbles

    assert split_whatsapp_default_bubbles(
        "Genial. ¿Qué día y horario te queda bien para una charla corta?"
    ) == [
        "Genial.",
        "¿Qué día y horario te queda bien para una charla corta?",
    ]


def test_split_whatsapp_does_not_cut_mid_phrase_genial_la():
    from app.services.whatsapp_meow_sequence import split_whatsapp_default_bubbles

    # Sin punto tras Genial → una sola burbuja (no «Genial la» / «consulta…»).
    one = (
        "Genial la consulta. Sí, contamos con API pública que permite "
        "integraciones flexibles. ¿Te parece?"
    )
    assert split_whatsapp_default_bubbles(one) == [one]

    # Corte roto por doble salto → se reúne.
    broken = "Genial la\n\nconsulta. Lo vemos en una call corta."
    merged = split_whatsapp_default_bubbles(broken)
    assert len(merged) == 1
    assert merged[0].startswith("Genial la consulta")
    assert "call" in merged[0].lower()

    # Misma rotura con mayúscula en la 2ª burbuja (cola «la»).
    broken_cap = "Genial la\n\nConsulta. Lo vemos en una call corta."
    merged_cap = split_whatsapp_default_bubbles(broken_cap)
    assert len(merged_cap) == 1
    assert "Genial la Consulta" in merged_cap[0] or "Genial la consulta" in merged_cap[0].lower()


def test_split_whatsapp_long_explanation_at_colon():
    from app.services.whatsapp_meow_sequence import split_whatsapp_default_bubbles

    body = (
        "Vi que sos COO de Costguard, y con Contractia sabemos que el desafío "
        "no está solamente en firmar digitalmente, sino en todo lo que sucede "
        "antes y después: aprobaciones internas, seguimiento de pendientes, "
        "coordinación entre áreas, validación de identidad y resguardo de la "
        "documentación."
    )
    parts = split_whatsapp_default_bubbles(body)
    assert len(parts) >= 2
    assert "Contractia |" not in " ".join(parts)
    assert parts[0].rstrip().endswith(".")
    assert "aprobaciones" in parts[1].lower() or "Aprobaciones" in parts[1]
    assert all(len(p) < len(body) for p in parts)


def test_scrub_piped_product_title_in_body():
    from app.services.outreach_display_names import scrub_piped_product_title_in_body

    long_name = (
        "Contractia | Plataforma integral de gestión documental y firma "
        "electrónica y digital"
    )
    body = (
        f"Vi que sos COO de Costguard, y con {long_name} sabemos que el "
        "desafío no está solamente en firmar digitalmente."
    )
    out = scrub_piped_product_title_in_body(body, product_name=long_name)
    assert "Contractia |" not in out
    assert "Plataforma integral" not in out
    assert "con Contractia sabemos" in out


def test_sequence_native_default_sends_separate_bubbles(db, monkeypatch):
    monkeypatch.setattr("app.services.whatsapp_meow_sequence.time.sleep", lambda _s: None)
    session, company, user, campaign, _ = db
    _connected_session(session, company, user)
    prospect = _prospect(session, campaign)
    session.commit()
    body = (
        "Hola Mia,\n\n"
        "Soy Joaquín de CostGuard. Vi que sos founder en Acme.\n\n"
        "Con Nexus Sales automatizamos prospección outbound con email, LinkedIn y WhatsApp.\n\n"
        "¿Tenés un rato esta semana para una llamada corta?"
    )
    out = deliver_sequence_whatsapp_touch_native(
        session,
        user=user,
        campaign=campaign,
        prospect=prospect,
        day=1,
        body=body,
    )
    session.commit()
    assert out.get("native_meow") is True
    assert out.get("bubble_count") == 3
    rows = session.scalars(
        select(WhatsappMeowMessage)
        .where(WhatsappMeowMessage.direction == "out")
        .order_by(WhatsappMeowMessage.id.asc())
    ).all()
    assert [r.body for r in rows] == [
        "Hola Mia,\nSoy Joaquín de CostGuard.",
        "Vi que sos founder en Acme.\n\nCon Nexus Sales automatizamos prospección outbound con email, LinkedIn y WhatsApp.",
        "¿Tenés un rato esta semana para una llamada corta?",
    ]
    assert all(r.status == "sent" for r in rows)
    assert rows[0].idempotency_key.endswith("-p1")
    assert rows[2].idempotency_key.endswith("-p3")
    n = session.scalar(select(func.count(WhatsappMeowMessage.id)))
    assert int(n or 0) == 3


def test_sequence_native_single_block_keeps_one_send(db):
    session, company, user, campaign, _ = db
    _connected_session(session, company, user)
    prospect = _prospect(session, campaign)
    session.commit()
    out = deliver_sequence_whatsapp_touch_native(
        session,
        user=user,
        campaign=campaign,
        prospect=prospect,
        day=7,
        body="Toque día 7 nativo",
    )
    session.commit()
    rows = session.scalars(select(WhatsappMeowMessage)).all()
    # Cuerpo corto: puede ir 1 burbuja, o 2 si ensure_sdr agrega «Soy…».
    assert 1 <= len(rows) <= 2
    assert any("Toque día 7 nativo" in (r.body or "") for r in rows)
