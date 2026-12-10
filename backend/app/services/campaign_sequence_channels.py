"""Canal efectivo por toque según plan de secuencia + canales habilitados (orden preservado)."""

from __future__ import annotations

from typing import Any

from app.core.sequence_playbook import PLAYBOOK_DAYS, normalize_milestone_day, playbook_channel_for_day
from app.core.sequence_templates import plan_channel_map, plan_is_ia, plan_touch_days
from app.models.campaign import Campaign
from app.schemas.campaign_channels import coerce_allowed_channels
from app.services.lead_sourcing.mvp_outreach_playbook import (
    DEFAULT_MVP_PLAYBOOK,
    Channel,
    PlaybookStepDef,
)


_INDIVIDUAL_CAMPAIGN_NAME = "Secuencias individuales"
_INDIVIDUAL_CAMPAIGN_PREFIX = "Nexus · Secuencias individuales"
_INDIVIDUAL_CHANNELS = ("linkedin", "email", "whatsapp")


def _is_individual_container_campaign(campaign: Campaign | None) -> bool:
    if campaign is None:
        return False
    name = str(getattr(campaign, "name", "") or "").strip()
    return name == _INDIVIDUAL_CAMPAIGN_NAME or name.startswith(_INDIVIDUAL_CAMPAIGN_PREFIX)


def _plan_whatsapp_aliases(channel: str) -> str:
    ch = str(channel or "").strip().lower()
    if ch in ("wa", "phone"):
        return "whatsapp"
    return ch


def campaign_allowed_channels_ordered(campaign: Campaign | None) -> list[str]:
    if campaign is None:
        return ["linkedin", "email"]
    allowed = coerce_allowed_channels(getattr(campaign, "allowed_channels", None))
    # Contenedor individual: un plan WA no puede quedar recortado por un allowed
    # viejo (campaña id=1 nació como linkedin+email).
    if not _is_individual_container_campaign(campaign):
        return allowed
    extra: list[str] = []
    plan = getattr(campaign, "sequence_plan", None)
    cmap = plan_channel_map(plan) if isinstance(plan, dict) and not plan_is_ia(plan) else None
    if cmap:
        extra.extend(_plan_whatsapp_aliases(v) for v in cmap.values())
    if isinstance(plan, dict):
        for step in plan.get("steps") or []:
            if isinstance(step, dict) and step.get("channel"):
                extra.append(_plan_whatsapp_aliases(str(step.get("channel") or "")))
    merged: list[str] = []
    for ch in list(allowed) + extra:
        lc = _plan_whatsapp_aliases(ch)
        if lc in _INDIVIDUAL_CHANNELS and lc not in merged:
            merged.append(lc)
    return merged or list(_INDIVIDUAL_CHANNELS)


def campaign_requires_whatsapp(campaign: Campaign | None) -> bool:
    """True si la campaña usa WhatsApp en canales habilitados o en el plan de secuencia."""
    if campaign is None:
        return False
    if "whatsapp" in campaign_allowed_channels_ordered(campaign):
        return True
    plan = getattr(campaign, "sequence_plan", None)
    if not isinstance(plan, dict):
        return False
    cmap = plan_channel_map(plan)
    wa_channels = {"whatsapp", "wa", "phone"}
    if cmap and any(str(ch).lower() in wa_channels for ch in cmap.values()):
        return True
    for touch in plan.get("touches") or []:
        if isinstance(touch, dict) and str(touch.get("channel") or "").lower() in wa_channels:
            return True
    follow_up = plan.get("follow_up")
    if isinstance(follow_up, dict) and str(follow_up.get("channel") or "").lower() in wa_channels:
        return True
    return False


def campaign_requires_linkedin(campaign: Campaign | None) -> bool:
    """True si la campaña usa LinkedIn en canales habilitados o en el plan de secuencia."""
    if campaign is None:
        return False
    if "linkedin" in campaign_allowed_channels_ordered(campaign):
        return True
    plan = getattr(campaign, "sequence_plan", None)
    if not isinstance(plan, dict):
        return False
    cmap = plan_channel_map(plan)
    if cmap and any(str(ch).lower() == "linkedin" for ch in cmap.values()):
        return True
    for touch in plan.get("touches") or []:
        if isinstance(touch, dict) and str(touch.get("channel") or "").lower() == "linkedin":
            return True
    for step in plan.get("steps") or []:
        if isinstance(step, dict) and str(step.get("channel") or "").lower() == "linkedin":
            return True
    follow_up = plan.get("follow_up")
    if isinstance(follow_up, dict) and str(follow_up.get("channel") or "").lower() == "linkedin":
        return True
    return False


