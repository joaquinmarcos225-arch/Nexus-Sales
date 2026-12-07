"""Criterios de lead válido Nexus (prospección)."""

from __future__ import annotations

from typing import Any

from app.schemas.lead_sourcing import LeadCandidateRead
from app.services.lead_sourcing.contact_identity import is_real_person_lead
from app.services.lead_sourcing.linkedin_identity import is_personal_linkedin_url
from app.services.lead_sourcing.prospeo_contact_validation import (
    domains_align,
    email_domain,
    is_consumer_email_domain,
    is_directory_host,
    is_forbidden_email,
)


def has_valid_corporate_email(lead: LeadCandidateRead | Any) -> bool:
    """Email corporativo alineado con dominio de empresa (incluye subdominios)."""
    em = (getattr(lead, "email", None) or "").strip()
    if not em or "@" not in em:
        return False
    if is_forbidden_email(em):
        return False
    em_dom = email_domain(em)
    if not em_dom or is_directory_host(em_dom) or is_consumer_email_domain(em_dom):
        return False
    corp = (getattr(lead, "company_domain", None) or "").strip().lower().removeprefix("www.")
    if corp:
        return domains_align(corp, em_dom)
    return True


def lead_has_whatsapp_signal(lead: Any) -> bool:
    """Número usable o señal Prospeo de móvil disponible (sin revelar aún)."""
    for key in ("whatsapp", "whatsapp_number", "phone", "mobile_phone"):
        raw = getattr(lead, key, None)
        if raw is not None and any(ch.isdigit() for ch in str(raw)):
            return True
    if bool(getattr(lead, "has_phone", False)):
        return True
    src = str(getattr(lead, "phone_source", None) or "").strip().lower()
    return src.endswith("available") or src in {"prospeo_pending", "prospeo_available"}


def lead_has_channel_for_import(lead: Any, channel: str | None) -> bool:
    """True si el lead trae dato suficiente para automatizar ese canal."""
    ch = str(channel or "").strip().lower()
    if ch in ("wa", "phone"):
        ch = "whatsapp"
    if ch == "email":
        return has_valid_corporate_email(lead)
    if ch == "linkedin":
        return is_personal_linkedin_url(getattr(lead, "linkedin_url", None))
    if ch == "whatsapp":
        return lead_has_whatsapp_signal(lead)
    return False


def _resolve_campaign_first_touch_channel(campaign: Any) -> str | None:
    """Canal del día 1 (plan fijo → allowed → helper). Autónomo para no fallar abierto."""
    plan = getattr(campaign, "sequence_plan", None)
    if isinstance(plan, dict):
        steps = [
            s
            for s in (plan.get("steps") or [])
            if isinstance(s, dict) and (s.get("channel") or "").strip()
        ]
        if steps:
            try:
                steps.sort(key=lambda s: int(s.get("day") or 0))
            except Exception:  # noqa: BLE001
                pass
            ch = str(steps[0].get("channel") or "").strip().lower()
            if ch in ("wa", "phone"):
                return "whatsapp"
            if ch in ("email", "linkedin", "whatsapp"):
                return ch
        try:
            from app.core.sequence_templates import plan_channel_map, plan_is_ia

            if not plan_is_ia(plan):
                cmap = plan_channel_map(plan) or {}
                if cmap:
                    day1 = min(int(d) for d in cmap.keys())
                    ch = str(cmap.get(day1) or "").strip().lower()
                    if ch in ("wa", "phone"):
                        return "whatsapp"
                    if ch in ("email", "linkedin", "whatsapp"):
                        return ch
        except Exception:  # noqa: BLE001
            pass
    allowed = getattr(campaign, "allowed_channels", None) or []
    if isinstance(allowed, str):
        allowed = [allowed]
    for raw in allowed:
        ch = str(raw or "").strip().lower()
        if ch in ("wa", "phone"):
            return "whatsapp"
        if ch in ("email", "linkedin", "whatsapp"):
            return ch
    try:
        from app.services.campaign_sequence_channels import first_touch_channel

        first = first_touch_channel(campaign)
        if first:
            return str(first).strip().lower()
    except Exception:  # noqa: BLE001
        pass
    return None


def lead_matches_campaign_first_touch(lead: Any, campaign: Any) -> bool:
    """
    El primer toque de la secuencia debe poder ejecutarse.
    Secuencia solo-mail → exige mail; solo-WA → WA; multi-canal → exige el del día 1.
    """
    first = _resolve_campaign_first_touch_channel(campaign)
    if not first:
        return True
    return lead_has_channel_for_import(lead, first)


def ordered_sequence_touch_channels(campaign: Any) -> list[tuple[int, str]]:
    """Toques del plan en orden (día, canal normalizado)."""
    from app.services.campaign_sequence_channels import (
        campaign_touch_days,
        effective_channel_for_day,
    )

    out: list[tuple[int, str]] = []
    for day in campaign_touch_days(campaign):
        raw = effective_channel_for_day(campaign, int(day))
        ch = str(raw or "").strip().lower()
        if ch in ("wa", "phone"):
            ch = "whatsapp"
        if ch in ("email", "linkedin", "whatsapp", "call"):
            out.append((int(day), ch))
    return out


def lead_matches_sequence_touch_channel(lead: Any, channel: str) -> bool:
    ch = str(channel or "").strip().lower()
    if ch in ("wa", "phone"):
        ch = "whatsapp"
    if not ch:
        return True
    return lead_has_channel_for_import(lead, ch)


