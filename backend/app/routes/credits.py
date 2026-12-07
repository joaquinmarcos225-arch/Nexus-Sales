from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.core.permissions import normalize_role
from app.database.session import get_db
from app.deps import get_company
from app.models import Company
from app.models.enums import UserRole
from app.models.seller_allocation import SellerCreditAllocation
from app.models.user import User
from app.schemas.credit import (
    CreditAllocationReadWithSeller,
    CreditLedgerRead,
    CreditPeerTransferRead,
    CreditTransferCreate,
    CreditPackRead,
    CreditPurchaseRequestCreate,
    CreditPurchaseRequestRead,
    CreditPurchaseCheckoutCreate,
    CreditPurchaseCheckoutRead,
    SellerAllocationCreate,
    WalletRead,
    WalletTopUp,
)
from app.services.credit_ledger import (
    LEDGER_KIND_LABELS,
    list_credit_ledger,
    list_peer_transfer_ledger,
)
from app.services.credit_plans import CUSTOM_PRICE_PER_CREDIT_USD, credits_for_plan
from app.services.credits import (
    CreditError,
    allocate_to_seller,
    assert_gerente_actor,
    assert_purchase_request_actor,
    assert_transfer_actor,
    get_user_available_credits,
    get_wallet_totals,
    plan_wallet_summary,
    reconcile_wallet_pool,
    top_up_company,
    transfer_credits_between_users,
    visible_allocation_user_ids,
)

router = APIRouter(tags=["credits"])


def _wallet_read(db: Session, company_id: int, wallet, total: int, assigned: int, unassigned: int) -> WalletRead:
    company = db.get(Company, company_id)
    plan_meta = plan_wallet_summary(company) if company else plan_wallet_summary(None)
    plan_credits = int(plan_meta.get("plan_contact_credits") or credits_for_plan(getattr(company, "plan", None)))
    return WalletRead(
        company_id=company_id,
        total_balance=total,
        assigned_to_sellers=assigned,
        unassigned_balance=max(0, unassigned),
        wallet_id=wallet.id,
        updated_at=_ensure_aware(wallet.updated_at),
        plan=str(plan_meta.get("plan") or "starter"),
        plan_label=str(plan_meta.get("plan_label") or "Starter"),
        plan_contact_credits=plan_credits,
        plan_description=str(plan_meta.get("plan_description") or ""),
        plan_cycle_key=getattr(wallet, "plan_cycle_key", None),
        plan_last_credited_at=_maybe_aware(getattr(wallet, "plan_last_credited_at", None)),
    )


def _maybe_aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return _ensure_aware(dt)


@router.get("/users/me/credits")
def get_my_credits(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, int | str]:
    role = normalize_role(user.role)
    row = db.scalars(
        select(SellerCreditAllocation).where(
            SellerCreditAllocation.company_id == user.company_id,
            SellerCreditAllocation.seller_id == user.id,
        )
    ).first()
    if role in (UserRole.gerente, UserRole.owner) and not (
        row is not None and int(row.allocated_balance) > 0
    ):
        try:
            _, _total, assigned, unassigned = get_wallet_totals(db, user.company_id)
        except CreditError:
            assigned = 0
            unassigned = 0
        available = max(0, int(unassigned))
        return {
            "user_id": user.id,
            "company_id": user.company_id,
            "role_scope": "director_pool",
            "allocated_balance": int(assigned),
            "used_balance": 0,
            "available_balance": available,
        }

    available = get_user_available_credits(db, user.company_id, user.id)
    allocated = int(row.allocated_balance) if row else 0
    used = int(row.used_balance) if row else 0
    return {
        "user_id": user.id,
        "company_id": user.company_id,
        "role_scope": "personal",
        "allocated_balance": allocated,
        "used_balance": used,
        "available_balance": available,
    }


