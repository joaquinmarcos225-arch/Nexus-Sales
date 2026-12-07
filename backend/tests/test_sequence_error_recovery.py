"""Recuperación ante errores temporales, reintentos e idempotencia de toques."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException
from sqlalchemy import func, select

from app.models.outreach import OutreachMessage
from app.models.user import User
from app.services import prospect_sequence as seq
from app.services.prospect_sequence import (
    TOUCH_ENVIADO,
    TOUCH_GENERADO,
    TOUCH_PENDIENTE,
    _mark_touch_openai_pending,
    _touch_log,
    execute_sequence_touch,
    mark_sequence_gmail_touch_sent,
    start_prospect_sequence,
)
from app.services.sequence_gmail_draft_sent import reconcile_prospect_gmail_draft_sents
from tests.test_explorar import _campaign, _session, _setup
from tests.test_sequence_integration_helpers import (
    mock_touch_content,
    sequence_ready_prospect,
)

_OPENAI_RATE_DETAIL = {
    "retryable": True,
    "summary": "OpenAI rate limit excedido. Reintentá en unos segundos.",
    "openai": {
        "retryable": True,
        "error_type": "rate_limit",
        "model": "gpt-test",
        "attempts": 2,
    },
}


def test_openai_rate_limit_leaves_touch_pending_not_failed():
    db = _session()
    cid, uid = _setup(db)
    user = db.get(User, uid)
    camp = _campaign(db, cid, uid, prospect_count=1)
    p = sequence_ready_prospect(
        db,
        camp,
        uid,
        name="Rate",
        email="rate@acme.com",
    )
    start_prospect_sequence(db, user=user, prospect=p)
    db.commit()

    def _rate_limit(db, *, prospect, campaign, product, day, prior):
        raise HTTPException(status_code=429, detail=_OPENAI_RATE_DETAIL)

    from app.services import outreach_metrics as om

    with patch.object(seq, "_generate_real_touch_content", side_effect=_rate_limit), patch.object(
        om, "is_real_mode", return_value=False
    ):
        with pytest.raises(HTTPException) as exc:
            execute_sequence_touch(db, user=user, prospect=p, day=1, scheduled=False)
    assert exc.value.status_code == 429

    entry = _touch_log(p)["1"]
    assert entry.get("status") in (TOUCH_PENDIENTE, TOUCH_GENERADO)
    assert entry.get("openai_last_error")
    assert entry.get("status") != "fallido"


def test_openai_pending_then_success_single_outbound():
    from app.services import outreach_metrics as om

    db = _session()
    cid, uid = _setup(db)
    user = db.get(User, uid)
    camp = _campaign(db, cid, uid, prospect_count=1)
    p = sequence_ready_prospect(
        db,
        camp,
        uid,
        name="Retry",
        email="retry@acme.com",
    )
    start_prospect_sequence(db, user=user, prospect=p)
    _mark_touch_openai_pending(
        p,
        1,
        error_detail=_OPENAI_RATE_DETAIL,
        generation_context={"day": 1, "channel": "email"},
    )
    db.commit()

    calls = {"n": 0}

    def _gen(db, *, prospect, campaign, product, day, prior):
        calls["n"] += 1
        return mock_touch_content(day=int(day), channel="email")

    with patch.object(seq, "_generate_real_touch_content", side_effect=_gen), patch.object(
        om, "is_real_mode", return_value=False
    ):
        out = execute_sequence_touch(db, user=user, prospect=p, day=1, scheduled=False)

    assert out["touch_status"] == TOUCH_ENVIADO
    assert calls["n"] == 1
    count = db.scalar(
        select(func.count())
        .select_from(OutreachMessage)
        .where(
            OutreachMessage.prospect_id == p.id,
            OutreachMessage.direction == "outbound",
        )
    )
    assert count == 1


def test_duplicate_gmail_sent_callback_does_not_double_complete():
    db = _session()
    cid, uid = _setup(db)
    user = db.get(User, uid)
    camp = _campaign(db, cid, uid, prospect_count=1)
    p = sequence_ready_prospect(
        db,
        camp,
        uid,
        name="Gmail",
        email="gmail@acme.com",
        sequence_started_at=datetime.now(UTC),
    )
    seq._set_touch_entry(
        p,
        1,
        status=TOUCH_GENERADO,
        subject="Asunto",
        message_body="Cuerpo",
        body="Cuerpo",
        gmail_draft_id="draft-1",
    )
    db.commit()

    with patch(
        "app.services.sequence_touch_gmail.sequence_email_touch_uses_gmail",
        return_value=True,
    ):
        first = mark_sequence_gmail_touch_sent(
            db, user=user, prospect=p, day=1, auto_detected=True
        )
    assert first["touch_status"] == TOUCH_ENVIADO

    with patch(
        "app.services.sequence_gmail_draft_sent.gmail_draft_status",
        return_value="missing",
    ), patch(
        "app.services.sequence_gmail_draft_sent.draft_touch_was_sent",
        return_value=True,
    ), patch(
        "app.services.sequence_gmail_draft_sent.sequence_email_touch_uses_gmail",
        return_value=True,
    ):
        marked = reconcile_prospect_gmail_draft_sents(
            db,
            user=user,
            campaign=camp,
            prospect=p,
            user_email="sdr@test.com",
            client=MagicMock(),
            access="token",
        )

    assert marked == []
    entry = _touch_log(p)["1"]
    assert entry["status"] == TOUCH_ENVIADO

    with pytest.raises(HTTPException) as exc:
        mark_sequence_gmail_touch_sent(db, user=user, prospect=p, day=1)
    assert exc.value.status_code == 400


def test_repeat_execute_after_sent_advances_without_duplicate_day1():
    from app.services import outreach_metrics as om

    db = _session()
    cid, uid = _setup(db)
    user = db.get(User, uid)
    camp = _campaign(db, cid, uid, prospect_count=1)
    p = sequence_ready_prospect(
        db,
        camp,
        uid,
        name="Dup",
        email="dup@acme.com",
    )
    start_prospect_sequence(db, user=user, prospect=p)

    with patch.object(
        seq, "_generate_real_touch_content", return_value=mock_touch_content(day=1, channel="email")
    ), patch.object(om, "is_real_mode", return_value=False):
        execute_sequence_touch(db, user=user, prospect=p, day=1, scheduled=False)

    with pytest.raises(HTTPException) as exc:
        execute_sequence_touch(db, user=user, prospect=p, day=1, scheduled=False)
    assert exc.value.status_code == 400

    count = db.scalar(
        select(func.count())
        .select_from(OutreachMessage)
        .where(
            OutreachMessage.prospect_id == p.id,
            OutreachMessage.direction == "outbound",
        )
    )
    assert count == 1


def test_failure_after_day1_sent_does_not_rollback_prior_touch():
    from datetime import timedelta

    from app.services import outreach_metrics as om

    db = _session()
    cid, uid = _setup(db)
    user = db.get(User, uid)
    camp = _campaign(db, cid, uid, prospect_count=1)
    p = sequence_ready_prospect(
        db,
        camp,
        uid,
        name="Stage",
        email="stage@acme.com",
        linkedin_url="https://www.linkedin.com/in/stage-test",
    )
    start_prospect_sequence(db, user=user, prospect=p)
    p.sequence_started_at = datetime.now(UTC) - timedelta(days=3)
    db.commit()

    with patch.object(
        seq, "_generate_real_touch_content", return_value=mock_touch_content(day=1, channel="email")
    ), patch.object(om, "is_real_mode", return_value=False):
        execute_sequence_touch(db, user=user, prospect=p, day=1, scheduled=False)

    def _fail_day4(db, *, prospect, campaign, product, day, prior):
        if int(day) == 4:
            raise HTTPException(status_code=502, detail="fallo temporal post-etapa")
        return mock_touch_content(day=int(day), channel="linkedin")

    with patch.object(seq, "_generate_real_touch_content", side_effect=_fail_day4), patch.object(
        om, "is_real_mode", return_value=False
    ):
        with pytest.raises(HTTPException):
            execute_sequence_touch(db, user=user, prospect=p, day=4, scheduled=False)

    assert _touch_log(p)["1"]["status"] == TOUCH_ENVIADO
    assert _touch_log(p)["4"]["status"] == "fallido"
    count = db.scalar(
        select(func.count())
        .select_from(OutreachMessage)
        .where(
            OutreachMessage.prospect_id == p.id,
            OutreachMessage.direction == "outbound",
        )
    )
    assert count == 1
