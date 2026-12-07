"""Recuperación de tareas review/hot_lead/silent tras errores transitorios."""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.enums import ProspectStatus
from app.models.outreach_task import OutreachTask
from app.models.prospect import Prospect
from app.services import followup_engine
from app.services.outreach_task_enqueue import (
    MAX_ENQUEUE_ATTEMPTS,
    is_transient_enqueue_error,
)

logger = logging.getLogger(__name__)

_EXCLUDED_STATUSES = frozenset(
    {
        ProspectStatus.not_interested.value,
        ProspectStatus.failed.value,
        ProspectStatus.not_compatible.value,
        ProspectStatus.meeting_booked.value,
    }
)


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def prospect_has_unanswered_inbound(prospect: Prospect) -> bool:
    li = _aware(prospect.last_inbound_at)
    if li is None:
        return False
    lo = _aware(prospect.last_outbound_at)
    return lo is None or li > lo


def _has_pending_kind(db: Session, prospect_id: int, task_kind: str) -> bool:
    row = db.scalars(
        select(OutreachTask.id)
        .where(
            OutreachTask.prospect_id == prospect_id,
            OutreachTask.task_kind == task_kind,
            OutreachTask.status == "pending",
        )
        .limit(1)
    ).first()
    return row is not None


def reconcile_inbound_review_tasks(
    db: Session,
    *,
    company_id: int,
    limit: int = 200,
) -> dict[str, int]:
    """
    Crea review_inbound faltante cuando hay inbound sin respuesta outbound confirmada.
    Idempotente vía dedup en followup_engine.
    """
    created = skipped = errors = permanent = 0
    rows = db.scalars(
        select(Prospect)
        .where(Prospect.company_id == company_id)
        .order_by(Prospect.id.asc())
        .limit(max(limit * 3, limit))
    ).all()

    examined = 0
    for prospect in rows:
        if examined >= limit:
            break
        examined += 1
        status = (prospect.status or "").strip()
        if status in _EXCLUDED_STATUSES:
            skipped += 1
            continue
        if not prospect_has_unanswered_inbound(prospect):
            skipped += 1
            continue
        if _has_pending_kind(db, prospect.id, "review_inbound"):
            skipped += 1
            continue
        if not prospect.campaign_id:
            skipped += 1
            continue

        attempts = 0
        last_exc: BaseException | None = None
        while attempts < MAX_ENQUEUE_ATTEMPTS:
            attempts += 1
            try:
                with db.begin_nested():
                    task = followup_engine.create_review_inbound_task(
                        db,
                        company_id=company_id,
                        campaign_id=int(prospect.campaign_id),
                        prospect_id=prospect.id,
                        inbound_at=_aware(prospect.last_inbound_at),
                    )
                if task is not None:
                    created += 1
                else:
                    skipped += 1
                last_exc = None
                break
            except Exception as exc:
                last_exc = exc
                if not is_transient_enqueue_error(exc):
                    permanent += 1
                    logger.warning(
                        "reconcile review_inbound permanent fail prospect=%s: %s",
                        prospect.id,
                        exc,
                    )
                    break
        if last_exc is not None and is_transient_enqueue_error(last_exc):
            errors += 1
            logger.info(
                "reconcile review_inbound transient exhausted prospect=%s attempts=%s",
                prospect.id,
                attempts,
            )

    return {
        "review_created": created,
        "skipped": skipped,
        "transient_errors": errors,
        "permanent_errors": permanent,
    }


def reconcile_hot_lead_tasks(
    db: Session,
    *,
    company_id: int,
    limit: int = 100,
) -> dict[str, int]:
    """Hot lead pendiente si interés alto + inbound sin respuesta."""
    created = skipped = 0
    rows = db.scalars(
        select(Prospect)
        .where(
            Prospect.company_id == company_id,
            Prospect.interest_level == "high",
        )
        .order_by(Prospect.id.asc())
        .limit(limit * 2)
    ).all()
    for prospect in rows:
        if created + skipped >= limit:
            break
        if (prospect.status or "") in _EXCLUDED_STATUSES:
            skipped += 1
            continue
        if not prospect_has_unanswered_inbound(prospect):
            skipped += 1
            continue
        if _has_pending_kind(db, prospect.id, "hot_lead"):
            skipped += 1
            continue
        if not prospect.campaign_id:
            skipped += 1
            continue
        task = followup_engine.create_hot_lead_task(
            db,
            company_id=company_id,
            campaign_id=int(prospect.campaign_id),
            prospect_id=prospect.id,
            inbound_at=_aware(prospect.last_inbound_at),
        )
        if task is None:
            skipped += 1
        else:
            created += 1
    return {"hot_created": created, "skipped": skipped}