@router.get("/companies/{company_id}/wallet", response_model=WalletRead)
def get_company_wallet(
    company_id: int,
    db: Session = Depends(get_db),
    _company=Depends(get_company),
    user: User = Depends(get_current_user),
) -> WalletRead:
    try:
        repaired = reconcile_wallet_pool(db, company_id)
        wallet, total, assigned, unassigned = get_wallet_totals(db, company_id)
        if repaired:
            db.commit()
            db.refresh(wallet)
    except CreditError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return _wallet_read(db, company_id, wallet, total, assigned, unassigned)


@router.get("/companies/{company_id}/whatsapp-usage")
def get_company_whatsapp_usage(
    company_id: int,
    db: Session = Depends(get_db),
    _company=Depends(get_company),
    user: User = Depends(get_current_user),
) -> dict:
    from app.services.mobile_fair_use import mobile_usage_status

    return mobile_usage_status(db, company_id)


@router.post("/companies/{company_id}/wallet/top-up", response_model=WalletRead)
def top_up_wallet(
    company_id: int,
    payload: WalletTopUp,
    db: Session = Depends(get_db),
    _company=Depends(get_company),
    user: User = Depends(get_current_user),
) -> WalletRead:
    """Ajuste manual de créditos (ops). Preferir el flujo de Support (cobro → proveedores → activar)."""
    from app.services.support import is_nexus_support_ops

    if not is_nexus_support_ops(user):
        raise HTTPException(
            status_code=403,
            detail="La carga manual de créditos la hace el equipo de Nexus.",
        )
    try:
        assert_gerente_actor(user)
        wallet = top_up_company(db, company_id, payload.amount, actor_user_id=user.id)
        db.commit()
        db.refresh(wallet)
        _, total, assigned, unassigned = get_wallet_totals(db, company_id)
    except CreditError as e:
        db.rollback()
        raise HTTPException(status_code=403, detail=str(e)) from e
    return _wallet_read(db, company_id, wallet, total, assigned, unassigned)


@router.get("/companies/{company_id}/credit-allocations", response_model=list[CreditAllocationReadWithSeller])
def list_credit_allocations(
    company_id: int,
    db: Session = Depends(get_db),
    _company=Depends(get_company),
    user: User = Depends(get_current_user),
) -> list[CreditAllocationReadWithSeller]:
    users = db.scalars(select(User).where(User.company_id == company_id)).all()
    visible_ids = visible_allocation_user_ids(user, list(users))
    rows = db.scalars(
        select(SellerCreditAllocation).where(SellerCreditAllocation.company_id == company_id)
    ).all()
    out: list[CreditAllocationReadWithSeller] = []
    for row in rows:
        if row.seller_id not in visible_ids:
            continue
        seller = db.get(User, row.seller_id)
        if seller is None:
            continue
        from app.database.seed import is_demo_test_email

        if is_demo_test_email(seller.email) or not seller.is_active:
            continue
        out.append(
            CreditAllocationReadWithSeller(
                id=row.id,
                company_id=row.company_id,
                seller_id=row.seller_id,
                allocated_balance=int(row.allocated_balance),
                used_balance=int(row.used_balance),
                created_at=row.created_at,
                updated_at=row.updated_at,
                seller_name=seller.name,
                seller_email=seller.email,
            )
        )
    return out


@router.get("/companies/{company_id}/credit-ledger", response_model=list[CreditLedgerRead])
def list_company_credit_ledger(
    company_id: int,
    limit: int = 60,
    db: Session = Depends(get_db),
    _company=Depends(get_company),
    user: User = Depends(get_current_user),
) -> list[CreditLedgerRead]:
    try:
        assert_gerente_actor(user)
    except CreditError as e:
        raise HTTPException(status_code=403, detail=str(e)) from e

    rows = list_credit_ledger(db, company_id, limit=limit)
    out: list[CreditLedgerRead] = []
    for row in rows:
        subject = db.get(User, row.user_id) if row.user_id else None
        from_user = db.get(User, row.from_user_id) if getattr(row, "from_user_id", None) else None
        actor = db.get(User, row.actor_user_id) if row.actor_user_id else None
        out.append(
            CreditLedgerRead(
                id=row.id,
                company_id=row.company_id,
                user_id=row.user_id,
                from_user_id=getattr(row, "from_user_id", None),
                actor_user_id=row.actor_user_id,
                kind=row.kind,
                kind_label=LEDGER_KIND_LABELS.get(row.kind, row.kind),
                amount=int(row.amount),
                note=row.note,
                created_at=_ensure_aware(row.created_at),
                user_name=subject.name if subject else None,
                from_user_name=from_user.name if from_user else None,
                actor_name=actor.name if actor else None,
            )
        )
    return out


