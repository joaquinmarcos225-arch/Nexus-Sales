from fastapi.testclient import TestClient

from app.main import NEXUS_EXTENSION_ORIGINS, app


def test_heartbeat_is_public_and_empty():
    client = TestClient(app)
    res = client.get("/extension/heartbeat", params={"v": "0.20.2", "s": "leyendo", "auth": 1, "wa": 1})
    assert res.status_code == 204
    assert res.content == b""


def test_extension_origin_passes_cors_preflight():
    client = TestClient(app)
    res = client.options(
        "/extension/wa-watch",
        headers={
            "Origin": NEXUS_EXTENSION_ORIGINS[0],
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        },
    )
    assert res.status_code == 200
    assert res.headers.get("access-control-allow-origin") == NEXUS_EXTENSION_ORIGINS[0]
