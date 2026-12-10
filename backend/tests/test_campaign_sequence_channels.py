"""Orden de canales + plan de secuencia en ejecución real."""

from types import SimpleNamespace

from app.schemas.campaign_channels import normalize_allowed_channels
from app.services.campaign_sequence_channels import (
    channel_plan_summary,
    effective_channel_for_day,
)


def test_normalize_preserves_user_order():
    assert normalize_allowed_channels(["whatsapp", "linkedin", "email"]) == [
        "whatsapp",
        "linkedin",
        "email",
    ]
    assert normalize_allowed_channels(["email", "whatsapp"]) == ["email", "whatsapp"]


def test_custom_plan_channels_respected():
    campaign = SimpleNamespace(
        allowed_channels=["whatsapp", "linkedin", "email"],
        sequence_plan={
            "mode": "fixed",
            "steps": [
                {"day": 1, "channel": "whatsapp"},
                {"day": 4, "channel": "linkedin"},
                {"day": 7, "channel": "email"},
                {"day": 10, "channel": "whatsapp"},
                {"day": 13, "channel": "linkedin"},
                {"day": 16, "channel": "email"},
                {"day": 19, "channel": "whatsapp"},
            ],
        },
    )
    assert effective_channel_for_day(campaign, 1) == "whatsapp"
    assert effective_channel_for_day(campaign, 4) == "linkedin"
    assert effective_channel_for_day(campaign, 7) == "email"
    summary = channel_plan_summary(campaign)
    assert [s["channel"] for s in summary[:3]] == ["whatsapp", "linkedin", "email"]


def test_call_step_kept_even_if_not_a_connected_channel():
    campaign = SimpleNamespace(
        allowed_channels=["linkedin", "email"],
        sequence_plan={
            "mode": "fixed",
            "steps": [
                {"day": 1, "channel": "email"},
                {"day": 4, "channel": "call"},
                {"day": 7, "channel": "whatsapp"},
            ],
        },
    )
    assert effective_channel_for_day(campaign, 4) == "call"
    assert effective_channel_for_day(campaign, 7) in ("linkedin", "email")


def test_short_custom_plan_only_those_touches():
    from app.core.sequence_templates import plan_touch_days, validate_plan
    from app.services.campaign_sequence_channels import effective_playbook_steps

    plan = validate_plan(
        {
            "mode": "fixed",
            "template_name": "Corta",
            "steps": [
                {"day": 1, "channel": "email"},
                {"day": 4, "channel": "linkedin"},
                {"day": 7, "channel": "whatsapp"},
            ],
            "follow_up": {"enabled": False, "channel": "auto"},
        }
    )
    assert plan_touch_days(plan) == (1, 4, 7)
    campaign = SimpleNamespace(
        allowed_channels=["email", "linkedin", "whatsapp"],
        sequence_plan=plan,
    )
    steps = effective_playbook_steps(campaign)
    assert [s.day for s in steps] == [1, 4, 7]
    assert [s.channel for s in steps] == ["email", "linkedin", "whatsapp"]
    assert channel_plan_summary(campaign) == [
        {"day": 1, "channel": "email"},
        {"day": 4, "channel": "linkedin"},
        {"day": 7, "channel": "whatsapp"},
    ]


def test_subset_whatsapp_linkedin_only_cycles_order():
    campaign = SimpleNamespace(
        allowed_channels=["whatsapp", "linkedin"],
        sequence_plan=None,
    )
    assert effective_channel_for_day(campaign, 1) == "whatsapp"
    assert effective_channel_for_day(campaign, 4) == "linkedin"
    assert effective_channel_for_day(campaign, 7) == "whatsapp"
    assert effective_channel_for_day(campaign, 10) == "linkedin"
    # Nunca email si no está habilitado
    for day in (1, 4, 7, 10, 13, 16, 19):
        assert effective_channel_for_day(campaign, day) in ("whatsapp", "linkedin")


def test_individual_container_keeps_whatsapp_even_if_allowed_is_stale():
    from app.services.campaign_sequence_channels import campaign_allowed_channels_ordered

    campaign = SimpleNamespace(
        name="Secuencias individuales",
        allowed_channels=["linkedin", "email"],
        sequence_plan={
            "mode": "fixed",
            "steps": [{"day": 1, "channel": "whatsapp"}],
        },
    )
    allowed = campaign_allowed_channels_ordered(campaign)
    assert "whatsapp" in allowed
    assert effective_channel_for_day(campaign, 1) == "whatsapp"


def test_individual_whatsapp_only_does_not_force_linkedin():
    from app.services.campaign_sequence_channels import (
        campaign_allowed_channels_ordered,
        campaign_is_whatsapp_only,
        campaign_requires_linkedin,
    )
    from app.services.manual_sequence_kickoff import ensure_individual_allowed_channels

    plan = {
        "mode": "fixed",
        "steps": [
            {"day": 1, "channel": "whatsapp"},
            {"day": 4, "channel": "whatsapp"},
        ],
    }
    campaign = SimpleNamespace(
        name="Secuencias individuales",
        allowed_channels=["whatsapp"],
        sequence_plan=plan,
    )
    ensure_individual_allowed_channels(campaign, plan)
    assert campaign.allowed_channels == ["whatsapp"]
    allowed = campaign_allowed_channels_ordered(campaign)
    assert allowed == ["whatsapp"]
    assert not campaign_requires_linkedin(campaign)
    assert campaign_is_whatsapp_only(campaign)
    assert effective_channel_for_day(campaign, 1) == "whatsapp"
    assert effective_channel_for_day(campaign, 4) == "whatsapp"


def test_bootstrap_real_mode_wa_day1_does_not_require_gmail(monkeypatch):
    from types import SimpleNamespace

    from app.services import multichannel_sequence as mseq

    camp = SimpleNamespace(
        id=1,
        seller_id=14,
        company_id=1,
        allowed_channels=["whatsapp"],
        sequence_plan={
            "mode": "fixed",
            "steps": [{"day": 1, "channel": "whatsapp"}],
        },
    )
    monkeypatch.setattr(mseq.om, "is_real_mode", lambda: True)
    monkeypatch.setattr(
        "app.services.campaign_activation.seller_has_gmail",
        lambda *a, **k: False,
    )

    class _Db:
        def scalars(self, *a, **k):
            return []

    out = mseq.bootstrap_on_start(
        _Db(), camp, channels_allowed=["whatsapp"], education_blob=""
    )
    assert out.get("deferred_assisted_kickoff") is True
    assert int(out.get("errors") or 0) == 0


def test_plan_email_day_remapped_when_email_not_allowed():
    campaign = SimpleNamespace(
        allowed_channels=["whatsapp", "linkedin"],
        sequence_plan={
            "mode": "fixed",
            "steps": [
                {"day": 1, "channel": "email"},
                {"day": 4, "channel": "linkedin"},
                {"day": 7, "channel": "whatsapp"},
                {"day": 10, "channel": "email"},
                {"day": 13, "channel": "linkedin"},
                {"day": 16, "channel": "whatsapp"},
                {"day": 19, "channel": "email"},
            ],
        },
    )
    # Día 1 pedía email pero no está allowed → remapea al orden permitido
    assert effective_channel_for_day(campaign, 1) == "whatsapp"
    assert effective_channel_for_day(campaign, 4) == "linkedin"