@router.get(
    "/companies/{company_id}/credit-peer-transfers",
    response_model=list[CreditPeerTransferRead],
)
def list_credit_peer_transfers(
    company_id: int,
    peer_user_id: int,
    limit: int = 80,
    db: Session = Depends(get_db),
    _company=Depends(get_company),
    user: User = Depends(get_current_user),
) -> list[CreditPeerTransferRead]:
    try:
        assert_transfer_actor(user)
    except CreditError as e:
        raise HTTPException(status_code=403, detail=str(e)) from e

    peer = db.get(User, peer_user_id)
    if peer is None or peer.company_id != company_id:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    if peer_user_id == user.id:
        raise HTTPException(status_code=400, detail="Elegí otro usuario del equipo")

    rows = list_peer_transfer_ledger(
        db, company_id, me_user_id=user.id, peer_user_id=peer_user_id, limit=limit
    )
    out: list[CreditPeerTransferRead] = []
    for row in rows:
        from_id = int(row.from_user_id or row.actor_user_id or 0)
        to_id = int(row.user_id or 0)
        if not from_id or not to_id:
            continue
        from_u = db.get(User, from_id)
        to_u = db.get(User, to_id)
        direction = "out" if from_id == user.id else "in"
        out.append(
            CreditPeerTransferRead(
                id=row.id,
                amount=int(row.amount),
                note=row.note or "",
                created_at=_ensure_aware(row.created_at),
                from_user_id=from_id,
                to_user_id=to_id,
                direction=direction,
                from_user_name=from_u.name if from_u else None,
                to_user_name=to_u.name if to_u else None,
            )
        )
    return out


@router.post("/companies/{company_id}/credit-allocations", response_model=CreditAllocationReadWithSeller)
def create_credit_allocation(
    company_id: int,
    payload: SellerAllocationCreate,
    db: Session = Depends(get_db),
    _company=Depends(get_company),
    user: User = Depends(get_current_user),
) -> CreditAllocationReadWithSeller:
    try:
        assert_gerente_actor(user)
        row = allocate_to_seller(db, company_id, payload.seller_id, payload.amount, actor_user_id=user.id)
        db.commit()
        db.refresh(row)
    except CreditError as e:
        db.rollback()
        status = 403 if "gerente" in str(e).lower() else 400
        raise HTTPException(status_code=status, detail=str(e)) from e

    seller = db.get(User, row.seller_id)
    if seller is None:
        raise HTTPException(status_code=500, detail="Vendedor inconsistente")
    return CreditAllocationReadWithSeller(
        id=row.id,
        company_id=row.company_id,
        seller_id=row.seller_id,
        allocated_balance=int(row.allocated_balance),
        used_balance=int(row.used_balance),
        created_at=row.created_at,
        updated_at=row.updated_at,
        seller_name=seller.name,
        seller_email=seller.email,
    )


