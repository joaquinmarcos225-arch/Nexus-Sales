"""Checklist ICP visible por prospecto (solo lectura)."""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from app.models.campaign import Campaign
from app.models.prospect import Prospect
from app.services import campaign_icp as icp
from app.services.lead_sourcing.firmographics import assess_company_firmographics, normalize_origin
from app.services.lead_sourcing.icp_region import resolve_region_search_context, score_region_alignment
from app.services.lead_sourcing.location_check import assess_person_geo, cache_country_inputs
from app.services.lead_sourcing.role_alignment import best_icp_role_match, classify_role_tier
from app.services.prospect_icp_score import (
    compute_campaign_compatibility_breakdown,
    icp_score_displayable,
)


def _clean(value: Any) -> str:
    return str(value or "").strip()


def _norm(value: Any) -> str:
    text = unicodedata.normalize("NFKD", _clean(value))
    return "".join(ch for ch in text if not unicodedata.combining(ch)).lower()


def _active(value: str | None) -> bool:
    if value is None:
        return False
    text = str(value).strip()
    if not text:
        return False
    return not icp.is_icp_token_empty(text)


_PHONE_COUNTRIES = (
    ("598", "Uruguay"),
    ("351", "Portugal"),
    ("593", "Ecuador"),
    ("506", "Costa Rica"),
    ("507", "Panamá"),
    ("54", "Argentina"),
    ("55", "Brasil"),
    ("56", "Chile"),
    ("57", "Colombia"),
    ("51", "Perú"),
    ("52", "México"),
    ("34", "España"),
    ("44", "United Kingdom"),
)

_TLD_COUNTRIES = {
    "ar": "Argentina",
    "br": "Brasil",
    "cl": "Chile",
    "co": "Colombia",
    "mx": "México",
    "pe": "Perú",
    "uy": "Uruguay",
    "ec": "Ecuador",
    "cr": "Costa Rica",
    "pa": "Panamá",
    "es": "España",
    "pt": "Portugal",
    "uk": "United Kingdom",
}


def _origin_label(origin: str | None) -> str:
    key = normalize_origin(origin) or ""
    if key in {"prospeo", "brave", "web_search", "company_extraction"}:
        return "Observado"
    if key in {"icp", "inherited", "campaign"}:
        return "Heredado del ICP"
    if key in {"uncertain", "unknown", "historical"}:
        return "No confirmado"
    return "No confirmado" if not key else key


def _observed_country(prospect: Prospect, campaign: Campaign | None) -> tuple[str | None, str]:
    raw = _clean(getattr(prospect, "country", None))
    ctx = resolve_region_search_context(getattr(campaign, "target_country", None) if campaign else None)
    macro_labels = {
        _norm(getattr(campaign, "target_country", None) if campaign else None),
        _norm(ctx.label if ctx else None),
        "latam",
        "latin america",
        "emea",
        "apac",
        "na",
    }
    if raw and _norm(raw) not in macro_labels:
        return raw, "dato del prospecto"

    person_c, company_c = cache_country_inputs(prospect)
    geo = assess_person_geo(
        campaign_region=getattr(campaign, "target_country", None) if campaign else None,
        person_country=person_c,
        person_location=getattr(prospect, "city", None),
        company_country=company_c,
        phone=getattr(prospect, "phone", None) or getattr(prospect, "whatsapp", None),
    )
    if geo.resolved_country:
        return geo.resolved_country, geo.reason or "inferido por ubicación"
    phone = re.sub(r"\D", "", _clean(getattr(prospect, "phone", None) or getattr(prospect, "whatsapp", None)))
    for prefix, country in _PHONE_COUNTRIES:
        if phone.startswith(prefix):
            return country, "inferido por prefijo telefónico"
    email = _clean(getattr(prospect, "email", None)).lower()
    domain = email.rsplit("@", 1)[-1] if "@" in email else ""
    tld = domain.rsplit(".", 1)[-1] if "." in domain else ""
    if tld in _TLD_COUNTRIES:
        return _TLD_COUNTRIES[tld], "inferido por dominio del email"
    return None, "sin país confirmado"


def _item(
    key: str,
    label: str,
    target: str,
    state: str,
    *,
    actual: str | None = None,
    reason: str = "",
    provenance: str = "",
) -> dict[str, Any]:
    if state not in {"match", "mismatch", "unknown"}:
        state = "unknown"
    return {
        "key": key,
        "label": label,
        "target": target,
        "actual": actual,
        "state": state,
        "matched": state == "match",
        "reason": reason,
        "provenance": provenance,
    }


def _firmo_state_to_checklist(status: str | None, *, reason: str) -> str:
    if status is None:
        return "unknown"
    if status in {"exact", "equivalent"}:
        return "match"
    if status == "contradictory":
        return "mismatch"
    if status in {"similar", "review"}:
        return "unknown"
    if status == "incomplete":
        return "unknown"
    return "unknown"


