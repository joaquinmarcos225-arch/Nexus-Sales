"""Checkout one-shot de paquetes de créditos (MP / Stripe / dev)."""

from __future__ import annotations

import logging
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.company import Company
from app.models.credit_ledger import CreditLedgerEntry
from app.models.user import User
from app.services.billing import config as cfg
from app.services.billing import service as billing
from app.services.billing.mercadopago_client import MercadoPagoError, _headers as mp_headers
from app.services.billing.stripe_client import StripeError, _form as stripe_form, _headers as stripe_headers
from app.services.credit_packs import CreditPackDef, get_credit_pack
from app.services.credits import CreditError, top_up_company
from app.services.lead_sourcing.sourcing_efficiency import clear_all_sourcing_stalls
from app.services.provider_guard import clear_brave_quota_pause

_logger = logging.getLogger("nexus.billing.credit_pack")

MP_API = "https://api.mercadopago.com"
STRIPE_API = "https://api.stripe.com/v1"


def pack_external_reference(company_id: int, pack_key: str) -> str:
    return f"nexus-company-{company_id}-pack-{pack_key}"


def parse_nexus_external_ref(ref: str) -> tuple[int | None, str | None, str | None]:
    """
    Parsea external_reference Nexus.
    Retorna (company_id, ref_type, ref_value) donde ref_type es plan|pack.
    """
    ref = (ref or "").strip()
    if not ref.startswith("nexus-company-"):
        return None, None, None
    parts = ref.split("-")
    try:
        idx = parts.index("company")
        company_id = int(parts[idx + 1])
    except (ValueError, IndexError):
        return None, None, None
    if "pack" in parts:
        pack_idx = parts.index("pack")
        if pack_idx + 1 < len(parts):
            return company_id, "pack", parts[pack_idx + 1]
    if "plan" in parts:
        plan_idx = parts.index("plan")
        if plan_idx + 1 < len(parts):
            return company_id, "plan", parts[plan_idx + 1]
    return company_id, None, None


def pack_mp_amount(price_usd: float) -> float:
    raw = (__import__("os").getenv("MP_USD_EXCHANGE_RATE") or "").strip()
    try:
        rate = float(raw) if raw else 1000.0
    except ValueError:
        rate = 1000.0
    return round(float(price_usd) * rate, 2)


def _payment_ref_note(provider: str, payment_ref: str | None) -> str:
    ref = (payment_ref or "").strip()
    if ref:
        return f"ref:{provider}:{ref}"
    return ""


def pack_purchase_already_fulfilled(
    session: Session,
    *,
    company_id: int,
    payment_ref: str,
    provider: str,
) -> bool:
    needle = _payment_ref_note(provider, payment_ref)
    if not needle:
        return False
    row = session.scalars(
        select(CreditLedgerEntry).where(
            CreditLedgerEntry.company_id == company_id,
            CreditLedgerEntry.kind == "pack_purchase",
            CreditLedgerEntry.note.contains(needle),
        )
    ).first()
    return row is not None


def _resume_sourcing_no_commit(db: Session) -> int:
    clear_brave_quota_pause(db)
    return clear_all_sourcing_stalls(db)


def fulfill_credit_pack_purchase(
    db: Session,
    company_id: int,
    pack_key: str,
    *,
    provider: str,
    payment_ref: str | None = None,
    actor_user_id: int | None = None,
) -> dict[str, Any]:
    pack = get_credit_pack(pack_key)
    if pack is None:
        raise CreditError("Paquete de créditos inválido")
    if payment_ref and pack_purchase_already_fulfilled(
        db,
        company_id=company_id,
        payment_ref=payment_ref,
        provider=provider,
    ):
        return {
            "ok": True,
            "action": "already_fulfilled",
            "company_id": company_id,
            "credits": pack.credits,
        }

    ref_note = _payment_ref_note(provider, payment_ref)
    note = (
        f"Compra paquete {pack.label} ({pack.credits} cr · {provider})"
        + (f" · {ref_note}" if ref_note else "")
    )
    wallet = top_up_company(
        db,
        company_id,
        pack.credits,
        actor_user_id=actor_user_id,
        note=note,
    )
    # Re-etiquetar el último movimiento como pack_purchase (top_up usa pool_top_up).
    last = db.scalars(
        select(CreditLedgerEntry)
        .where(
            CreditLedgerEntry.company_id == company_id,
            CreditLedgerEntry.kind == "pool_top_up",
        )
        .order_by(CreditLedgerEntry.id.desc())
        .limit(1)
    ).first()
    if last is not None and note in (last.note or ""):
        last.kind = "pack_purchase"

    stalls = _resume_sourcing_no_commit(db)
    db.flush()
    _logger.info(
        "pack purchase fulfilled company=%s pack=%s credits=%s provider=%s ref=%s stalls=%s",
        company_id,
        pack.key,
        pack.credits,
        provider,
        payment_ref,
        stalls,
    )
    return {
        "ok": True,
        "action": "pack_credited",
        "company_id": company_id,
        "credits": pack.credits,
        "balance": int(wallet.total_balance),
        "stalls_cleared": stalls,
    }


