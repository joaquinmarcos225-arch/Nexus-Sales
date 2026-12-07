"""Forzar sourcing campaña 12 + ampliar créditos Joan + relajar size si hace falta."""
from __future__ import annotations

import json
from sqlalchemy import select
from app.database.session import SessionLocal
from app.models.campaign import Campaign
from app.models.user import User
from app.models.seller_allocation import SellerCreditAllocation
from app.services.credits import (
    allocate_to_seller,
    get_user_available_credits,
    get_wallet_totals,
    release_user_credits,
)
from app.services.lead_sourcing.auto_bootstrap import auto_source_and_import_until_quota
from app.services.lead_sourcing import pipeline_store as sourcing_store
from app.services.campaign_prospects import (
    count_campaign_prospects,
    get_campaign_prospects_found_total,
)

CAMPAIGN_ID = 12
JOAN_ID = 9
TOPUP_IF_BELOW = 20


def main() -> int:
    db = SessionLocal()
    try:
        c = db.get(Campaign, CAMPAIGN_ID)
        joan = db.get(User, JOAN_ID)
        if c is None or joan is None:
            print("ERROR missing campaign/user")
            return 1

        print("before", json.dumps({
            "status": c.status,
            "size": c.target_company_size,
            "country": c.target_country,
            "found": get_campaign_prospects_found_total(db, c.id, campaign=c),
            "active": count_campaign_prospects(db, c.id),
            "joan_avail": get_user_available_credits(db, joan.company_id, joan.id),
            "pool_free": get_wallet_totals(db, joan.company_id)[3],
        }, ensure_ascii=False))

        # Size 1-10 + Founder/VP Sales en SaaS España suele dar 0. Ampliar a 1-50.
        size = (c.target_company_size or "").strip().lower()
        if "1" in size and "10" in size and "50" not in size and "200" not in size:
            c.target_company_size = "1–50 empleados"
            print("size_relaxed", c.target_company_size)

        # Devolver créditos reservados de la campaña vacía y volver a dejarle cupo.
        row = db.scalars(
            select(SellerCreditAllocation).where(
                SellerCreditAllocation.company_id == joan.company_id,
                SellerCreditAllocation.seller_id == joan.id,
            )
        ).first()
        if row is not None and int(row.used_balance) > 0 and count_campaign_prospects(db, c.id) == 0:
            used = int(row.used_balance)
            release_user_credits(
                db,
                joan.company_id,
                joan.id,
                used,
                reason=f"devolución campaña {c.id} sin prospectos importados",
                actor_user_id=joan.id,
            )
            print("released_used", used)

        avail = get_user_available_credits(db, joan.company_id, joan.id)
        if avail < TOPUP_IF_BELOW:
            need = TOPUP_IF_BELOW - avail
            free = get_wallet_totals(db, joan.company_id)[3]
            if free >= need:
                allocate_to_seller(
                    db,
                    joan.company_id,
                    joan.id,
                    need,
                    actor_user_id=joan.id,
                )
                print("topup", need)
            else:
                print("WARN pool_free_insufficient", free, "need", need)

        db.commit()

        # Limpiar stall / meta vacía para reintentar fuerte
        try:
            rowp = sourcing_store.get_or_create(db, c.id)
            meta = sourcing_store.load_meta(rowp)
            meta.pop("sourcing_stall", None)
            meta.pop("prospeo_health", None)
            meta["quota_force_full"] = True
            sourcing_store.save_meta(rowp, meta)
            db.commit()
        except Exception as e:  # noqa: BLE001
            print("meta_reset_err", e)
            db.rollback()

        result = auto_source_and_import_until_quota(db, c, max_pipeline_passes=5)
        db.commit()
        print("sourcing", json.dumps(result, ensure_ascii=False, default=str)[:2000])

        rowp = sourcing_store.get_or_create(db, c.id)
        companies = sourcing_store.load_companies(rowp) or []
        people = sourcing_store.load_people(rowp) or []
        print("pipeline", json.dumps({
            "stage": rowp.stage,
            "companies": len(companies),
            "people": len(people),
            "company_names": [getattr(x, "name", None) or (x.get("name") if isinstance(x, dict) else None) for x in companies[:8]],
            "people_names": [
                getattr(x, "full_name", None) or getattr(x, "name", None) or (x.get("full_name") if isinstance(x, dict) else None)
                for x in people[:8]
            ],
        }, ensure_ascii=False, default=str))

        print("after", json.dumps({
            "status": c.status,
            "size": c.target_company_size,
            "found": get_campaign_prospects_found_total(db, c.id, campaign=c),
            "active": count_campaign_prospects(db, c.id),
            "joan_avail": get_user_available_credits(db, joan.company_id, joan.id),
            "alloc": (
                None
                if (r := db.scalars(select(SellerCreditAllocation).where(SellerCreditAllocation.seller_id == joan.id)).first()) is None
                else (r.allocated_balance, r.used_balance)
            ),
        }, ensure_ascii=False))
        return 0
    except Exception as e:  # noqa: BLE001
        db.rollback()
        print("ERROR", type(e).__name__, str(e)[:800])
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
