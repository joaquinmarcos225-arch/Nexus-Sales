"""Seguir llenando campaña 12 con rol-first España (varios pases)."""
from __future__ import annotations

import json
from app.database.session import SessionLocal
from app.models.campaign import Campaign
from app.services.campaign_prospects import (
    count_campaign_prospects,
    get_campaign_prospects_found_total,
)
from app.services.lead_sourcing import pipeline_store as store
from app.services.lead_sourcing.pipeline import _run_role_first_people
from app.services.lead_sourcing.auto_bootstrap import auto_source_and_import_until_quota
from app.services.credits import get_user_available_credits

TARGET = 12  # al menos 12 para que Joan vea movimiento real hoy

db = SessionLocal()
try:
    c = db.get(Campaign, 12)
    if c is None:
        print("NO_CAMPAIGN")
        raise SystemExit(1)
    c.target_company_size = "1–50 empleados"
    # Ampliar un poco industrias genéricas SaaS no ayuda; país sí.
    db.commit()

    for i in range(6):
        found = get_campaign_prospects_found_total(db, 12, campaign=c)
        if found >= TARGET:
            break
        row = store.get_or_create(db, 12)
        meta = store.load_meta(row)
        meta["quota_force_full"] = True
        # No borrar gente importable previa
        n = _run_role_first_people(db, row, meta, c, people_limit=40)
        db.commit()
        people = store.load_people(row) or []
        print(f"pass={i} role_first_newish={n} people_pipeline={len(people)} found_before={found}")
        result = auto_source_and_import_until_quota(db, c, max_pipeline_passes=2)
        db.commit()
        print("import", json.dumps({
            "imported": result.get("imported"),
            "after": result.get("prospect_count_after"),
            "msg": (result.get("message") or "")[:240],
        }, ensure_ascii=False))

    print("FINAL", json.dumps({
        "found": get_campaign_prospects_found_total(db, 12, campaign=c),
        "active": count_campaign_prospects(db, 12),
        "joan_credits": get_user_available_credits(db, 1, 9),
        "size": c.target_company_size,
    }, ensure_ascii=False))
finally:
    db.close()
print("DONE")