def sequence_channel_coverage_count(lead: Any, campaign: Any) -> int:
    """Cuántos canales del plan/allowed el lead ya cubre (para ordenar, no descartar)."""
    try:
        from app.services.campaign_sequence_channels import campaign_allowed_channels_ordered
        from app.core.sequence_templates import plan_channel_map, plan_is_ia
    except Exception:  # noqa: BLE001
        return 0
    channels: list[str] = []
    plan = getattr(campaign, "sequence_plan", None)
    if isinstance(plan, dict) and not plan_is_ia(plan):
        cmap = plan_channel_map(plan) or {}
        for raw in cmap.values():
            ch = str(raw or "").strip().lower()
            if ch in ("wa", "phone"):
                ch = "whatsapp"
            if ch in ("email", "linkedin", "whatsapp") and ch not in channels:
                channels.append(ch)
        for step in plan.get("steps") or []:
            if not isinstance(step, dict):
                continue
            ch = str(step.get("channel") or "").strip().lower()
            if ch in ("wa", "phone"):
                ch = "whatsapp"
            if ch in ("email", "linkedin", "whatsapp") and ch not in channels:
                channels.append(ch)
    if not channels:
        for ch in campaign_allowed_channels_ordered(campaign):
            lc = str(ch or "").strip().lower()
            if lc in ("wa", "phone"):
                lc = "whatsapp"
            if lc in ("email", "linkedin", "whatsapp") and lc not in channels:
                channels.append(lc)
    return sum(1 for ch in channels if lead_has_channel_for_import(lead, ch))


def prospecting_missing_fields(lead: LeadCandidateRead) -> list[str]:
    """Campos que bloquean Outreach Ready (teléfono/WhatsApp no bloquean)."""
    missing: list[str] = []
    if not is_real_person_lead(lead):
        missing.append("persona real")
    if not has_valid_corporate_email(lead):
        missing.append("email corporativo")
    if not is_personal_linkedin_url(lead.linkedin_url):
        missing.append("LinkedIn personal")
    return missing


def is_prospecting_outreach_ready(lead: LeadCandidateRead, *, fit_threshold: int = 70) -> bool:
    """
    Listo para Outreach: persona real + email corporativo + LinkedIn personal
    + score ICP ≥ umbral + sin ruido recruiter/careers.
    """
    if len(prospecting_missing_fields(lead)) > 0:
        return False
    from app.services.lead_sourcing.icp_import_gate import is_noisy_prospect

    if is_noisy_prospect(
        role=lead.role,
        company_name=lead.company_name,
        company_domain=getattr(lead, "company_domain", None),
        linkedin_url=lead.linkedin_url,
    ):
        return False

    score = int(lead.compatibility_score or 0)
    if score < int(fit_threshold):
        return False
    return True


def is_prospecting_outreach_ready_for_campaign(
    lead: LeadCandidateRead,
    campaign,
    *,
    fit_threshold: int = 70,
) -> bool:
    """Outreach-ready + rol / ICP de la campaña."""
    if not is_prospecting_outreach_ready(lead, fit_threshold=fit_threshold):
        return False
    from app.services.lead_sourcing.icp_import_gate import lead_passes_icp_import_gate

    return lead_passes_icp_import_gate(lead, campaign, fit_threshold=fit_threshold)


def is_prospecting_importable_for_touch(
    lead: LeadCandidateRead,
    campaign,
    channel: str,
    *,
    fit_threshold: int = 70,
) -> bool:
    """
    Importable si cumple ICP y tiene el canal del toque indicado (día del plan).
    """
    from app.services.lead_sourcing.icp_import_gate import (
        is_noisy_prospect,
        lead_passes_icp_import_gate,
    )

    if not is_real_person_lead(lead):
        return False
    if is_noisy_prospect(
        role=lead.role,
        company_name=lead.company_name,
        company_domain=getattr(lead, "company_domain", None),
        linkedin_url=lead.linkedin_url,
    ):
        return False
    has_email = has_valid_corporate_email(lead)
    has_li = is_personal_linkedin_url(lead.linkedin_url)
    has_wa = lead_has_whatsapp_signal(lead)
    if not (has_email or has_li or has_wa):
        return False
    if not lead_matches_sequence_touch_channel(lead, channel):
        return False
    floor = 55 if int(fit_threshold) >= 55 else int(fit_threshold)
    if int(lead.compatibility_score or 0) < floor:
        return False
    return lead_passes_icp_import_gate(lead, campaign, fit_threshold=fit_threshold)


def is_prospecting_importable_for_campaign(
    lead: LeadCandidateRead,
    campaign,
    *,
    fit_threshold: int = 70,
) -> bool:
    """
    Importable para llenar cupo (perfecto o casi):
    persona real, contacto usable, rol/identidad ICP (admite near), score >= 55.
    Exige canal del **primer toque** (compatibilidad con llamadas que no pasan toque).
    """
    touches = ordered_sequence_touch_channels(campaign)
    if touches:
        _day, channel = touches[0]
        return is_prospecting_importable_for_touch(
            lead, campaign, channel, fit_threshold=fit_threshold
        )
    if not lead_matches_campaign_first_touch(lead, campaign):
        return False
    return is_prospecting_importable_for_touch(
        lead, campaign, _resolve_campaign_first_touch_channel(campaign) or "email",
        fit_threshold=fit_threshold,
    )
