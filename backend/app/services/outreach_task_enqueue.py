"""Encolado idempotente de OutreachTask (dedup cross-process + metadatos)."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.outreach_task import OutreachTask

logger = logging.getLogger(__name__)

MAX_ENQUEUE_ATTEMPTS = int(__import__("os").getenv("NEXUS_TASK_ENQUEUE_MAX_ATTEMPTS", "5"))

DEDUP_REVIEW_INBOUND = "review_inbound:open"
DEDUP_HOT_LEAD = "hot_lead:open"


def silent_reactivation_dedup_key(*, period_key: str) -> str:
    return f"silent:{period_key}"


def encode_task_notes_meta(
    *,
    inbound_at: datetime | None = None,
    period_key: str | None = None,
    extra: dict[str, Any] | None = None,
) -> str:
    payload: dict[str, Any] = {}
    if inbound_at is not None:
        ref = inbound_at if inbound_at.tzinfo else inbound_at.replace(tzinfo=UTC)
        payload["inbound_at"] = ref.isoformat()
    if period_key:
        payload["period_key"] = period_key
    if extra:
        payload.update(extra)
    if not payload:
        return ""
    return json.dumps(payload, ensure_ascii=False)


def parse_task_notes_meta(notes: str | None) -> dict[str, Any]:
    raw = (notes or "").strip()
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def inbound_at_from_notes(notes: str | None) -> str | None:
    val = parse_task_notes_meta(notes).get("inbound_at")
    return str(val) if val else None


@dataclass(frozen=True)
class EnqueueResult:
    task: OutreachTask | None
    created: bool
    duplicate: bool


def _find_pending_by_dedup(
    db: Session,
    *,
    company_id: int,
    prospect_id: int,
    task_kind: str,
    dedup_key: str,
) -> OutreachTask | None:
    return db.scalars(
        select(OutreachTask)
        .where(
            OutreachTask.company_id == company_id,
            OutreachTask.prospect_id == prospect_id,
            OutreachTask.task_kind == task_kind,
            OutreachTask.dedup_key == dedup_key,
            OutreachTask.status == "pending",
        )
        .limit(1)
    ).first()


def enqueue_outreach_task(
    db: Session,
    *,
    company_id: int,
    campaign_id: int,
    prospect_id: int,
    task_kind: str,
    title: str,
    notes: str | None,
    due_at: datetime,
    dedup_key: str | None,
) -> EnqueueResult:
    """
    Inserta una tarea pending con dedup_key. Ante carrera entre procesos, gana el índice único.
    """
    if dedup_key:
        existing = _find_pending_by_dedup(
            db,
            company_id=company_id,
            prospect_id=prospect_id,
            task_kind=task_kind,
            dedup_key=dedup_key,
        )
        if existing is not None:
            return EnqueueResult(existing, False, True)

    task = OutreachTask(
        company_id=company_id,
        campaign_id=campaign_id,
        prospect_id=prospect_id,
        task_kind=task_kind,
        title=title,
        notes=notes,
        due_at=due_at,
        status="pending",
        dedup_key=dedup_key,
        attempt_count=0,
        last_error=None,
        next_attempt_at=None,
    )
    try:
        with db.begin_nested():
            db.add(task)
            db.flush()
        return EnqueueResult(task, True, False)
    except IntegrityError:
        logger.info(
            "outreach task race-deduped company=%s prospect=%s kind=%s dedup=%s",
            company_id,
            prospect_id,
            task_kind,
            dedup_key,
        )
        if dedup_key:
            existing = _find_pending_by_dedup(
                db,
                company_id=company_id,
                prospect_id=prospect_id,
                task_kind=task_kind,
                dedup_key=dedup_key,
            )
            if existing is not None:
                return EnqueueResult(existing, False, True)
        return EnqueueResult(None, False, True)


def is_transient_enqueue_error(exc: BaseException) -> bool:
    name = type(exc).__name__
    if name in {"OperationalError", "TimeoutError", "PendingRollbackError"}:
        return True
    msg = str(exc).lower()
    return "database is locked" in msg or "deadlock" in msg
