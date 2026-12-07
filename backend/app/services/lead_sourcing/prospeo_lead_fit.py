"""Scoring ICP para contactos Prospeo (persona real o genérico)."""

from __future__ import annotations

from app.services.lead_sourcing.prospeo_contact_validation import (
    domains_align,
    email_domain,
    is_directory_host,
    is_forbidden_email,
)


def email_matches_company_domain(
    email: str | None,
    company_domain: str | None,
) -> bool:
    dom = (company_domain or "").strip().lower().removeprefix("www.")
    em_dom = email_domain(email)
    if not dom or not em_dom or is_directory_host(dom):
        return False
    if is_forbidden_email(email) or is_directory_host(em_dom):
        return False
    return domains_align(dom, em_dom)


def score_prospeo_contact_fit(
    *,
    email: str | None,
    company_domain: str | None,
    company_icp_score: int,
    role: str | None,
    fit_threshold: int,
    is_generic: bool = False,
    icp_target_role: str | None = None,
    icp_target_industry: str | None = None,
    icp_target_country: str | None = None,
    icp_target_company_size: str | None = None,
    prospect_industry: str | None = None,
    prospect_country: str | None = None,
    company_size: str | None = None,
    employee_count: int | None = None,
    industry_origin: str | None = None,
    size_origin: str | None = None,
    linkedin_url: str | None = None,
) -> tuple[int, str]:
    """Devuelve (compatibility_score, score_breakdown) usando auditoría + política de admisión."""
    del fit_threshold
    from app.services.prospect_icp_admission import compute_admission_breakdown
    from app.services.lead_sourcing.icp_import_gate import ICP_TIER_PERFECT

    fields = {
        "industry": prospect_industry,
        "country": prospect_country,
        "role": role,
        "company_size": company_size,
        "employee_count": employee_count,
        "industry_origin": industry_origin,
        "size_origin": size_origin,
        "email": email,
        "linkedin_url": linkedin_url,
        "company_domain": company_domain,
    }
    breakdown, tier, score = compute_admission_breakdown(
        fields,
        campaign_country=icp_target_country,
        campaign_industry=icp_target_industry,
        campaign_role=icp_target_role,
        campaign_company_size=icp_target_company_size,
        company_icp_relevance_score=company_icp_score,
    )
    if is_generic and email_matches_company_domain(email, company_domain):
        if tier == ICP_TIER_PERFECT:
            score = min(100, max(score, 72))
            breakdown = breakdown.model_copy(update={"final_score": score})
    parts = [
        f"industria {breakdown.industry_score}%",
        f"cargo {breakdown.role_score}%",
        f"país {breakdown.country_score}%",
        f"tamaño {breakdown.company_size_score}%",
        f"señales {breakdown.additional_signals_score}%",
        f"final {breakdown.final_score}%",
        f"tier {tier}",
    ]
    if breakdown.role_mismatch_cap_applied:
        parts.append("tope mismatch rol")
    return breakdown.final_score, " · ".join(parts)
