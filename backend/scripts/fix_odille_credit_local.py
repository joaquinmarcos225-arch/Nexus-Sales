"""Ajuste local: cobrar crédito Odille devuelto por bug + reactivar secuencia coherente."""
import json
from datetime import UTC, datetime

from app.database.session import SessionLocal
from app.models.prospect import Prospect
from app.models.user import User
from app.services.credits import _consume_company_pool_credits, get_user_available_credits

PROSPECT_ID = 65
USER_ID = 14
COMPANY_ID = 1
STARTED_AT = datetime(2026, 11, 1, 21, 16, 34, tzinfo=UTC)
OUTREACH_MSG_ID = 3


def main() -> None:
    db = SessionLocal()
    try:
        user = db.get(User, USER_ID)
        prospect = db.get(Prospect, PROSPECT_ID)
        if user is None or prospect is None:
            print("missing user or prospect")
            return
        before = get_user_available_credits(db, COMPANY_ID, USER_ID)
        print("available_before", before)
        if before < 1:
            print("already at 0 or less — skip charge")
        else:
            _consume_company_pool_credits(
                db,
                COMPANY_ID,
                USER_ID,
                1,
                reason="secuencia individual · Odille (ajuste: devolución errónea post-WhatsApp)",
                actor_user_id=USER_ID,
            )
        if prospect.sequence_started_at is None:
            touch_log = {
                "1": {
                    "status": "enviado",
                    "sent_at": STARTED_AT.isoformat(),
                    "message_id": OUTREACH_MSG_ID,
                    "channel": "whatsapp",
                }
            }
            prospect.sequence_started_at = STARTED_AT
            prospect.sequence_touch_log = json.dumps(touch_log, ensure_ascii=False)
            prospect.sequence_fired_milestones = json.dumps([1])
            prospect.sequence_paused = False
        db.commit()
        after = get_user_available_credits(db, COMPANY_ID, USER_ID)
        print("available_after", after)
        db.refresh(prospect)
        print("sequence_started_at", prospect.sequence_started_at)
    finally:
        db.close()


if __name__ == "__main__":
    main()
