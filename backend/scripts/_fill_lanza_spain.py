"""Llenar campaña 12 (Lanza) con Prospeo España, sin cache basura."""
from __future__ import annotations

import json
from app.database.session import SessionLocal
from app.models.campaign import Campaign
from app.services.campaign_prospects import (
    count_campaign_prospects,
    get_campaign_prospects_found_total,
)
from app.services.credits import get_user_available_credits
from app.services.lead_sourcing import pipeline_store as store
from app.services.lead_sourcing.pipeline import _run_role_first_people
from app.services.lead_sourcing.auto_bootstrap import auto_source_and_import_until_quota
from app.services.lead_sourcing.sourcing_efficiency import clear_sourcing_stall

db = SessionLocal()
try:
    c = db.get(Campaign, 12)
    clear_sourcing_stall(db, 12)
    # Bajar umbral un punto para no perder Founders 69
    row = store.get_or_create(db, 12)
    if int(row.fit_threshold or 70) > 65:
        row.fit_threshold = 65
    # Limpiar people de cache Colombia
    people = store.load_people(row) or []
    kept = []
    for p in people:
        co = (p.company_name or "").lower()
        if "avicola" in co or "disonex" in co or "valdavia" in co:
            continue
        # sin país y provider cache → fuera
        if (getattr(p, "provider", None) == "nexus_cache") and not (p.country or "").strip():
            continue
        kept.append(p)
    store.save_people(row, kept)
    meta = store.load_meta(row)
    meta.pop("sourcing_stall", None)
    meta["quota_force_full"] = True
    # forzar a no preferir cache saturado: vaciar companies
    store.save_companies(row, [])
    store.save_meta(row, meta)
    db.commit()

    for i in range(10):
        found = get_campaign_prospects_found_total(db, 12, campaign=c)
        if found >= 15:
            break
        clear_sourcing_stall(db, 12)
        row = store.get_or_create(db, 12)
        meta = store.load_meta(row)
        n = _run_role_first_people(db, row, meta, c, people_limit=50)
        db.commit()
        people = store.load_people(row) or []
        print(f"pass={i} role={n} people={len(people)} found={found}")
        for p in people[:5]:
            print(" ", getattr(p, "full_name", None), p.role, p.company_name, p.country, bool(p.email), bool(p.linkedin_url), p.compatibility_score)
        result = auto_source_and_import_until_quota(db, c, max_pipeline_passes=2)
        db.commit()
        print(" import", result.get("imported"), (result.get("message") or "")[:180])

    print("FINAL", json.dumps({
        "found": get_campaign_prospects_found_total(db, 12, campaign=c),
        "active": count_campaign_prospects(db, 12),
        "credits": get_user_available_credits(db, 3, 9),
        "fit": store.get_or_create(db, 12).fit_threshold,
    }, ensure_ascii=False))
finally:
    db.close()
print("DONE")
