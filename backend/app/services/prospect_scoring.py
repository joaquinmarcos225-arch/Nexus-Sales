"""Scoring determinístico: fit inicial + interés conversacional."""

from collections.abc import Mapping

from app.models.enums import ProspectStatus
from app.services import campaign_icp as icp
from app.services.lead_sourcing.icp_import_gate import (
    MIN_ROLE_MATCH_FOR_IMPORT,
    is_noisy_prospect,
)
from app.services.lead_sourcing.fit_refinement import refine_fit_score
from app.services.lead_sourcing.role_alignment import best_icp_role_match


def _industry_rank_pts(
    prospect_industry: str | None,
    campaign_industry: str | None,
    *,
    origin: str | None = None,
    scale: int = 35,
) -> int:
    from app.services.lead_sourcing.firmographics import assess_company_firmographics
    from app.services.lead_sourcing.icp_import_gate import _FIRMO_STATUS_SCORE

    firm = assess_company_firmographics(
        campaign_industry=campaign_industry,
        industry=prospect_industry,
        industry_origin=origin,
    )
    st = firm.industry.status
    if st is None:
        return 0
    return int(round(scale * int(_FIRMO_STATUS_SCORE.get(st, 0)) / 100))


def _norm(value: str | None) -> str:
    return (value or "").strip().lower()


def _icp_usable_campaign_field(value: str | None) -> bool:
    if value is None:
        return False
    text = value.strip()
    return not icp.is_icp_token_empty(text)


def score_prospect_against_campaign(
    prospect_fields: Mapping[str, str | None],
    *,
    campaign_country: str | None,
    campaign_industry: str | None,
    campaign_role: str | None,
    campaign_company_size: str | None = None,
    company_icp_relevance_score: int | None = None,
) -> tuple[int, int, ProspectStatus]:
    """
    Devuelve (compatibility_score 0–100, interest_probability 0–100, estado inicial clase).
    Score alineado con compute_icp_score_breakdown (import gate / auditoría).
    """
    from app.services.prospect_icp_admission import compute_admission_breakdown

    breakdown, tier, compatibility = compute_admission_breakdown(
        prospect_fields,
        campaign_country=campaign_country,
        campaign_industry=campaign_industry,
        campaign_role=campaign_role,
        campaign_company_size=campaign_company_size,
    )
    role_score = int(breakdown.role_score)

    noisy = is_noisy_prospect(
        role=prospect_fields.get("role"),
        company_name=prospect_fields.get("company_name"),
        linkedin_url=prospect_fields.get("linkedin_url"),
    )
    role_fail = _icp_usable_campaign_field(campaign_role) and role_score < MIN_ROLE_MATCH_FOR_IMPORT
    if noisy or role_fail:
        compatibility = min(compatibility, 45)

    bonus = 0
    if prospect_fields.get("email"):
        bonus += 8
    if prospect_fields.get("linkedin_url"):
        bonus += 5

    interest = compatibility - 12 + bonus
    interest = max(0, min(100, interest))

    status = (
        ProspectStatus.compatible
        if compatibility >= 70
        else ProspectStatus.not_compatible
    )

    return compatibility, interest, status


def explain_compatibility(
    prospect_fields: Mapping[str, str | None],
    *,
    campaign_country: str | None,
    campaign_industry: str | None,
    campaign_role: str | None,
    campaign_company_size: str | None = None,
    product_name: str | None = None,
) -> tuple[int, str]:
    from app.services.prospect_icp_score import (
        breakdown_score_reason,
        compute_campaign_compatibility_breakdown,
    )

    breakdown = compute_campaign_compatibility_breakdown(
        prospect_fields,
        campaign_country=campaign_country,
        campaign_industry=campaign_industry,
        campaign_role=campaign_role,
        campaign_company_size=campaign_company_size,
    )
    compat, _, _ = score_prospect_against_campaign(
        prospect_fields,
        campaign_country=campaign_country,
        campaign_industry=campaign_industry,
        campaign_role=campaign_role,
        campaign_company_size=campaign_company_size,
    )
    reason = breakdown_score_reason(breakdown)
    if product_name:
        reason = f"{reason}; producto: {product_name}"
    return compat, reason