@router.post(
    "/companies/{company_id}/credit-transfers",
    response_model=CreditAllocationReadWithSeller,
)
def transfer_credit_allocation(
    company_id: int,
    payload: CreditTransferCreate,
    db: Session = Depends(get_db),
    _company=Depends(get_company),
    user: User = Depends(get_current_user),
) -> CreditAllocationReadWithSeller:
    try:
        assert_transfer_actor(user)
        # Siempre desde el saldo del usuario autenticado (no confiar en from_user_id del body).
        if int(payload.from_user_id) != int(user.id):
            raise CreditError("Solo podés transferir desde tu propio saldo")
        _from_row, to_row = transfer_credits_between_users(
            db,
            company_id,
            user.id,
            payload.to_user_id,
            payload.amount,
            actor=user,
        )
        db.commit()
        db.refresh(to_row)
    except CreditError as e:
        db.rollback()
        status = 403 if "permiso" in str(e).lower() else 400
        raise HTTPException(status_code=status, detail=str(e)) from e

    seller = db.get(User, to_row.seller_id)
    if seller is None:
        raise HTTPException(status_code=500, detail="Usuario destino inconsistente")
    return CreditAllocationReadWithSeller(
        id=to_row.id,
        company_id=to_row.company_id,
        seller_id=to_row.seller_id,
        allocated_balance=int(to_row.allocated_balance),
        used_balance=int(to_row.used_balance),
        created_at=to_row.created_at,
        updated_at=to_row.updated_at,
        seller_name=seller.name,
        seller_email=seller.email,
    )