def create_mp_pack_checkout(
    db: Session,
    *,
    company: Company,
    pack: CreditPackDef,
    actor: User,
) -> dict[str, str]:
    if not cfg.mp_configured():
        raise MercadoPagoError("MERCADOPAGO_ACCESS_TOKEN no configurado")

    amount = pack_mp_amount(pack.price_usd)
    if amount <= 0:
        raise MercadoPagoError("Monto de paquete inválido para Mercado Pago")

    success = f"{cfg.frontend_url()}/creditos?billing=success&provider=mercadopago&pack={pack.key}"
    cancel = f"{cfg.frontend_url()}/creditos?billing=cancel&provider=mercadopago"
    notify = f"{cfg.backend_public_url()}/billing/webhooks/mercadopago"

    payload: dict[str, Any] = {
        "items": [
            {
                "id": f"pack-{pack.key}",
                "title": f"Nexus créditos — {pack.label} ({pack.credits} cr)",
                "quantity": 1,
                "currency_id": cfg.mp_currency(),
                "unit_price": amount,
            }
        ],
        "payer": {"email": actor.email},
        "back_urls": {
            "success": success,
            "failure": cancel,
            "pending": success,
        },
        "external_reference": pack_external_reference(company.id, pack.key),
        "metadata": {
            "company_id": str(company.id),
            "pack_key": pack.key,
            "credits": str(pack.credits),
        },
        "statement_descriptor": "NEXUS",
    }
    if success.startswith("https://"):
        payload["auto_return"] = "approved"
    if notify.startswith("https://"):
        payload["notification_url"] = notify

    with httpx.Client(timeout=30.0) as client:
        resp = client.post(f"{MP_API}/checkout/preferences", headers=mp_headers(), json=payload)
    if resp.status_code not in (200, 201):
        raise MercadoPagoError(f"Checkout Preference: {resp.status_code} {resp.text[:400]}")
    data = resp.json()
    token = cfg.mp_access_token()
    if token.startswith("TEST-"):
        init_point = str(data.get("sandbox_init_point") or data.get("init_point") or "")
    else:
        init_point = str(data.get("init_point") or data.get("sandbox_init_point") or "")
    if not init_point:
        raise MercadoPagoError("Mercado Pago no devolvió init_point")
    return {"checkout_url": init_point, "preference_id": str(data.get("id") or "")}


def create_stripe_pack_checkout(
    db: Session,
    *,
    company: Company,
    pack: CreditPackDef,
    actor: User,
) -> dict[str, str]:
    if not cfg.stripe_configured():
        raise StripeError("STRIPE_SECRET_KEY no configurado")

    success = f"{cfg.frontend_url()}/creditos?billing=success&provider=stripe&pack={pack.key}"
    cancel = f"{cfg.frontend_url()}/creditos?billing=cancel&provider=stripe"
    amount_cents = int(round(pack.price_usd * 100))

    customer_id = company.stripe_customer_id
    if not customer_id:
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(
                f"{STRIPE_API}/customers",
                headers=stripe_headers(),
                data=stripe_form(
                    {
                        "email": actor.email,
                        "name": company.name,
                        "metadata[company_id]": company.id,
                    }
                ),
            )
        if resp.status_code not in (200, 201):
            raise StripeError(f"Crear customer: {resp.status_code} {resp.text[:300]}")
        customer_id = str(resp.json().get("id") or "")
        company.stripe_customer_id = customer_id
        db.flush()

    payload: dict[str, Any] = {
        "mode": "payment",
        "customer": customer_id,
        "client_reference_id": str(company.id),
        "success_url": success,
        "cancel_url": cancel,
        "metadata[company_id]": company.id,
        "metadata[pack_key]": pack.key,
        "metadata[credits]": pack.credits,
        "line_items[0][price_data][currency]": cfg.stripe_currency(),
        "line_items[0][price_data][unit_amount]": amount_cents,
        "line_items[0][price_data][product_data][name]": (
            f"Nexus créditos — {pack.label} ({pack.credits} cr)"
        ),
        "line_items[0][quantity]": 1,
    }

    with httpx.Client(timeout=30.0) as client:
        resp = client.post(
            f"{STRIPE_API}/checkout/sessions",
            headers=stripe_headers(),
            data=stripe_form(payload),
        )
    if resp.status_code not in (200, 201):
        raise StripeError(f"Checkout: {resp.status_code} {resp.text[:400]}")
    data = resp.json()
    url = str(data.get("url") or "")
    if not url:
        raise StripeError("Stripe no devolvió URL de checkout")
    return {"checkout_url": url, "session_id": str(data.get("id") or "")}


def fulfill_dev_pack_purchase(
    db: Session,
    *,
    company: Company,
    pack: CreditPackDef,
    actor: User,
) -> dict[str, Any]:
    if not cfg.billing_dev_mode():
        raise CreditError("BILLING_DEV_MODE no está activo en el servidor")
    return fulfill_credit_pack_purchase(
        db,
        company.id,
        pack.key,
        provider=billing.PROVIDER_DEV,
        payment_ref=f"dev-{company.id}-{pack.key}",
        actor_user_id=actor.id,
    )
