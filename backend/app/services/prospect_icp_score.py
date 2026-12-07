"""Score ICP unificado (persistencia + UI) vía compute_icp_score_breakdown."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.schemas.mvp_outreach import IcpScoreBreakdownRead
from app.services import campaign_icp as icp
from app.services.lead_sourcing.icp_score_audit import compute_icp_score_breakdown
from app.services.prospect_icp_admission import compute_admission_breakdown


def _clean(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _icp_active(value: str | None) -> bool:
    return value is not None and not icp.is_icp_token_empty(value)


def prospect_fields_to_breakdown_kwargs(
    fields: Mapping[str, Any],
    *,
    campaign_country: str | None,
    campaign_industry: str | None,
    campaign_role: str | None,
    campaign_company_size: str | None = None,
    company_icp_relevance_score: int | None = None,
    legacy_compatibility_score: int | None = None,
) -> dict[str, Any]:
    emp = fields.get("employee_count")
    try:
        emp_i = int(emp) if emp is not None else None
    except (TypeError, ValueError):
        emp_i = None
    return dict(
        campaign_industry=campaign_industry,
        campaign_country=campaign_country,
        campaign_role=campaign_role,
        campaign_company_size=campaign_company_size,
        prospect_industry=_clean(fields.get("industry")),
        prospect_country=_clean(fields.get("country")),
        prospect_role=_clean(fields.get("role")),
        company_size=_clean(fields.get("company_size")),
        employee_count=emp_i,
        industry_origin=_clean(fields.get("industry_origin")),
        size_origin=_clean(fields.get("size_origin")),
        email=_clean(fields.get("email")),
        linkedin_url=_clean(fields.get("linkedin_url")),
        company_domain=_clean(fields.get("company_domain")),
        company_icp_relevance_score=company_icp_relevance_score,
        legacy_compatibility_score=legacy_compatibility_score,
    )


def compute_campaign_compatibility_breakdown(
    fields: Mapping[str, Any],
    *,
    campaign_country: str | None,
    campaign_industry: str | None,
    campaign_role: str | None,
    campaign_company_size: str | None = None,
    company_icp_relevance_score: int | None = None,
    legacy_compatibility_score: int | None = None,
) -> IcpScoreBreakdownRead:
    kwargs = prospect_fields_to_breakdown_kwargs(
        fields,
        campaign_country=campaign_country,
        campaign_industry=campaign_industry,
        campaign_role=campaign_role,
        campaign_company_size=campaign_company_size,
        company_icp_relevance_score=company_icp_relevance_score,
        legacy_compatibility_score=legacy_compatibility_score,
    )
    breakdown, _, _ = compute_admission_breakdown(
        fields,
        campaign_country=campaign_country,
        campaign_industry=campaign_industry,
        campaign_role=campaign_role,
        campaign_company_size=campaign_company_size,
        company_icp_relevance_score=company_icp_relevance_score,
        legacy_compatibility_score=legacy_compatibility_score,
    )
    return breakdown


def icp_score_displayable(
    breakdown: IcpScoreBreakdownRead,
    *,
    campaign_country: str | None,
    campaign_industry: str | None,
    campaign_role: str | None,
    campaign_company_size: str | None,
    fields: Mapping[str, Any] | None = None,
) -> bool:
    """
    True si hay al menos una dimensión ICP configurada evaluable (no solo base 55).
    """
    if "Sin ICP estricto" in (breakdown.formula_explanation or ""):
        return False
    configured = any(
        _icp_active(v)
        for v in (
            campaign_country,
            campaign_industry,
            campaign_role,
            campaign_company_size,
        )
    )
    if not configured:
        return False
    if fields:
        has_core_data = False
        if _icp_active(campaign_industry) and _clean(fields.get("industry")):
            has_core_data = True
        if _icp_active(campaign_role) and _clean(fields.get("role")):
            has_core_data = True
        if _icp_active(campaign_country) and _clean(fields.get("country")):
            has_core_data = True
        if _icp_active(campaign_company_size) and (
            _clean(fields.get("company_size")) or fields.get("employee_count") is not None
        ):
            has_core_data = True
        if not has_core_data:
            return False
    core_scores = (
        breakdown.industry_score,
        breakdown.role_score,
        breakdown.country_score,
        breakdown.company_size_score,
    )
    if all(s == 0 for s in core_scores):
        return False
    return True


def breakdown_score_reason(breakdown: IcpScoreBreakdownRead) -> str:
    parts = [
        f"industria {breakdown.industry_score}%",
        f"cargo {breakdown.role_score}%",
        f"región {breakdown.country_score}%",
        f"tamaño {breakdown.company_size_score}%",
    ]
    if breakdown.additional_signals_score:
        parts.append(f"señales {breakdown.additional_signals_score}%")
    return f"ICP {breakdown.final_score}% · " + " · ".join(parts)