def campaign_is_whatsapp_only(campaign: Campaign | None) -> bool:
    """True si los canales habilitados (o el plan) son solo WhatsApp."""
    if campaign is None:
        return False
    allowed = campaign_allowed_channels_ordered(campaign)
    if allowed:
        return set(allowed) <= {"whatsapp", "wa", "phone"}
    plan = getattr(campaign, "sequence_plan", None)
    if not isinstance(plan, dict):
        return False
    channels: set[str] = set()
    cmap = plan_channel_map(plan)
    if cmap:
        channels |= {str(ch).lower() for ch in cmap.values() if ch}
    for touch in plan.get("touches") or []:
        if isinstance(touch, dict) and touch.get("channel"):
            channels.add(str(touch.get("channel")).lower())
    for step in plan.get("steps") or []:
        if isinstance(step, dict) and step.get("channel"):
            channels.add(str(step.get("channel")).lower())
    if not channels:
        return False
    return channels <= {"whatsapp", "wa", "phone"}


def first_touch_channel(campaign: Campaign | None) -> str | None:
    """Canal del primer toque efectivo (plan o playbook + allowed)."""
    if campaign is None:
        return None
    days = campaign_touch_days(campaign)
    if not days:
        return None
    return str(effective_channel_for_day(campaign, days[0]) or "").strip().lower() or None


def campaign_touch_days(campaign: Campaign | None) -> tuple[int, ...]:
    """Días de toque efectivos de la campaña (respeta secuencia personalizada 1–7)."""
    if campaign is None:
        return tuple(PLAYBOOK_DAYS)
    return plan_touch_days(getattr(campaign, "sequence_plan", None))


def _remap_to_allowed(channel: str, allowed: list[str], *, day_index: int) -> str:
    if not allowed:
        return channel
    # La llamada no es un canal conectado: es una tarea manual del SDR, siempre disponible.
    if channel in allowed or channel == "call":
        return channel
    return allowed[day_index % len(allowed)]


def effective_channel_for_day(campaign: Campaign | None, day: int) -> Channel:
    """
    Canal del toque:
    1) sequence_plan fixed (UI «Crear tu secuencia») si existe
    2) si no hay plan / modo IA: playbook default
    3) siempre se recorta a allowed_channels (orden del usuario)
    """
    d = normalize_milestone_day(day)
    touch_days = list(campaign_touch_days(campaign))
    try:
        day_index = touch_days.index(d)
    except ValueError:
        try:
            day_index = list(PLAYBOOK_DAYS).index(d)
        except ValueError:
            day_index = 0

    allowed = campaign_allowed_channels_ordered(campaign)
    plan = getattr(campaign, "sequence_plan", None) if campaign is not None else None
    cmap = plan_channel_map(plan) if not plan_is_ia(plan) else None

    if cmap and d in cmap:
        primary = str(cmap[d]).lower()
    elif allowed and (plan is None or plan_is_ia(plan)):
        # Sin plan fijo: el orden de allowed_channels define el ciclo de toques.
        primary = allowed[day_index % len(allowed)]
    else:
        primary = playbook_channel_for_day(d) or "email"

    return _remap_to_allowed(primary, allowed, day_index=day_index)  # type: ignore[return-value]


def effective_playbook_steps(campaign: Campaign | None) -> tuple[PlaybookStepDef, ...]:
    """Solo los toques del plan (1–7). La ejecución debe coincidir con lo editado."""
    out: list[PlaybookStepDef] = []
    base_by_day = {s.day: s for s in DEFAULT_MVP_PLAYBOOK}
    for day in campaign_touch_days(campaign):
        base = base_by_day.get(day)
        ch = effective_channel_for_day(campaign, day)
        out.append(
            PlaybookStepDef(
                day=day,
                channel=ch,
                objective=base.objective if base is not None else f"Toque día {day}",
            )
        )
    return tuple(out)


def effective_playbook_step(campaign: Campaign | None, day: int) -> PlaybookStepDef | None:
    d = normalize_milestone_day(day)
    for step in effective_playbook_steps(campaign):
        if step.day == d:
            return step
    if d not in campaign_touch_days(campaign):
        return None
    base = next((s for s in DEFAULT_MVP_PLAYBOOK if s.day == d), None)
    if base is None:
        return None
    return PlaybookStepDef(
        day=base.day,
        channel=effective_channel_for_day(campaign, d),
        objective=base.objective,
    )


def channel_plan_summary(campaign: Campaign | None) -> list[dict[str, Any]]:
    return [{"day": s.day, "channel": s.channel} for s in effective_playbook_steps(campaign)]
