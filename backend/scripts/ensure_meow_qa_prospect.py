"""
Crea o actualiza un prospecto WA QA (testing) con el mismo teléfono allowlist pero id > histórico.

No modifica prospecto 65: el match inbound usa el id más alto con esos dígitos.
Limpia solo el historial del prospecto QA (no el 65).
"""

from __future__ import annotations

import json
import os
import sys
from datetime import UTC, datetime

from dotenv import load_dotenv
from sqlalchemy import create_engine, delete, select
from sqlalchemy.orm import sessionmaker

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))

QA_NAME = "WA QA Clean"
QA_COMPANY = "WA QA Co"
TEST_DIGITS = "5491154763730"
REFERENCE_PROSPECT_ID = 65


def _reset_qa_prospect_state(prospect) -> None:
    from app.services import meeting_scheduling_extras as extras

    prospect.meeting_scheduling_state = None
    prospect.whatsapp_assisted_draft = None
    prospect.whatsapp_assist_status = "none"
    prospect.email = None
    prospect.email_source = None
    prospect.interest_level = "medium"
    prospect.commercial_state_is_testing = True
    extras.clear_pending_slot(prospect)
    extras.clear_proposed_invite_email(prospect)
    extras.clear_offered_slots(prospect)


def _clear_qa_conversation(db, prospect_id: int) -> None:
    from app.models.inbound_auto_reply_receipt import InboundAutoReplyReceipt
    from app.models.outreach import OutreachMessage

    db.execute(delete(OutreachMessage).where(OutreachMessage.prospect_id == int(prospect_id)))
    db.execute(
        delete(InboundAutoReplyReceipt).where(
            InboundAutoReplyReceipt.prospect_id == int(prospect_id)
        )
    )


def main() -> int:
    from app.database.config import DATABASE_URL
    from app.models.enums import ProspectStatus
    from app.models.prospect import Prospect

    if not DATABASE_URL:
        print("FAIL: DATABASE_URL missing")
        return 1
    engine = create_engine(DATABASE_URL)
    Session = sessionmaker(bind=engine)
    db = Session()

    ref = db.get(Prospect, REFERENCE_PROSPECT_ID)
    if ref is None:
        print(f"FAIL: reference prospect {REFERENCE_PROSPECT_ID} missing")
        return 1

    existing = db.scalars(
        select(Prospect)
        .where(Prospect.company_id == ref.company_id, Prospect.name == QA_NAME)
        .limit(1)
    ).first()

    now = datetime.now(UTC)
    if existing is None:
        p = Prospect(
            company_id=ref.company_id,
            campaign_id=ref.campaign_id,
            name=QA_NAME,
            company_name=QA_COMPANY,
            role="Head of Sales",
            phone=f"+{TEST_DIGITS}",
            whatsapp=f"+{TEST_DIGITS}",
            email=None,
            email_source=None,
            status=ProspectStatus.replied.value,
            compatibility_score=int(getattr(ref, "compatibility_score", None) or 50),
            interest_probability=int(getattr(ref, "interest_probability", None) or 50),
            interest_level="medium",
            owner_user_id=getattr(ref, "owner_user_id", None),
            sequence_started_at=now,
            commercial_state="prospeccion",
            commercial_state_is_testing=True,
            meeting_scheduling_state=None,
            whatsapp_assisted_draft=None,
            whatsapp_assist_status="none",
        )
        db.add(p)
        db.commit()
        db.refresh(p)
        prospect = p
        created = True
    else:
        prospect = existing
        prospect.sequence_started_at = prospect.sequence_started_at or now
        _reset_qa_prospect_state(prospect)
        _clear_qa_conversation(db, prospect.id)
        db.commit()
        db.refresh(prospect)
        created = False

    print(
        json.dumps(
            {
                "created": created,
                "prospect_id": prospect.id,
                "campaign_id": prospect.campaign_id,
                "company_id": prospect.company_id,
                "whatsapp_digits": TEST_DIGITS[-4:],
                "commercial_state_is_testing": bool(prospect.commercial_state_is_testing),
                "reference_prospect_unchanged": REFERENCE_PROSPECT_ID,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
