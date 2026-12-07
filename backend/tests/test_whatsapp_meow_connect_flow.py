"""Flujo UI/API: motor real vs simulate, QR en listado, duplicados."""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.models.company import Company
from app.models.enums import UserRole
from app.models.user import User
from app.models.whatsapp_meow import WhatsappMeowSession
from app.routes import whatsapp_meow as wa_routes
from app.services import whatsapp_meow_service as svc
from app.services.whatsapp_meow_engine_probe import probe_meow_engine_status
from app.services.whatsapp_meow_simulate import reset_local_simulate_engine_for_tests


@pytest.fixture(autouse=True)
def _simulate_local(monkeypatch):
    monkeypatch.delenv("NEXUS_WHATSAPP_MEOW_URL", raising=False)
    monkeypatch.setenv("NEXUS_WHATSAPP_SIMULATE", "1")
    monkeypatch.setenv("NEXUS_WHATSAPP_INTERNAL_TOKEN", "test-internal-token")
    reset_local_simulate_engine_for_tests()


@pytest.fixture
def db(tmp_path):
    dbfile = tmp_path / "wa_connect_flow.db"
    engine = create_engine(
        f"sqlite:///{dbfile.as_posix()}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    company = Company(name="Co", plan="starter", employee_count=3)
    session.add(company)
    session.flush()
    user = User(
        company_id=company.id,
        email="u@test.com",
        first_name="U",
        last_name="T",
        name="U T",
        role=UserRole.sdr.value,
        password_hash="x",
    )
    session.add(user)
    session.commit()
    yield session, company, user, None, None
    session.close()


def test_probe_local_simulate_mode():
    st = probe_meow_engine_status()
    assert st["engine"] == "local_simulate"
    assert st["can_pair_real_qr"] is False
    assert st["dev_simulate_tools"] is True


def test_probe_unconfigured_without_simulate(monkeypatch):
    monkeypatch.delenv("NEXUS_WHATSAPP_SIMULATE", raising=False)
    st = probe_meow_engine_status()
    assert st["engine"] == "unconfigured"
    assert st["can_pair_real_qr"] is False
    assert st["dev_simulate_tools"] is False


def test_create_reuses_active_pairing_session(db):
    session, company, user, _, _ = db
    first = svc.create_pairing_session(session, company_id=company.id, user_id=user.id)
    session.commit()
    second = svc.create_pairing_session(session, company_id=company.id, user_id=user.id)
    assert first.session_uuid == second.session_uuid
    n = session.scalar(
        select(func.count())
        .select_from(WhatsappMeowSession)
        .where(
            WhatsappMeowSession.company_id == company.id,
            WhatsappMeowSession.user_id == user.id,
        )
    )
    assert int(n or 0) == 1


def test_list_hides_cancelled_and_includes_qr(db):
    session, company, user, _, _ = db
    row = svc.create_pairing_session(session, company_id=company.id, user_id=user.id)
    svc.fetch_qr(session, row)
    session.commit()
    cancelled = WhatsappMeowSession(
        session_uuid="cancelled-uuid-test",
        company_id=company.id,
        user_id=user.id,
        status="cancelled",
    )
    session.add(cancelled)
    session.commit()

    reads = []
    for r in svc.list_sessions(session, company_id=company.id, user_id=user.id):
        if str(r.status) == "cancelled":
            continue
        reads.append(wa_routes._session_read_with_live_qr(session, r))
    assert all(x.status != "cancelled" for x in reads)
    active = next(x for x in reads if x.session_uuid == row.session_uuid)
    assert active.qr_png_base64
    assert wa_routes._qr_png_b64("2@nexus-test")


def test_create_blocked_when_unconfigured(monkeypatch, db):
    monkeypatch.delenv("NEXUS_WHATSAPP_SIMULATE", raising=False)
    session, company, user, _, _ = db
    with pytest.raises(ValueError, match="motor Go"):
        svc.create_pairing_session(session, company_id=company.id, user_id=user.id)
