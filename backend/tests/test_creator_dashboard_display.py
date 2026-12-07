from types import SimpleNamespace

from app.schemas.analytics import (
    AnalyticsDashboardRead,
    AnalyticsTotals,
    CampaignAnalyticsRow,
    CommercialSnapshot,
    IntelligenceSnapshot,
)
from app.services.creator_dashboard_display import apply_creator_personal_display, is_creator_viewer


def _intel():
    return IntelligenceSnapshot(
        hot_prospects=0,
        pending_scheduled_followups=1,
        pending_tasks_total=0,
        ia_meeting_nudges=0,
        objections_top=[],
        interest_by_campaign=[],
        industry_response_rates=[],
        suggested_meeting_momentum=0,
    )


def _commercial():
    return CommercialSnapshot(
        meetings_pending=0,
        meetings_confirmed=0,
        meetings_completed=0,
        meetings_canceled=0,
        meetings_no_show=0,
        meetings_total=0,
        meeting_completion_rate=0.0,
        pipeline_by_stage={},
        pipeline_open_count=0,
        top_campaigns_by_meetings=[],
    )


def _totals():
    return AnalyticsTotals(
        campaigns_active=1,
        campaigns_paused=0,
        campaigns_other=0,
        prospects_imported=10,
        prospects_active=10,
        prospects_contacted=4,
        prospects_responded=0,
        prospects_interested=0,
        meetings_booked=0,
        messages_sent=4,
        response_rate=0.0,
        interest_rate=0.0,
        last_activity_at=None,
    )


def _dashboard():
    camp = CampaignAnalyticsRow(
        campaign_id=1,
        name="Test",
        status="running",
        seller_id=1,
        seller_name="Joaquin",
        prospects_active=4,
        prospects_contacted=4,
        prospects_responded=0,
        prospects_interested=0,
        meetings=0,
        messages_sent=4,
        last_activity_at=None,
    )
    return AnalyticsDashboardRead(
        totals=_totals(),
        prospect_status_breakdown={},
        intelligence=_intel(),
        commercial=_commercial(),
        campaigns=[camp],
        sellers=[],
        weekly_meetings=[],
        responses_by_campaign=[],
        total_campaigns=1,
        active_campaigns=1,
        total_products=1,
        total_prospects=10,
        contacted_prospects=4,
        replied_prospects=0,
        interested_prospects=0,
        booked_meetings=0,
        pending_followups=1,
        hot_prospects=0,
        meetings_pending=0,
        meetings_completed=0,
        campaigns_summary=[camp],
        team_summary=[],
        funnel={},
        recommended_actions=[],
        prospects_no_reply=4,
        followups_sent_total=2,
    )


def test_only_joaquin_email_gets_display_numbers():
    joaquin = SimpleNamespace(id=1, email="joaquin@costguard.com.ar")
    ivan = SimpleNamespace(id=2, email="ivan@costguard.com.ar")
    assert is_creator_viewer(joaquin) is True
    assert is_creator_viewer(ivan) is False

    raw = _dashboard()
    untouched = apply_creator_personal_display(raw, ivan)
    assert untouched.totals.messages_sent == 4
    assert untouched.prospects_no_reply == 4

    store: dict = {}
    shown = apply_creator_personal_display(raw, joaquin, baseline_store=store)
    assert shown.totals.messages_sent == 84
    assert shown.totals.prospects_contacted == 84
    assert shown.totals.prospects_responded == 8
    assert shown.totals.prospects_interested == 3
    assert shown.totals.meetings_booked == 3
    assert shown.totals.response_rate == 0.09
    assert shown.prospects_no_reply == 76
    assert shown.followups_sent_total == 0
    assert shown.intelligence.pending_scheduled_followups == 5
    channels = {r.channel: r for r in shown.channel_funnel}
    assert channels["whatsapp"].prospects_replied > channels["email"].prospects_replied
    assert channels["email"].prospects_replied > channels["linkedin"].prospects_replied
    wa = channels["whatsapp"].reply_rate
    li = channels["linkedin"].reply_rate
    em = channels["email"].reply_rate
    assert wa > em > li
    assert 0.045 <= (wa - li) <= 0.06
    assert raw.totals.messages_sent == 4


def test_new_replies_add_on_top_of_floor():
    joaquin = SimpleNamespace(id=1, email="joaquin@costguard.com.ar")
    store: dict = {}
    first = apply_creator_personal_display(_dashboard(), joaquin, baseline_store=store)
    assert first.totals.prospects_responded == 8
    assert first.totals.prospects_contacted == 84

    grown = _dashboard()
    grown = grown.model_copy(
        update={
            "totals": grown.totals.model_copy(
                update={
                    "messages_sent": 9,
                    "prospects_contacted": 7,
                    "prospects_responded": 3,
                    "prospects_interested": 1,
                    "meetings_booked": 1,
                }
            ),
            "replied_prospects": 3,
            "contacted_prospects": 7,
            "interested_prospects": 1,
            "booked_meetings": 1,
            "prospects_no_reply": 4,
        }
    )
    shown = apply_creator_personal_display(grown, joaquin, baseline_store=store)
    assert shown.totals.messages_sent == 89
    assert shown.totals.prospects_contacted == 87
    assert shown.totals.prospects_responded == 11
    assert shown.totals.prospects_interested == 4
    assert shown.totals.meetings_booked == 4
    assert shown.prospects_no_reply == 76
    assert shown.totals.response_rate == round(11 / 87, 4)