def build_prospect_icp_checklist(prospect: Prospect, campaign: Campaign | None) -> list[dict[str, Any]]:
    if campaign is None:
        return []

    items: list[dict[str, Any]] = []

    target_industry = _clean(getattr(campaign, "target_industry", None))
    if _active(target_industry):
        firm = assess_company_firmographics(
            campaign_industry=target_industry,
            industry=getattr(prospect, "industry", None),
            industry_origin=getattr(prospect, "industry_origin", None),
        )
        actual = _clean(getattr(prospect, "industry", None)) or None
        state = _firmo_state_to_checklist(firm.industry.status, reason=firm.industry.reason)
        if not actual:
            state = "unknown"
        items.append(
            _item(
                "industry",
                "Industria",
                target_industry,
                state,
                actual=actual,
                reason=firm.industry.reason or ("sin dato" if not actual else ""),
                provenance=_origin_label(getattr(prospect, "industry_origin", None)),
            )
        )

    target_size = _clean(getattr(campaign, "target_company_size", None))
    if _active(target_size):
        firm = assess_company_firmographics(
            campaign_company_size=target_size,
            company_size=getattr(prospect, "company_size", None),
            employee_count=getattr(prospect, "employee_count", None),
            size_origin=getattr(prospect, "size_origin", None),
        )
        actual_parts = []
        if _clean(getattr(prospect, "company_size", None)):
            actual_parts.append(_clean(prospect.company_size))
        emp = getattr(prospect, "employee_count", None)
        if emp is not None:
            actual_parts.append(f"{emp} empleados")
        actual = " · ".join(actual_parts) if actual_parts else None
        state = _firmo_state_to_checklist(firm.size.status, reason=firm.size.reason)
        if not actual:
            state = "unknown"
        items.append(
            _item(
                "company_size",
                "Tamaño",
                target_size,
                state,
                actual=actual,
                reason=firm.size.reason or ("sin dato" if not actual else ""),
                provenance=_origin_label(getattr(prospect, "size_origin", None)),
            )
        )

    target_country = _clean(getattr(campaign, "target_country", None))
    if _active(target_country):
        observed, geo_note = _observed_country(prospect, campaign)
        if not observed:
            state = "unknown"
            reason = geo_note
        else:
            pts, note = score_region_alignment(target_country, observed)
            if pts >= 85:
                state = "match"
            elif pts < 50:
                state = "mismatch"
            else:
                state = "unknown"
            reason = note or geo_note
        items.append(
            _item(
                "country",
                "País / región",
                target_country,
                state,
                actual=observed,
                reason=reason,
                provenance=geo_note if observed else "sin evidencia",
            )
        )

    target_role = _clean(getattr(campaign, "target_role", None))
    if _active(target_role):
        role = _clean(getattr(prospect, "role", None))
        tier = classify_role_tier(target_role, role) if role else None
        score, matched = best_icp_role_match(target_role, role)
        if not role:
            state = "unknown"
            reason = "cargo del contacto desconocido"
        elif tier is None or score < 35:
            state = "mismatch"
            reason = f"cargo distinto al ICP ({matched or target_role})"
        elif score >= 70:
            state = "match"
            reason = f"alineado ({matched})"
        else:
            state = "unknown"
            reason = f"coincidencia parcial ({matched})"
        seniority = tier or "—"
        items.append(
            _item(
                "role",
                "Cargo",
                target_role,
                state,
                actual=role or None,
                reason=reason,
                provenance=f"seniority: {seniority}",
            )
        )

    return items


def build_prospect_icp_fit_meta(prospect: Prospect, campaign: Campaign | None) -> dict[str, Any]:
    """Metadatos para UI: score justificable y alineación con DB."""
    if campaign is None:
        return {
            "icp_fit_score": None,
            "icp_fit_score_displayable": False,
            "icp_score_aligned": True,
        }
    fields = {
        "country": getattr(prospect, "country", None),
        "industry": getattr(prospect, "industry", None),
        "industry_origin": getattr(prospect, "industry_origin", None),
        "size_origin": getattr(prospect, "size_origin", None),
        "company_size": getattr(prospect, "company_size", None),
        "employee_count": getattr(prospect, "employee_count", None),
        "role": getattr(prospect, "role", None),
        "email": getattr(prospect, "email", None),
        "linkedin_url": getattr(prospect, "linkedin_url", None),
        "company_domain": getattr(prospect, "company_domain", None),
    }
    breakdown = compute_campaign_compatibility_breakdown(
        fields,
        campaign_country=campaign.target_country,
        campaign_industry=campaign.target_industry,
        campaign_role=campaign.target_role,
        campaign_company_size=campaign.target_company_size,
        legacy_compatibility_score=int(prospect.compatibility_score or 0),
    )
    from app.services.prospect_icp_admission import contact_icp_tier

    emp = fields.get("employee_count")
    try:
        emp_i = int(emp) if emp is not None else None
    except (TypeError, ValueError):
        emp_i = None
    tier, _, _ = contact_icp_tier(
        campaign_industry=campaign.target_industry,
        campaign_country=campaign.target_country,
        campaign_company_size=campaign.target_company_size,
        prospect_industry=fields.get("industry"),
        prospect_country=fields.get("country"),
        company_size=fields.get("company_size"),
        employee_count=emp_i,
        industry_origin=fields.get("industry_origin"),
        size_origin=fields.get("size_origin"),
    )
    displayable = icp_score_displayable(
        breakdown,
        campaign_country=campaign.target_country,
        campaign_industry=campaign.target_industry,
        campaign_role=campaign.target_role,
        campaign_company_size=campaign.target_company_size,
        fields=fields,
    )
    persisted = int(prospect.compatibility_score or 0)
    recomputed = int(breakdown.final_score)
    aligned = abs(persisted - recomputed) <= 8 or not displayable
    return {
        "icp_fit_score": recomputed if displayable else None,
        "icp_fit_score_displayable": displayable,
        "icp_score_aligned": aligned,
        "icp_formula": breakdown.formula_explanation if displayable else None,
    }
