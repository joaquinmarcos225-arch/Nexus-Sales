"""LOCAL ONLY: prende el stack completo de Gmail auto (outbound + inbound + ticks).

No cambia defaults de la app: solo upserta claves en backend/.env.
Sin este script (o flags equivalentes), el código sigue en draft / sin ticks Gmail.

Stack mínimo alineado con operational_safety / nexus_scheduler:
  NEXUS_REAL_MODE=1
  NEXUS_AUTOMATION_SCHEDULER=1
  ENABLE_GMAIL_AUTOMATION=1
  NEXUS_AUTO_SEND_ENABLED=1
  NEXUS_INBOUND_AUTO_REPLY=1
"""
from pathlib import Path

ENV = Path(__file__).resolve().parents[1] / ".env"

KEYS = {
    "NEXUS_REAL_MODE": "1",
    "NEXUS_AUTOMATION_SCHEDULER": "1",
    "ENABLE_GMAIL_AUTOMATION": "1",
    "NEXUS_INBOUND_AUTO_REPLY": "1",
    "NEXUS_AUTO_SEND_ENABLED": "1",
    "NEXUS_GMAIL_POLL_INTERVAL_SEC": "45",
    "NEXUS_INBOUND_REPLY_POLL_INTERVAL_SEC": "45",
}


def upsert(text: str, key: str, value: str) -> str:
    lines = text.splitlines()
    out = []
    found = False
    for line in lines:
        if line.startswith(f"{key}=") or line.startswith(f"#{key}="):
            out.append(f"{key}={value}")
            found = True
        else:
            out.append(line)
    if not found:
        out.append(f"{key}={value}")
    return "\n".join(out) + ("\n" if text.endswith("\n") else "")


def main() -> None:
    raw = ENV.read_text(encoding="utf-8") if ENV.is_file() else ""
    for k, v in KEYS.items():
        raw = upsert(raw, k, v)
    ENV.write_text(raw, encoding="utf-8")
    print("updated", ENV)
    print("LOCAL ONLY — reiniciá el backend para tomar los flags.")
    for k, v in KEYS.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
