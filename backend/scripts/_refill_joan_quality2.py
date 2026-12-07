"""Forzar refill C12: bajar found_total al vivo (leads no tocados) y rellenar SaaS ES."""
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
from app.services.lead_sourcing.pipeline import _run_role_first_people
from app.services.lead_sourcing.auto_bootstrap import auto_source_and_import_until_quota
from app.services.lead_sourcing.sourcing_efficiency import clear_sourcing_stall

db = SessionLocal()
try:
    c = db.get(Campaign, 12)
    if c is None:
        print("NO_CAMPAIGN")
        raise SystemExit(1)

    live = count_campaign_prospects(db, 12)
    # Leads borrados no estaban en secuencia: liberar cupo found para reemplazo de calidad.
    c.prospects_found_total = live
    c.target_company_size = "1–50 empleados"
    db.commit()
    print("RESET_FOUND", live, "target", c.prospect_count, "industry", (c.target_industry or "")[:80])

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

    for i in range(12):
        found = get_campaign_prospects_found_total(db, 12, campaign=c)
        live_n = count_campaign_prospects(db, 12)
        print(f"--- pass={i} found={found} live={live_n} ---")
        if found >= int(c.prospect_count or 20):
            break
        clear_sourcing_stall(db, 12)
        row = store.get_or_create(db, 12)
        meta = store.load_meta(row)
        # Si el pipeline quedó con gente que no importa, limpiar entre pases
        if i and i % 3 == 0:
            store.save_people(row, [])
            store.save_companies(row, [])
            meta = store.load_meta(row)
            meta["quota_force_full"] = True
            store.save_meta(row, meta)
            db.commit()
        n = _run_role_first_people(db, row, meta, c, people_limit=40)
        db.commit()
        people = store.load_people(row) or []
        print(f" role_first={n} pipeline_people={len(people)}")
        for pe in people[:8]:
            print(
                "  ",
                (getattr(pe, "full_name", None) or "")[:28],
                "|",
                (pe.role or "")[:24],
                "|",
                (pe.company_name or "")[:22],
                "|",
                (pe.industry or "")[:36],
                "|",
                pe.country,
                "|",
                pe.compatibility_score,
            )
        result = auto_source_and_import_until_quota(db, c, max_pipeline_passes=2)
        db.commit()
        print(
            " import",
            result.get("imported"),
            "after_found",
            get_campaign_prospects_found_total(db, 12, campaign=c),
            (result.get("message") or result.get("reason") or "")[:180],
        )

    rows = list(db.scalars(select(Prospect).where(Prospect.campaign_id == 12)).all())
    print("SAMPLE")
    for p in rows:
        print(
            "P",
            p.id,
            "|",
            (p.name or "")[:36],
            "|",
            (p.company_name or "")[:28],
            "|",
            (p.industry or "")[:44],
            "|",
            p.country,
            "|",
            getattr(p, "compatibility_score", None),
        )
    print(
        "FINAL",
        json.dumps(
            {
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
