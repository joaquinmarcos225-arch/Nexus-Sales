"""Integración HTTP real Python ↔ servicio Go nexus-whatsapp (modo simulate).

Requiere nexus-whatsapp.exe compilado y Go en PATH. No usa WhatsApp real.
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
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
from app.services.whatsapp_meow_client import HttpMeowEngineClient, get_meow_engine_client

_REPO = Path(__file__).resolve().parents[2]
_GO_EXE = _REPO / "services" / "nexus-whatsapp" / "nexus-whatsapp.exe"
_INTEGRATION_TOKEN = "go-integration-internal-token"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_go_health(base: str, token: str, timeout: float = 20.0) -> None:
    deadline = time.time() + timeout
    headers = {"X-Nexus-Internal-Token": token}
    last_err = ""
    while time.time() < deadline:
        try:
            r = httpx.get(f"{base}/health", headers=headers, timeout=2.0)
            if r.status_code == 200 and r.json().get("ok"):
                return
            last_err = f"status={r.status_code} body={r.text[:200]}"
        except Exception as exc:
            last_err = str(exc)
        time.sleep(0.15)
    raise RuntimeError(f"Go service not ready at {base}: {last_err}")


@pytest.fixture
def go_service(tmp_path):
    if not _GO_EXE.is_file():
        pytest.skip(f"Missing Go binary: {_GO_EXE} (run go build)")

    data_dir = tmp_path / "go-wa-data"
    data_dir.mkdir()
    port = _free_port()
    listen = f"127.0.0.1:{port}"
    base = f"http://{listen}"
    env = os.environ.copy()
    env["NEXUS_WHATSAPP_LISTEN"] = listen
    env["NEXUS_WHATSAPP_INTERNAL_TOKEN"] = _INTEGRATION_TOKEN
    env["NEXUS_WHATSAPP_DATA_DIR"] = str(data_dir)
    env["NEXUS_WHATSAPP_SIMULATE"] = "1"
    env.pop("NEXUS_WHATSAPP_NEXUS_CALLBACK_URL", None)

    proc = subprocess.Popen(
        [str(_GO_EXE)],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        cwd=str(_GO_EXE.parent),
    )
    try:
        _wait_go_health(base, _INTEGRATION_TOKEN)
    except Exception:
        proc.kill()
        out = proc.stdout.read(4000).decode(errors="replace") if proc.stdout else ""
        pytest.fail(f"Go failed to start: {out}")

    yield {"base": base, "token": _INTEGRATION_TOKEN, "proc": proc, "data_dir": data_dir}

    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()


@pytest.fixture
def go_env(monkeypatch, go_service):
    monkeypatch.setenv("NEXUS_WHATSAPP_MEOW_URL", go_service["base"])
    monkeypatch.setenv("NEXUS_WHATSAPP_INTERNAL_TOKEN", go_service["token"])
    monkeypatch.setenv("NEXUS_WHATSAPP_SIMULATE", "1")
    monkeypatch.delenv("NEXUS_WHATSAPP_NEXUS_CALLBACK_URL", raising=False)


@pytest.fixture
def db(go_env, tmp_path):
    dbfile = tmp_path / "pytest_meow.db"
    engine = create_engine(
        f"sqlite:///{dbfile.as_posix()}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    company_a = Company(name="Co A", plan="starter", employee_count=5)
    session.add(company_a)
    session.flush()
    user_a1 = User(
        company_id=company_a.id,
        email="a1@test.com",
        first_name="A1",
        last_name="X",
        name="A1 X",
        role=UserRole.sdr.value,
        password_hash="x",
    )
    user_a2 = User(
        company_id=company_a.id,
        email="a2@test.com",
        first_name="A2",
        last_name="X",
        name="A2 X",
        role=UserRole.sdr.value,
        password_hash="x",
    )
    session.add_all([user_a1, user_a2])
    session.flush()
    company_b = Company(name="Co B", plan="starter", employee_count=3)
    session.add(company_b)
    session.flush()
    user_b = User(
        company_id=company_b.id,
        email="b@test.com",
        first_name="B",
        last_name="Y",
        name="B Y",
        role=UserRole.sdr.value,
        password_hash="x",
    )
    session.add(user_b)
    session.commit()
    yield session, company_a, user_a1, user_a2, company_b, user_b
    session.close()


def test_go_health_is_public(go_service):
    r = httpx.get(f"{go_service['base']}/health", timeout=5.0)
    assert r.status_code == 200
    assert r.json().get("ok") is True


def test_go_auth_rejects_bad_token(go_service):
    r = httpx.get(
        f"{go_service['base']}/v1/tenants/1/1/sessions",
        headers={"X-Nexus-Internal-Token": "wrong"},
        timeout=5.0,
    )
    assert r.status_code == 401


def test_python_go_full_pairing_flow(db, go_env):
    session, company, user, _, _, _ = db
    row = svc.create_pairing_session(session, company_id=company.id, user_id=user.id, label="line1")
    view = svc.fetch_qr(session, row)
    session.commit()
    assert view.qr_code
    assert row.status == "qr_ready"

    paired = svc.simulate_pair_for_tests(session, row)
    session.commit()
    assert paired.status == "connected"
    assert row.phone_e164

    msg = svc.send_text_message(
        session,
        row=row,
        to="5491112223333@s.whatsapp.net",
        body="hola go",
        idempotency_key="idem-go-1",
    )
    session.commit()
    assert msg.status == "sent"
    assert msg.whatsapp_msg_id

    svc.disconnect_session(session, row)
    session.commit()
    assert row.status == "disconnected"


def test_go_down_surfaces_error(db, go_env, monkeypatch):
    session, company, user, _, _, _ = db
    monkeypatch.setenv("NEXUS_WHATSAPP_MEOW_URL", "http://127.0.0.1:9")
    with pytest.raises(Exception):
        svc.create_pairing_session(session, company_id=company.id, user_id=user.id)


def test_tenant_isolation_python_layer(db, go_env):
    session, company_a, user_a, _, company_b, user_b = db
    row_b = svc.create_pairing_session(session, company_id=company_b.id, user_id=user_b.id)
    session.commit()
    assert (
        svc.get_session_for_tenant(
            session,
            company_id=company_a.id,
            user_id=user_a.id,
            session_uuid=row_b.session_uuid,
        )
        is None
    )


def test_two_users_same_company_multiple_sessions(db, go_env):
    session, company, user_a1, user_a2, _, _ = db
    r1 = svc.create_pairing_session(session, company_id=company.id, user_id=user_a1.id)
    r2 = svc.create_pairing_session(session, company_id=company.id, user_id=user_a2.id)
    r1b = svc.create_pairing_session(session, company_id=company.id, user_id=user_a1.id)
    session.commit()
    assert r1.session_uuid != r2.session_uuid != r1b.session_uuid
    listed_a1 = svc.list_sessions(session, company_id=company.id, user_id=user_a1.id)
    assert len(listed_a1) == 2


def test_go_tokenless_http_client_rejected(go_service):
    bad = HttpMeowEngineClient(go_service["base"], "not-the-token")
    with pytest.raises(RuntimeError, match="401"):
        bad.get_session("does-not-exist", company_id=1, user_id=1)


def test_idempotency_across_python_and_go(db, go_env):
    session, company, user, _, _, _ = db
    row = svc.create_pairing_session(session, company_id=company.id, user_id=user.id)
    svc.simulate_pair_for_tests(session, row)
    m1 = svc.send_text_message(
        session,
        row=row,
        to="5491@s.whatsapp.net",
        body="x",
        idempotency_key="same-key",
    )
    m2 = svc.send_text_message(
        session,
        row=row,
        to="5491@s.whatsapp.net",
        body="x",
        idempotency_key="same-key",
    )
    session.commit()
    assert m1.id == m2.id
    assert m1.whatsapp_msg_id == m2.whatsapp_msg_id


def test_concurrent_send_same_idempotency_key(db, go_env):
    session, company, user, _, _, _ = db
    row = svc.create_pairing_session(session, company_id=company.id, user_id=user.id)
    svc.simulate_pair_for_tests(session, row)
    session.commit()
    session_uuid = row.session_uuid
    cid, uid = int(company.id), int(user.id)
    client = get_meow_engine_client()
    assert client is not None
    to = "5491@s.whatsapp.net"

    def send_once():
        return client.send_text(
            session_uuid,
            company_id=cid,
            user_id=uid,
            to=to,
            body="race",
            idempotency_key="race-key-go",
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = [f.result() for f in [pool.submit(send_once) for _ in range(4)]]
    assert len({r.whatsapp_msg_id for r in results if r.whatsapp_msg_id}) == 1


def test_inbound_dedup_via_internal_route(db, go_env):
    from app.database.session import get_db

    session, company, user, _, _, _ = db
    row = svc.create_pairing_session(session, company_id=company.id, user_id=user.id)
    session.commit()

    def _db():
        yield session

    app.dependency_overrides[get_db] = _db
    try:
        client = TestClient(app)
        payload = {
            "session_id": row.session_uuid,
            "company_id": company.id,
            "user_id": user.id,
            "from": "5491",
            "body": "in",
            "whatsapp_msg_id": "wa-dedup-go",
        }
        headers = {"X-Nexus-Internal-Token": _INTEGRATION_TOKEN}
        r1 = client.post("/internal/whatsapp/meow/events", json=payload, headers=headers)
        r2 = client.post("/internal/whatsapp/meow/events", json=payload, headers=headers)
        assert r1.status_code == 200
        assert r2.status_code == 200
    finally:
        app.dependency_overrides.clear()
    count = session.scalar(
        select(func.count())
        .select_from(WhatsappMeowMessage)
        .where(WhatsappMeowMessage.whatsapp_msg_id == "wa-dedup-go")
    )
    assert int(count or 0) == 1


def test_go_simulate_inbound_callback_to_python(go_env, go_service, tmp_path, monkeypatch):
    """Go POST real al webhook interno de Python (uvicorn en puerto efímero)."""
    db_path = tmp_path / "callback.db"
    py_port = _free_port()
    py_base = f"http://127.0.0.1:{py_port}"
    callback = f"{py_base}/internal/whatsapp/meow/events"
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
    env["NEXUS_WHATSAPP_INTERNAL_TOKEN"] = _INTEGRATION_TOKEN
    env["NEXUS_WHATSAPP_SIMULATE"] = "1"
    env["NEXUS_SKIP_DEMO_SEED"] = "1"

    uvicorn = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(py_port),
        ],
        cwd=str(_REPO / "backend"),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    go_cb_port = _free_port()
    go_cb_base = f"http://127.0.0.1:{go_cb_port}"
    go_env_cb = os.environ.copy()
    go_env_cb["NEXUS_WHATSAPP_LISTEN"] = f"127.0.0.1:{go_cb_port}"
    go_env_cb["NEXUS_WHATSAPP_INTERNAL_TOKEN"] = _INTEGRATION_TOKEN
    go_env_cb["NEXUS_WHATSAPP_DATA_DIR"] = str(tmp_path / "go-cb")
    go_env_cb["NEXUS_WHATSAPP_SIMULATE"] = "1"
    go_env_cb["NEXUS_WHATSAPP_NEXUS_CALLBACK_URL"] = callback
    go_proc = subprocess.Popen(
        [str(_GO_EXE)],
        env=go_env_cb,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        cwd=str(_GO_EXE.parent),
    )
    py_session = None
    try:
        deadline = time.time() + 25
        while time.time() < deadline:
            try:
                if httpx.get(f"{py_base}/health", timeout=2.0).status_code == 200:
                    break
            except Exception:
                pass
            time.sleep(0.2)
        else:
            pytest.fail("Python uvicorn did not become ready")
        _wait_go_health(go_cb_base, _INTEGRATION_TOKEN)

        engine = create_engine(
            f"sqlite:///{db_path.as_posix()}",
            connect_args={"check_same_thread": False},
        )
        SessionLocal = sessionmaker(bind=engine)
        py_session = SessionLocal()
        company = Company(name="Cb Co", plan="starter", employee_count=1)
        py_session.add(company)
        py_session.flush()
        user = User(
            company_id=company.id,
            email="cb@test.com",
            first_name="C",
            last_name="B",
            name="C B",
            role=UserRole.sdr.value,
            password_hash="x",
        )
        py_session.add(user)
        py_session.commit()

        client = HttpMeowEngineClient(go_cb_base, _INTEGRATION_TOKEN)
        sid = "cb-session-1"
        client.create_session(company_id=company.id, user_id=user.id, session_id=sid)
        row = WhatsappMeowSession(
            session_uuid=sid,
            company_id=company.id,
            user_id=user.id,
            status="qr_ready",
        )
        py_session.add(row)
        py_session.commit()
        client.simulate_pair(sid, company_id=company.id, user_id=user.id)

        headers = {
            "X-Nexus-Internal-Token": _INTEGRATION_TOKEN,
            "X-Nexus-Company-Id": str(company.id),
            "X-Nexus-User-Id": str(user.id),
            "Content-Type": "application/json",
        }
        r = httpx.post(
            f"{go_cb_base}/v1/sessions/{sid}/simulate-inbound",
            headers=headers,
            json={"from": "5491999", "body": "desde go", "whatsapp_msg_id": "sim-in-cb-1"},
            timeout=10.0,
        )
        assert r.status_code == 202, r.text

        deadline = time.time() + 8
        found = False
        while time.time() < deadline:
            py_session.expire_all()
            n = py_session.scalar(
                select(func.count())
                .select_from(WhatsappMeowMessage)
                .where(WhatsappMeowMessage.whatsapp_msg_id == "sim-in-cb-1")
            )
            if int(n or 0) >= 1:
                found = True
                break
            time.sleep(0.25)
        assert found, "Inbound message not recorded in Python DB after Go callback"
    finally:
        go_proc.terminate()
        go_proc.wait(timeout=5)
        uvicorn.terminate()
        uvicorn.wait(timeout=5)
        if py_session is not None:
            py_session.close()


def test_go_restart_loses_simulate_sessions_db_stale(db, go_env, go_service, monkeypatch):
    session, company, user, _, _, _ = db
    row = svc.create_pairing_session(session, company_id=company.id, user_id=user.id)
    svc.simulate_pair_for_tests(session, row)
    session.commit()
    assert row.status == "connected"

    go_service["proc"].terminate()
    go_service["proc"].wait(timeout=5)
    port = _free_port()
    env = os.environ.copy()
    env["NEXUS_WHATSAPP_LISTEN"] = f"127.0.0.1:{port}"
    env["NEXUS_WHATSAPP_INTERNAL_TOKEN"] = _INTEGRATION_TOKEN
    env["NEXUS_WHATSAPP_DATA_DIR"] = str(go_service["data_dir"])
    env["NEXUS_WHATSAPP_SIMULATE"] = "1"
    new_proc = subprocess.Popen([str(_GO_EXE)], env=env, cwd=str(_GO_EXE.parent))
    base = f"http://127.0.0.1:{port}"
    _wait_go_health(base, _INTEGRATION_TOKEN)
    go_service["proc"] = new_proc
    go_service["base"] = base
    monkeypatch.setenv("NEXUS_WHATSAPP_MEOW_URL", base)

    svc.list_sessions(session, company_id=company.id, user_id=user.id)
    session.commit()
    assert row.status == "disconnected"
    assert row.last_error


def test_send_not_connected_reports_failed_not_sent(db, go_env):
    session, company, user, _, _, _ = db
    row = svc.create_pairing_session(session, company_id=company.id, user_id=user.id)
    session.commit()
    msg = svc.send_text_message(
        session,
        row=row,
        to="5491@s.whatsapp.net",
        body="nope",
        idempotency_key=None,
    )
    session.commit()
    assert msg.status == "failed"
    assert not msg.whatsapp_msg_id or msg.error


def test_cross_user_cannot_access_peer_session(db, go_env):
    session, company, user_a1, user_a2, _, _ = db
    row = svc.create_pairing_session(session, company_id=company.id, user_id=user_a1.id)
    session.commit()
    assert (
        svc.get_session_for_tenant(
            session,
            company_id=company.id,
            user_id=user_a2.id,
            session_uuid=row.session_uuid,
        )
        is None
    )


GO_LOAD_TIMINGS: dict[int, float] = {}


@pytest.mark.parametrize("count", [10, 50, 100, 200])
def test_go_simulate_session_creation_load(db, go_env, count):
    session, company, user, _, _, _ = db
    client = get_meow_engine_client()
    assert client is not None
    t0 = time.perf_counter()
    ids = []
    for i in range(count):
        sid = f"load-{count}-{i}-{time.time_ns()}"
        view = client.create_session(company_id=company.id, user_id=user.id, session_id=sid)
        ids.append(view.session_id)
    elapsed = time.perf_counter() - t0
    GO_LOAD_TIMINGS[count] = elapsed
    assert len(ids) == count
    assert elapsed < 120.0, f"create {count} sessions took {elapsed:.2f}s"


def test_go_list_tenant_performance(db, go_env):
    session, company, user, _, _, _ = db
    client = get_meow_engine_client()
    assert client is not None
    for i in range(20):
        client.create_session(company_id=company.id, user_id=user.id, session_id=f"lt-{i}")
    t0 = time.perf_counter()
    listed = client.list_tenant(company.id, user.id)
    elapsed = time.perf_counter() - t0
    assert len(listed) >= 20
    assert elapsed < 2.0
