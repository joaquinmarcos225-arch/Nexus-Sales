"""Bloque WhatsApp 1: sesiones multi-tenant, QR simulado, mensajes, aislamiento."""

from __future__ import annotations

import os
import threading
import time
import tracemalloc
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.main import app
from app.models.company import Company
from app.models.enums import UserRole
from app.models.user import User
from app.models.whatsapp_meow import WhatsappMeowMessage, WhatsappMeowSession
from app.services import whatsapp_meow_service as svc
from app.services.whatsapp_meow_simulate import reset_local_simulate_engine_for_tests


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
    company = Company(name="Co A", plan="starter", employee_count=5)
    session.add(company)
    session.flush()
    user_a = User(
        company_id=company.id,
        email="a@test.com",
        first_name="A",
        last_name="A",
        name="A A",
        role=UserRole.sdr.value,
        password_hash="x",
    )
    session.add(user_a)
    session.flush()
    company_b = Company(name="Co B", plan="starter", employee_count=3)
    session.add(company_b)
    session.flush()
    user_b = User(
        company_id=company_b.id,
        email="b@test.com",
        first_name="B",
        last_name="B",
        name="B B",
        role=UserRole.sdr.value,
        password_hash="x",
    )
    session.add(user_b)
    session.commit()
    yield session, company, user_a, company_b, user_b
    session.close()


def test_create_session_and_simulated_qr(db):
    session, company, user, _, _ = db
    row = svc.create_pairing_session(session, company_id=company.id, user_id=user.id)
    view = svc.fetch_qr(session, row)
    session.commit()
    assert view.qr_code
    assert row.status in {"qr_ready", "pending_qr"}


def test_tenant_isolation(db):
    session, company_a, user_a, company_b, user_b = db
    row_a = svc.create_pairing_session(session, company_id=company_a.id, user_id=user_a.id)
    row_b = svc.create_pairing_session(session, company_id=company_b.id, user_id=user_b.id)
    session.commit()
    assert (
        svc.get_session_for_tenant(
            session, company_id=company_a.id, user_id=user_a.id, session_uuid=row_b.session_uuid
        )
        is None
    )
    assert row_a.company_id != row_b.company_id


def test_simulate_pair_send_and_idempotency(db):
    session, company, user, _, _ = db
    row = svc.create_pairing_session(session, company_id=company.id, user_id=user.id)
    svc.simulate_pair_for_tests(session, row)
    m1 = svc.send_text_message(
        session,
        row=row,
        to="5491112223333@s.whatsapp.net",
        body="Hola test",
        idempotency_key="op-1",
    )
    m2 = svc.send_text_message(
        session,
        row=row,
        to="5491112223333@s.whatsapp.net",
        body="Hola test",
        idempotency_key="op-1",
    )
    session.commit()
    assert m1.status == "sent"
    assert m2.id == m1.id
    assert m1.whatsapp_msg_id


def test_inbound_dedup(db):
    session, company, user, _, _ = db
    row = svc.create_pairing_session(session, company_id=company.id, user_id=user.id)
    first = svc.record_inbound_message(
        session,
        session_uuid=row.session_uuid,
        company_id=company.id,
        user_id=user.id,
        peer="5491",
        body="in",
        whatsapp_msg_id="wa-in-1",
    )
    dup = svc.record_inbound_message(
        session,
        session_uuid=row.session_uuid,
        company_id=company.id,
        user_id=user.id,
        peer="5491",
        body="in",
        whatsapp_msg_id="wa-in-1",
    )
    session.commit()
    assert first is not None
    assert dup is None


def test_disconnect_and_cancel(db):
    session, company, user, _, _ = db
    row = svc.create_pairing_session(session, company_id=company.id, user_id=user.id)
    svc.cancel_pairing(session, row)
    session.commit()
    assert row.status == "cancelled"
    row2 = svc.create_pairing_session(session, company_id=company.id, user_id=user.id)
    svc.simulate_pair_for_tests(session, row2)
    svc.disconnect_session(session, row2)
    session.commit()
    assert row2.status == "disconnected"


def test_configurable_session_limit(monkeypatch, db):
    session, company, user, _, _ = db
    monkeypatch.setenv("NEXUS_WHATSAPP_MAX_SESSIONS_PER_USER", "1")
    row1 = svc.create_pairing_session(session, company_id=company.id, user_id=user.id)
    svc.simulate_pair_for_tests(session, row1)
    session.commit()
    with pytest.raises(ValueError, match="Límite"):
        svc.create_pairing_session(session, company_id=company.id, user_id=user.id)


