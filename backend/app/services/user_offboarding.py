"""Desvincular a un usuario: reasigna su cartera, devuelve créditos y lo desactiva."""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import is_company_admin, normalize_role
from app.models.campaign import Campaign
from app.models.enums import UserRole
from app.models.prospect import Prospect
from app.models.prospect_ownership_event import ProspectOwnershipEvent
from app.models.seller_allocation import SellerCreditAllocation
from app.models.user import User
from app.services.credit_ledger import record_credit_ledger


def can_offboard(actor: User, target: User) -> bool:
    if target.id == actor.id or not target.is_active or target.company_id != actor.company_id:
        return False
    actor_role = normalize_role(actor.role)
    target_role = normalize_role(target.role)
    if is_company_admin(actor_role):
        return target_role != UserRole.owner or actor_role == UserRole.owner
    if actor_role == UserRole.manager:
        return (
            target_role == UserRole.sdr
            and actor.team_id is not None
            and target.team_id == actor.team_id
        )
    return False


def can_receive_portfolio(actor: User, departing: User, receiver: User) -> bool:
    if receiver.id == departing.id or not receiver.is_active:
        return False
    if receiver.company_id != departing.company_id:
        return False
    if is_company_admin(actor.role):
        return True
    # Manager: solo puede pasar la cartera a sí mismo o a alguien de su equipo.
    return receiver.id == actor.id or (
        actor.team_id is not None and receiver.team_id == actor.team_id
    )


def offboard_user(
    db: Session,
    *,
    actor: User,
    user: User,
    reassign_to: User,
) -> dict[str, int]:
    if not can_offboard(actor, user):
        raise HTTPException(status_code=403, detail="No podés desvincular a este usuario")
    if not can_receive_portfolio(actor, user, reassign_to):
        raise HTTPException(status_code=400, detail="Elegí a otra persona activa de la empresa para recibir la cartera")
    result = hand_over_portfolio(db, actor_id=actor.id, user=user, reassign_to=reassign_to)
    user.is_active = False
    user.team_id = None
    db.commit()
    return result


def _director_for(db: Session, user: User) -> User | None:
    rows = db.scalars(
        select(User).where(
            User.company_id == user.company_id,
            User.id != user.id,
            User.is_active.is_(True),
            User.deleted_at.is_(None),
        ).order_by(User.id)
    ).all()
    for role in (UserRole.owner, UserRole.gerente):
        for u in rows:
            if normalize_role(u.role) == role:
                return u
    return None


def delete_account(db: Session, *, actor: User, user: User) -> dict[str, object]:
    """Nexus Support: elimina una cuenta. Su cartera pasa al director y el mail queda libre."""
    if user.id == actor.id:
        raise HTTPException(status_code=400, detail="No podés eliminar tu propia cuenta.")
    if user.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Esa cuenta ya estaba eliminada.")

    receiver = _director_for(db, user)
    others_active = db.scalar(
        select(User.id).where(
            User.company_id == user.company_id,
            User.id != user.id,
            User.is_active.is_(True),
            User.deleted_at.is_(None),
        ).limit(1)
    )
    if receiver is None and others_active is not None:
        raise HTTPException(
            status_code=400,
            detail="Es el único director de la empresa. Primero hacé director a otra persona.",
        )

    result = hand_over_portfolio(db, actor_id=actor.id, user=user, reassign_to=receiver)

    from datetime import UTC, datetime

    from app.models.connected_account import ConnectedAccount

    for acc in db.scalars(select(ConnectedAccount).where(ConnectedAccount.user_id == user.id)).all():
        db.delete(acc)

    user.is_active = False
    user.team_id = None
    user.password_hash = None
    user.deleted_at = datetime.now(UTC)
    user.email = f"eliminado+{user.id}+{user.email}"[:255]
    db.commit()
    return {**result, "reassigned_to": (receiver.name or receiver.email) if receiver else None}


def hand_over_portfolio(
    db: Session,
    *,
    actor_id: int,
    user: User,
    reassign_to: User | None,
) -> dict[str, int]:
    """Pasa prospectos y campañas a `reassign_to` (si hay) y devuelve los créditos sin usar a la empresa."""
    departing_label = user.name or user.email or f"usuario {user.id}"

    prospects = []
    campaigns = []
    if reassign_to is not None:
        prospects = db.scalars(
            select(Prospect).where(
                Prospect.company_id == user.company_id,
                Prospect.owner_user_id == user.id,
            )
        ).all()
        for p in prospects:
            p.previous_owner_user_id = user.id
            p.owner_user_id = reassign_to.id
            db.add(
                ProspectOwnershipEvent(
                    company_id=p.company_id,
                    prospect_id=p.id,
                    actor_user_id=actor_id,
                    from_user_id=user.id,
                    to_user_id=reassign_to.id,
                    action="offboard_reassign",
                    note=f"{departing_label} desvinculado",
                )
            )

        campaigns = db.scalars(
            select(Campaign).where(
                Campaign.company_id == user.company_id,
                Campaign.seller_id == user.id,
            )
        ).all()
        from app.services.credits import transfer_campaign_reservation

        for c in campaigns:
            transfer_campaign_reservation(db, c, user.id, reassign_to.id, actor_user_id=actor_id)
            c.seller_id = reassign_to.id

    returned = 0
    alloc = db.scalars(
        select(SellerCreditAllocation).where(
            SellerCreditAllocation.company_id == user.company_id,
            SellerCreditAllocation.seller_id == user.id,
        )
    ).first()
    if alloc is not None:
        returned = max(0, int(alloc.allocated_balance) - int(alloc.used_balance))
        if returned:
            alloc.allocated_balance = int(alloc.allocated_balance) - returned
            record_credit_ledger(
                db,
                company_id=user.company_id,
                user_id=user.id,
                actor_user_id=actor_id,
                kind="offboard_return",
                amount=-returned,
                note=f"{departing_label} desvinculado: {returned} créditos vuelven a la empresa",
            )

    return {
        "prospects_reassigned": len(prospects),
        "campaigns_reassigned": len(campaigns),
        "credits_returned": returned,
    }