def _ensure_aware(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


@router.get("/credit-packs", response_model=list[CreditPackRead])
def list_credit_packs_route(
    user: User = Depends(get_current_user),
) -> list[CreditPackRead]:
    from app.services.credit_packs import list_credit_packs

    _ = user  # auth required
    packs = list_credit_packs()
    return [CreditPackRead.model_validate(p) for p in packs]


@router.get("/credit-packs/info")
def credit_packs_info(user: User = Depends(get_current_user)) -> dict:
    from app.services.billing import config as billing_config
    from app.services.credit_packs import LOW_CREDIT_THRESHOLD, payment_instructions_text

    _ = user
    providers = billing_config.providers_status()
    checkout_available = bool(
        providers.get("mercadopago") or providers.get("stripe") or providers.get("dev_mode")
    )
    preferred = "mercadopago" if providers.get("mercadopago") else (
        "stripe" if providers.get("stripe") else "dev" if providers.get("dev_mode") else None
    )
    return {
        "low_credit_threshold": LOW_CREDIT_THRESHOLD,
        "payment_instructions": payment_instructions_text(),
        "price_per_credit_usd": CUSTOM_PRICE_PER_CREDIT_USD,
        "checkout_available": checkout_available,
        "preferred_provider": preferred,
        "providers": providers,
    }


@router.post(
    "/companies/{company_id}/credit-purchase-requests",
    response_model=CreditPurchaseRequestRead,
)
def create_credit_purchase_request(
    company_id: int,
    payload: CreditPurchaseRequestCreate,
    db: Session = Depends(get_db),
    _company=Depends(get_company),
    user: User = Depends(get_current_user),
) -> CreditPurchaseRequestRead:
    from app.services.credit_packs import get_credit_pack, payment_instructions_text
    from app.services.support import add_message, get_or_create_user_thread

    try:
        assert_purchase_request_actor(user)
    except CreditError as e:
        raise HTTPException(status_code=403, detail=str(e)) from e

    pack = get_credit_pack(payload.pack_key)
    if pack is None:
        raise HTTPException(status_code=400, detail="Paquete de créditos inválido")

    company = db.get(Company, company_id)
    if company is None:
        raise HTTPException(status_code=404, detail="Empresa no encontrada")

    try:
        _, total, assigned, unassigned = get_wallet_totals(db, company_id)
    except CreditError:
        total, assigned, unassigned = 0, 0, 0

    my_available = get_user_available_credits(db, company_id, user.id)
    body = (
        "[Solicitud de compra de créditos]\n"
        f"Paquete: {pack.label} ({pack.credits} créditos)\n"
        f"Precio: USD {pack.price_usd:.2f}\n"
        f"Solicitante: {user.name} ({normalize_role(user.role)})\n"
        f"Empresa: {company.name} (id {company_id})\n"
        f"Pool actual: {total} total · {unassigned} disponible para asignar\n"
        f"Saldo personal solicitante: {my_available}\n\n"
        "Confirmo que quiero proceder con la compra. Aguardo instrucciones de pago."
    )

    thread = get_or_create_user_thread(db, company_id=company_id, user=user)
    try:
        add_message(db, thread=thread, author=user, role="user", body=body)
    except ValueError as e:
        raise HTTPException(status_code=403, detail=str(e)) from e
    db.commit()

    instructions = payment_instructions_text()
    return CreditPurchaseRequestRead(
        pack_key=pack.key,
        credits=pack.credits,
        price_usd=pack.price_usd,
        support_thread_id=int(thread.id),
        payment_instructions=instructions,
        message=(
            f"Solicitud enviada: {pack.label} ({pack.credits} créditos · USD {pack.price_usd:.2f}). "
            "Te respondemos por Soporte con el pago."
        ),
    )


@router.post(
    "/companies/{company_id}/credit-purchase-checkout",
    response_model=CreditPurchaseCheckoutRead,
)
def create_credit_purchase_checkout(
    company_id: int,
    payload: CreditPurchaseCheckoutCreate,
    db: Session = Depends(get_db),
    _company=Depends(get_company),
    user: User = Depends(get_current_user),
) -> CreditPurchaseCheckoutRead:
    from app.services.billing import config as billing_config
    from app.services.billing.credit_pack_checkout import (
        create_mp_pack_checkout,
        create_stripe_pack_checkout,
        fulfill_dev_pack_purchase,
    )
    from app.services.billing.mercadopago_client import MercadoPagoError
    from app.services.billing.stripe_client import StripeError
    from app.services.credit_packs import get_credit_pack

    try:
        assert_purchase_request_actor(user)
    except CreditError as e:
        raise HTTPException(status_code=403, detail=str(e)) from e

    pack = get_credit_pack(payload.pack_key)
    if pack is None:
        raise HTTPException(status_code=400, detail="Paquete de créditos inválido")

    company = db.get(Company, company_id)
    if company is None:
        raise HTTPException(status_code=404, detail="Empresa no encontrada")

    provider = payload.provider
    if provider == "mercadopago" and not billing_config.mp_configured():
        if billing_config.stripe_configured():
            provider = "stripe"
        elif billing_config.billing_dev_mode():
            provider = "dev"
        else:
            raise HTTPException(
                status_code=503,
                detail="Mercado Pago no configurado (MERCADOPAGO_ACCESS_TOKEN)",
            )
    if provider == "stripe" and not billing_config.stripe_configured():
        if billing_config.mp_configured():
            provider = "mercadopago"
        elif billing_config.billing_dev_mode():
            provider = "dev"
        else:
            raise HTTPException(
                status_code=503,
                detail="Stripe no configurado (STRIPE_SECRET_KEY)",
            )

    try:
        if provider == "dev":
            if not billing_config.billing_dev_mode():
                raise HTTPException(
                    status_code=403,
                    detail="BILLING_DEV_MODE no está activo en el servidor",
                )
            result = fulfill_dev_pack_purchase(db, company=company, pack=pack, actor=user)
            db.commit()
            return CreditPurchaseCheckoutRead(
                provider="dev",
                activated=True,
                credits=pack.credits,
                message=(
                    f"Paquete {pack.label} acreditado en modo desarrollo "
                    f"({pack.credits} créditos)."
                ),
            )

        if provider == "mercadopago":
            checkout = create_mp_pack_checkout(db, company=company, pack=pack, actor=user)
            db.commit()
            return CreditPurchaseCheckoutRead(
                provider="mercadopago",
                checkout_url=checkout["checkout_url"],
                credits=pack.credits,
                message=f"Checkout Mercado Pago — {pack.label} ({pack.credits} cr).",
            )

        checkout = create_stripe_pack_checkout(db, company=company, pack=pack, actor=user)
        db.commit()
        return CreditPurchaseCheckoutRead(
            provider="stripe",
            checkout_url=checkout["checkout_url"],
            session_id=checkout.get("session_id"),
            credits=pack.credits,
            message=f"Checkout Stripe — {pack.label} ({pack.credits} cr).",
        )
    except (MercadoPagoError, StripeError, CreditError) as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
