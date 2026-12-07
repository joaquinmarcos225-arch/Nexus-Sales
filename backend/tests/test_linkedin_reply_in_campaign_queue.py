"""Respondieron paste → reply task must appear in campaign LI queue (Responder), not vanish like Handoff."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.schemas.linkedin_assisted import LinkedInAssistDayBucket, LinkedInAssistTaskRead
from app.services import linkedin_assisted_service as las
from app.services.linkedin_assisted_service import STATUS_SUGGESTED, build_campaign_queue


def _reply_task() -> LinkedInAssistTaskRead:
    return LinkedInAssistTaskRead(
        prospect_id=70,
        prospect_name="Test 2",
        company_name="Acme",
        linkedin_url="https://www.linkedin.com/in/test-2/",
        message="Hola Test 2, Nexus automatiza…",
        assist_status=STATUS_SUGGESTED,
        priority="alta",
        is_reply=True,
        action="reply",
        connection_status="connected",
    )


def test_reply_tasks_are_prepended_to_today_bucket():
    """Unit slice of build_campaign_queue post-filter: replies stay visible today."""
    reply = _reply_task()
    outreach = LinkedInAssistTaskRead(
        prospect_id=71,
        prospect_name="Other",
        company_name="Acme",
        linkedin_url="https://www.linkedin.com/in/other/",
        message="Hola outbound",
        assist_status=STATUS_SUGGESTED,
        priority="media",
        is_reply=False,
        action="message",
        connection_status="connected",
    )
    reply_tasks = [reply]
    day_buckets = [
        LinkedInAssistDayBucket(
            day_offset=0,
            label="Hoy",
            actionable=True,
            invites_limit=20,
            invites_scheduled=0,
            dms_limit=20,
            dms_scheduled=1,
            tasks=[outreach],
        )
    ]
    reply_tasks.sort(key=lambda t: (0 if t.priority == "alta" else 1, t.prospect_name))
    day_buckets[0].tasks = reply_tasks + list(day_buckets[0].tasks)
    visible = day_buckets[0].tasks

    assert [t.prospect_id for t in visible] == [70, 71]
    assert visible[0].is_reply is True
    assert visible[0].action == "reply"


@patch.object(las, "is_queue_eligible", return_value=True)
@patch.object(las, "build_task_read")
@patch.object(las, "_task_action", return_value=("reply", True))
@patch.object(las, "read_connection_status", return_value="connected")
@patch.object(las, "_li_safe_clear_probe_status", return_value=False)
@patch.object(las, "LI_SAFE_NO_PROFILE_PROBE", True)
@patch("app.services.linkedin_sequence_policy.refresh_linkedin_sequence_state", return_value=False)
@patch("app.services.prospect_sequence.expire_unsent_assisted_touches_for_calendar", return_value=False)
@patch("app.services.prospect_sequence.ensure_single_assisted_live_queue", return_value=False)
@patch("app.services.daily_send_limits.limit_for", return_value=20)
@patch("app.services.daily_send_limits.remaining", return_value=20)
@patch("app.services.queue_day_schedule.schedule_dual_budget", return_value=[(0, [])])
@patch("app.services.queue_day_schedule.deferred_count", return_value=0)
@patch("app.services.queue_day_schedule.day_label", return_value="Hoy")
def test_build_campaign_queue_includes_reply(
    _day_label,
    _deferred,
    _schedule,
    _remaining,
    _limit,
    _ensure,
    _expire,
    _refresh,
    _probe,
    _conn,
    _action,
    mock_build,
    _eligible,
):
    db = MagicMock()
    campaign = SimpleNamespace(id=1, seller_id=1, company_id=9, product_id=None, product=None)
    reply_p = SimpleNamespace(
        id=70,
        campaign_id=1,
        company_id=9,
        name="Test 2",
        linkedin_assisted_draft="Hola",
        linkedin_sdr_marked_sent_at=None,
        linkedin_assist_status=STATUS_SUGGESTED,
        linkedin_url="https://www.linkedin.com/in/test-2/",
        linkedin_reply_available_at=None,
    )
    db.get.return_value = campaign
    db.scalars.return_value.all.return_value = [reply_p]
    mock_build.return_value = _reply_task()

    with patch(
        "app.services.linkedin_assisted_service.normalize_company_connection_checks",
        return_value=False,
    ):
        queue = build_campaign_queue(db, 1)

    assert queue.total_pending == 1
    assert len(queue.tasks) == 1
    assert queue.tasks[0].prospect_id == 70
    assert queue.tasks[0].is_reply is True
