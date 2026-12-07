"""Cero fuera-de-ICP: pedís X → solo X (con variaciones), nunca Y.

No es un filtro “anti-vet para tech”: es simétrico.
- SaaS/ES → no clínicas veterinarias (aunque Prospeo diga Software).
- Veterinaria → no SaaS.
"""

from __future__ import annotations

from types import SimpleNamespace

from app.services import explorar as explorar_svc
from app.services.lead_sourcing.firmographics import (
    icp_industry_clusters,
    sector_mismatch_reason,
)
from app.services.lead_sourcing.icp_import_gate import lead_passes_icp_import_gate


JOAN_INDUSTRY = (
    "Software Development, IT Services and IT Consulting, "
    "Technology, Information and Internet"
)
JOAN_ROLE = (
    "Founder, Head of Sales, Gerente Comercial, Sales Manager, "
    "Director Comercial, VP Sales"
)


def _camp(**kw):
    return SimpleNamespace(
        target_industry=kw.get("target_industry", JOAN_INDUSTRY),
        target_country=kw.get("target_country", "España"),
        target_role=kw.get("target_role", JOAN_ROLE),
        target_company_size=kw.get("target_company_size", "1–50 empleados"),
    )


def _lead(**kw):
    base = dict(
        role="CEO & Co-Founder",
        industry="Software Development",
        industry_origin="prospeo",
        country="Spain",
        company_size="11-20",
        size_origin="prospeo",
        company_name="Acme SaaS",
        company_domain="acme.com",
        linkedin_url="https://linkedin.com/in/x",
        email="ceo@acme.com",
        compatibility_score=90,
    )
    base.update(kw)
    return SimpleNamespace(**base)


def test_icp_clusters_for_tech_and_vet():
    assert "tech" in icp_industry_clusters(JOAN_INDUSTRY)
    assert "veterinary" in icp_industry_clusters("Veterinary Services")
    assert icp_industry_clusters(None) == set()


def test_mismatch_is_symmetric():
    # Pedís tech → vet fuera
    assert sector_mismatch_reason(
        JOAN_INDUSTRY,
        company_name="Clínica Veterinaria Norte",
        role="CEO",
        industry="Software Development",
    )
    # Pedís vet → SaaS fuera
    assert sector_mismatch_reason(
        "Veterinary",
        company_name="NubeApp SaaS",
        role="CEO",
        industry="Software Development",
    )
    # Pedís vet → vet OK
    assert not sector_mismatch_reason(
        "Veterinary",
        company_name="Clínica Veterinaria Norte",
        role="Director",
        industry="Veterinary",
    )
    # Pedís tech → SaaS OK
    assert not sector_mismatch_reason(
        JOAN_INDUSTRY,
        company_name="Codee",
        role="CEO",
        industry="Software Development",
    )


def test_joan_saas_campaign_rejects_vet_keeps_saas():
    camp = _camp()
    assert not lead_passes_icp_import_gate(
        _lead(company_name="Clínica Veterinaria Sur", role="CEO", industry="Software Development"),
        camp,
    )
    assert not lead_passes_icp_import_gate(
        _lead(company_name="Pet Hospital Madrid", role="Founder", industry="IT Services and IT Consulting"),
        camp,
    )
    assert lead_passes_icp_import_gate(
        _lead(company_name="Codee", role="CEO & Co-Founder", industry="Software Development"),
        camp,
    )


def test_veterinary_campaign_rejects_saas_keeps_vet():
    camp = _camp(
        target_industry="Veterinary",
        target_role="Founder, CEO, Director",
    )
    assert not lead_passes_icp_import_gate(
        _lead(company_name="Codee", role="CEO", industry="Software Development"),
        camp,
    )
    assert lead_passes_icp_import_gate(
        _lead(
            company_name="Clínica Veterinaria Centro",
            role="CEO",
            industry="Veterinary",
            company_domain="vetcentro.es",
            email="ceo@vetcentro.es",
        ),
        camp,
    )


def test_explorar_x_only_x_both_directions():
    tech_filters = explorar_svc.build_filters(
        titles=["CEO"],
        location="España",
        industries=["Software Development"],
    )
    vet_filters = explorar_svc.build_filters(
        titles=["CEO"],
        location="España",
        industries=["Veterinary"],
    )
    vet_hit = {
        "person_id": "v1",
        "name": "Dr Vet",
        "role": "CEO",
        "company_name": "Clínica Veterinaria Centro",
        "industry": "Veterinary",
        "country": "Spain",
        "company_size": "11-20",
    }
    saas_hit = {
        "person_id": "s1",
        "name": "Ana SaaS",
        "role": "CEO",
        "company_name": "NubeApp",
        "industry": "Software Development",
        "country": "Spain",
        "company_size": "11-20",
    }
    # tech search
    assert not explorar_svc.hit_matches_filters(vet_hit, tech_filters)
    assert explorar_svc.hit_matches_filters(saas_hit, tech_filters)
    # vet search (si el catálogo acepta Veterinary; si sanitize lo saca, skip soft)
    if "company_industry" in vet_filters:
        assert explorar_svc.hit_matches_filters(vet_hit, vet_filters)
        assert not explorar_svc.hit_matches_filters(saas_hit, vet_filters)
