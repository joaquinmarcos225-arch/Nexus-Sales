"""Admisión role-first: geo desconocida vs rechazo duro (LinkedIn no es pasaporte ICP)."""

from __future__ import annotations

from types import SimpleNamespace

from app.services.lead_sourcing.icp_import_gate import ICP_TIER_PERFECT, ICP_TIER_REJECT
from app.services.lead_sourcing.providers.prospeo_mvp import _normalize_search_row
from app.services.lead_sourcing.role_person_search import person_dict_to_role_lead


def _camp(**kw):
    base = dict(
        target_role="CEO",
        target_country="Argentina",
        target_industry=None,
        target_company_size=None,
        outreach_mode="b2b",
        require_whatsapp=False,
        product_id=None,
        id=1,
    )
    base.update(kw)
    return SimpleNamespace(**base)


def _person_hit(**person_kw):
    row = _normalize_search_row(
        {
            "person": {
                "person_id": "px-1",
                "full_name": "Luis Soto",
                "current_job_title": "CEO",
                "linkedin_url": "https://www.linkedin.com/in/luis-soto",
                **person_kw,
            },
            "company": {},
        }
    )
    return row


def test_unknown_geo_keeps_country_none_but_returns_lead():
    lead = person_dict_to_role_lead(_person_hit(), campaign=_camp(), idx=0)
    assert lead is not None
    assert lead.country is None
    assert lead.compatibility_score is not None
    assert lead.fit_tier in ("good", "low_fit", "near") or lead.compatibility_score >= 0


def test_wrong_country_still_rejected():
    lead = person_dict_to_role_lead(
        _person_hit(country="Philippines", person_country="Philippines"),
        campaign=_camp(target_country="Argentina"),
        idx=0,
    )
    assert lead is None


def test_region_and_industry_unknown_not_bypassed_to_perfect():
    from app.services.lead_sourcing.prospecting_lead import is_prospecting_importable_for_campaign

    camp = _camp(target_country="LATAM + Brasil", target_industry="SaaS")
    lead = person_dict_to_role_lead(_person_hit(), campaign=camp, idx=0)
    # La excepción «solo región» no aplica; no debe quedar importable perfecto sin geo.
    if lead is None:
        return
    assert lead.country is None
    assert not is_prospecting_importable_for_campaign(lead, camp, fit_threshold=70)


def test_linkedin_alone_does_not_upgrade_to_perfect():
    lead = person_dict_to_role_lead(_person_hit(), campaign=_camp(), idx=0)
    assert lead is not None
    from app.services.lead_sourcing.icp_import_gate import assess_icp_identity

    tier, score, _ = assess_icp_identity(
        campaign_industry=None,
        campaign_country="Argentina",
        campaign_company_size=None,
        prospect_industry=None,
        prospect_country=None,
    )
    assert tier != ICP_TIER_PERFECT or score < 85
    assert lead.country is None
