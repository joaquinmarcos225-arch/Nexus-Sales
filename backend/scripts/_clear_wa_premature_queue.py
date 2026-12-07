"""One-shot: sacar borradores WA prematuros de la cola asistida (prod).

- Limpia whatsapp_assisted_draft / session / status (si no está enviado).
- Si el toque WA en sequence_touch_log está en 'generado' sin envío real,
  lo vuelve a 'pendiente' para que se regenere el día de calendario correcto.
"""

from __future__ import annotations

import json
import sys

from app.database.session import SessionLocal
from app.models.prospect import Prospect
from app.services.prospect_sequence import (
    TOUCH_ENVIADO,
    TOUCH_GENERADO,
    TOUCH_PENDIENTE,
    TOUCH_RESPONDIDO,
    _clear_assisted_live_queue,
    _playbook_step,
    _set_touch_entry,
    _touch_log,
    compute_next_touch,
)


def _wa_touch_was_sent(prospect: Prospect, entry: dict) -> bool:
    if entry.get("sdr_marked_sent") or entry.get("whatsapp_assisted_sent"):
        return True
    if getattr(prospect, "whatsapp_sdr_marked_sent_at", None):
        return True
    if entry.get("status") in (TOUCH_ENVIADO, TOUCH_RESPONDIDO):
        return True
    return False


def main() -> int:
    db = SessionLocal()
    cleared_drafts = 0
    reset_touches = 0
    samples: list[str] = []
    try:
        rows = db.query(Prospect).all()
        for p in rows:
            had_draft = bool((getattr(p, "whatsapp_assisted_draft", None) or "").strip())
            if had_draft and not getattr(p, "whatsapp_sdr_marked_sent_at", None):
                _clear_assisted_live_queue(p, "whatsapp")
                cleared_drafts += 1
                if len(samples) < 12:
                    samples.append(f"#{p.id} {p.name or ''} camp={p.campaign_id}")

            log = _touch_log(p)
            campaign = getattr(p, "campaign", None)
            changed = False
            for day_key, entry in list(log.items()):
                if not isinstance(entry, dict):
                    continue
                try:
                    day = int(day_key)
                except (TypeError, ValueError):
                    continue
                channel = str(entry.get("channel") or "").strip().lower()
                if not channel:
                    step = _playbook_step(day, campaign)
                    channel = str(getattr(step, "channel", None) or "").strip().lower()
                if channel != "whatsapp":
                    continue
                if entry.get("status") != TOUCH_GENERADO:
                    continue
                if _wa_touch_was_sent(p, entry):
                    continue
                _set_touch_entry(
                    p,
                    day,
                    status=TOUCH_PENDIENTE,
                    generated_at=None,
                    message_body=None,
                    body=None,
                    error=None,
                    channel="whatsapp",
                )
                reset_touches += 1
                changed = True

            if changed or had_draft:
                next_at, _ = compute_next_touch(p, campaign)
                p.next_touch_at = next_at

        db.commit()
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    finally:
        db.close()

    print(
        json.dumps(
            {
                "ok": True,
                "cleared_whatsapp_drafts": cleared_drafts,
                "reset_whatsapp_touches_to_pending": reset_touches,
                "samples": samples,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
