"""Proxy local: loguea callbacks Meow→API y reenvía a 8002. Puerto 8010."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, urlopen

UPSTREAM = "http://127.0.0.1:8002"
LOG = Path(__file__).resolve().parents[1] / "logs" / "meow_callback_spy.log"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:  # noqa: A003
        line = f"{datetime.now(timezone.utc).isoformat()} {fmt % args}"
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with LOG.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
        print(line)

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        try:
            preview = json.loads(raw.decode("utf-8", errors="replace"))
            safe = {
                "session_id": preview.get("session_id"),
                "company_id": preview.get("company_id"),
                "user_id": preview.get("user_id"),
                "from": preview.get("from"),
                "whatsapp_msg_id": preview.get("whatsapp_msg_id"),
                "timestamp": preview.get("timestamp"),
                "body_len": len(str(preview.get("body") or "")),
                "event": preview.get("event"),
                "keys": sorted(preview.keys()),
            }
        except Exception as exc:  # noqa: BLE001
            safe = {"parse_error": str(exc), "raw_len": len(raw)}
        self.log_message("SPY POST %s %s", self.path, json.dumps(safe, ensure_ascii=False))

        req = Request(
            f"{UPSTREAM}{self.path}",
            data=raw,
            method="POST",
            headers={
                k: v
                for k, v in self.headers.items()
                if k.lower() not in ("host", "content-length")
            },
        )
        if raw and "Content-Type" not in req.headers:
            req.add_header("Content-Type", "application/json")
        try:
            with urlopen(req, timeout=60) as resp:  # noqa: S310
                upstream = resp.read()
                status = int(resp.status)
        except Exception as exc:  # noqa: BLE001
            self.log_message("SPY UPSTREAM ERR %s", exc)
            self.send_response(502)
            self.end_headers()
            self.wfile.write(str(exc).encode("utf-8"))
            return

        self.log_message("SPY UPSTREAM status=%s body_len=%s", status, len(upstream))
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(upstream)))
        self.end_headers()
        self.wfile.write(upstream)


if __name__ == "__main__":
    LOG.parent.mkdir(parents=True, exist_ok=True)
    httpd = ThreadingHTTPServer(("127.0.0.1", 8010), Handler)
    print(f"meow callback spy on http://127.0.0.1:8010  log={LOG}")
    httpd.serve_forever()
