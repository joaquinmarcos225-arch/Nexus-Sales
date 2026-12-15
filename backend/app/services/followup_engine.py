"""
Motor de sequía automatizada (simulado).

Futuro cercano:
- Worker/cron (Celery, APScheduler, Cloud Scheduler) ejecuta run_due_followups periódicamente.
- Conectores LinkedIn/Gmail/WhatsApp consumen los mismos registros OutreachMessage sin cambiar el contrato.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from app.models.campaign import Campaign
from app.models.enums import ProspectStatus
from app.models.outreach import OutreachMessage
from app.models.outreach_task import OutreachTask
from app.models.prospect import Prospect
from app.schemas.campaign_channels import coerce_allowed_channels
from app.services.campaign_outreach_context import campaign_dict_for_outreach

FOLLOWUP_DELAY_DAYS = int(os.getenv("NEXUS_FOLLOWUP_DELAY_DAYS", "30"))
# Producto: un solo follow-up post-secuencia por prospecto (no configurable).
MAX_AUTO_FOLLOWUPS = 1


def _now() -> datetime:
    return datetime.now(UTC)


def _effective_followup_days(days: int | None, campaign: Campaign | None) -> int:
    if days is not None:
        return max(1, min(int(days), 365))
    if campaign is not None:
        cd = getattr(campaign, "followup_delay_days", None)
        if cd is not None:
            try:
                v = int(cd)
                if v >= 1:
                    return max(1, min(v, 365))
            except (TypeError, ValueError):
                pass
    return FOLLOWUP_DELAY_DAYS


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def followup_status_allowed(prospect: Prospect) -> bool:
    """Contactado, o respondió y lo re-contactamos después (postergado retomado)."""
    if prospect.status == ProspectStatus.contacted.value:
        return True
    if prospect.status != ProspectStatus.replied.value:
        return False
    ra = _aware(getattr(prospect, "reactivation_sent_at", None))
    li = _aware(getattr(prospect, "last_inbound_at", None))
    return ra is not None and (li is None or ra > li)


def effective_max_auto_followups(campaign: Campaign | None) -> int:
    """Siempre 1 — no se pregunta en la UI."""
    _ = campaign
    return MAX_AUTO_FOLLOWUPS


def cancel_pending_followup_tasks(db: Session, prospect_id: int) -> None:
    db.execute(
        update(OutreachTask)
        .where(
            OutreachTask.prospect_id == prospect_id,
            OutreachTask.task_kind == "scheduled_followup",
            OutreachTask.status == "pending",
        )
        .values(status="cancelled", updated_at=_now())
    )


def cancel_deferred_resume_tasks(db: Session, prospect_id: int) -> None:
    db.execute(
        update(OutreachTask)
        .where(
            OutreachTask.prospect_id == prospect_id,
            OutreachTask.task_kind == "deferred_sequence_resume",
            OutreachTask.status == "pending",
        )
        .values(status="cancelled", updated_at=_now())
    )


def _completed_auto_followups(db: Session, prospect_id: int) -> int:
    return int(
        db.scalar(
            select(func.count())
            .select_from(OutreachTask)
            .where(
                OutreachTask.prospect_id == prospect_id,
                OutreachTask.task_kind == "scheduled_followup",
                OutreachTask.status == "done",
            )
        )
        or 0
    )


def post_sequence_followup_enabled(campaign: Campaign | None) -> bool:
    if campaign is None:
        return True
    return bool(getattr(campaign, "post_sequence_followup_enabled", True))


def cancel_campaign_pending_followup_tasks(db: Session, campaign_id: int) -> int:
    result = db.execute(
        update(OutreachTask)
        .where(
            OutreachTask.campaign_id == campaign_id,
            OutreachTask.task_kind == "scheduled_followup",
            OutreachTask.status == "pending",
        )
        .values(status="cancelled", updated_at=_now())
    )
    return int(result.rowcount or 0)


def schedule_followup_task(
    db: Session,
    *,
    company_id: int,
    campaign_id: int,
    prospect_id: int,
    days: int | None = None,
    campaign: Campaign | None = None,
    title: str | None = None,
) -> OutreachTask | None:
    if campaign is None:
        campaign = db.get(Campaign, campaign_id)
    if not post_sequence_followup_enabled(campaign):
        return None
    d = _effective_followup_days(days, campaign)
    cancel_pending_followup_tasks(db, prospect_id)
    from app.services.prospect_timezone import prospect_timezone
    from app.services.send_window import snap_to_send_window

    due = snap_to_send_window(
        _now() + timedelta(days=d),
        timezone=prospect_timezone(db.get(Prospect, prospect_id), campaign),
    )
    t = OutreachTask(
        company_id=company_id,
        campaign_id=campaign_id,
        prospect_id=prospect_id,
        task_kind="scheduled_followup",
        title=title or f"Último follow-up (despedida) — {d} días",
        notes=(
            "Follow-up post-secuencia opcional: último intento con aire de despedida sutil "
            "(si no hay interés, se deja de insistir)."
        ),
        due_at=due,
        status="pending",
    )
    db.add(t)
    return t


def create_review_inbound_task(
    db: Session,
    *,
    company_id: int,
    campaign_id: int,
    prospect_id: int,
    inbound_at: datetime | None = None,
) -> OutreachTask | None:
    from app.services.outreach_task_enqueue import (
        DEDUP_REVIEW_INBOUND,
        EnqueueResult,
        encode_task_notes_meta,
        enqueue_outreach_task,
    )

    ref_inbound = _aware(inbound_at)
    notes = encode_task_notes_meta(inbound_at=ref_inbound) or "Nueva respuesta inbound clasificada."
    result: EnqueueResult = enqueue_outreach_task(
        db,
        company_id=company_id,
        campaign_id=campaign_id,
        prospect_id=prospect_id,
        task_kind="review_inbound",
        title="Revisar respuesta del prospecto",
        notes=notes,
        due_at=_now(),
        dedup_key=DEDUP_REVIEW_INBOUND,
    )
    return result.task


def create_awaiting_reply_task(
    db: Session,
    *,
    company_id: int,
    campaign_id: int,
    prospect_id: int,
) -> None:
    t = OutreachTask(
        company_id=company_id,
        campaign_id=campaign_id,
        prospect_id=prospect_id,
        task_kind="awaiting_reply",
        title="Esperando respuesta del prospecto",
        notes="Se envió mensaje; pendiente de réplica.",
        due_at=_now() + timedelta(days=1),
        status="pending",
    )
    db.add(t)


def create_hot_lead_task(
    db: Session,
    *,
    company_id: int,
    campaign_id: int,
    prospect_id: int,
    inbound_at: datetime | None = None,
) -> OutreachTask | None:
    from app.services.outreach_task_enqueue import (
        DEDUP_HOT_LEAD,
        encode_task_notes_meta,
        enqueue_outreach_task,
    )

    ref_inbound = _aware(inbound_at)
    notes = encode_task_notes_meta(inbound_at=ref_inbound) or "Interés alto detectado por IA + reglas."
    result = enqueue_outreach_task(
        db,
        company_id=company_id,
        campaign_id=campaign_id,
        prospect_id=prospect_id,
        task_kind="hot_lead",
        title="Prospecto caliente (alto interés)",
        notes=notes,
        due_at=_now(),
        dedup_key=DEDUP_HOT_LEAD,
    )
    return result.task


def should_close_inbound_review_on_outbound(prospect: Prospect) -> bool:
    """True si hay inbound sin outbound posterior (respuesta humana/IA al prospecto)."""
    li = _aware(prospect.last_inbound_at)
    if li is None:
        return False
    lo = _aware(prospect.last_outbound_at)
    return lo is None or li > lo


def record_ai_outbound(
    db: Session,
    prospect: Prospect,
    *,
    campaign_calendar_link: str | None,
    outbound_text: str,
    closes_inbound_review: bool = False,
) -> None:
    inbound_at_for_close = _aware(prospect.last_inbound_at) if closes_inbound_review else None
    prev = int(prospect.outreach_touch_count or 0)
    prospect.outreach_touch_count = prev + 1
    prospect.last_outbound_at = _now()
    if prev >= 1:
        prospect.followup_count = int(getattr(prospect, "followup_count", 0) or 0) + 1
        prospect.last_followup_at = _now()
    if campaign_calendar_link and campaign_calendar_link.strip() in (outbound_text or ""):
        prospect.meeting_nudge_sent_at = _now()
    if closes_inbound_review:
        close_obsolete_inbound_review_tasks(
            db,
            prospect.id,
            inbound_at=inbound_at_for_close,
        )


def close_obsolete_inbound_review_tasks(
    db: Session,
    prospect_id: int,
    *,
    inbound_at: datetime | None = None,
) -> int:
    """Cierra review/hot_lead pendientes solo si el outbound responde ese inbound (no follow-ups)."""
    if prospect_id is None or int(prospect_id) <= 0:
        return 0
    from app.services.outreach_task_kinds import INBOUND_REVIEW_TASK_KINDS
    from app.services.outreach_task_enqueue import inbound_at_from_notes

    ref_inbound = _aware(inbound_at)
    ref_iso = ref_inbound.isoformat() if ref_inbound else None

    tasks = list(
        db.scalars(
            select(OutreachTask).where(
                OutreachTask.prospect_id == int(prospect_id),
                OutreachTask.status == "pending",
                OutreachTask.task_kind.in_(tuple(sorted(INBOUND_REVIEW_TASK_KINDS))),
            )
        ).all()
    )
    closed = 0
    now = _now()
    for task in tasks:
        task_inbound = inbound_at_from_notes(task.notes)
        if ref_iso and task_inbound and task_inbound != ref_iso:
            continue
        task.status = "done"
        task.updated_at = now
        closed += 1
    return closed


def record_prospect_inbound(db: Session, prospect: Prospect) -> None:
    prospect.last_inbound_at = _now()


def apply_inbound_signals(
    db: Session,
    prospect: Prospect,
    *,
    objection_type: str | None,
    interest_level: str,
) -> None:
    if objection_type:
        prospect.objection_type = objection_type
        prospect.objection_detected_at = _now()
    lvl = (interest_level or "low").lower()
    if lvl not in ("low", "medium", "high"):
        lvl = "low"
    prospect.interest_level = lvl
    try:
        from app.services.conversation_summary import refresh_conversation_summary

        refresh_conversation_summary(db, prospect)
    except Exception:
        pass


def count_inbound_prospect_messages(db: Session, prospect_id: int) -> int:
    res = db.scalar(
        select(func.count(OutreachMessage.id)).where(
            OutreachMessage.prospect_id == prospect_id,
            OutreachMessage.direction == "inbound",
            OutreachMessage.sender_type == "prospect",
        )
    )
    return int(res or 0)


def _messages_desc(
    db: Session,
    prospect_id: int,
    *,
    prospect: Any | None = None,
) -> list[OutreachMessage]:
    from app.services.conversation_history import load_conversation_for_active_sequence

    if prospect is not None and getattr(prospect, "sequence_started_at", None) is not None:
        return load_conversation_for_active_sequence(db, prospect)[-500:]
    return list(
        db.scalars(
            select(OutreachMessage)
            .where(OutreachMessage.prospect_id == prospect_id)
            .order_by(OutreachMessage.created_at.asc(), OutreachMessage.id.asc())
        ).all()
    )


def _payload(msgs: list[OutreachMessage]) -> list[dict[str, str]]:
    from app.services.conversation_history import conversation_payload

    return conversation_payload(msgs)


def _campaign_dict(campaign: Campaign) -> dict[str, str]:
    return campaign_dict_for_outreach(campaign)


def _product_dict(campaign: Campaign) -> dict[str, str]:
    p = campaign.product
    return {
        "name": (p.name if p else "") or "",
        "value_proposition": p.value_proposition if p and p.value_proposition else "",
        "description": p.description if p and p.description else "",
    }


def _prospect_dict(prospect: Prospect) -> dict[str, str]:
    data = {
        "name": prospect.name,
        "company_name": prospect.company_name,
        "role": prospect.role or "",
        "industry": prospect.industry or "",
        "country": prospect.country or "",
        "email": prospect.email or "",
        "company_website": getattr(prospect, "company_website", None) or "",
        "source_provider": getattr(prospect, "source_provider", None) or "",
    }
    summary = (getattr(prospect, "conversation_summary", None) or "").strip()
    if summary:
        data["conversation_summary"] = summary
    return data


def run_due_followups_for_campaign_real(
    db: Session,
    campaign_id: int,
    *,
    education: str,
) -> dict[str, int]:
    """Follow-ups vencidos en NEXUS_REAL_MODE vía Gmail (borrador o envío)."""
    from app.services import real_followup_gmail as rfg
    from app.services.prospect_timezone import prospect_timezone
    from app.services.send_window import is_within_send_window

    now = _now()
    camp = db.scalars(
        select(Campaign)
        .where(Campaign.id == campaign_id)
        .options(selectinload(Campaign.product), selectinload(Campaign.company))
    ).first()
    if camp is None:
        return {"processed": 0, "skipped": 0, "errors": 0}
    if not post_sequence_followup_enabled(camp):
        return {"processed": 0, "skipped": 0, "errors": 0}

    tasks = db.scalars(
        select(OutreachTask)
        .where(
            OutreachTask.campaign_id == campaign_id,
            OutreachTask.task_kind == "scheduled_followup",
            OutreachTask.status == "pending",
            OutreachTask.due_at <= now,
        )
        .order_by(OutreachTask.due_at.asc())
    ).all()

    processed = skipped = errors = 0
    for task in tasks:
        if not task.prospect_id:
            task.status = "cancelled"
            skipped += 1
            continue
        prospect = db.get(Prospect, task.prospect_id)
        if prospect is None:
            task.status = "cancelled"
            skipped += 1
            continue
        if getattr(prospect, "sequence_group", None) == "postergado":
            task.status = "cancelled"
            skipped += 1
            continue
        if prospect.status == ProspectStatus.not_compatible.value:
            task.status = "cancelled"
            skipped += 1
            continue
        if not followup_status_allowed(prospect):
            task.status = "cancelled"
            skipped += 1
            continue
        cap = effective_max_auto_followups(camp)
        if _completed_auto_followups(db, prospect.id) >= cap:
            task.status = "cancelled"
            skipped += 1
            continue

        history = _messages_desc(db, prospect.id)
        if history and history[-1].direction == "inbound" and history[-1].sender_type == "prospect":
            task.status = "cancelled"
            skipped += 1
            continue
        if not is_within_send_window(now, timezone=prospect_timezone(prospect, camp)):
            skipped += 1
            continue

        try:
            outcome = rfg.deliver_scheduled_followup_via_gmail(
                db, campaign=camp, prospect=prospect, education=education
            )
            if outcome == "skipped":
                task.status = "cancelled"
                skipped += 1
                continue
            task.status = "done"
            task.updated_at = _now()
            if _completed_auto_followups(db, prospect.id) < cap:
                schedule_followup_task(
                    db,
                    company_id=camp.company_id,
                    campaign_id=campaign_id,
                    prospect_id=prospect.id,
                    campaign=camp,
                )
            processed += 1
        except Exception:
            errors += 1
            continue

    return {"processed": processed, "skipped": skipped, "errors": errors}


def run_due_followups_for_campaign(
    db: Session,
    campaign_id: int,
    *,
    education: str,
) -> dict[str, int]:
    """
    Ejecuta tareas `scheduled_followup` vencidas. Pensado para llamarse desde endpoint
    manual hoy; mañana lo dispara un cron worker.
    """
    from app.services import openai_service
    from app.services import outreach_metrics as om
    from app.services import outreach_simulation as sim

    if om.is_real_mode():
        return run_due_followups_for_campaign_real(db, campaign_id, education=education)

    now = _now()
    tasks = db.scalars(
        select(OutreachTask)
        .where(
            OutreachTask.campaign_id == campaign_id,
            OutreachTask.task_kind == "scheduled_followup",
            OutreachTask.status == "pending",
            OutreachTask.due_at <= now,
        )
        .order_by(OutreachTask.due_at.asc())
    ).all()

    camp = db.scalars(
        select(Campaign)
        .where(Campaign.id == campaign_id)
        .options(selectinload(Campaign.product), selectinload(Campaign.company))
    ).first()
    if camp is None:
        return {"processed": 0, "skipped": 0, "errors": 0}
    if not post_sequence_followup_enabled(camp):
        return {"processed": 0, "skipped": 0, "errors": 0}

    processed = skipped = errors = 0
    for task in tasks:
        if not task.prospect_id:
            task.status = "cancelled"
            skipped += 1
            continue
        prospect = db.get(Prospect, task.prospect_id)
        if prospect is None:
            task.status = "cancelled"
            skipped += 1
            continue
        if getattr(prospect, "sequence_group", None) == "postergado":
            task.status = "cancelled"
            skipped += 1
            continue
        if prospect.status == ProspectStatus.not_compatible.value:
            task.status = "cancelled"
            skipped += 1
            continue
        if not followup_status_allowed(prospect):
            task.status = "cancelled"
            skipped += 1
            continue
        cap = effective_max_auto_followups(camp)
        if _completed_auto_followups(db, prospect.id) >= cap:
            task.status = "cancelled"
            skipped += 1
            continue

        history = _messages_desc(db, prospect.id)
        if history and history[-1].direction == "inbound" and history[-1].sender_type == "prospect":
            task.status = "cancelled"
            skipped += 1
            continue

        try:
            with db.begin_nested():
                content = openai_service.generate_followup_message(
                    prospect=_prospect_dict(prospect),
                    previous_messages=_payload(history),
                    campaign=_campaign_dict(camp),
                    product=_product_dict(camp),
                    education=education,
                    objection_type=prospect.objection_type,
                    interest_level=prospect.interest_level or "low",
                    outbound_seq_index=int(prospect.outreach_touch_count or 0),
                    allow_soft_meeting_hint=False,
                    is_final_goodbye=True,
                )
                allowed = coerce_allowed_channels(getattr(camp, "allowed_channels", None))
                ch = sim.choose_channel(prospect, allowed)
                msg = sim.make_message(
                    prospect_id=prospect.id,
                    campaign_id=campaign_id,
                    sender_type="ai",
                    message=content,
                    channel=ch,
                    direction="outbound",
                )
                db.add(msg)
                record_ai_outbound(
                    db,
                    prospect,
                    campaign_calendar_link=camp.calendar_link,
                    outbound_text=content,
                )
                task.status = "done"
                task.updated_at = _now()
                if _completed_auto_followups(db, prospect.id) < cap:
                    schedule_followup_task(
                        db,
                        company_id=camp.company_id,
                        campaign_id=campaign_id,
                        prospect_id=prospect.id,
                        campaign=camp,
                    )
                processed += 1
        except Exception:
            errors += 1
            continue

    return {"processed": processed, "skipped": skipped, "errors": errors}
