"""Follow-up manual disparado desde Pipeline (1 crédito por acción)."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.orm import Session, selectinload

from app.models.campaign import Campaign
from app.models.enums import ProspectStatus
from app.models.prospect import Prospect
from app.services import followup_engine
from app.services import openai_service
from app.services import outreach_metrics as om
from app.services import outreach_simulation as sim
from app.services import pipeline_sync
from app.services.ai_instruction_context import campaign_education_blob
from app.services.credits import CreditError, consume_followup_credit


class PipelineFollowupError(RuntimeError):
    pass


# Pipeline = vista manager de solo lectura; ningún rol dispara follow-up desde ahí.
_PIPELINE_MANUAL_FOLLOWUP_ENABLED = False


def _generate_followup_content(
    db: Session,
    *,
    prospect: Prospect,
    campaign: Campaign,
    education: str,
) -> str:
    history = followup_engine._messages_desc(db, prospect.id)
    return openai_service.generate_followup_message(
        prospect=followup_engine._prospect_dict(prospect),
        previous_messages=followup_engine._payload(history),
        campaign=followup_engine._campaign_dict(campaign),
        product=followup_engine._product_dict(campaign),
        education=education,
        objection_type=prospect.objection_type,
        interest_level=prospect.interest_level or "low",
        outbound_seq_index=int(prospect.outreach_touch_count or 0),
        allow_soft_meeting_hint=False,
        is_final_goodbye=True,
    )


def trigger_pipeline_followup(
    db: Session,
    *,
    prospect: Prospect,
    campaign: Campaign,
    actor_user_id: int,
    education: str | None = None,
) -> dict:
    """
    Cobra 1 crédito del SDR de la campaña y ejecuta un follow-up inmediato.
    No programa follow-ups automáticos posteriores.
    """
    if not _PIPELINE_MANUAL_FOLLOWUP_ENABLED:
        raise PipelineFollowupError(
            "El follow-up manual desde Pipeline no está disponible. "
            "El SDR gestiona el contacto desde su campaña."
        )

    if getattr(prospect, "sequence_group", None) == "postergado":
        raise PipelineFollowupError("Prospecto postergado — reactivá antes de hacer follow-up.")
    if prospect.status == ProspectStatus.not_compatible.value:
        raise PipelineFollowupError("Prospecto no compatible — no aplica follow-up.")

    consume_followup_credit(
        db,
        campaign.company_id,
        campaign.seller_id,
        actor_user_id=actor_user_id,
        prospect_id=prospect.id,
    )

    blob = education if education is not None else campaign_education_blob(db, campaign)
    channels_allowed = campaign.allowed_channels or ["email", "linkedin", "whatsapp"]
    if isinstance(channels_allowed, list):
        channels_allowed = [str(c).lower() for c in channels_allowed]
    else:
        channels_allowed = ["email", "linkedin", "whatsapp"]

    delivery = "preview"
    channel = "email"
    detail = ""

    if om.is_outreach_simulation_disabled():
        from app.services import real_followup_gmail as rfg

        outcome = rfg.deliver_scheduled_followup_via_gmail(
            db,
            campaign=campaign,
            prospect=prospect,
            education=blob,
        )
        if outcome == "sent":
            delivery = "sent"
            channel = "email"
            detail = "Follow-up enviado por Gmail."
        elif outcome == "draft":
            delivery = "draft"
            channel = "email"
            detail = "Borrador de follow-up creado en Gmail."
        else:
            content = _generate_followup_content(
                db, prospect=prospect, campaign=campaign, education=blob
            )
            channel = sim.choose_channel(prospect, channels_allowed)
            msg = sim.make_message(
                prospect_id=prospect.id,
                campaign_id=prospect.campaign_id,
                sender_type="ai",
                message=content,
                channel=channel,
                direction="outbound",
            )
            db.add(msg)
            delivery = "generated"
            detail = (
                "No se pudo enviar por Gmail (sin mail o canal bloqueado). "
                "Mensaje generado en la conversación."
            )
    else:
        content = _generate_followup_content(
            db, prospect=prospect, campaign=campaign, education=blob
        )
        channel = sim.choose_channel(prospect, channels_allowed)
        msg = sim.make_message(
            prospect_id=prospect.id,
            campaign_id=prospect.campaign_id,
            sender_type="ai",
            message=content,
            channel=channel,
            direction="outbound",
        )
        db.add(msg)
        followup_engine.record_ai_outbound(
            db,
            prospect,
            campaign_calendar_link=campaign.calendar_link or "",
            outbound_text=content,
        )
        delivery = "simulated"
        detail = "Follow-up generado (simulado)."

    followup_engine.cancel_pending_followup_tasks(db, prospect.id)
    prospect.followup_count = int(getattr(prospect, "followup_count", 0) or 0) + 1
    prospect.last_followup_at = datetime.now(UTC)
    if prospect.status in (ProspectStatus.imported.value, ProspectStatus.compatible.value):
        prospect.status = ProspectStatus.contacted.value
    pipeline_sync.sync_pipeline_from_status(prospect)
    db.flush()
    return {
        "ok": True,
        "prospect_id": prospect.id,
        "delivery": delivery,
        "channel": channel,
        "detail": detail,
        "credits_charged": 1,
        "followup_count": int(prospect.followup_count),
    }
