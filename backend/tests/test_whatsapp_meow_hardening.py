"""Endurecimiento: ACL Go, reconciliación, idempotencia, callbacks."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx
import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.models.company import Company
from app.models.enums import UserRole
from app.models.user import User
from app.models.whatsapp_meow import WhatsappMeowMessage, WhatsappMeowSession
from app.services import whatsapp_meow_service as svc
from app.services.whatsapp_meow_client import HttpMeowEngineClient

_REPO = Path(__file__).resolve().parents[2]
_GO_EXE = _REPO / "services" / "nexus-whatsapp" / "nexus-whatsapp.exe"
_TOKEN = "hardening-token"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _start_go(work_dir: Path, *, callback: str | None = None) -> dict:
    work_dir.mkdir(parents=True, exist_ok=True)
    data_dir = work_dir / "data"
    data_dir.mkdir(exist_ok=True)
    port = _free_port()
    base = f"http://127.0.0.1:{port}"
    env = os.environ.copy()
    env["NEXUS_WHATSAPP_LISTEN"] = f"127.0.0.1:{port}"
    env["NEXUS_WHATSAPP_INTERNAL_TOKEN"] = _TOKEN
    env["NEXUS_WHATSAPP_DATA_DIR"] = str(data_dir)
    env["NEXUS_WHATSAPP_SIMULATE"] = "1"
    if callback:
        env["NEXUS_WHATSAPP_NEXUS_CALLBACK_URL"] = callback
    proc = subprocess.Popen(
        [str(_GO_EXE)],
        env=env,
        cwd=str(_GO_EXE.parent),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    headers = {"X-Nexus-Internal-Token": _TOKEN}
    for _ in range(80):
        try:
            if httpx.get(f"{base}/health", headers=headers, timeout=1).status_code == 200:
                return {"base": base, "proc": proc, "data_dir": data_dir}
        except Exception:
            pass
        time.sleep(0.1)
    proc.kill()
    raise RuntimeError("go not ready")


@pytest.fixture
def go_stack(tmp_path, monkeypatch):
    if not _GO_EXE.is_file():
        pytest.skip("nexus-whatsapp.exe missing")
    stack = _start_go(tmp_path)
    monkeypatch.setenv("NEXUS_WHATSAPP_MEOW_URL", stack["base"])
    monkeypatch.setenv("NEXUS_WHATSAPP_INTERNAL_TOKEN", _TOKEN)
    monkeypatch.setenv("NEXUS_WHATSAPP_SIMULATE", "1")
    yield stack
    stack["proc"].terminate()
    stack["proc"].wait(timeout=5)


@pytest.fixture
def db(go_stack, tmp_path):
    dbfile = tmp_path / "t.db"
    engine = create_engine(f"sqlite:///{dbfile.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    ca = Company(name="A", plan="starter", employee_count=1)
    cb = Company(name="B", plan="starter", employee_count=1)
    session.add_all([ca, cb])
    session.flush()
    ua = User(
        company_id=ca.id,
        email="a@t.com",
        first_name="A",
        last_name="A",
        name="A",
        role=UserRole.sdr.value,
        password_hash="x",
    )
    ub = User(
        company_id=cb.id,
        email="b@t.com",
        first_name="B",
        last_name="B",
        name="B",
        role=UserRole.sdr.value,
        password_hash="x",
    )
    session.add_all([ua, ub])
    session.commit()
    yield session, ca, ua, cb, ub
    session.close()


def test_go_cross_tenant_forbidden(db, go_stack):
    session, ca, ua, cb, ub = db
    row = svc.create_pairing_session(session, company_id=ca.id, user_id=ua.id)
    session.commit()
    client = HttpMeowEngineClient(go_stack["base"], _TOKEN)
    with pytest.raises(RuntimeError, match="403"):
        client.get_session(row.session_uuid, company_id=cb.id, user_id=ub.id)


def test_go_reconcile_after_restart(db, go_stack, monkeypatch, tmp_path):
    session, company, user, _, _ = db
    row = svc.create_pairing_session(session, company_id=company.id, user_id=user.id)
    svc.simulate_pair_for_tests(session, row)
    session.commit()
    assert row.status == "connected"

    go_stack["proc"].terminate()
    go_stack["proc"].wait(timeout=5)
    stack2 = _start_go(tmp_path / "restart")
    monkeypatch.setenv("NEXUS_WHATSAPP_MEOW_URL", stack2["base"])

    svc.list_sessions(session, company_id=company.id, user_id=user.id)
    session.commit()
    assert row.status == "disconnected"
    stack2["proc"].terminate()


def test_go_transient_down_marks_error_not_connected(db, go_stack, monkeypatch):
    session, company, user, _, _ = db
    row = svc.create_pairing_session(session, company_id=company.id, user_id=user.id)
    svc.simulate_pair_for_tests(session, row)
    session.commit()

    monkeypatch.setenv("NEXUS_WHATSAPP_MEOW_URL", "http://127.0.0.1:9")
    svc.list_sessions(session, company_id=company.id, user_id=user.id)
    session.commit()
    assert row.status == "error"
    assert row.last_error


def test_idempotency_concurrent_db(db, go_stack):
    import uuid

    session, company, user, _, _ = db
    row = svc.create_pairing_session(session, company_id=company.id, user_id=user.id)
    svc.simulate_pair_for_tests(session, row)
    session.commit()
    idem = f"race-db-{uuid.uuid4().hex[:12]}"
    bind = session.get_bind()
    errors: list[Exception] = []
    results: list[int] = []

    def worker():
        s = sessionmaker(bind=bind)()
        try:
            r = s.get(WhatsappMeowSession, row.id)
            msg = svc.send_text_message(
                s,
                row=r,
                to="5491@s.whatsapp.net",
                body="x",
                idempotency_key=idem,
            )
            s.commit()
            results.append(msg.id)
        except Exception as exc:
            errors.append(exc)
        finally:
            s.close()

    threads = [threading.Thread(target=worker) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    assert len(set(results)) == 1
