"""Ticker solo WhatsApp: dispara réplicas inbound cuando vence la espera humana.

No prende Gmail ni NEXUS_AUTOMATION_SCHEDULER. Corre en un hilo del backend
si NEXUS_MEOW_INBOUND_AUTO_SEND=1 (o NEXUS_WA_HUMANIZE_TICK=1).
"""

from __future__ import annotations

import logging
import os
import threading

logger = logging.getLogger(__name__)

_stop = threading.Event()
_thread: threading.Thread | None = None
_TICK_SEC = 5


def _truthy(name: str) -> bool:
    return (os.getenv(name) or "").strip().lower() in ("1", "true", "yes", "on")


def worker_enabled() -> bool:
    raw = (os.getenv("NEXUS_WA_HUMANIZE_TICK") or "").strip()
    if raw:
        return raw.lower() in ("1", "true", "yes", "on")
    return _truthy("NEXUS_MEOW_INBOUND_AUTO_SEND") and _truthy("NEXUS_INBOUND_AUTO_REPLY")


def start_whatsapp_humanize_worker() -> None:
    global _thread
    if not worker_enabled():
        logger.info("WhatsApp humanize worker off.")
        return
    if _thread is not None and _thread.is_alive():
        return
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="wa-humanize", daemon=True)
    _thread.start()
    logger.info("WhatsApp humanize worker on (tick=%ss).", _TICK_SEC)


def shutdown_whatsapp_humanize_worker() -> None:
    global _thread
    _stop.set()
    if _thread is not None:
        _thread.join(timeout=2.0)
    _thread = None


def _loop() -> None:
    from app.database.session import SessionLocal
    from app.services.inbound_auto_reply import process_due_inbound_auto_reply_tasks

    while not _stop.wait(_TICK_SEC):
        try:
            with SessionLocal() as db:
                process_due_inbound_auto_reply_tasks(db, channels={"whatsapp"})
                from app.services.whatsapp_inbound_auto_reply import (
                    recover_unanswered_whatsapp_inbounds,
                )

                recovered = recover_unanswered_whatsapp_inbounds(db)
                if recovered:
                    logger.info("recovered %s unanswered WhatsApp inbound(s)", recovered)
                db.commit()
        except Exception:
            logger.exception("tick whatsapp humanize")
