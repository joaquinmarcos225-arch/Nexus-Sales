"""Forzar más contactos España vía Prospeo search-person directo (sin cache)."""
from __future__ import annotations

import json
from app.database.session import SessionLocal
from app.models.campaign import Campaign
from app.services.campaign_prospects import get_campaign_prospects_found_total, count_campaign_prospects
from app.services.credits import get_user_available_credits
from app.services.lead_sourcing import pipeline_store as store
from app.services.lead_sourcing.role_person_search import collect_role_first_people_progressive
from app.services.lead_sourcing.auto_bootstrap import auto_source_and_import_until_quota
from app.services.lead_sourcing.sourcing_efficiency import clear_sourcing_stall
from app.services.prospect_ingestion import find_duplicate_in_company, normalize_linkedin_url

db = SessionLocal()
try:
    c = db.get(Campaign, 12)
    clear_sourcing_stall(db, 12)
    row = store.get_or_create(db, 12)
    row.fit_threshold = 60
    # limpiar pipeline people que no sirven
    store.save_people(row, [])
    store.save_companies(row, [])
    meta = store.load_meta(row)
    meta.clear()
    meta["quota_force_full"] = True
    store.set_stage(row, "idle")
    store.save_meta(row, meta)
    db.commit()

    for page_pass in range(8):
        found = get_campaign_prospects_found_total(db, 12, campaign=c)
        if found >= 18:
            break
        clear_sourcing_stall(db, 12)
        people, diag = collect_role_first_people_progressive(
            c,
            limit=40,
            max_enrich=16,
            require_mobile=False,
            db=db,
        )
        # filtrar duplicados ya en Lanza y basura
        fresh = []
        for p in people:
            if find_duplicate_in_company(
                db,
                company_id=int(c.company_id),
                linkedin_url=normalize_linkedin_url(p.linkedin_url),
                email=p.email,
                phone=getattr(p, "phone", None),
                whatsapp=getattr(p, "whatsapp", None),
            ) is not None:
                continue
            co = (p.company_name or "").lower()
            if "avicola" in co or "disonex" in co:
                continue
            if (p.country or "").lower() in ("colombia", "mexico", "argentina", "peru", "chile"):
                continue
            fresh.append(p)
        print(f"pass={page_pass} raw={len(people)} fresh={len(fresh)} diag_keys={list((diag or {}).keys())[:12]}")
        print(" diag", json.dumps({k: diag.get(k) for k in ("raw_hits","enriched","provider_queries","role_rejected","pages") if isinstance(diag, dict)}, ensure_ascii=False, default=str)[:400])
        for p in fresh[:6]:
            print(" ", getattr(p, "full_name", None), p.role, p.company_name, p.country, p.email, bool(p.linkedin_url), p.compatibility_score, getattr(p, "provider", None))

        row = store.get_or_create(db, 12)
        # merge fresh into pipeline
        existing = {p.external_id: p for p in (store.load_people(row) or [])}
        for p in fresh:
            existing[p.external_id] = p
        store.save_people(row, list(existing.values()))
        store.set_stage(row, "ready_to_import")
        meta = store.load_meta(row)
        meta["mvp_mode"] = "role_first"
        store.save_meta(row, meta)
        db.commit()

        result = auto_source_and_import_until_quota(db, c, max_pipeline_passes=1)
        db.commit()
        print(" import", result.get("imported"), "found", get_campaign_prospects_found_total(db, 12, campaign=c), (result.get("message") or "")[:160])
        if int(result.get("imported") or 0) == 0 and len(fresh) == 0:
            # sin fresh: igual intentar full pipeline por si Brave trae
            break

    print("FINAL", json.dumps({
        "found": get_campaign_prospects_found_total(db, 12, campaign=c),
        "active": count_campaign_prospects(db, 12),
        "credits": get_user_available_credits(db, int(c.company_id), 9),
    }, ensure_ascii=False))
finally:
    db.close()
print("DONE")
