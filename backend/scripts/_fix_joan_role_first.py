"""Forzar rol-first España en campaña 12 e importar."""
from __future__ import annotations

import json
from app.database.session import SessionLocal
from app.models.campaign import Campaign
from app.services.campaign_prospects import (
    count_campaign_prospects,
    get_campaign_prospects_found_total,
)
from app.services.lead_sourcing import pipeline_store as store
from app.services.lead_sourcing.pipeline import _run_role_first_people, run_step
from app.services.lead_sourcing.auto_bootstrap import auto_source_and_import_until_quota
from app.services.credits import get_user_available_credits

db = SessionLocal()
try:
    c = db.get(Campaign, 12)
    if c is None:
        print("NO_CAMPAIGN")
        raise SystemExit(1)

    # Asegurar ICP usable para España SaaS
    if "50" not in (c.target_company_size or ""):
        c.target_company_size = "1–50 empleados"
    # Limpiar basura del cache (Colombia / avícolas)
    row = store.get_or_create(db, 12)
    meta = store.load_meta(row)
    store.save_companies(row, [])
    store.save_people(row, [])
    meta["quota_force_full"] = True
    meta.pop("enrich_progress", None)
    meta.pop("nexus_company_cache", None)
    meta.pop("sourcing_stall", None)
    meta.pop("prospeo_empty_domain_roles", None)
    meta.pop("last_error", None)
    store.set_stage(row, "idle")
    store.save_meta(row, meta)
    db.commit()

    # Rol-first directo (Founder / Head of Sales / etc. en España)
    n = _run_role_first_people(db, row, meta, c, people_limit=40)
    db.commit()
    people = store.load_people(row) or []
    print("role_first_people", n, "stored", len(people))
    for p in people[:10]:
        name = getattr(p, "full_name", None) or getattr(p, "name", None)
        print("person", name, getattr(p, "role", None), getattr(p, "company_name", None), getattr(p, "country", None), getattr(p, "email", None))

    # Importar hasta cupo
    result = auto_source_and_import_until_quota(db, c, max_pipeline_passes=3)
    db.commit()
    print("import", json.dumps({
        k: result.get(k) for k in (
            "imported", "prospect_count_after", "quota_met", "message", "ok", "pipeline_runs"
        )
    }, ensure_ascii=False, default=str)[:1500])
    print("found", get_campaign_prospects_found_total(db, 12, campaign=c),
          "active", count_campaign_prospects(db, 12),
          "joan_credits", get_user_available_credits(db, 1, 9))
finally:
    db.close()
print("DONE")
