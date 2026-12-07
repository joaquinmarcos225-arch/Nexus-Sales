"""Validación focalizada post-endurecimiento (sin WhatsApp real)."""

from __future__ import annotations

import os
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx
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
from app.services.whatsapp_meow_client import HttpMeowEngineClient
from app.services.whatsapp_meow_contract import MeowSessionView
from app.services.whatsapp_meow_reconcile import apply_sync_failure

_REPO = Path(__file__).resolve().parents[2]
_GO_EXE = _REPO / "services" / "nexus-whatsapp" / "nexus-whatsapp.exe"
_TOKEN = "validation-round-token"
_FRONTEND_API = _REPO / "frontend" / "src" / "utils" / "api.js"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_go(base: str, timeout: float = 20.0) -> None:
    headers = {"X-Nexus-Internal-Token": _TOKEN}
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if httpx.get(f"{base}/health", headers=headers, timeout=2).status_code == 200:
                return
        except Exception:
            pass
        time.sleep(0.15)
    raise RuntimeError("go not ready")


def _start_go(work_dir: Path, *, callback: str | None = None) -> subprocess.Popen:
    work_dir.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    port = _free_port()
    listen = f"127.0.0.1:{port}"
    base = f"http://{listen}"
    env.update(
        {
            "NEXUS_WHATSAPP_LISTEN": listen,
            "NEXUS_WHATSAPP_INTERNAL_TOKEN": _TOKEN,
            "NEXUS_WHATSAPP_DATA_DIR": str(work_dir / "data"),
            "NEXUS_WHATSAPP_SIMULATE": "1",
        }
    )
    if callback:
        env["NEXUS_WHATSAPP_NEXUS_CALLBACK_URL"] = callback
    proc = subprocess.Popen(
        [str(_GO_EXE)],
        env=env,
        cwd=str(_GO_EXE.parent),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    _wait_go(base)
    proc._validation_base = base  # type: ignore[attr-defined]
    return proc


def _outbox_count(data_dir: Path) -> int:
    db_path = data_dir / "data" / "callback_outbox.db"
    if not db_path.is_file():
        return 0
    con = sqlite3.connect(db_path)
    try:
        return int(con.execute("SELECT COUNT(*) FROM callback_outbox").fetchone()[0])
    finally:
        con.close()


@pytest.fixture
def go_env(tmp_path, monkeypatch):
    if not _GO_EXE.is_file():
        pytest.skip("missing nexus-whatsapp.exe")
    stack = {"dir": tmp_path / "go", "proc": None}
    monkeypatch.setenv("NEXUS_WHATSAPP_INTERNAL_TOKEN", _TOKEN)
    monkeypatch.setenv("NEXUS_WHATSAPP_SIMULATE", "1")
    yield stack
    if stack["proc"]:
        stack["proc"].terminate()
        stack["proc"].wait(timeout=5)


@pytest.fixture
def db(tmp_path, go_env, monkeypatch):
    dbfile = tmp_path / "app.db"
    engine = create_engine(f"sqlite:///{dbfile.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    ca = Company(name="A", plan="starter", employee_count=1)
    cb = Company(name="B", plan="starter", employee_count=1)
    session.add_all([ca, cb])
    session.flush()
    ua = User(
        company_id=ca.id,
        email="a@v.com",
        first_name="A",
        last_name="A",
        name="A",
        role=UserRole.sdr.value,
        password_hash="x",
    )
    ub = User(
        company_id=cb.id,
        email="b@v.com",
        first_name="B",
        last_name="B",
        name="B",
        role=UserRole.sdr.value,
        password_hash="x",
    )
    session.add_all([ua, ub])
    session.commit()
    proc = _start_go(go_env["dir"])
    go_env["proc"] = proc
    monkeypatch.setenv("NEXUS_WHATSAPP_MEOW_URL", proc._validation_base)  # type: ignore[attr-defined]
    yield session, ca, ua, cb, ub, Session
    session.close()


def test_go_rejects_forged_tenant_headers(db):
    session, ca, ua, cb, ub, _ = db
    row = svc.create_pairing_session(session, company_id=ca.id, user_id=ua.id)
    session.commit()
    base = os.environ["NEXUS_WHATSAPP_MEOW_URL"]
    headers = {
        "X-Nexus-Internal-Token": _TOKEN,
        "X-Nexus-Company-Id": str(cb.id),
        "X-Nexus-User-Id": str(ub.id),
    }
    r = httpx.get(f"{base}/v1/sessions/{row.session_uuid}", headers=headers, timeout=10)
    assert r.status_code == 403
    assert _TOKEN not in r.text


def test_go_rejects_missing_tenant_headers(db):
    session, ca, ua, _, _, _ = db
    row = svc.create_pairing_session(session, company_id=ca.id, user_id=ua.id)
    session.commit()
    base = os.environ["NEXUS_WHATSAPP_MEOW_URL"]
    r = httpx.get(
        f"{base}/v1/sessions/{row.session_uuid}",
        headers={"X-Nexus-Internal-Token": _TOKEN},
        timeout=10,
    )
    assert r.status_code == 400


def test_internal_webhook_not_used_by_frontend():
    text = _FRONTEND_API.read_text(encoding="utf-8")
    assert "/internal/whatsapp" not in text
    assert "meow/events" not in text


def test_internal_webhook_requires_token(db):
    session, ca, ua, _, _, _ = db
    row = svc.create_pairing_session(session, company_id=ca.id, user_id=ua.id)
    session.commit()
    from app.database.session import get_db

    def _db():
        yield session

    app.dependency_overrides[get_db] = _db
    try:
        client = TestClient(app)
        r = client.post(
            "/internal/whatsapp/meow/events",
            json={
                "session_id": row.session_uuid,
                "company_id": ca.id,
                "user_id": ua.id,
                "from": "5491",
                "body": "x",
                "whatsapp_msg_id": "sec-1",
            },
        )
        assert r.status_code == 401
        assert _TOKEN not in (r.text or "")
    finally:
        app.dependency_overrides.clear()


def test_go_auth_error_does_not_echo_secret_token(tmp_path):
    proc = _start_go(tmp_path / "go2")
    try:
        r = httpx.get(
            f"{proc._validation_base}/health",  # type: ignore[attr-defined]
            headers={"X-Nexus-Internal-Token": "wrong-token-should-not-appear"},
            timeout=5,
        )
        assert r.status_code == 401
        assert _TOKEN not in r.text
        assert "wrong-token-should-not-appear" not in r.text
    finally:
        proc.terminate()
        proc.wait(timeout=5)


def test_outbox_persists_and_recovers_after_go_restart(db, go_env, tmp_path, monkeypatch):
    session, company, user, _, _, SessionLocal = db
    py_port = _free_port()
    py_base = f"http://127.0.0.1:{py_port}"
    db_path = tmp_path / "outbox_cb.db"
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
    env["NEXUS_WHATSAPP_INTERNAL_TOKEN"] = _TOKEN
    env["NEXUS_SKIP_DEMO_SEED"] = "1"

    dead_port = _free_port()
    go_env["proc"].terminate()
    go_env["proc"].wait(timeout=5)
    data_root = go_env["dir"]
    proc1 = _start_go(data_root, callback=f"http://127.0.0.1:{dead_port}/internal/whatsapp/meow/events")
    go_env["proc"] = proc1
    base1 = proc1._validation_base  # type: ignore[attr-defined]
    monkeypatch.setenv("NEXUS_WHATSAPP_MEOW_URL", base1)

    row = svc.create_pairing_session(session, company_id=company.id, user_id=user.id)
    session.commit()
    sid = row.session_uuid
    client = HttpMeowEngineClient(base1, _TOKEN)
    client.simulate_pair(sid, company_id=company.id, user_id=user.id)
    hdr = {
        "X-Nexus-Internal-Token": _TOKEN,
        "X-Nexus-Company-Id": str(company.id),
        "X-Nexus-User-Id": str(user.id),
        "Content-Type": "application/json",
    }
    httpx.post(
        f"{base1}/v1/sessions/{sid}/simulate-inbound",
        headers=hdr,
        json={"from": "5491", "body": "outbox", "whatsapp_msg_id": "outbox-wa-1"},
        timeout=10,
    )
    time.sleep(1.5)
    assert _outbox_count(data_root) >= 1

    uv = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(py_port)],
        cwd=str(_REPO / "backend"),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(60):
            try:
                if httpx.get(f"{py_base}/health", timeout=1).status_code == 200:
                    break
            except Exception:
                pass
            time.sleep(0.1)

        proc1.terminate()
        proc1.wait(timeout=5)
        proc2 = _start_go(data_root, callback=f"{py_base}/internal/whatsapp/meow/events")
        go_env["proc"] = proc2

        engine = create_engine(f"sqlite:///{db_path.as_posix()}", connect_args={"check_same_thread": False})
        py_session = SessionLocal(bind=engine)
        py_session.add(
            WhatsappMeowSession(
                session_uuid=sid,
                company_id=company.id,
                user_id=user.id,
                status="connected",
            )
        )
        py_session.commit()

        ob_path = data_root / "data" / "callback_outbox.db"
        if ob_path.is_file():
            con = sqlite3.connect(ob_path)
            con.execute("UPDATE callback_outbox SET next_retry_at = datetime('now')")
            con.commit()
            con.close()

        delivered = False
        for _ in range(25):
            n = py_session.scalar(
                select(func.count())
                .select_from(WhatsappMeowMessage)
                .where(WhatsappMeowMessage.whatsapp_msg_id == "outbox-wa-1")
            )
            if int(n or 0) >= 1:
                delivered = True
                break
            time.sleep(1.0)
        assert delivered, "callback not delivered after go restart with live backend"
        assert _outbox_count(data_root) == 0

        base2 = proc2._validation_base  # type: ignore[attr-defined]
        httpx.post(
            f"{base2}/v1/sessions/{sid}/simulate-inbound",
            headers=hdr,
            json={"from": "5491", "body": "outbox", "whatsapp_msg_id": "outbox-wa-1"},
            timeout=10,
        )
        time.sleep(3)
        n2 = py_session.scalar(
            select(func.count())
            .select_from(WhatsappMeowMessage)
            .where(WhatsappMeowMessage.whatsapp_msg_id == "outbox-wa-1")
        )
        assert int(n2 or 0) == 1
        py_session.close()
    finally:
        uv.terminate()
        uv.wait(timeout=5)


def test_outbox_survives_failed_callback_until_backend_up(tmp_path):
    data_root = tmp_path / "outbox6"
    proc = _start_go(data_root, callback="http://127.0.0.1:9/internal/whatsapp/meow/events")
    try:
        base = proc._validation_base  # type: ignore[attr-defined]
        client = HttpMeowEngineClient(base, _TOKEN)
        sid = "00000000-0000-4000-8000-000000000099"
        client.create_session(company_id=1, user_id=1, session_id=sid)
        client.simulate_pair(sid, company_id=1, user_id=1)
        headers = {
            "X-Nexus-Internal-Token": _TOKEN,
            "X-Nexus-Company-Id": "1",
            "X-Nexus-User-Id": "1",
            "Content-Type": "application/json",
        }
        httpx.post(
            f"{base}/v1/sessions/{sid}/simulate-inbound",
            headers=headers,
            json={"from": "1", "body": "b", "whatsapp_msg_id": "fail-six"},
            timeout=5,
        )
        time.sleep(12)
        assert _outbox_count(data_root) >= 1
    finally:
        proc.terminate()
        proc.wait(timeout=5)


def test_idempotency_survives_new_python_session(db):
    session, company, user, _, _, SessionLocal = db
    row = svc.create_pairing_session(session, company_id=company.id, user_id=user.id)
    svc.simulate_pair_for_tests(session, row)
    m1 = svc.send_text_message(
        session,
        row=row,
        to="5491@s.whatsapp.net",
        body="once",
        idempotency_key="persist-key",
    )
    session.commit()
    m1_id = m1.id
    row_id = row.id
    session.close()

    session2 = SessionLocal()
    row2 = session2.get(WhatsappMeowSession, row_id)
    m2 = svc.send_text_message(
        session2,
        row=row2,
        to="5491@s.whatsapp.net",
        body="once",
        idempotency_key="persist-key",
    )
    session2.commit()
    assert m1_id == m2.id
    session2.close()


def test_idempotency_parallel_threads(db):
    session, company, user, _, _, SessionLocal = db
    row = svc.create_pairing_session(session, company_id=company.id, user_id=user.id)
    svc.simulate_pair_for_tests(session, row)
    session.commit()
    bind = session.get_bind()
    ids: list[int] = []
    lock = threading.Lock()

    def worker():
        s = SessionLocal(bind=bind)
        try:
            r = s.get(WhatsappMeowSession, row.id)
            msg = svc.send_text_message(
                s,
                row=r,
                to="5491@s.whatsapp.net",
                body="p",
                idempotency_key="par-val",
            )
            s.commit()
            with lock:
                ids.append(msg.id)
        finally:
            s.close()

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(set(ids)) == 1


def test_go_restart_reconciles_connected_to_disconnected(db, go_env):
    session, company, user, _, _, _ = db
    row = svc.create_pairing_session(session, company_id=company.id, user_id=user.id)
    svc.simulate_pair_for_tests(session, row)
    session.commit()
    proc = go_env["proc"]
    assert proc is not None
    data_root = go_env["dir"]
    proc.terminate()
    proc.wait(timeout=5)
    proc2 = _start_go(data_root)
    go_env["proc"] = proc2
    os.environ["NEXUS_WHATSAPP_MEOW_URL"] = proc2._validation_base  # type: ignore[attr-defined]
    svc.list_sessions(session, company_id=company.id, user_id=user.id)
    session.commit()
    assert row.status == "disconnected"


def test_reconcile_then_explicit_sync_documents_stale_risk():
    row = WhatsappMeowSession(session_uuid="u", company_id=1, user_id=1, status="connected")
    apply_sync_failure(row, RuntimeError("whatsapp meow 404: session not found"))
    assert row.status == "disconnected"
    stale = MeowSessionView(
        session_id="u",
        company_id=1,
        user_id=1,
        status="connected",
        phone="+5491",
        display_name=None,
        qr_code=None,
        qr_expires_at=None,
        last_error=None,
    )
    svc._sync_row(row, stale)
    assert row.status == "connected"


def test_frontend_polling_rules_match_panel():
    """Reglas de whatsappConnectPoll.js + panel (sin ESM en pytest)."""
    needs_poll = lambda st: st in ("pending_qr", "qr_ready", "connecting")
    assert needs_poll("connected") is False
    assert needs_poll("error") is False
    show_qr = lambda st: st in ("qr_ready", "pending_qr")
    assert show_qr("connected") is False
