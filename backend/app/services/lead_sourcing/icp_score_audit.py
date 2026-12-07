"""Auditoría del score ICP — desglose por dimensión (industria, rol, tamaño, país, señales)."""

from __future__ import annotations

import re
from typing import Any

from app.schemas.mvp_outreach import IcpScoreBreakdownRead
from app.services import campaign_icp as icp
from app.services.lead_sourcing.prospeo_contact_validation import (
    domains_align,
    email_domain,
    is_directory_host,
    is_forbidden_email,
)
from app.services.lead_sourcing.fit_refinement import refine_fit_score
from app.services.lead_sourcing.role_alignment import best_icp_role_match


def _norm(value: str | None) -> str:
    return (value or "").strip().lower()


def _icp_active(value: str | None) -> bool:
    return value is not None and not icp.is_icp_token_empty(value)


def _score_country(prospect_country: str | None, campaign_country: str | None) -> tuple[int, str]:
    if not _icp_active(campaign_country):
        return 0, "ICP región no configurada"
    from app.services.lead_sourcing.icp_region import score_region_alignment

    return score_region_alignment(campaign_country, prospect_country)


def _dim_rank_score(status: str | None, reason: str) -> tuple[int, str]:
    from app.services.lead_sourcing.icp_import_gate import _FIRMO_STATUS_SCORE

    if status is None:
        return 0, reason
    return int(_FIRMO_STATUS_SCORE.get(status, 0)), reason


def _score_industry(
    prospect_industry: str | None,
    campaign_industry: str | None,
    *,
    origin: str | None = None,
) -> tuple[int, str]:
    """Ranking de industria: mismos estados que el clasificador, no substring del ICP."""
    if not _icp_active(campaign_industry):
        return 0, "ICP industria no configurado"
    from app.services.lead_sourcing.firmographics import assess_company_firmographics

    firm = assess_company_firmographics(
        campaign_industry=campaign_industry,
        industry=prospect_industry,
        industry_origin=origin,
    )
    return _dim_rank_score(firm.industry.status, firm.industry.reason)


def _score_company_size(
    company_size: str | None,
    employee_count: int | None,
    campaign_size: str | None,
    *,
    origin: str | None = None,
) -> tuple[int, str]:
    """Ranking de tamaño: mismos estados que el clasificador (1000+ es intervalo)."""
    if not _icp_active(campaign_size):
        return 0, "ICP tamaño no configurado"
    from app.services.lead_sourcing.firmographics import assess_company_firmographics

    firm = assess_company_firmographics(
        campaign_company_size=campaign_size,
        company_size=company_size,
        employee_count=employee_count,
        size_origin=origin,
    )
    return _dim_rank_score(firm.size.status, firm.size.reason)


def _score_role(prospect_role: str | None, campaign_role: str | None) -> tuple[int, str]:
    if not _icp_active(campaign_role):
        return 0, "ICP cargo no configurado"
    if not (prospect_role or "").strip():
        return 0, "Cargo del contacto desconocido"
    score, matched = best_icp_role_match(campaign_role, prospect_role)
    if score >= 70:
        return score, f"Cargo alineado con ICP ({matched})"
    if score >= 35:
        return score, f"Coincidencia parcial de cargo ({matched})"
    return score, f"Cargo distinto al ICP objetivo ({matched or campaign_role})"


def _score_additional_signals(
    *,
    email: str | None,
    linkedin_url: str | None,
    company_domain: str | None,
    company_icp_score: int | None,
) -> tuple[int, str]:
    pts = 0
    parts: list[str] = []
    dom = (company_domain or "").strip().lower().removeprefix("www.")
    em_dom = email_domain(email)
    if email and dom and em_dom and not is_forbidden_email(email) and not is_directory_host(dom):
        if domains_align(dom, em_dom):
            pts += 45
            parts.append("email corporativo en dominio")
        elif em_dom:
            pts += 20
            parts.append(f"email @{em_dom}")
    if linkedin_url:
        pts += 15
        parts.append("LinkedIn personal")
    if company_icp_score is not None and company_icp_score > 0:
        company_pts = min(40, int(company_icp_score * 0.4))
        pts += company_pts
        parts.append(f"empresa ICP base {company_icp_score}% → +{company_pts}")
    return min(100, pts), (" · ".join(parts) if parts else "Sin señales adicionales")


