"""Política de admisión ICP (PERFECT / NEAR / REJECT) alineada con score y gate."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from app.services.lead_sourcing.icp_import_gate import (
    ICP_TIER_NEAR,
    ICP_TIER_PERFECT,
    ICP_TIER_REJECT,
    assess_icp_identity,
    icp_import_gate_reason,
)
from app.services.lead_sourcing.icp_score_audit import compute_icp_score_breakdown
from app.schemas.mvp_outreach import IcpScoreBreakdownRead


def contact_icp_tier(
    *,
    campaign_industry: str | None,
    campaign_country: str | None,
    campaign_company_size: str | None,
    prospect_industry: str | None,
    prospect_country: str | None,
    company_size: str | None = None,
    employee_count: int | None = None,
    industry_origin: str | None = None,
    size_origin: str | None = None,
) -> tuple[int, int, str | None]:
    return assess_icp_identity(
        campaign_industry=campaign_industry,
        campaign_country=campaign_country,
        campaign_company_size=campaign_company_size,
        prospect_industry=prospect_industry,
        prospect_country=prospect_country,
        company_size=company_size,
        employee_count=employee_count,
        industry_origin=industry_origin,
        size_origin=size_origin,
    )


def apply_admission_score_cap(score: int, tier: int) -> int:
    """
    Evita que NEAR/REJECT se muestren como encaje pleno (≥70) por señales accesorias.
    No relaja umbrales de importación: solo alinea score persistido con identidad.
    """
    s = max(0, min(100, int(score)))
    if tier == ICP_TIER_REJECT:
        return min(s, 44)
    if tier == ICP_TIER_NEAR:
        return min(s, 69)
    return s


def finalize_breakdown_score(
    breakdown: IcpScoreBreakdownRead,
    *,
    tier: int,
) -> IcpScoreBreakdownRead:
    capped = apply_admission_score_cap(breakdown.final_score, tier)
    if capped == breakdown.final_score:
        return breakdown
    notes = list(breakdown.notes or [])
    notes.append(f"Tope admisión tier={tier}: {breakdown.final_score}% → {capped}%")
    return breakdown.model_copy(update={"final_score": capped, "notes": notes})


def compute_admission_breakdown(
    fields: Mapping[str, Any],
    *,
    campaign_country: str | None,
    campaign_industry: str | None,
    campaign_role: str | None,
    campaign_company_size: str | None = None,
    company_icp_relevance_score: int | None = None,
    legacy_compatibility_score: int | None = None,
) -> tuple[IcpScoreBreakdownRead, int, int]:
    """Breakdown + tier + score final ya capado por política."""
    emp = fields.get("employee_count")
    try:
        emp_i = int(emp) if emp is not None else None
    except (TypeError, ValueError):
        emp_i = None
    breakdown = compute_icp_score_breakdown(
        campaign_industry=campaign_industry,
        campaign_country=campaign_country,
        campaign_role=campaign_role,
        campaign_company_size=campaign_company_size,
        prospect_industry=(fields.get("industry") or None),
        prospect_country=(fields.get("country") or None),
        prospect_role=(fields.get("role") or None),
        company_size=(fields.get("company_size") or None),
        employee_count=emp_i,
        industry_origin=(fields.get("industry_origin") or None),
        size_origin=(fields.get("size_origin") or None),
        email=(fields.get("email") or None),
        linkedin_url=(fields.get("linkedin_url") or None),
        company_domain=(fields.get("company_domain") or None),
        company_icp_relevance_score=company_icp_relevance_score,
        legacy_compatibility_score=legacy_compatibility_score,
    )
    tier, _, _ = contact_icp_tier(
        campaign_industry=campaign_industry,
        campaign_country=campaign_country,
        campaign_company_size=campaign_company_size,
        prospect_industry=(fields.get("industry") or None),
        prospect_country=(fields.get("country") or None),
        company_size=(fields.get("company_size") or None),
        employee_count=emp_i,
        industry_origin=(fields.get("industry_origin") or None),
        size_origin=(fields.get("size_origin") or None),
    )
    breakdown = finalize_breakdown_score(breakdown, tier=tier)
    return breakdown, tier, breakdown.final_score


@dataclass(frozen=True)
class AdmissionEvaluation:
    tier: int
    identity_score: int
    reject_reason: str | None
    compatibility_score: int
    gate_reason: str | None
    breakdown: IcpScoreBreakdownRead


def evaluate_contact_admission(
    fields: Mapping[str, Any],
    *,
    campaign: Any,
    fit_threshold: int = 70,
    perfect_only: bool = False,
    company_name: str | None = None,
    company_domain: str | None = None,
) -> AdmissionEvaluation:
    breakdown, tier, score = compute_admission_breakdown(
        fields,
        campaign_country=getattr(campaign, "target_country", None),
        campaign_industry=getattr(campaign, "target_industry", None),
        campaign_role=getattr(campaign, "target_role", None),
        campaign_company_size=getattr(campaign, "target_company_size", None),
    )
    emp = fields.get("employee_count")
    try:
        emp_i = int(emp) if emp is not None else None
    except (TypeError, ValueError):
        emp_i = None
    _, identity, reject = contact_icp_tier(
        campaign_industry=getattr(campaign, "target_industry", None),
        campaign_country=getattr(campaign, "target_country", None),
        campaign_company_size=getattr(campaign, "target_company_size", None),
        prospect_industry=(fields.get("industry") or None),
        prospect_country=(fields.get("country") or None),
        company_size=(fields.get("company_size") or None),
        employee_count=emp_i,
        industry_origin=(fields.get("industry_origin") or None),
        size_origin=(fields.get("size_origin") or None),
    )
    gate = icp_import_gate_reason(
        campaign_role=getattr(campaign, "target_role", None),
        campaign_industry=getattr(campaign, "target_industry", None),
        campaign_country=getattr(campaign, "target_country", None),
        campaign_company_size=getattr(campaign, "target_company_size", None),
        prospect_role=(fields.get("role") or None),
        prospect_industry=(fields.get("industry") or None),
        prospect_country=(fields.get("country") or None),
        company_name=company_name or (fields.get("company_name") or None),
        company_domain=company_domain or (fields.get("company_domain") or None),
        linkedin_url=(fields.get("linkedin_url") or None),
        email=(fields.get("email") or None),
        company_size=(fields.get("company_size") or None),
        employee_count=emp_i,
        industry_origin=(fields.get("industry_origin") or None),
        size_origin=(fields.get("size_origin") or None),
        compatibility_score=score,
        fit_threshold=fit_threshold,
        perfect_only=perfect_only,
    )
    return AdmissionEvaluation(
        tier=tier,
        identity_score=identity,
        reject_reason=reject,
        compatibility_score=score,
        gate_reason=gate,
        breakdown=breakdown,
    )


def tier_label(tier: int) -> str:
    if tier == ICP_TIER_PERFECT:
        return "PERFECT"
    if tier == ICP_TIER_NEAR:
        return "NEAR"
    return "REJECT"
