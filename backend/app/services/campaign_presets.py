"""Extraer / normalizar config de presets de campaña."""

from __future__ import annotations

from typing import Any

from app.models.campaign import Campaign
from app.schemas.campaign_channels import normalize_allowed_channels


_CONFIG_KEYS = (
    "product_id",
    "product_name",
    "outreach_mode",
    "target_company_size",
    "target_industry",
    "target_country",
    "target_language",
    "target_role",
    "target_area",
    "target_interests",
    "prospect_count",
    "timezone",
    "available_hours",
    "tone",
    "allowed_channels",
    "sequence_plan",
    "calendar_link",
    "ai_context",
    "sender_name",
    "sender_email",
    "followup_delay_days",
    "max_auto_followups",
    "post_sequence_followup_enabled",
    "outreach_email_mode",
    "inbound_reply_mode",
    "inbound_reply_delay_minutes",
)


def config_from_campaign(campaign: Campaign, *, product_name: str | None = None) -> dict[str, Any]:
    channels = getattr(campaign, "allowed_channels", None) or ["linkedin", "email"]
    try:
        channels = normalize_allowed_channels(list(channels))
    except ValueError:
        channels = ["linkedin", "email"]

    plan = getattr(campaign, "sequence_plan", None)
    if plan is not None and not isinstance(plan, dict):
        plan = None

    return {
        "product_id": int(campaign.product_id) if campaign.product_id else None,
        "product_name": (product_name or "").strip() or None,
        "outreach_mode": (getattr(campaign, "outreach_mode", None) or "b2b"),
        "target_company_size": getattr(campaign, "target_company_size", None),
        "target_industry": getattr(campaign, "target_industry", None),
        "target_country": getattr(campaign, "target_country", None),
        "target_language": getattr(campaign, "target_language", None),
        "target_role": getattr(campaign, "target_role", None),
        "target_area": getattr(campaign, "target_area", None),
        "target_interests": getattr(campaign, "target_interests", None),
        "prospect_count": int(getattr(campaign, "prospect_count", 30) or 30),
        "timezone": getattr(campaign, "timezone", None) or "America/Argentina/Buenos_Aires",
        "available_hours": getattr(campaign, "available_hours", None) or "",
        "tone": getattr(campaign, "tone", None) or "",
        "allowed_channels": channels,
        "sequence_plan": plan,
        "calendar_link": getattr(campaign, "calendar_link", None) or "",
        "ai_context": getattr(campaign, "ai_context", None),
        "sender_name": getattr(campaign, "sender_name", None),
        "sender_email": getattr(campaign, "sender_email", None),
        "followup_delay_days": getattr(campaign, "followup_delay_days", None),
        "max_auto_followups": getattr(campaign, "max_auto_followups", None),
        "post_sequence_followup_enabled": bool(
            getattr(campaign, "post_sequence_followup_enabled", False)
        ),
        "outreach_email_mode": getattr(campaign, "outreach_email_mode", None) or "auto_send",
        "inbound_reply_mode": getattr(campaign, "inbound_reply_mode", None) or "auto_send",
        "inbound_reply_delay_minutes": (
            0
            if int(getattr(campaign, "inbound_reply_delay_minutes", 0) or 0) == 2
            else int(getattr(campaign, "inbound_reply_delay_minutes", 0) or 0)
        ),
    }


def normalize_preset_config(raw: dict[str, Any] | None) -> dict[str, Any]:
    data = raw if isinstance(raw, dict) else {}
    out: dict[str, Any] = {}
    for key in _CONFIG_KEYS:
        if key in data:
            out[key] = data[key]

    channels = out.get("allowed_channels")
    if channels is not None:
        try:
            out["allowed_channels"] = normalize_allowed_channels(list(channels))
        except ValueError:
            out["allowed_channels"] = ["linkedin", "email"]

    plan = out.get("sequence_plan")
    if plan is not None:
        if not isinstance(plan, dict):
            out["sequence_plan"] = None
        else:
            try:
                from app.core.sequence_templates import validate_plan

                out["sequence_plan"] = validate_plan(plan)
            except ValueError:
                out["sequence_plan"] = plan

    mode = str(out.get("outreach_mode") or "b2b").lower()
    out["outreach_mode"] = "b2c" if mode == "b2c" else "b2b"

    try:
        pc = int(out.get("prospect_count") or 30)
    except (TypeError, ValueError):
        pc = 30
    out["prospect_count"] = max(1, min(pc, 200_000))

    if "product_id" in out and out["product_id"] is not None:
        try:
            out["product_id"] = int(out["product_id"])
        except (TypeError, ValueError):
            out["product_id"] = None

    return out