def test_internal_inbound_requires_token(db):
    session, company, user, _, _ = db
    row = svc.create_pairing_session(session, company_id=company.id, user_id=user.id)
    session.commit()
    client = TestClient(app)
    bad = client.post(
        "/internal/whatsapp/meow/events",
        json={
            "session_id": row.session_uuid,
            "company_id": company.id,
            "user_id": user.id,
            "from": "5491",
            "body": "hola",
            "whatsapp_msg_id": "x1",
        },
    )
    assert bad.status_code == 401


def test_internal_inbound_handler_rejects_unauthorized(db):
    from app.routes.whatsapp_meow_internal import process_meow_inbound_event
    from app.schemas.whatsapp_meow import WhatsappMeowInboundEvent

    session, company, user, _, _ = db
    row = svc.create_pairing_session(session, company_id=company.id, user_id=user.id)
    session.commit()
    payload = WhatsappMeowInboundEvent(
        session_id=row.session_uuid,
        company_id=company.id,
        user_id=user.id,
        **{"from": "5491"},
        body="hola",
        whatsapp_msg_id="x2",
    )
    out = process_meow_inbound_event(payload, session)
    session.commit()
    assert out is None
    rows = list(session.scalars(select(WhatsappMeowMessage)).all())
    # Puede quedar auditoría ignored; nunca "received" comercial.
    assert all((r.status or "") == "ignored" for r in rows)


def test_concurrent_simulate_engine_sessions():
    from app.services.whatsapp_meow_simulate import LocalSimulateMeowEngine

    engine = LocalSimulateMeowEngine()
    errors: list[Exception] = []

    def worker(n: int):
        try:
            engine.create_session(company_id=1, user_id=1, session_id=f"c-{n}")
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(12)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    listed = engine.list_tenant(1, 1)
    assert len(listed) == 12


def test_memory_footprint_simulate_engine():
    tracemalloc.start()
    from app.services.whatsapp_meow_simulate import LocalSimulateMeowEngine

    engine = LocalSimulateMeowEngine()
    for i in range(50):
        engine.create_session(company_id=1, user_id=1, session_id=f"s-{i}")
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    per_session_kb = (peak / 50) / 1024
    assert per_session_kb < 512, f"peak per session too high: {per_session_kb:.1f} KB"


def test_scoring_batch_cpu_time(db):
    session, company, user, _, _ = db
    row = svc.create_pairing_session(session, company_id=company.id, user_id=user.id)
    svc.simulate_pair_for_tests(session, row)
    t0 = time.perf_counter()
    for i in range(100):
        svc.send_text_message(
            session,
            row=row,
            to="5491@s.whatsapp.net",
            body=f"m{i}",
            idempotency_key=f"k{i}",
        )
    elapsed = time.perf_counter() - t0
    session.commit()
    assert elapsed < 5.0


def test_idempotency_same_key_different_dest_resends(db):
    session, company, user, _, _ = db
    row = svc.create_pairing_session(session, company_id=company.id, user_id=user.id)
    svc.simulate_pair_for_tests(session, row)
    m1 = svc.send_text_message(
        session,
        row=row,
        to="5491112223333@s.whatsapp.net",
        body="Hola Mia",
        idempotency_key="seq-65-d1",
    )
    m2 = svc.send_text_message(
        session,
        row=row,
        to="5491199988877@s.whatsapp.net",
        body="Hola Mia",
        idempotency_key="seq-65-d1",
    )
    session.commit()
    assert m1.status == "sent"
    assert m2.status == "sent"
    assert m2.id != m1.id
    assert svc._normalize_meow_peer(m2.peer) == "5491199988877"


def test_meow_sequence_touch_idempotency_stable_across_restarts(db):
    from app.services.whatsapp_meow_sequence import meow_sequence_touch_idempotency_key

    class _P:
        id = 65
        campaign_id = 5
        meeting_scheduling_state = None

    p = _P()
    k1 = meow_sequence_touch_idempotency_key(p, day=1, to_digits="5491128942875", campaign_id=5)
    k2 = meow_sequence_touch_idempotency_key(p, day=1, to_digits="5491128942875", campaign_id=5)
    assert k1 == k2
    assert k1 == "seq-65-c5-d1-5491128942875-n0"
    k3 = meow_sequence_touch_idempotency_key(p, day=1, to_digits="5491128942875", campaign_id=9)
    assert k3 != k1
    from app.services.commercial_conversation_state import bump_sequence_send_cycle

    bump_sequence_send_cycle(p)
    k4 = meow_sequence_touch_idempotency_key(p, day=1, to_digits="5491128942875", campaign_id=5)
    # Tras bump: n1 + stamp (-t…) para no reusar filas Meow viejas tras wipe.
    assert k4.startswith("seq-65-c5-d1-5491128942875-n1-t")
    assert k4 != k1
