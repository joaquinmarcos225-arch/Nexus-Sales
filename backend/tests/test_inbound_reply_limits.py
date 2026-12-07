from datetime import UTC, datetime, timedelta

from app.database.base import Base
from app.database.session import SessionLocal, engine
from app.models.outreach import OutreachMessage
from app.models.prospect import Prospect
from app.services.inbound_reply_limits import max_ai_replies_per_sequence, sequence_ai_reply_cap_reached


def test_sequence_ai_reply_cap():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        p = Prospect(
            company_id=1,
            campaign_id=5,
            name="Cap Test",
            company_name="X",
            compatibility_score=50,
            interest_probability=50,
            status="contacted",
            sequence_started_at=datetime.now(UTC) - timedelta(hours=1),
        )
        db.add(p)
        db.flush()
        cap = max_ai_replies_per_sequence()
        for i in range(cap):
            db.add(
                OutreachMessage(
                    prospect_id=p.id,
                    campaign_id=5,
                    sender_type="ai",
                    message=f"reply {i}",
                    channel="whatsapp",
                    direction="outbound",
                )
            )
        db.commit()
        reached, count, lim = sequence_ai_reply_cap_reached(db, p)
        assert reached is True
        assert count >= lim
    finally:
        db.rollback()
        db.close()