def compute_icp_score_breakdown(
    *,
    campaign_industry: str | None,
    campaign_country: str | None,
    campaign_role: str | None,
    campaign_company_size: str | None,
    prospect_industry: str | None,
    prospect_country: str | None,
    prospect_role: str | None,
    company_size: str | None = None,
    employee_count: int | None = None,
    industry_origin: str | None = None,
    size_origin: str | None = None,
    email: str | None = None,
    linkedin_url: str | None = None,
    company_domain: str | None = None,
    company_icp_relevance_score: int | None = None,
    legacy_compatibility_score: int | None = None,
) -> IcpScoreBreakdownRead:
    """
    Score ICP a nivel contacto (no solo empresa).
    El rol tiene peso alto; mismatch fuerte limita el score final.
    """
    industry_score, industry_note = _score_industry(
        prospect_industry, campaign_industry, origin=industry_origin
    )
    role_score, role_note = _score_role(prospect_role, campaign_role)
    country_score, country_note = _score_country(prospect_country, campaign_country)
    size_score, size_note = _score_company_size(
        company_size, employee_count, campaign_company_size, origin=size_origin
    )
    additional_score, additional_note = _score_additional_signals(
        email=email,
        linkedin_url=linkedin_url,
        company_domain=company_domain,
        company_icp_score=company_icp_relevance_score,
    )

    # Dimensión activa solo si el ICP la pide Y hay dato del prospecto/empresa.
    # Desconocido ≠ fuera de ICP (no hundir el score a 0 en el denominador).
    industry_on = _icp_active(campaign_industry) and bool((prospect_industry or "").strip())
    role_on = _icp_active(campaign_role) and bool((prospect_role or "").strip())
    country_on = _icp_active(campaign_country) and bool((prospect_country or "").strip())
    size_on = _icp_active(campaign_company_size) and (
        bool((company_size or "").strip()) or employee_count is not None
    )

    dimensions: list[tuple[str, int, int, bool]] = [
        ("industry", industry_score, 25, industry_on),
        ("role", role_score, 30, role_on),
        ("country", country_score, 15, country_on),
        ("company_size", size_score, 10, size_on),
        ("additional", additional_score, 20, True),
    ]

    active = [(name, score, weight) for name, score, weight, on in dimensions if on]
    if not active:
        weighted = 55
        formula = "Sin ICP estricto configurado → base 55"
    else:
        total_w = sum(w for _, _, w in active)
        weighted = int(round(sum(s * w for _, s, w in active) / total_w))
        formula = " + ".join(f"{s}×{w}" for _, s, w in active) + f" / {total_w}"

    final = max(0, min(100, weighted))

    notes: list[str] = [
        f"Industria ({industry_score}%): {industry_note}",
        f"Cargo ({role_score}%): {role_note}",
        f"País ({country_score}%): {country_note}",
        f"Tamaño ({size_score}%): {size_note}",
        f"Señales ({additional_score}%): {additional_note}",
    ]

    role_mismatch_cap_applied = False
    if _icp_active(campaign_role) and role_score < 35:
        capped = min(final, int(role_score * 0.6 + final * 0.4))
        if capped < final:
            role_mismatch_cap_applied = True
            notes.append(
                f"Tope por mismatch de rol: {final}% → {capped}% "
                f"(cargo ICP ≠ cargo contacto; score cargo={role_score}%)"
            )
            final = capped

    refined, refine_notes = refine_fit_score(
        final,
        prospect_role=prospect_role,
        campaign_role=campaign_role if _icp_active(campaign_role) else None,
        prospect_industry=prospect_industry,
        campaign_industry=campaign_industry if _icp_active(campaign_industry) else None,
        email=email,
        linkedin_url=linkedin_url,
    )
    if refined != final:
        notes.append(f"Ajuste fino {final}% → {refined}%: " + " · ".join(refine_notes))
        final = refined

    from app.services.lead_sourcing.firmographics import assess_company_firmographics

    firm = assess_company_firmographics(
        campaign_industry=campaign_industry,
        campaign_company_size=campaign_company_size,
        industry=prospect_industry,
        industry_origin=industry_origin,
        company_size=company_size,
        employee_count=employee_count,
        size_origin=size_origin,
    )
    if firm.contradicts_icp and final >= 70:
        notes.append(
            f"Tope por contradicción firmográfica: {final}% → 69% ({firm.combined_reason})"
        )
        final = 69

    if legacy_compatibility_score is not None and legacy_compatibility_score > final + 15:
        notes.append(
            f"Score legacy ({legacy_compatibility_score}%) sobrevaloraba el contacto "
            f"— usaba sobre todo encaje de empresa, no de cargo."
        )

    return IcpScoreBreakdownRead(
        industry_score=industry_score,
        role_score=role_score,
        company_size_score=size_score,
        country_score=country_score,
        additional_signals_score=additional_score,
        final_score=final,
        company_only_score=company_icp_relevance_score,
        legacy_compatibility_score=legacy_compatibility_score,
        role_mismatch_cap_applied=role_mismatch_cap_applied,
        notes=notes,
        formula_explanation=formula,
    )


def breakdown_from_profile_and_campaign(
    campaign: Any,
    profile: Any,
    *,
    company_row: Any | None = None,
    legacy_compatibility_score: int | None = None,
) -> IcpScoreBreakdownRead:
    """Conveniencia: Campaign + LeadProfileRead + fila empresa opcional."""
    person = profile.person
    company = profile.company
    row = company_row
    return compute_icp_score_breakdown(
        campaign_industry=getattr(campaign, "target_industry", None),
        campaign_country=getattr(campaign, "target_country", None),
        campaign_role=getattr(campaign, "target_role", None),
        campaign_company_size=getattr(campaign, "target_company_size", None),
        prospect_industry=company.industry if company else None,
        prospect_country=getattr(row, "country", None) if row else None,
        prospect_role=person.role if person else None,
        company_size=getattr(row, "company_size", None) if row else (company.size if company else None),
        employee_count=getattr(row, "employee_count", None) if row else None,
        industry_origin=getattr(row, "industry_origin", None) if row else None,
        size_origin=getattr(row, "size_origin", None) if row else None,
        email=person.email if person else None,
        linkedin_url=person.linkedin_url if person else None,
        company_domain=company.domain if company else None,
        company_icp_relevance_score=(
            getattr(row, "icp_relevance_score", None) if row else company.icp_score
        ),
        legacy_compatibility_score=legacy_compatibility_score or (
            company.icp_score if company else None
        ),
    )
