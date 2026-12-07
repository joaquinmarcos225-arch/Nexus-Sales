"""Tests persistencia del motor simulate tras reinicio (Bloque 1B)."""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.models.company import Company
from app.models.enums import UserRole
from app.models.user import User
from app.services import whatsapp_meow_service as svc
from app.services.whatsapp_meow_simulate import reset_local_simulate_engine_for_tests


@pytest.fixture(autouse=True)
def _simulate_env(monkeypatch):
    monkeypatch.delenv("NEXUS_WHATSAPP_MEOW_URL", raising=False)
    monkeypatch.setenv("NEXUS_WHATSAPP_SIMULATE", "1")
    reset_local_simulate_engine_for_tests()


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    company = Company(name="Co", plan="starter", employee_count=1)
    session.add(company)
    session.flush()
    user = User(
        company_id=company.id,
        email="u@t.com",
        first_name="U",
        last_name="U",
        name="U",
        role=UserRole.sdr.value,
        password_hash="x",
    )
    session.add(user)
    session.flush()
    yield session, company, user
    session.close()


def test_refresh_after_simulate_engine_reset(db):
    session, company, user = db
    row = svc.create_pairing_session(session, company_id=company.id, user_id=user.id)
    session.commit()
    reset_local_simulate_engine_for_tests()
    view = svc.refresh_session_from_engine(session, row)
    session.commit()
    assert view.session_id == row.session_uuid
    assert row.status in {"qr_ready", "pending_qr", "connecting"}


def test_send_after_backend_restart(db):
    session, company, user = db
    row = svc.create_pairing_session(session, company_id=company.id, user_id=user.id)
    svc.simulate_pair_for_tests(session, row)
    session.commit()
    reset_local_simulate_engine_for_tests()
    msg = svc.send_text_message(
        session,
        row=row,
        to="549111@s.whatsapp.net",
        body="hola",
        idempotency_key="after-restart",
    )
    session.commit()
    assert msg.status == "sent"


def test_disconnect_and_reconnect_after_restart(db):
    session, company, user = db
    row = svc.create_pairing_session(session, company_id=company.id, user_id=user.id)
    svc.simulate_pair_for_tests(session, row)
    session.commit()
    reset_local_simulate_engine_for_tests()
    svc.disconnect_session(session, row)
    session.commit()
    assert row.status == "disconnected"
    row2 = svc.create_pairing_session(session, company_id=company.id, user_id=user.id)
    svc.simulate_pair_for_tests(session, row2)
    session.commit()
    assert row2.status == "connected"


def test_list_sessions_rehydrates_engine(db):
    session, company, user = db
    svc.create_pairing_session(session, company_id=company.id, user_id=user.id)
    session.commit()
    reset_local_simulate_engine_for_tests()
    listed = svc.list_sessions(session, company_id=company.id, user_id=user.id)
    assert len(listed) == 1
    assert listed[0].status in {"qr_ready", "pending_qr"}
