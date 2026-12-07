"""Funnel de conversión por canal y por paso de secuencia."""

from datetime import UTC, datetime

from app.models.enums import ProspectStatus
from app.services.analytics_funnels import (
    assemble_channel_funnel_rows,
    assemble_sequence_step_funnel_rows,
    assemble_variant_funnel_rows,
    attribute_reply_to_step,
    normalize_analytics_channel,
)


def test_normalize_analytics_channel():
    assert normalize_analytics_channel("LI") == "linkedin"
    assert normalize_analytics_channel("gmail") == "email"
    assert normalize_analytics_channel("wa") == "whatsapp"


def test_channel_funnel_reply_and_meeting_rates():
    rows = assemble_channel_funnel_rows(
        sent_by_channel={"linkedin": 40, "email": 80, "whatsapp": 10},
        contacted_by_channel={"linkedin": 20, "email": 40, "whatsapp": 8},
        inbound_by_channel={"linkedin": 6, "email": 4, "whatsapp": 3},
        replied_by_channel={"linkedin": 5, "email": 4, "whatsapp": 3},
        last_inbound_statuses=[
            ("linkedin", ProspectStatus.interested.value),
            ("linkedin", ProspectStatus.meeting_booked.value),
            ("email", ProspectStatus.replied.value),
            ("whatsapp", ProspectStatus.meeting_booked.value),
        ],
    )
    by_ch = {r["channel"]: r for r in rows}
    assert by_ch["linkedin"]["prospects_replied"] == 5
    assert by_ch["linkedin"]["prospects_interested"] == 2
    assert by_ch["linkedin"]["meetings"] == 1
    assert by_ch["linkedin"]["reply_rate"] == 0.25
    assert by_ch["email"]["meetings"] == 0
    assert by_ch["whatsapp"]["meetings"] == 1
    assert by_ch["whatsapp"]["meeting_rate"] == 0.125


def test_channel_funnel_hides_empty_channels():
    rows = assemble_channel_funnel_rows(
        sent_by_channel={"email": 3},
        contacted_by_channel={"email": 2},
        inbound_by_channel={},
        replied_by_channel={},
        last_inbound_statuses=[],
    )
    assert [r["channel"] for r in rows] == ["email"]


def test_attribute_reply_to_last_touch_before_inbound():
    touches = [
        (1, datetime(2026, 3, 1, 12, 0, tzinfo=UTC)),
        (4, datetime(2026, 3, 4, 12, 0, tzinfo=UTC)),
        (7, datetime(2026, 3, 7, 12, 0, tzinfo=UTC)),
    ]
    inbound = datetime(2026, 3, 5, 9, 0, tzinfo=UTC)
    assert attribute_reply_to_step(touches, inbound_at=inbound) == 4


def test_attribute_reply_falls_back_to_last_day_without_inbound_ts():
    touches = [(1, None), (4, None), (7, None)]
    assert attribute_reply_to_step(touches, inbound_at=None) == 7


def test_sequence_step_funnel_rates_and_attribution():
    rows = assemble_sequence_step_funnel_rows(
        prospect_snapshots=[
            {
                "touch_log": {
                    "1": {"status": "enviado", "sent_at": "2026-03-01T12:00:00+00:00"},
                    "4": {"status": "enviado", "sent_at": "2026-03-04T12:00:00+00:00"},
                },
                "last_inbound_at": "2026-03-05T10:00:00+00:00",
                "status": ProspectStatus.interested.value,
            },
            {
                "touch_log": {
                    "1": {"status": "enviado", "sent_at": "2026-03-01T12:00:00+00:00"},
                    "4": {"status": "enviado", "sent_at": "2026-03-04T12:00:00+00:00"},
                    "7": {"status": "enviado", "sent_at": "2026-03-07T12:00:00+00:00"},
                },
                "last_inbound_at": "2026-03-08T10:00:00+00:00",
                "status": ProspectStatus.meeting_booked.value,
            },
            {
                "touch_log": {
                    "1": {"status": "enviado", "sent_at": "2026-03-01T12:00:00+00:00"},
                },
                "last_inbound_at": None,
                "status": ProspectStatus.contacted.value,
            },
        ]
    )
    by_day = {r["day"]: r for r in rows}
    assert by_day[1]["touches_sent"] == 3
    assert by_day[4]["touches_sent"] == 2
    assert by_day[7]["touches_sent"] == 1
    assert by_day[4]["prospects_replied"] == 1
    assert by_day[4]["prospects_interested"] == 1
    assert by_day[4]["meetings"] == 0
    assert by_day[7]["prospects_replied"] == 1
    assert by_day[7]["meetings"] == 1
    assert by_day[7]["meeting_rate"] == 1.0
    assert by_day[1]["prospects_replied"] == 0


def test_sequence_step_normalizes_legacy_day_14_to_13():
    rows = assemble_sequence_step_funnel_rows(
        prospect_snapshots=[
            {
                "touch_log": {
                    "14": {"status": "enviado", "sent_at": "2026-03-14T12:00:00+00:00"},
                },
                "last_inbound_at": "2026-03-15T10:00:00+00:00",
                "status": ProspectStatus.replied.value,
            }
        ]
    )
    by_day = {r["day"]: r for r in rows}
    assert 13 in by_day
    assert by_day[13]["touches_sent"] == 1
    assert by_day[13]["prospects_replied"] == 1
    assert 14 not in by_day


def test_variant_funnel_attributes_reply_to_bank_template():
    rows = assemble_variant_funnel_rows(
        prospect_snapshots=[
            {
                "touch_log": {
                    "1": {
                        "status": "enviado",
                        "sent_at": "2026-03-01T12:00:00+00:00",
                        "channel": "email",
                        "bank_template_id": "b2b-email-cold-01",
                        "structure_variant": "problem_offer",
                    },
                    "4": {
                        "status": "enviado",
                        "sent_at": "2026-03-04T12:00:00+00:00",
                        "channel": "linkedin",
                        "bank_template_id": "b2b-linkedin-cold-03",
                        "structure_variant": "direct_short",
                    },
                },
                "last_inbound_at": "2026-03-05T10:00:00+00:00",
                "status": ProspectStatus.meeting_booked.value,
            },
            {
                "touch_log": {
                    "1": {
                        "status": "enviado",
                        "sent_at": "2026-03-01T12:00:00+00:00",
                        "channel": "email",
                        "bank_template_id": "b2b-email-cold-01",
                        "structure_variant": "problem_offer",
                    },
                },
                "last_inbound_at": None,
                "status": ProspectStatus.contacted.value,
            },
        ]
    )
    by_v = {r["variant_key"]: r for r in rows}
    assert by_v["b2b-email-cold-01"]["touches_sent"] == 2
    assert by_v["b2b-linkedin-cold-03"]["touches_sent"] == 1
    assert by_v["b2b-linkedin-cold-03"]["prospects_replied"] == 1
    assert by_v["b2b-linkedin-cold-03"]["meetings"] == 1
    assert by_v["b2b-email-cold-01"]["prospects_replied"] == 0
    assert by_v["b2b-linkedin-cold-03"]["structure_variant"] == "direct_short"
