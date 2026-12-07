"""Pausa automática de campañas que ya terminaron todo su trabajo."""

from __future__ import annotations

import json
import logging
import os
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.campaign import Campaign
from app.models.enums import CampaignStatus, ProspectStatus
from app.models.outreach_task import OutreachTask
from app.models.prospect import Prospect

logger = logging.getLogger(__name__)

# Margen tras el último toque/respuesta: pausar corta el sync de Gmail inbound de la campaña.
COMPLETION_GRACE_DAYS = int(os.getenv("NEXUS_CAMPAIGN_COMPLETION_GRACE_DAYS", "5"))
# Tareas humanas que nadie cerró en este plazo no frenan la pausa (ej. «Revisar respuesta» de hace un mes).
STALE_TASK_DAYS = int(os.getenv("NEXUS_CAMPAIGN_STALE_TASK_DAYS", "14"))

_CLOSED_STATUSES = {
    ProspectStatus.meeting_booked.value,
    ProspectStatus.not_interested.value,
    ProspectStatus.failed.value,
    ProspectStatus.not_compatible.value,
}

_ASSIST_PENDING = {"suggested", "prepared", "opened", "auto_pending", "pending"}


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _last_touch_sent_at(prospect: Prospect) -> datetime | None:
    """last_outbound_at no siempre se completa; el touch log sí guarda cuándo salió cada toque."""
    try:
        log = json.loads(prospect.sequence_touch_log or "{}")
    except ValueError:
        return None
    latest: datetime | None = None
    for entry in log.values() if isinstance(log, dict) else []:
        raw = entry.get("sent_at") if isinstance(entry, dict) else None
        if not raw:
            continue
        try:
            dt = _aware(datetime.fromisoformat(str(raw)))
        except ValueError:
            continue
        if latest is None or dt > latest:
            latest = dt
    return latest


def campaign_work_finished(
    db: Session,
    campaign: Campaign,
    *,
    now: datetime | None = None,
) -> tuple[bool, str]:
    from app.services.postergados_campaign import is_system_container_campaign

    if is_system_container_campaign(campaign):
        return False, "contenedor del sistema"

    prospects = list(db.scalars(select(Prospect).where(Prospect.campaign_id == campaign.id)).all())
    if not prospects:
        return False, "sin prospectos"
    target = int(campaign.prospect_count or 0)
    if target and len(prospects) < target:
        return False, "cupo de prospectos incompleto"

    ref = now or datetime.now(UTC)
    stale_cutoff = ref - timedelta(days=STALE_TASK_DAYS)
    pending_tasks = 0
    for task in db.scalars(
        select(OutreachTask).where(
            OutreachTask.campaign_id == campaign.id,
            OutreachTask.status == "pending",
        )
    ).all():
        due = _aware(task.due_at) or _aware(task.created_at)
        if due is None or due >= stale_cutoff:
            pending_tasks += 1
    if pending_tasks:
        return False, f"{pending_tasks} tarea(s) pendiente(s)"

    last_activity: datetime | None = None
    for p in prospects:
        if p.status not in _CLOSED_STATUSES:
            if p.sequence_started_at is None:
                return False, "prospectos sin secuencia iniciada"
            if p.sequence_completed_at is None and p.next_touch_at is not None:
                return False, "secuencias en curso"
        for assist, draft in (
            (p.linkedin_assist_status, p.linkedin_assisted_draft),
            (p.whatsapp_assist_status, p.whatsapp_assisted_draft),
            (p.call_assist_status, "call"),
        ):
            # Estado «suggested» sin borrador = resto viejo, no hay nada en la bandeja.
            if (assist or "").strip().lower() in _ASSIST_PENDING and (draft or "").strip():
                return False, "envíos manuales pendientes en la bandeja"
        # La espera es por respuestas a un mensaje real; cerrar por toques vencidos no reinicia el plazo.
        real = [d for d in (p.last_outbound_at, p.last_inbound_at, _last_touch_sent_at(p)) if d]
        for dt in real:
            dt = _aware(dt)
            if dt and (last_activity is None or dt > last_activity):
                last_activity = dt

    if last_activity and ref - last_activity < timedelta(days=COMPLETION_GRACE_DAYS):
        return False, "esperando respuestas al último toque"
    return True, "trabajo terminado"


def auto_pause_finished_campaigns(db: Session, campaigns: list[Campaign]) -> list[int]:
    from app.services import multichannel_sequence as mseq
    from app.services.campaign_activation import pause_campaign

    paused: list[int] = []
    for c in campaigns:
        if c.status != CampaignStatus.running.value or c.automation_paused:
            continue
        done, _ = campaign_work_finished(db, c)
        if not done:
            continue
        pause_campaign(db, c.id)
        mseq._append_log(
            c,
            "Campaña finalizada: todas las secuencias terminaron y no quedan respuestas pendientes. Se pausó automáticamente.",
            kind="info",
        )
        db.commit()
        paused.append(c.id)
        logger.info("campaign auto-paused after completion campaign=%s", c.id)
    return paused
