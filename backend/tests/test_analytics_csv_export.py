"""CSV export de funnels."""

from app.services.analytics_csv_export import build_analytics_funnels_csv


def test_build_analytics_funnels_csv_has_sections():
    text = build_analytics_funnels_csv(
        channel_funnel=[
            {
                "channel": "email",
                "label": "Email",
                "messages_sent": 10,
                "prospects_contacted": 5,
                "prospects_replied": 2,
                "prospects_interested": 1,
                "meetings": 0,
                "reply_rate": 0.4,
                "interest_rate": 0.2,
                "meeting_rate": 0.0,
            }
        ],
        sequence_step_funnel=[],
        variant_funnel=[
            {
                "variant_key": "b2b-email-cold-01",
                "label": "b2b-email-cold-01",
                "channel": "email",
                "channel_label": "Email",
                "structure_variant": "problem_offer",
                "touches_sent": 3,
                "prospects_replied": 1,
                "prospects_interested": 0,
                "meetings": 0,
                "reply_rate": 0.3333,
                "interest_rate": 0.0,
                "meeting_rate": 0.0,
            }
        ],
    )
    assert "channel_funnel" in text
    assert "sequence_step_funnel" in text
    assert "variant_funnel" in text
    assert "b2b-email-cold-01" in text
    assert "email" in text
