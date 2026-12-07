"""Prod repair: LI omitido por TTL + WA regenerado → restaurar LI, sacar WA.

Para campañas plan LI→WA donde el Día 1 quedó omitido sin mark-sent pero el SDR
aún tiene (o debería tener) el borrador LinkedIn, y el Día 4 WA se encoló solo.
"""

from __future__ import annotations

import json
import sys

from app.database.session import SessionLocal
from app.models.campaign import Campaign
from app.models.prospect import Prospect
from app.services.prospect_sequence import (
    TOUCH_GENERADO,
    TOUCH_OMITIDO,
    TOUCH_PENDIENTE,
    _clear_assisted_live_queue,
    _playbook_step,
    _set_touch_entry,
    _touch_log,
    compute_next_touch,
)


def main(campaign_id: int = 2) -> int:
    db = SessionLocal()
    restored_li = 0
    cleared_wa = 0
    samples: list[str] = []
    try:
        camp = db.get(Campaign, campaign_id)
        rows = db.query(Prospect).filter(Prospect.campaign_id == campaign_id).all()
        for p in rows:
            log = _touch_log(p)
            d1 = log.get("1") if isinstance(log.get("1"), dict) else {}
            d4 = log.get("4") if isinstance(log.get("4"), dict) else {}
            li_omitted = (d1.get("status") == TOUCH_OMITIDO) and not (
                d1.get("sdr_marked_sent") or getattr(p, "linkedin_sdr_marked_sent_at", None)
            )
            wa_live = bool((getattr(p, "whatsapp_assisted_draft", None) or "").strip()) or (
                d4.get("status") == TOUCH_GENERADO
                and str(d4.get("channel") or "").lower() == "whatsapp"
            )
            if not (li_omitted or wa_live):
                continue

            body = (
                (d1.get("message_body") or d1.get("body") or "").strip()
                or (getattr(p, "linkedin_assisted_draft", None) or "").strip()
            )
            if li_omitted:
                _set_touch_entry(
                    p,
                    1,
                    status=TOUCH_GENERADO,
                    channel="linkedin",
                    generated_at=d1.get("generated_at"),
                    message_body=body or None,
                    body=body or None,
                    error=None,
                    skip_reason=None,
                    skipped_at=None,
                )
                if body:
                    p.linkedin_assisted_draft = body
                    if not (getattr(p, "linkedin_assist_status", None) or "").strip():
                        p.linkedin_assist_status = "suggested"
                restored_li += 1

            if wa_live or (d4.get("status") == TOUCH_GENERADO):
                _clear_assisted_live_queue(p, "whatsapp")
                step4 = _playbook_step(4, camp)
                ch4 = str(getattr(step4, "channel", None) or d4.get("channel") or "whatsapp")
                if str(ch4).lower() == "whatsapp" and d4.get("status") in (
                    TOUCH_GENERADO,
                    TOUCH_PENDIENTE,
                    TOUCH_OMITIDO,
                ):
                    _set_touch_entry(
                        p,
                        4,
                        status=TOUCH_PENDIENTE,
                        channel="whatsapp",
                        generated_at=None,
                        message_body=None,
                        body=None,
                        error=None,
                    )
                cleared_wa += 1

            next_at, _ = compute_next_touch(p, camp)
            p.next_touch_at = next_at
            if len(samples) < 12:
                samples.append(f"#{p.id} {p.name or ''}")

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
                "campaign_id": campaign_id,
                "restored_linkedin_day1": restored_li,
                "cleared_whatsapp": cleared_wa,
                "samples": samples,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    cid = int(sys.argv[1]) if len(sys.argv) > 1 else 2
    raise SystemExit(main(cid))
