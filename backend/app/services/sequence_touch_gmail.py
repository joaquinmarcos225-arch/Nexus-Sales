"""Entrega Gmail real para toques de secuencia (Días de email del playbook)."""

from __future__ import annotations

import logging
import os
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.campaign import Campaign
from app.models.enums import OutreachEmailMode
from app.models.prospect import Prospect
from app.models.user import User
from app.services import outreach_metrics as om
from app.services.email_deliverability import deliverable_email_skip_reason, is_real_deliverable_email
from app.services.gmail_drafts import create_draft_for_user, get_valid_gmail_connection
from app.services.gmail_send import send_email_for_user
from app.services.outreach_simulation import make_message

logger = logging.getLogger(__name__)


def _truthy_env(name: str) -> bool:
    return (os.getenv(name) or "").strip().lower() in ("1", "true", "yes", "on")


def sequence_email_touch_uses_gmail(*, day: int, channel: str) -> bool:
    """True si este toque debe ir por Gmail real (no simulación en BD).

    Cualquier día cuya canal efectiva sea email (plan custom o playbook default).
    """
    _ = day  # day queda por compatibilidad de firma / logs
    return om.is_real_mode() and str(channel or "").strip().lower() == "email"


def _campaign_wants_auto_send(campaign: Campaign) -> bool:
    from app.services.operational_safety import auto_send_operations_allowed

    mode = (getattr(campaign, "outreach_email_mode", None) or OutreachEmailMode.draft_only.value).strip()
    return mode == OutreachEmailMode.auto_send.value and auto_send_operations_allowed()


