"""Visibilidad de toques omitidos (_auto_omit_sequence_touch + tracking)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from sqlalchemy import select

from app.models.outreach_task import OutreachTask
from app.models.user import User
from app.services import prospect_sequence as seq
from app.services.prospect_sequence import (
    TOUCH_OMITIDO,
    _auto_omit_sequence_touch,
    _touch_log,
    build_sequence_tracking,
    execute_sequence_touch,
    next_executable_day,
    start_prospect_sequence,
)
from tests.test_explorar import _campaign, _session, _setup
from tests.test_sequence_integration_helpers import sequence_ready_prospect


def _mark_day1_sent(prospect, *, user_id: int) -> None:
    started = prospect.sequence_started_at or datetime.now(UTC)
    seq._set_touch_entry(
        prospect,
        1,
        status="enviado",
        sent_at=started.isoformat(),
        message_body="Hola día 1",
        body="Hola día 1",
        gmail_message_id="gm-test-1",
    )
    seq._append_fired(prospect, 1)


def test_auto_omit_persists_summary_and_sdr_task_for_missing_channel():
    db = _session()
    cid, uid = _setup(db)
    camp = _campaign(db, cid, uid, prospect_count=1)
    p = sequence_ready_prospect(
        db,
        camp,
        uid,
        name="Sin LI",
        email="ana@acme.com",
        sequence_started_at=datetime.now(UTC) - timedelta(days=3),
    )
    _mark_day1_sent(p, user_id=uid)
    db.commit()

    result = _auto_omit_sequence_touch(
        db,
        prospect=p,
        day=4,
        reason="linkedin_sin_dato",
        channel="linkedin",
    )
    db.commit()

    entry = _touch_log(p)["4"]
    assert entry["status"] == TOUCH_OMITIDO
    assert entry["skip_reason"] == "linkedin_sin_dato"
    assert entry.get("contact_attempted") is False
    assert "Nexus no envió mensaje" in entry.get("omit_summary", "")
    assert entry.get("needs_sdr_action") is True
    assert result["contact_attempted"] is False
    assert result["status_label"] == "Omitido · sin contacto"

    task = db.scalars(
        select(OutreachTask).where(
            OutreachTask.prospect_id == p.id,
            OutreachTask.task_kind == "sequence_sdr_hint",
        )
    ).first()
    assert task is not None
    assert "omit" in (task.dedup_key or "")


def test_execute_omit_without_linkedin_shows_tracking_without_contact():
    db = _session()
    cid, uid = _setup(db)
    user = db.get(User, uid)
    camp = _campaign(db, cid, uid, prospect_count=1)
    p = sequence_ready_prospect(
        db,
        camp,
        uid,
        name="Sin LI",
        email="ana@acme.com",
    )
    start_prospect_sequence(db, user=user, prospect=p)
    p.sequence_started_at = datetime.now(UTC) - timedelta(days=3)
    _mark_day1_sent(p, user_id=uid)
    db.commit()

    with patch.object(seq, "_generate_real_touch_content") as gen:
        out = execute_sequence_touch(db, user=user, prospect=p, day=4, scheduled=False)

    gen.assert_not_called()
    assert out.get("omitted") is True
    assert out.get("contact_attempted") is False
    assert "Nexus no envió mensaje" in str(out.get("omit_summary") or out.get("message") or "")

    tracking = out.get("tracking") or build_sequence_tracking(db, prospect=p)
    step4 = next(s for s in tracking["steps"] if s["day"] == 4)
    assert step4["touch_status"] == TOUCH_OMITIDO
    assert step4["status_label"] == "Omitido · sin contacto"
    assert step4["contact_attempted"] is False
    assert step4.get("needs_sdr_action") is True
    assert next_executable_day(p, camp) == 7


def test_legacy_omit_log_backfills_omit_summary_in_tracking():
    from unittest.mock import MagicMock

    log = {
        "7": {
            "status": "omitido",
            "skip_reason": "whatsapp_pendiente",
        }
    }
    prospect = MagicMock()
    prospect.id = 1
    prospect.campaign_id = None
    prospect.sequence_started_at = datetime(2026, 1, 1, tzinfo=UTC)
    prospect.sequence_paused = False
    prospect.sequence_touch_log = json.dumps(log)
    prospect.sequence_playbook_draft = None
    prospect.sequence_fired_milestones = "[]"
    prospect.last_inbound_at = None

    db = MagicMock()
    db.get.return_value = None
    db.scalars.return_value.all.return_value = []

    tracking = build_sequence_tracking(db, prospect=prospect)
    step7 = next(s for s in tracking["steps"] if s["day"] == 7)
    assert "WhatsApp no está habilitado" in step7["omit_summary"]
    assert step7["contact_attempted"] is False
