"""Mover Joan + campaña 12 + producto LANZA a empresa propia (sin chocar con CostGuard)."""
from __future__ import annotations

import json
from sqlalchemy import select, update
from app.core.security import hash_password
from app.database.session import SessionLocal
from app.models.campaign import Campaign
from app.models.company import Company
from app.models.credit_wallet import CreditWallet
from app.models.enums import UserRole
from app.models.product import Product
from app.models.prospect import Prospect
from app.models.seller_allocation import SellerCreditAllocation
from app.models.user import User
from app.services.credits import allocate_to_seller, get_user_available_credits, get_wallet_totals, top_up_company
from app.services.lead_sourcing import pipeline_store as store
from app.services.lead_sourcing.pipeline import _run_role_first_people
from app.services.lead_sourcing.auto_bootstrap import auto_source_and_import_until_quota
from app.services.campaign_prospects import (
    count_campaign_prospects,
    get_campaign_prospects_found_total,
)

JOAN_ID = 9
CAMPAIGN_ID = 12
PRODUCT_ID = 3
LOGIN = "Joan.Garcia"
PASSWORD = "NexusJoan26"


def main() -> int:
    db = SessionLocal()
    try:
        joan = db.get(User, JOAN_ID)
        camp = db.get(Campaign, CAMPAIGN_ID)
        product = db.get(Product, PRODUCT_ID)
        if joan is None or camp is None or product is None:
            print("ERROR missing joan/campaign/product")
            return 1

        # Empresa Lanza (idempotente)
        lanza = db.scalars(
            select(Company).where(Company.name == "Lanza Acquisition")
        ).first()
        if lanza is None:
            lanza = Company(
                name="Lanza Acquisition",
                billing_status="trialing",
                billing_provider="dev",
            )
            db.add(lanza)
            db.flush()
            print("created company", lanza.id)
        else:
            lanza.billing_status = "trialing"
            if not (lanza.billing_provider or "").strip():
                lanza.billing_provider = "dev"
            print("existing company", lanza.id)

        # Wallet + 40 créditos de pool (para Joan y margen)
        wallet = db.scalars(
            select(CreditWallet).where(CreditWallet.company_id == lanza.id)
        ).first()
        if wallet is None:
            top_up_company(db, lanza.id, 40, actor_user_id=joan.id, note="Alta Lanza / Joan prueba")
        else:
            _, total, assigned, free = get_wallet_totals(db, lanza.id)
            if free < 20:
                top_up_company(
                    db,
                    lanza.id,
                    40 - free,
                    actor_user_id=joan.id,
                    note="Top-up Lanza / Joan",
                )

        # Mover Joan
        joan.company_id = lanza.id
        joan.role = UserRole.gerente.value
        joan.email = LOGIN
        joan.password_hash = hash_password(PASSWORD)
        joan.is_active = True
        joan.first_name = "Joan"
        joan.last_name = "Garcia"
        joan.name = "Joan Garcia"

        # Producto: clonar a Lanza si sigue en CostGuard (y sacar el original de CostGuard)
        if int(product.company_id) != int(lanza.id):
            old_product = product
            clone = Product(
                company_id=lanza.id,
                name=product.name,
                description=product.description or "",
                value_proposition=product.value_proposition or "",
                target_notes=product.target_notes or "",
                market_scope=product.market_scope or "b2b",
                potential_filters=product.potential_filters,
                potential_filters_hash=product.potential_filters_hash,
                is_active=True,
            )
            db.add(clone)
            db.flush()
            product = clone
            # No dejar el producto del cliente en CostGuard (contaminación de tenant).
            old_product.is_active = False
            print("cloned product", product.id, "deactivated old", old_product.id)
        camp.product_id = product.id

        # Mover campaña + prospectos existentes
        old_cid = int(camp.company_id)
        camp.company_id = lanza.id
        camp.seller_id = joan.id
        camp.target_company_size = "1–50 empleados"
        db.execute(
            update(Prospect)
            .where(Prospect.campaign_id == camp.id)
            .values(company_id=lanza.id, owner_user_id=joan.id)
        )

        # Allocation Joan en Lanza
        alloc = db.scalars(
            select(SellerCreditAllocation).where(
                SellerCreditAllocation.company_id == lanza.id,
                SellerCreditAllocation.seller_id == joan.id,
            )
        ).first()
        if alloc is None:
            allocate_to_seller(db, lanza.id, joan.id, 20, actor_user_id=joan.id)
        else:
            need = 20 - max(0, int(alloc.allocated_balance) - int(alloc.used_balance))
            if need > 0:
                allocate_to_seller(db, lanza.id, joan.id, need, actor_user_id=joan.id)

        # Liberar used de CostGuard viejo si queda basura
        old_alloc = db.scalars(
            select(SellerCreditAllocation).where(
                SellerCreditAllocation.company_id == old_cid,
                SellerCreditAllocation.seller_id == joan.id,
            )
        ).first()
        if old_alloc is not None:
            old_alloc.allocated_balance = 0
            old_alloc.used_balance = 0

        db.commit()

        # Reset pipeline y buscar gente España sin choque CostGuard
        row = store.get_or_create(db, camp.id)
        meta = store.load_meta(row)
        store.save_companies(row, [])
        store.save_people(row, [])
        meta.clear()
        meta["quota_force_full"] = True
        store.set_stage(row, "idle")
        store.save_meta(row, meta)
        db.commit()

        total_imported = 0
        for i in range(8):
            found = get_campaign_prospects_found_total(db, camp.id, campaign=camp)
            if found >= 15:
                break
            row = store.get_or_create(db, camp.id)
            meta = store.load_meta(row)
            n = _run_role_first_people(db, row, meta, camp, people_limit=40)
            db.commit()
            result = auto_source_and_import_until_quota(db, camp, max_pipeline_passes=2)
            db.commit()
            total_imported += int(result.get("imported") or 0)
            print(
                f"pass={i} role={n} imported={result.get('imported')} "
                f"found={get_campaign_prospects_found_total(db, camp.id, campaign=camp)} "
                f"msg={(result.get('message') or '')[:160]}"
            )

        print("OK", json.dumps({
            "lanza_id": lanza.id,
            "joan_company": joan.company_id,
            "joan_role": joan.role,
            "campaign_company": camp.company_id,
            "product_id": product.id,
            "found": get_campaign_prospects_found_total(db, camp.id, campaign=camp),
            "active": count_campaign_prospects(db, camp.id),
            "joan_credits": get_user_available_credits(db, lanza.id, joan.id),
            "pool_free": get_wallet_totals(db, lanza.id)[3],
            "total_imported_this_run": total_imported,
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