def deliver_sequence_email_touch_via_gmail(
    db: Session,
    *,
    user: User,
    campaign: Campaign,
    prospect: Prospect,
    day: int,
    subject: str,
    body: str,
) -> dict[str, Any]:
    """
    Entrega el toque de email de secuencia por Gmail.
    - auto_send + NEXUS_AUTO_SEND_ENABLED=1 → envía
    - si no → crea borrador (legacy)
    """
    if not sequence_email_touch_uses_gmail(day=day, channel="email"):
        raise HTTPException(status_code=400, detail="Este toque no está configurado para Gmail real.")

    from app.core.permissions import is_company_admin

    seller_id = int(campaign.seller_id or 0)
    if seller_id <= 0:
        raise HTTPException(
            status_code=400,
            detail="La campaña no tiene vendedor asignado. Asigná un SDR antes de enviar.",
        )

    actor_is_seller = int(user.id) == seller_id
    actor_is_owner_admin = (
        is_company_admin(user.role) and prospect.owner_user_id == user.id
    )
    if not actor_is_seller and not actor_is_owner_admin:
        raise HTTPException(
            status_code=403,
            detail="Solo el vendedor asignado a la campaña puede enviar el email de la secuencia.",
        )

    # Preferí Gmail del actor; si el director no tiene Gmail, usá la del seller de la campaña.
    gmail_candidates: list[int] = []
    for uid in (int(user.id), seller_id):
        if uid > 0 and uid not in gmail_candidates:
            gmail_candidates.append(uid)

    from app.services import daily_send_limits as dsl

    to_addr = (prospect.email or "").strip()
    if not to_addr or "@" not in to_addr:
        raise HTTPException(status_code=400, detail="El prospecto no tiene email válido.")
    skip_reason = deliverable_email_skip_reason(to_addr)
    if skip_reason:
        raise HTTPException(
            status_code=400,
            detail=f"No se puede enviar a este email: {skip_reason}",
        )
    if not is_real_deliverable_email(to_addr):
        raise HTTPException(
            status_code=400,
            detail="El email del prospecto no es entregable (dominio demo o interno bloqueado).",
        )

    subj = (subject or "").strip()
    text = (body or "").strip()
    if not subj or not text:
        # Nunca frenar el arranque por un compose vacío: armar un mail mínimo usable.
        company = (getattr(prospect, "company_name", None) or "").strip()
        first = (getattr(prospect, "name", None) or "").strip().split()
        greet = first[0] if first else ""
        prod = ""
        try:
            prod_obj = getattr(campaign, "product", None)
            prod = (getattr(prod_obj, "name", None) or "").strip() if prod_obj else ""
        except Exception:
            prod = ""
        if not subj:
            subj = (
                f"Una idea para {company}"
                if company
                else (f"{prod}: ¿hablamos 15 minutos?" if prod else "¿Tenés 15 minutos esta semana?")
            )
        if not text:
            hello = f"Hola {greet}," if greet else "Hola,"
            pitch = prod or "nuestra solución"
            text = (
                f"{hello}\n\n"
                f"Te escribo por {pitch}. "
                f"¿Te viene bien una charla corta esta semana?\n\n"
                f"Saludos"
            )
        logger.warning(
            "sequence email empty compose patched prospect_id=%s day=%s",
            getattr(prospect, "id", None),
            day,
        )

    cid = int(campaign.company_id)
    if _campaign_wants_auto_send(campaign):
        from app.services.operational_safety import (
            assert_live_email_send_allowed,
            find_confirmed_sequence_gmail_message,
        )

        assert_live_email_send_allowed(db, company_id=cid)
        if isinstance(getattr(prospect, "id", None), int) and isinstance(getattr(campaign, "id", None), int):
            existing = find_confirmed_sequence_gmail_message(
                db, prospect_id=int(prospect.id), campaign_id=int(campaign.id), day=int(day)
            )
            # Día 1: también cuenta el blast «primer contacto automático Nexus»
            # (otro prefijo de historial) para no mandar dos veces el primer toque.
            if existing is None and int(day) == 1:
                from app.services.operational_safety import prospect_has_confirmed_gmail_outbound
                from app.models.outreach import OutreachMessage
                from sqlalchemy import select

                if prospect_has_confirmed_gmail_outbound(db, int(prospect.id)):
                    existing = db.scalars(
                        select(OutreachMessage)
                        .where(
                            OutreachMessage.prospect_id == int(prospect.id),
                            OutreachMessage.campaign_id == int(campaign.id),
                            OutreachMessage.direction == "outbound",
                            OutreachMessage.channel == "email",
                            OutreachMessage.gmail_message_id.isnot(None),
                            OutreachMessage.gmail_message_id != "",
                        )
                        .order_by(OutreachMessage.id.desc())
                    ).first()
            if existing is not None:
                gid = (existing.gmail_message_id or "").strip()
                return {
                    "message_id": existing.id,
                    "gmail_draft_id": None,
                    "gmail_message_id": gid,
                    "thread_id": (prospect.gmail_thread_id or None),
                    "gmail_web_link": f"https://mail.google.com/mail/u/0/#all/{gid}" if gid else None,
                    "sent": True,
                    "already_sent": True,
                }
    sender_id: int | None = None
    row = None
    last_exc: Exception | None = None
    for candidate in gmail_candidates:
        try:
            _, row = get_valid_gmail_connection(db, company_id=cid, user_id=candidate)
            sender_id = candidate
            break
        except Exception as exc:  # noqa: BLE001 — probamos el siguiente candidato
            last_exc = exc
            continue
    if sender_id is None or row is None:
        raise HTTPException(
            status_code=400,
            detail=(
                "Gmail no está conectado. Conectá Google en Integraciones "
                "(si Google dice Access blocked, agregá tu mail como Test user en Google Cloud)."
            ),
        ) from last_exc

    if dsl.email_address_bounced(db, to_addr):
        raise HTTPException(
            status_code=400,
            detail="Este email rebotó antes (la dirección no existe). No lo volvemos a intentar.",
        )
    if not dsl.can_send(db, sender_id, dsl.KIND_EMAIL):
        cap = int(dsl.email_cap_today(db, sender_id)["cap"])
        raise HTTPException(
            status_code=429,
            detail=(
                f"Límite de emails alcanzado ({cap} en 24 h para esta casilla). "
                "Se retoma cuando se libere cupo, para cuidar la reputación de tu cuenta."
            ),
        )

    auto_send = _campaign_wants_auto_send(campaign)
    from_addr = (row.external_email or "").strip()
    draft_id = None
    gid = None
    tid = None
    web_link = None

    try:
        if auto_send:
            if not from_addr:
                raise HTTPException(status_code=400, detail="Gmail conectado sin email de remitente.")
            out = send_email_for_user(
                db,
                company_id=cid,
                user_id=sender_id,
                from_addr=from_addr,
                to_addr=to_addr,
                subject=subj,
                body=text,
                thread_id=(prospect.gmail_thread_id or None),
            )
            gid = (out.get("gmail_message_id") or out.get("message_id") or "").strip() or None
            tid = (out.get("thread_id") or "").strip() or None
            web_link = out.get("gmail_web_link")
            if not gid:
                raise HTTPException(
                    status_code=503,
                    detail=(
                        "Gmail no devolvió ID de mensaje. No se marca como enviado. "
                        "Revisá la casilla e intentá de nuevo."
                    ),
                )
            from app.services.operational_safety import sequence_gmail_sent_prefix

            hist_prefix = sequence_gmail_sent_prefix(day)
            log_event = "sequence_touch_gmail_sent"
        else:
            out = create_draft_for_user(
                db,
                company_id=cid,
                user_id=sender_id,
                to_addr=to_addr,
                subject=subj,
                body=text,
                thread_id=(prospect.gmail_thread_id or None),
            )
            draft_id = (out.get("draft_id") or "").strip() or None
            gid = (out.get("message_id") or "").strip() or None
            tid = (out.get("thread_id") or "").strip() or None
            web_link = out.get("gmail_web_link")
            hist_prefix = f"[Borrador Gmail · secuencia Día {day}]"
            log_event = "sequence_touch_gmail_draft"
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    if tid:
        prospect.gmail_thread_id = tid

    hist_text = f"{hist_prefix}\nAsunto: {subj}\n\n{text}"
    msg = make_message(
        prospect_id=prospect.id,
        campaign_id=campaign.id,
        sender_type="system",
        message=hist_text,
        channel="email",
        direction="outbound",
        gmail_message_id=gid,
    )
    db.add(msg)
    db.flush()
    if auto_send and gid:
        # Sobrevive un rollback posterior: si no, el retry vuelve a llamar a Gmail.
        db.commit()
        db.refresh(msg)
        db.refresh(prospect)

    logger.info(
        "%s prospect_id=%s day=%s draft_id=%s message_id=%s",
        log_event,
        prospect.id,
        day,
        (draft_id or "")[:20],
        (gid or "")[:20],
    )
    return {
        "message_id": msg.id,
        "gmail_draft_id": draft_id,
        "gmail_message_id": gid,
        "thread_id": tid,
        "gmail_web_link": web_link,
        "sent": auto_send,
    }