def score_prospect_breakdown(
    prospect_fields: Mapping[str, str | None],
    *,
    campaign_country: str | None,
    campaign_industry: str | None,
    campaign_role: str | None,
    campaign_company_size: str | None = None,
) -> tuple[int, str, dict[str, int | str | bool]]:
    """Desglose alineado con compute_icp_score_breakdown (Lead Sourcing / import)."""
    from app.services.prospect_icp_admission import compute_admission_breakdown
    from app.services.prospect_icp_score import breakdown_score_reason

    breakdown, tier, compatibility = compute_admission_breakdown(
        prospect_fields,
        campaign_country=campaign_country,
        campaign_industry=campaign_industry,
        campaign_role=campaign_role,
        campaign_company_size=campaign_company_size,
    )
    role_score = int(breakdown.role_score)
    noisy = is_noisy_prospect(
        role=prospect_fields.get("role"),
        company_name=prospect_fields.get("company_name"),
        linkedin_url=prospect_fields.get("linkedin_url"),
    )
    role_active = _icp_usable_campaign_field(campaign_role)
    role_fail = role_active and role_score < MIN_ROLE_MATCH_FOR_IMPORT
    score_mode = "icp_breakdown"
    if noisy or role_fail:
        score_mode = "capped_role_or_noise"
    breakdown_dict: dict[str, int | str | bool] = {
        "industry_score": breakdown.industry_score,
        "role_score": breakdown.role_score,
        "country_score": breakdown.country_score,
        "company_size_score": breakdown.company_size_score,
        "additional_signals_score": breakdown.additional_signals_score,
        "final_score": breakdown.final_score,
        "admission_tier": tier,
        "score_mode": score_mode,
        "noisy": noisy,
        "role_fail": role_fail,
    }
    return compatibility, breakdown_score_reason(breakdown), breakdown_dict


def compute_interest_probability(
    *,
    current_status: str,
    prior_interest_level: str | None,
    objection_type: str | None,
    inbound_count: int,
    asks_questions: bool,
    wants_meeting: bool,
    last_inbound_text: str | None,
    days_since_last_inbound: float | None,
) -> tuple[int, str]:
    score = 20
    reasons: list[str] = []
    txt = (last_inbound_text or "").lower()

    if current_status == ProspectStatus.failed.value:
        return 6, "contacto fallido o error tecnico"
    if current_status == ProspectStatus.not_interested.value:
        return 10, "declaro no interes"
    if current_status == ProspectStatus.meeting_booked.value:
        return 98, "reunion agendada"

    if inbound_count > 0:
        score += min(25, inbound_count * 9)
        reasons.append(f"{inbound_count} respuestas")
    else:
        score = 18
        reasons.append("sin respuesta")

    il = (prior_interest_level or "low").lower()
    if il == "high":
        score += 28
        reasons.append("interes alto detectado")
    elif il == "medium":
        score += 14
        reasons.append("interes medio detectado")

    if wants_meeting or "reuni" in txt:
        score = max(score, 92)
        reasons.append("pidio reunion")
    elif "me interesa" in txt or "interesa" in txt:
        score = max(score, 82)
        reasons.append("expreso interes")
    elif objection_type == "send_info":
        score = max(score, 60)
        score = min(score, 70)
        reasons.append("pidio info")
    elif objection_type in ("now_not_priority", "now_not_time"):
        score = max(30, min(45, score))
        reasons.append("ahora no / no prioridad")
    elif objection_type == "not_interested":
        score = min(score, 15)
        reasons.append("no interesado")

    if asks_questions or "?" in txt:
        score += 9
        reasons.append("hizo pregunta concreta")

    if days_since_last_inbound is not None and inbound_count == 0:
        if days_since_last_inbound > 5:
            score -= 10
            reasons.append("silencio prolongado")
        elif days_since_last_inbound > 2:
            score -= 5

    score = max(0, min(100, int(round(score))))
    return score, ", ".join(reasons) if reasons else "score por señales conversacionales"
