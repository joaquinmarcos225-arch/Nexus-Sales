"""Bloque 1: reglas visibles de automatización, sin cambiar motores de envío."""

from types import SimpleNamespace

import pytest

from app.schemas.operations import OperationsOverviewRead
from app.services.operations_service import _campaign_automation_visibility


def _campaign(mode: str, *, paused: bool = False):
    mode_fields = {
        "manual": ("draft_only", "draft_only"),
        "semi_auto": ("draft_only", "auto_send"),
        "full_auto": ("auto_send", "auto_send"),
    }
    outbound, inbound = mode_fields[mode]
    return SimpleNamespace(
        id=7,
        automation_mode=mode,
        outreach_email_mode=outbound,
        inbound_reply_mode=inbound,
        automation_paused=paused,
    )


def _visibility(mode: str, **overrides):
    kwargs = {
        "global_stop": False,
        "real_mode": True,
        "scheduler_running": True,
        "auto_send_enabled": True,
        "gmail_connected": True,
        "whatsapp_configured": False,
        "whatsapp_dry_run": False,
        "limits": {
            "email": {"used": 12, "limit": 400, "effective_limit": 40, "remaining": 28},
            "linkedin_invite": {
                "used": 3,
                "limit": 80,
                "remaining": 77,
                "week_used": 8,
                "week_limit": 100,
            },
        },
    }
    kwargs.update(overrides)
    return _campaign_automation_visibility(_campaign(mode), **kwargs)


def _actions(result):
    return {item["id"]: item for item in result["actions"]}


@pytest.mark.parametrize(
    ("mode", "outbound_state", "inbound_state"),
    [
        ("manual", "human_required", "human_required"),
        ("semi_auto", "human_required", "automatic"),
        ("full_auto", "automatic", "automatic"),
    ],
)
def test_mode_visibility_matches_existing_modes(mode, outbound_state, inbound_state):
    actions = _actions(_visibility(mode))
    assert actions["outbound_email"]["state"] == outbound_state
    assert actions["inbound_reply"]["state"] == inbound_state


@pytest.mark.parametrize(
    ("override", "blocker_id"),
    [
        ({"global_stop": True}, "global_stop"),
        ({"real_mode": False}, "real_mode"),
        ({"scheduler_running": False}, "scheduler"),
        ({"auto_send_enabled": False}, "auto_send"),
        ({"gmail_connected": False}, "gmail"),
    ],
)
def test_current_conditions_block_automatic_email(override, blocker_id):
    result = _visibility("full_auto", **override)
    actions = _actions(result)
    assert actions["outbound_email"]["state"] == "blocked"
    assert actions["inbound_reply"]["state"] == "blocked"
    assert any(b["id"] == blocker_id and b["blocked"] for b in result["blockers"])


def test_campaign_pause_blocks_automatic_email():
    result = _campaign_automation_visibility(
        _campaign("full_auto", paused=True),
        global_stop=False,
        real_mode=True,
        scheduler_running=True,
        auto_send_enabled=True,
        gmail_connected=True,
        whatsapp_configured=False,
        whatsapp_dry_run=False,
        limits=None,
    )
    assert _actions(result)["outbound_email"]["state"] == "blocked"
    assert any(b["id"] == "campaign_paused" and b["blocked"] for b in result["blockers"])


def test_full_auto_is_presented_as_eligible_not_guaranteed():
    result = _visibility("full_auto")
    outbound = _actions(result)["outbound_email"]
    inbound = _actions(result)["inbound_reply"]
    assert outbound["state"] == "automatic"
    assert "sujeto" in outbound["detail"].lower()
    assert "puede" in inbound["detail"].lower()
    assert "ambigüedad" in inbound["detail"].lower()


def test_linkedin_is_always_human_and_whatsapp_is_information_only():
    off = _actions(_visibility("full_auto"))
    assert off["linkedin"]["state"] == "human_required"
    assert "siempre" in off["linkedin"]["detail"].lower()
    assert off["whatsapp"]["state"] == "information_only"
    assert "no figura configurada" in off["whatsapp"]["detail"].lower()

    on = _actions(
        _visibility(
            "full_auto",
            whatsapp_configured=True,
            whatsapp_dry_run=True,
        )
    )
    assert on["whatsapp"]["state"] == "information_only"
    assert "dry-run" in on["whatsapp"]["detail"].lower()
    assert "no determina autorización" in on["whatsapp"]["detail"].lower()


def test_limits_and_consumption_are_exposed_without_recomputing_them():
    result = _visibility("semi_auto")
    assert result["limits_available"] is True
    assert result["limits"]["email"] == {
        "used": 12,
        "limit": 400,
        "effective_limit": 40,
        "remaining": 28,
    }

    missing = _visibility("semi_auto", limits=None)
    assert missing["limits_available"] is False
    assert missing["limits"] is None


def test_exhausted_email_limit_blocks_current_auto_send():
    result = _visibility(
        "full_auto",
        limits={
            "email": {
                "used": 40,
                "limit": 400,
                "effective_limit": 40,
                "remaining": 0,
            }
        },
    )
    assert _actions(result)["outbound_email"]["state"] == "blocked"
    assert any(
        b["id"] == "email_limit" and b["blocked"] for b in result["blockers"]
    )


def test_operations_overview_schema_accepts_structured_visibility():
    result = OperationsOverviewRead.model_validate(
        {
            "generated_at": "2026-10-31T18:00:00+00:00",
            "global_automation_stop": False,
            "real_mode": True,
            "automation_visibility": {
                "states": {
                    "automatic": "Puede enviar automáticamente",
                    "human_required": "Requiere aprobación humana",
                    "blocked": "Bloqueado actualmente",
                    "information_only": "Solo información",
                    "unavailable": "Información no disponible",
                },
                "modes": [
                    {
                        "mode": "manual",
                        "label": "Manual",
                        "summary": "Solo borradores",
                        "outbound_email": "human_required",
                        "inbound_reply": "human_required",
                    }
                ],
            },
            "scheduler": {},
            "integrations": {},
            "jobs": [],
            "recent_errors": [],
            "inbound_auto_reply_tasks": {},
            "task_queue": {},
            "metrics_24h": {},
            "metrics_7d": {},
            "campaigns": [],
            "campaigns_running": 0,
            "campaigns_paused": 0,
        }
    )
    assert result.automation_visibility.modes[0].mode == "manual"
