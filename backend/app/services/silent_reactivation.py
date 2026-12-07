"""
Cola de revisión humana para prospectos enfriados (sin respuesta tras secuencia inactiva).

No envía mensajes ni modifica secuencias. Distinto de Postergados y de reactivation_touch.

Idempotencia: dedup_key + índice único parcial (pending) en outreach_tasks; carrera entre
procesos resuelta con IntegrityError y re-lectura.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.campaign import Campaign
from app.models.enums import ProspectStatus
from app.models.meeting import Meeting
from app.models.outreach_task import OutreachTask
from app.models.prospect import Prospect
from app.services.campaign_completion import _last_touch_sent_at
from app.services.multichannel_sequence import (
    SEQUENCE_GROUP_POSTERGADO,
    SEQUENCE_GROUP_REUNIONES,
)
from app.services.postergados_campaign import is_postergados_campaign
from app.services.prospect_opt_out import is_opted_out
from app.services.prospect_sequence import next_executable_day

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)

SILENCE_THRESHOLD_DAYS = 30
COOLDOWN_DAYS = 90
TASK_KIND_SILENT_REACTIVATION = "silent_reactivation_review"

_EXCLUDED_STATUSES = frozenset(
    {
        ProspectStatus.not_interested.value,
        ProspectStatus.failed.value,
        ProspectStatus.not_compatible.value,
        ProspectStatus.meeting_booked.value,
    }
)

_BLOCKING_PENDING_TASK_KINDS = frozenset(
    {
        "scheduled_followup",
        "deferred_sequence_resume",
        "reactivation_touch",
        "inbound_auto_reply",
        "review_inbound",
        "awaiting_reply",
        TASK_KIND_SILENT_REACTIVATION,
    }
)

_ACTIVE_MEETING_STATUSES = frozenset({"pending", "confirmed"})


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def last_real_outbound_at(prospect: Prospect) -> datetime | None:
    """Último envío real: prioriza sent_at del touch log; fallback last_outbound_at."""
    touch = _last_touch_sent_at(prospect)
    if touch is not None:
        return _aware(touch)
    return _aware(prospect.last_outbound_at)


def _has_usable_channel(prospect: Prospect) -> bool:
    if (prospect.email or "").strip():
        return True
    if (prospect.phone or "").strip() or (getattr(prospect, "whatsapp", None) or "").strip():
        return True
    if (prospect.linkedin_url or "").strip():
        return True
    return False


def _has_blocking_pending_task(db: Session, prospect_id: int) -> bool:
    row = db.scalars(
        select(OutreachTask.id)
        .where(
            OutreachTask.prospect_id == prospect_id,
            OutreachTask.status == "pending",
            OutreachTask.task_kind.in_(_BLOCKING_PENDING_TASK_KINDS),
        )
        .limit(1)
    ).first()
    return row is not None


def _recent_silent_review_task(db: Session, prospect_id: int, now: datetime) -> OutreachTask | None:
    cutoff = now - timedelta(days=COOLDOWN_DAYS)
    return db.scalars(
        select(OutreachTask)
        .where(
            OutreachTask.prospect_id == prospect_id,
            OutreachTask.task_kind == TASK_KIND_SILENT_REACTIVATION,
            OutreachTask.status != "cancelled",
            OutreachTask.created_at >= cutoff,
        )
        .order_by(OutreachTask.created_at.desc())
        .limit(1)
    ).first()


def _has_active_meeting(db: Session, prospect_id: int, now: datetime) -> bool:
    if db.scalars(
        select(Meeting.id)
        .where(
            Meeting.prospect_id == prospect_id,
            Meeting.meeting_status.in_(_ACTIVE_MEETING_STATUSES),
            Meeting.scheduled_for >= now - timedelta(hours=1),
        )
        .limit(1)
    ).first():
        return True
    return False


def eligibility_reason(
    db: Session,
    prospect: Prospect,
    campaign: Campaign | None,
    *,
    now: datetime | None = None,
) -> str | None:
    """
    None si es elegible; string con motivo de exclusión si no.
    """
    ref = now or datetime.now(UTC)

    if campaign is None:
        return "sin_campaña"

    if is_postergados_campaign(campaign):
        return "postergados_campaign"

    if is_opted_out(prospect):
        return "opt_out"

    status = (prospect.status or "").strip()
    if status in _EXCLUDED_STATUSES:
        return "status"

    if getattr(prospect, "meeting_suggestion_pending", False):
        return "meeting_suggestion"

    if (prospect.sequence_group or "") in (SEQUENCE_GROUP_POSTERGADO, SEQUENCE_GROUP_REUNIONES):
        return "sequence_group"

    defer = _aware(getattr(prospect, "defer_resume_at", None))
    if defer is not None and defer > ref:
        return "defer_future"

    if _has_active_meeting(db, prospect.id, ref):
        return "meeting"

    if not _has_usable_channel(prospect):
        return "sin_canal"

    last_out = last_real_outbound_at(prospect)
    if last_out is None:
        return "sin_outbound"

    silence_cutoff = ref - timedelta(days=SILENCE_THRESHOLD_DAYS)
    if last_out > silence_cutoff:
        return "outbound_reciente"

    last_in = _aware(prospect.last_inbound_at)
    if last_in is not None and last_in > last_out:
        return "inbound_tras_outbound"

    inbound_cutoff = ref - timedelta(days=SILENCE_THRESHOLD_DAYS)
    if last_in is not None and last_in > inbound_cutoff:
        return "inbound_reciente"

    next_touch = _aware(prospect.next_touch_at)
    if next_touch is not None and next_touch > ref:
        return "secuencia_activa"

    if next_executable_day(prospect, campaign) is not None:
        return "secuencia_pendiente"

    if _has_blocking_pending_task(db, prospect.id):
        return "tarea_pendiente"

    if _recent_silent_review_task(db, prospect.id, ref) is not None:
        return "cooldown_o_duplicado"

    return None


def is_eligible_silent_reactivation(
    db: Session,
    prospect: Prospect,
    campaign: Campaign | None,
    *,
    now: datetime | None = None,
) -> bool:
    return eligibility_reason(db, prospect, campaign, now=now) is None


def create_silent_reactivation_task(
    db: Session,
    *,
    prospect: Prospect,
    campaign: Campaign,
    now: datetime | None = None,
) -> OutreachTask | None:
    ref = now or datetime.now(UTC)
    if not is_eligible_silent_reactivation(db, prospect, campaign, now=ref):
        return None
    if _recent_silent_review_task(db, prospect.id, ref) is not None:
        return None

    last_out = last_real_outbound_at(prospect)
    assert last_out is not None
    period_key = last_out.date().isoformat()

    from app.services.outreach_task_enqueue import (
        encode_task_notes_meta,
        enqueue_outreach_task,
        silent_reactivation_dedup_key,
    )

    notes = encode_task_notes_meta(
        period_key=period_key,
        extra={
            "detected_at": ref.isoformat(),
            "last_outbound_at": last_out.isoformat(),
        },
    )
    result = enqueue_outreach_task(
        db,
        company_id=prospect.company_id,
        campaign_id=campaign.id,
        prospect_id=prospect.id,
        task_kind=TASK_KIND_SILENT_REACTIVATION,
        title="Prospecto enfriado — revisar",
        notes=notes,
        due_at=ref,
        dedup_key=silent_reactivation_dedup_key(period_key=period_key),
    )
    return result.task


def scan_and_enqueue_silent_reactivations(db: Session, *, company_id: int) -> dict[str, Any]:
    ref = datetime.now(UTC)
    created = 0
    skipped = 0
    prospects = list(db.scalars(select(Prospect).where(Prospect.company_id == company_id)).all())
    campaign_cache: dict[int, Campaign | None] = {}

    for prospect in prospects:
        cid = prospect.campaign_id
        if cid not in campaign_cache:
            campaign_cache[cid] = db.get(Campaign, cid)
        campaign = campaign_cache[cid]
        reason = eligibility_reason(db, prospect, campaign, now=ref)
        if reason is not None:
            skipped += 1
            continue
        task = create_silent_reactivation_task(db, prospect=prospect, campaign=campaign, now=ref)
        if task is None:
            skipped += 1
        else:
            created += 1

    return {"company_id": company_id, "scanned": len(prospects), "created": created, "skipped": skipped}
