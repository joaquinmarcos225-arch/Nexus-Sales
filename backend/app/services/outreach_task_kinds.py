"""Tipos de OutreachTask usados en contadores y curación (Bloque 4)."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.outreach_task import OutreachTask

# Tareas visibles en cola operativa de campaña (curación + contador campaña).
CAMPAIGN_OPERATIONAL_TASK_KINDS: frozenset[str] = frozenset(
    {
        "scheduled_followup",
        "deferred_sequence_resume",
        "review_inbound",
        "hot_lead",
        "awaiting_reply",
        "inbound_auto_reply",
    }
)

# Incluye revisión humana de enfriados (panel «Tu día» a nivel empresa).
COMPANY_OPERATIONAL_TASK_KINDS: frozenset[str] = CAMPAIGN_OPERATIONAL_TASK_KINDS | frozenset(
    {"silent_reactivation_review"}
)

# Siempre consideradas al curar prioridad (no quedan fuera por pool due_at).
CURATED_PRIORITY_TASK_KINDS: frozenset[str] = frozenset(
    {
        "hot_lead",
        "review_inbound",
        "deferred_sequence_resume",
        "inbound_auto_reply",
    }
)

INBOUND_REVIEW_TASK_KINDS: frozenset[str] = frozenset({"review_inbound", "hot_lead"})

CURATED_REST_POOL = 200
CURATED_PRIORITY_POOL = 400


def count_pending_operational_tasks(
    db: Session,
    *,
    company_id: int,
    campaign_id: int | None = None,
    kinds: frozenset[str] = COMPANY_OPERATIONAL_TASK_KINDS,
) -> int:
    q = select(func.count(OutreachTask.id)).where(
        OutreachTask.company_id == company_id,
        OutreachTask.status == "pending",
        OutreachTask.task_kind.in_(tuple(sorted(kinds))),
    )
    if campaign_id is not None:
        q = q.where(OutreachTask.campaign_id == campaign_id)
    return int(db.scalar(q) or 0)
