"""Purgar leads fuera de ICP SaaS en campaña 12 y rellenar con Prospeo estricto."""
from __future__ import annotations

import json
from sqlalchemy import select
from app.database.session import SessionLocal
from app.models.campaign import Campaign
from app.models.prospect import Prospect
from app.services.campaign_prospects import (
    count_campaign_prospects,
    get_campaign_prospects_found_total,
)
from app.services.credits import get_user_available_credits
from app.services.lead_sourcing import pipeline_store as store
from app.services.lead_sourcing.icp_import_gate import icp_import_gate_reason
from app.services.lead_sourcing.pipeline import _run_role_first_people
from app.services.lead_sourcing.auto_bootstrap import auto_source_and_import_until_quota
from app.services.lead_sourcing.sourcing_efficiency import clear_sourcing_stall
from app.services.prospect_scoring import score_prospect_against_campaign


def _gate_fail(c: Campaign, p: Prospect) -> str | None:
    score, _, _ = score_prospect_against_campaign(
        {
            "role": p.role,
            "industry": p.industry,
            "industry_origin": getattr(p, "industry_origin", None) or "prospeo",
            "country": p.country,
            "email": p.email,
            "linkedin_url": p.linkedin_url,
            "company_size": getattr(p, "company_size", None),
            "employee_count": getattr(p, "employee_count", None),
            "size_origin": getattr(p, "size_origin", None),
        },
        campaign_country=c.target_country,
        campaign_industry=c.target_industry,
        campaign_role=c.target_role,
        campaign_company_size=c.target_company_size,
    )
    return icp_import_gate_reason(
        campaign_role=c.target_role,
        campaign_industry=c.target_industry,
        campaign_country=c.target_country,
        campaign_company_size=c.target_company_size,
        prospect_role=p.role,
        prospect_industry=p.industry,
        prospect_country=p.country,
        company_name=p.company_name,
        company_domain=getattr(p, "company_domain", None),
        linkedin_url=p.linkedin_url,
        email=p.email,
        company_size=getattr(p, "company_size", None),
        employee_count=getattr(p, "employee_count", None),
        industry_origin=getattr(p, "industry_origin", None) or "prospeo",
        size_origin=getattr(p, "size_origin", None),
        compatibility_score=score,
        fit_threshold=70,
    )


db = SessionLocal()
try:
    c = db.get(Campaign, 12)
    if c is None:
        print("NO_CAMPAIGN")
        raise SystemExit(1)
    c.target_company_size = "1–50 empleados"
    rows = list(db.scalars(select(Prospect).where(Prospect.campaign_id == 12)).all())
    removed = 0
    kept = 0
    for p in rows:
        reason = _gate_fail(c, p)
        if reason:
            print("DROP", p.id, p.name, p.company_name, p.industry, "->", reason[:120])
            db.delete(p)
            removed += 1
        else:
            kept += 1
            print("KEEP", p.id, p.name, p.company_name, p.industry)
    # Sync cupo found
    c.prospects_found_total = kept
    db.commit()

    clear_sourcing_stall(db, 12)
    row = store.get_or_create(db, 12)
    row.fit_threshold = 70
    store.save_companies(row, [])
    store.save_people(row, [])
    meta = store.load_meta(row)
    meta.clear()
    meta["quota_force_full"] = True
    store.set_stage(row, "idle")
    store.save_meta(row, meta)
    db.commit()

    for i in range(10):
        found = get_campaign_prospects_found_total(db, 12, campaign=c)
        if found >= 18:
            break
        clear_sourcing_stall(db, 12)
        row = store.get_or_create(db, 12)
        meta = store.load_meta(row)
        n = _run_role_first_people(db, row, meta, c, people_limit=40)
        db.commit()
        people = store.load_people(row) or []
        print(f"pass={i} role_first={n} pipeline_people={len(people)} found={found}")
        for pe in people[:6]:
            print(
                " ",
                getattr(pe, "full_name", None),
                pe.role,
                pe.company_name,
                pe.industry,
                pe.country,
                pe.compatibility_score,
            )
        result = auto_source_and_import_until_quota(db, c, max_pipeline_passes=2)
        db.commit()
        print(" import", result.get("imported"), (result.get("message") or "")[:200])

    print(
        "FINAL",
        json.dumps(
            {
                "removed": removed,
                "kept_before_refill": kept,
                "found": get_campaign_prospects_found_total(db, 12, campaign=c),
                "active": count_campaign_prospects(db, 12),
                "credits": get_user_available_credits(db, int(c.company_id), 9),
            },
            ensure_ascii=False,
        ),
    )
finally:
    db.close()
print("DONE")
