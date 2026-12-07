"""Integración multi-día: secuencia → toque → inbound → pausa; opt-out detiene todo."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from sqlalchemy import func, select

from app.models.outreach import OutreachMessage
from app.models.user import User
from app.services import multichannel_sequence as mseq
from app.services import prospect_opt_out as opt
from app.services import prospect_sequence as seq
from app.services.multichannel_sequence import SEQUENCE_GROUP_ENCAJONADO
from app.services.prospect_sequence import (
    TOUCH_ENVIADO,
    TOUCH_GENERADO,
    _touch_log,
    execute_sequence_touch,
    next_executable_day,
    start_prospect_sequence,
)
from app.services.sequence_touch_scheduler import (
    _prospect_eligible,
    evaluate_scheduled_touch,
    process_campaign_scheduled_touches,
)
from tests.test_explorar import _campaign, _session, _setup
from tests.test_sequence_integration_helpers import install_mock_touch_generation, sequence_ready_prospect

_TOUCH_CONTENT = {
    "day": 1,
    "channel": "email",
    "subject": "Hola",
    "body": "Cuerpo del toque generado para tests.",
    "message_body": "Cuerpo del toque generado para tests.",
}


@pytest.fixture
def mock_touch_generation(monkeypatch):
    install_mock_touch_generation(monkeypatch)


def test_multiday_inbound_pause_blocks_scheduler_and_next_touch(mock_touch_generation):
    db = _session()
    cid, uid = _setup(db)
    user = db.get(User, uid)
    camp = _campaign(db, cid, uid, prospect_count=1)
    p = sequence_ready_prospect(
        db,
        camp,
        uid,
        name="Respondió",
        email="reply@acme.com",
    )
    db.commit()

    start_prospect_sequence(db, user=user, prospect=p)
    db.refresh(p)
    assert _touch_log(p)

    prep = execute_sequence_touch(db, user=user, prospect=p, day=1, scheduled=False)
    assert prep["touch_status"] == TOUCH_ENVIADO
    assert next_executable_day(p, camp) == 4

    inbound_at = datetime.now(UTC)
    db.add(
        OutreachMessage(
            prospect_id=p.id,
            campaign_id=camp.id,
            sender_type="prospect",
            message="Gracias, contame más",
            channel="email",
            direction="inbound",
            created_at=inbound_at,
        )
    )
    p.last_inbound_at = inbound_at
    mseq.on_inbound_pause_sequence(db, p)
    db.commit()
    db.refresh(p)

    assert p.sequence_paused is True
    assert _prospect_eligible(p) is False
    day, reason = evaluate_scheduled_touch(p, campaign=camp)
    assert day is None
    assert reason == "not_eligible"

    with pytest.raises(HTTPException) as exc:
        execute_sequence_touch(db, user=user, prospect=p, day=4, scheduled=False)
    assert exc.value.status_code == 400
    assert "pausada" in str(exc.value.detail).lower()

    stats = process_campaign_scheduled_touches(db, camp, user, max_batch=5)
    assert stats["executed"] == 0
    assert stats["considered"] == 0

    outbound_count = db.scalar(
        select(func.count())
        .select_from(OutreachMessage)
        .where(
            OutreachMessage.prospect_id == p.id,
            OutreachMessage.direction == "outbound",
        )
    )
    assert outbound_count == 1


def test_opt_out_stops_sequence_and_scheduler(mock_touch_generation):
    db = _session()
    cid, uid = _setup(db)
    user = db.get(User, uid)
    camp = _campaign(db, cid, uid, prospect_count=2)
    p = sequence_ready_prospect(
        db,
        camp,
        uid,
        name="Baja",
        email="baja@acme.com",
    )
    db.commit()

    start_prospect_sequence(db, user=user, prospect=p)
    execute_sequence_touch(db, user=user, prospect=p, day=1, scheduled=False)

    with patch("app.services.pipeline_sync.sync_pipeline_from_status"), patch(
        "app.services.ai_decision_log.record_ai_decision"
    ), patch("app.services.multichannel_sequence._append_log"), patch(
        "app.services.crm.exclusions.merge_hits"
    ):
        opt.apply_opt_out(
            db,
            campaign=camp,
            prospect=p,
            channel="email",
            inbound_text="No me escriban más",
        )
    db.commit()
    db.refresh(p)

    assert p.sequence_group == SEQUENCE_GROUP_ENCAJONADO
    assert p.sequence_paused is True
    assert opt.is_suppressed(p) is True
    assert _prospect_eligible(p) is False

    day, reason = evaluate_scheduled_touch(p, campaign=camp)
    assert day is None
    assert reason == "not_eligible"

    with pytest.raises(HTTPException) as exc:
        execute_sequence_touch(db, user=user, prospect=p, day=4, scheduled=False)
    assert exc.value.status_code == 403

    stats = process_campaign_scheduled_touches(db, camp, user, max_batch=5)
    assert stats["executed"] == 0

    outbound_count = db.scalar(
        select(func.count())
        .select_from(OutreachMessage)
        .where(
            OutreachMessage.prospect_id == p.id,
            OutreachMessage.direction == "outbound",
        )
    )
    assert outbound_count == 1
