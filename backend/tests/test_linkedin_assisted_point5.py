"""Punto 5: mark-sent, cola, dedupe inbound, secuencia (sin LinkedIn real)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.models.prospect import Prospect
from app.services import linkedin_assisted_service as las
from app.services.linkedin_inbound_sync import register_linkedin_inbound
from app.services.prospect_sequence import TOUCH_ENVIADO, TOUCH_GENERADO, _touch_log


def _prospect(**kw) -> Prospect:
    base = dict(
        id=42,
        company_id=1,
        campaign_id=7,
        name="Ada Lovelace",
        company_name="Acme",
        linkedin_url="https://www.linkedin.com/in/ada-lovelace/",
        status="imported",
        compatibility_score=80,
        interest_probability=50,
        linkedin_assisted_draft="Hola Ada, ¿coordinamos 10 min?",
        linkedin_assist_status="suggested",
    )
    base.update(kw)
    return Prospect(**base)


def _campaign():
    return SimpleNamespace(id=7, company_id=1, seller_id=6, calendar_link="")


def _mock_db_for_prospect(p):
    db = MagicMock()
    db.scalars.return_value.one_or_none.return_value = p
    claim = MagicMock()
    claim.rowcount = 1
    db.execute.return_value = claim
    db.refresh.side_effect = lambda _obj: None
    return db


@patch("app.services.linkedin_assisted_service._update_group_for_prospect")
@patch("app.services.linkedin_assisted_service._log_activity")
@patch("app.services.linkedin_assisted_service.followup_engine")
@patch("app.services.prospect_sequence.complete_pending_linkedin_sequence_touch", return_value=4)
@patch("app.services.linkedin_sequence_policy.reset_sequence_clock_after_post_connect_dm")
@patch("app.services.linkedin_sequence_policy.clear_post_connect_draft_meta")
@patch("app.services.linkedin_assisted_service._load_campaign")
def test_confirm_sent_requires_draft_on_repeat(
    mock_load,
    _clear,
    _reset,
    _complete,
    mock_fe,
    _log,
    _grp,
):
    mock_load.return_value = _campaign()
    mock_fe.record_ai_outbound = MagicMock()
    mock_fe.should_close_inbound_review_on_outbound = MagicMock(return_value=False)
    p = _prospect()
    db = _mock_db_for_prospect(p)

    with patch.object(las, "_prospect_has_pending_linkedin_inbound", return_value=False):
        las.confirm_linkedin_sent(db, p)
    assert p.linkedin_assisted_draft is None
    assert p.linkedin_sdr_marked_sent_at is not None

    p2 = _prospect(linkedin_assisted_draft=None, linkedin_sdr_marked_sent_at=p.linkedin_sdr_marked_sent_at)
    db2 = _mock_db_for_prospect(p2)
    with pytest.raises(ValueError, match="borrador|confirmado"):
        las.confirm_linkedin_sent(db2, p2)


@patch("app.services.linkedin_assisted_service._update_group_for_prospect")
@patch("app.services.linkedin_assisted_service._log_activity")
@patch("app.services.linkedin_assisted_service.followup_engine")
@patch("app.services.prospect_sequence.complete_pending_linkedin_sequence_touch")
@patch("app.services.linkedin_sequence_policy.reset_sequence_clock_after_post_connect_dm")
@patch("app.services.linkedin_sequence_policy.clear_post_connect_draft_meta")
@patch("app.services.linkedin_assisted_service._load_campaign")
def test_confirm_sent_completes_generado_linkedin_touch(
    mock_load,
    _clear,
    _reset,
    mock_complete,
    mock_fe,
    _log,
    _grp,
):
    mock_load.return_value = _campaign()
    mock_fe.record_ai_outbound = MagicMock()
    mock_fe.should_close_inbound_review_on_outbound = MagicMock(return_value=False)

    def _complete(db, *, prospect, sent_at=None):
        log = _touch_log(prospect)
        if log.get("4", {}).get("status") == TOUCH_GENERADO:
            log["4"]["status"] = TOUCH_ENVIADO
            prospect.sequence_touch_log = json.dumps(log)
            prospect.sequence_fired_milestones = json.dumps([4])
        return 4

    mock_complete.side_effect = _complete
    started = datetime.now(UTC)
    log = {
        "4": {
            "status": TOUCH_GENERADO,
            "channel": "linkedin",
            "body": "Hola Ada",
            "message_body": "Hola Ada",
        }
    }
    p = _prospect(
        sequence_started_at=started,
        sequence_touch_log=json.dumps(log),
        sequence_fired_milestones="[]",
    )
    db = _mock_db_for_prospect(p)

    with patch.object(las, "_prospect_has_pending_linkedin_inbound", return_value=False):
        las.confirm_linkedin_sent(db, p)

    assert _touch_log(p)["4"]["status"] == TOUCH_ENVIADO
    assert "4" in json.loads(p.sequence_fired_milestones or "[]") or 4 in json.loads(
        p.sequence_fired_milestones or "[]"
    )


def test_confirm_sent_responder_without_pending_touch_does_not_reset_clock():
    started = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
    p = _prospect(sequence_started_at=started)
    db = _mock_db_for_prospect(p)
    with patch.object(las, "_load_campaign", return_value=_campaign()), patch.object(
        las, "_update_group_for_prospect"
    ), patch.object(las, "_log_activity"), patch.object(
        las, "_prospect_has_pending_linkedin_inbound", return_value=False
    ), patch(
        "app.services.prospect_sequence.complete_pending_linkedin_sequence_touch",
        return_value=None,
    ) as mock_complete, patch(
        "app.services.linkedin_sequence_policy.reset_sequence_clock_after_post_connect_dm"
    ) as mock_reset, patch(
        "app.services.linkedin_sequence_policy.clear_post_connect_draft_meta"
    ), patch.object(las, "followup_engine") as mock_fe:
        mock_fe.record_ai_outbound = MagicMock()
        mock_fe.should_close_inbound_review_on_outbound = MagicMock(return_value=False)
        las.confirm_linkedin_sent(db, p)

    mock_complete.assert_called_once()
    mock_reset.assert_not_called()
    assert p.sequence_started_at == started


def test_confirm_sent_inbound_reply_does_not_reset_sequence_clock():
    started = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
    p = _prospect(sequence_started_at=started)
    db = _mock_db_for_prospect(p)
    with patch.object(las, "_load_campaign", return_value=_campaign()), patch.object(
        las, "_update_group_for_prospect"
    ), patch.object(las, "_log_activity"), patch.object(
        las, "_prospect_has_pending_linkedin_inbound", return_value=True
    ), patch(
        "app.services.prospect_sequence.complete_pending_linkedin_sequence_touch"
    ) as mock_complete, patch(
        "app.services.linkedin_sequence_policy.reset_sequence_clock_after_post_connect_dm"
    ) as mock_reset, patch(
        "app.services.linkedin_sequence_policy.clear_post_connect_draft_meta"
    ), patch.object(las, "followup_engine") as mock_fe:
        mock_fe.record_ai_outbound = MagicMock()
        mock_fe.should_close_inbound_review_on_outbound = MagicMock(return_value=False)
        las.confirm_linkedin_sent(db, p)

    mock_complete.assert_not_called()
    mock_reset.assert_not_called()
    assert p.sequence_started_at == started


def test_confirm_sent_records_outbound_with_manual_sdr_marker():
    p = _prospect()
    db = _mock_db_for_prospect(p)
    with patch.object(las, "_load_campaign", return_value=_campaign()), patch.object(
        las, "_update_group_for_prospect"
    ), patch.object(las, "_log_activity"), patch(
        "app.services.linkedin_sequence_policy.reset_sequence_clock_after_post_connect_dm"
    ), patch(
        "app.services.linkedin_sequence_policy.clear_post_connect_draft_meta"
    ), patch.object(las, "followup_engine") as mock_fe:
        mock_fe.record_ai_outbound = MagicMock()
        mock_fe.should_close_inbound_review_on_outbound = MagicMock(return_value=False)
        with patch.object(las, "_prospect_has_pending_linkedin_inbound", return_value=False):
            las.confirm_linkedin_sent(db, p)

    added = db.add.call_args[0][0]
    assert added.channel == "linkedin"
    assert added.direction == "outbound"
    assert "enviado por SDR" in added.message


@patch("app.services.linkedin_inbound_sync.process_linkedin_inbound_for_prospect", return_value=False)
def test_register_inbound_duplicate_skips_compose(_proc):
    db = MagicMock()
    prospect = MagicMock(id=10, linkedin_assisted_draft=None)
    campaign = MagicMock(id=4, company_id=1)

    out = register_linkedin_inbound(
        db,
        prospect=prospect,
        campaign=campaign,
        message="Hola",
        linkedin_message_id="dup-1",
    )
    assert out.get("duplicate") is True
    assert out.get("inserted") is False


def test_opt_out_prospect_not_queue_eligible():
    from app.services.multichannel_sequence import SEQUENCE_GROUP_ENCAJONADO
    from app.services.prospect_opt_out import OPT_OUT_OBJECTION

    p = _prospect(
        objection_type=OPT_OUT_OBJECTION,
        sequence_group=SEQUENCE_GROUP_ENCAJONADO,
        linkedin_assisted_draft="No debería salir",
    )
    assert las.is_queue_eligible(p) is False
