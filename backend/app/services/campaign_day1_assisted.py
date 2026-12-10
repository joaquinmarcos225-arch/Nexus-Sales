"""Día 1 LinkedIn / WhatsApp / email al importar o iniciar campaña ICP."""

from __future__ import annotations

import logging
from typing import Any, Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.campaign import Campaign
from app.models.enums import ProspectStatus
from app.models.product import Product
from app.models.prospect import Prospect
from app.models.user import User
from app.core.sequence_playbook import is_touch_calendar_due
from app.services import prospect_sequence as seq
from app.services.campaign_sequence_channels import effective_channel_for_day
from app.services.linkedin_assisted_service import (
    CONN_CHECK_FAILED,
    CONN_CHECK_QUEUED,
    CONN_CHECKING,
    CONN_CONNECTED,
    CONN_INVITE_PENDING,
    CONN_INVITE_SENT,
    read_connection_status,
)
from app.services.sequence_channel_gate import (
    channel_label,
    seller_channel_block,
    set_campaign_integration_block,
)

_logger = logging.getLogger(__name__)

_TERMINAL = frozenset(
    {
        ProspectStatus.not_interested.value,
        ProspectStatus.meeting_booked.value,
        ProspectStatus.failed.value,
    }
)


def _day_channel(campaign: Campaign, day: int) -> str | None:
    ch = effective_channel_for_day(campaign, day)
    return (ch or "").strip().lower() or None


def _linkedin_day1_touch_log_body(prospect: Prospect, campaign) -> str:
    from app.services import prospect_sequence as seq

    for day in seq._planned_days(prospect, campaign) or [1]:
        if int(day) != 1:
            continue
        step = seq._playbook_step(int(day), campaign)
        if step is None or step.channel != "linkedin":
            continue
        entry = seq._touch_log(prospect).get(str(int(day)), {})
        return (
            (entry.get("message_body") or entry.get("body") or "").strip()
        )
    return ""


def _linkedin_day1_already_queued(prospect: Prospect, campaign=None) -> bool:
    """
    Solo True si ya hay borrador LinkedIn válido (OpenAI), no por estado de conexión solo.
    Plantilla/banco → False para forzar execute → OpenAI.
    """
    from app.services.linkedin_assisted_service import (
        linkedin_openai_draft_is_ready,
        purge_invalid_linkedin_assisted_draft,
    )

    purge_invalid_linkedin_assisted_draft(prospect)
    log_body = ""
    if campaign is not None:
        log_body = _linkedin_day1_touch_log_body(prospect, campaign)
        if log_body:
            from app.services.linkedin_assisted_service import _linkedin_template_draft_not_allowed

            if _linkedin_template_draft_not_allowed(log_body):
                log_body = ""

    return linkedin_openai_draft_is_ready(prospect, touch_log_body=log_body or None)


def _whatsapp_day_already_queued(prospect: Prospect, day: int | None = None) -> bool:
    if (prospect.whatsapp_assisted_draft or "").strip():
        return True
    if day is not None:
        from app.services.prospect_sequence import TOUCH_ENVIADO, TOUCH_GENERADO, _touch_log

        entry = _touch_log(prospect).get(str(int(day)), {})
        status = entry.get("status")
        if status == TOUCH_ENVIADO and (
            entry.get("whatsapp_assisted_sent")
            or entry.get("sdr_marked_sent")
            or getattr(prospect, "whatsapp_sdr_marked_sent_at", None)
        ):
            return True
        if status == TOUCH_GENERADO and (
            (entry.get("message_body") or "").strip()
            or (entry.get("body") or "").strip()
            or getattr(prospect, "whatsapp_sdr_marked_sent_at", None)
        ):
            return True
    return False


def kickoff_assisted_day1_for_prospect(
    db: Session,
    campaign: Campaign,
    prospect: Prospect,
    *,
    actor: User | None,
    product: Product | None = None,
) -> dict[str, Any]:
    """
    Arranca la secuencia de UN prospecto.
    - Sin dato de contacto del canal → omite ese día y prueba el siguiente.
    - Extensión/Gmail desconectados → espera (hold), no omite.
    """
    out: dict[str, Any] = {
        "prospect_id": prospect.id,
        "started": False,
        "queued_linkedin": False,
        "queued_whatsapp": False,
        "omitted_days": [],
        "held": False,
        "block": None,
        "delivered_day": None,
        "channel": None,
        "skipped": False,
        "error": None,
    }
    if actor is None:
        out["error"] = "Sin vendedor asignado."
        out["skipped"] = True
        return out
    if getattr(prospect, "sequence_paused", False):
        out["skipped"] = True
        out["error"] = "Prospecto con secuencia pausada."
        return out
    if (prospect.status or "") in _TERMINAL:
        out["skipped"] = True
        out["error"] = f"Prospecto en estado terminal ({prospect.status})."
        return out

    if product is None and campaign.product_id:
        product = db.get(Product, int(campaign.product_id))

    # Campaña ICP: arrancar como post-claim (igual que kickoff individual).
    # El gate manual «Tomado» / readiness bloqueaba el día 1 en silencio agregado.
    try:
        from datetime import UTC, datetime

        from app.models.enums import ProspectOwnershipStatus

        if not getattr(prospect, "owner_user_id", None):
            prospect.owner_user_id = int(actor.id)
            prospect.claimed_at = datetime.now(UTC)
        owner_id = int(getattr(prospect, "owner_user_id", None) or 0)
        if owner_id == int(actor.id):
            own_st = (getattr(prospect, "ownership_status", None) or "").strip()
            if own_st not in (
                ProspectOwnershipStatus.tomado.value,
                ProspectOwnershipStatus.en_secuencia.value,
            ):
                try:
                    prospect.ownership_status = ProspectOwnershipStatus.tomado.value
                except Exception:  # noqa: BLE001
                    pass
        need_scaffold = prospect.sequence_started_at is None or not (
            getattr(prospect, "sequence_playbook_draft", None) or ""
        ).strip()
        if need_scaffold:
            try:
                seq.bootstrap_sequence_scaffold_fast(
                    db,
                    prospect=prospect,
                    campaign=campaign,
                    product=product,
                )
            except Exception as scaffold_exc:  # noqa: BLE001
                # Si la secuencia ya arrancó, no abortar el día 1 por un scaffold flojo.
                if prospect.sequence_started_at is None:
                    raise
                _logger.info(
                    "assisted day1 scaffold skipped campaign=%s prospect=%s: %s",
                    campaign.id,
                    prospect.id,
                    str(scaffold_exc)[:200],
                )
        if prospect.sequence_started_at is None:
            seq.start_prospect_sequence(
                db,
                user=actor,
                prospect=prospect,
                continuation_after_claim=True,
            )
            db.refresh(prospect)
    except Exception as exc:  # noqa: BLE001
        detail = getattr(exc, "detail", None) or str(exc)
        out["error"] = str(detail)[:400]
        out["skipped"] = True
        return out

    planned = list(seq._planned_days(prospect, campaign)) or [1]
    done = seq._completed_days(prospect, campaign)

    for day in planned:
        day_i = int(day)
        if day_i in done:
            # Día 1 omitido / falso completo → reintentar kickoff real del canal del plan.
            if day_i == 1:
                entry = seq._touch_log(prospect).get(str(day_i), {})
                status = entry.get("status")
                if status == seq.TOUCH_OMITIDO or seq._touch_entry_lacks_real_delivery_meta(
                    prospect, day_i, entry
                ):
                    seq._reset_touch_for_retry(prospect, day_i)
                    done = seq._completed_days(prospect, campaign)
                else:
                    continue
            else:
                continue
        channel = _day_channel(campaign, day_i)
        out["channel"] = channel

        # Día 1 del kickoff siempre se intenta ya (primer toque al iniciar).
        # Foco D solo para días futuros: no adelantar 4/7/… desde el kickoff.
        if day_i != 1 and not is_touch_calendar_due(prospect.sequence_started_at, day_i):
            next_at, _ = seq.compute_next_touch(prospect, campaign)
            prospect.next_touch_at = next_at
            db.flush()
            out["waiting_calendar"] = True
            out["next_day"] = day_i
            out["skipped"] = True
            if out["omitted_days"] and not out.get("error"):
                out["error"] = (
                    f"Día 1 omitido por falta de dato; el día {day_i} queda "
                    "para el calendario de la secuencia."
                )
            elif not out.get("error"):
                out["error"] = (
                    f"El toque del día {day_i} queda programado según el calendario "
                    "de la secuencia (no se adelanta desde el kickoff)."
                )
            return out

        if channel == "linkedin" and day_i == 1:
            from app.services.linkedin_assisted_service import (
                _purge_template_linkedin_touch_log,
                purge_invalid_linkedin_assisted_draft,
            )

            purge_invalid_linkedin_assisted_draft(prospect)
            _purge_template_linkedin_touch_log(db, prospect, campaign)
            if _linkedin_day1_already_queued(prospect, campaign):
                out["skipped"] = True
                out["queued_linkedin"] = True
                return out
        if channel == "whatsapp" and _whatsapp_day_already_queued(prospect, day_i):
            out["skipped"] = True
            out["queued_whatsapp"] = True
            return out

        # Día 1: enriquecer ANTES del hold de integración. Si Meow está caído un
        # momento, igual revelamos el móvil; al reconectar el re-kickoff ya tiene dato.
        channel_ready = False
        try:
            channel_ready = bool(channel and seq._channel_ready(prospect, channel))
        except Exception:  # noqa: BLE001
            channel_ready = False
        if day_i == 1 and channel == "whatsapp" and not channel_ready:
            try:
                from app.services.manual_prospect_channel_enrichment import (
                    ensure_whatsapp_mobile,
                )

                ensure_whatsapp_mobile(db, prospect, campaign=campaign)
                db.flush()
                try:
                    db.refresh(prospect)
                except Exception:  # noqa: BLE001
                    pass
            except Exception as enrich_exc:  # noqa: BLE001
                _logger.info(
                    "assisted day1 WA enrich skipped campaign=%s prospect=%s: %s",
                    campaign.id,
                    prospect.id,
                    str(enrich_exc)[:200],
                )
        elif day_i == 1 and channel and not channel_ready:
            try:
                from app.services.manual_prospect_channel_enrichment import (
                    enrich_missing_channels,
                )

                enrich_missing_channels(
                    db,
                    prospect,
                    needed_channels={channel},
                    sequence_plan=getattr(campaign, "sequence_plan", None),
                    campaign=campaign,
                    first_touch_only=True,
                )
                db.flush()
                try:
                    db.refresh(prospect)
                except Exception:  # noqa: BLE001
                    pass
            except Exception as enrich_exc:  # noqa: BLE001
                _logger.info(
                    "assisted day1 pre-enrich skipped campaign=%s prospect=%s: %s",
                    campaign.id,
                    prospect.id,
                    str(enrich_exc)[:200],
                )

        # Integración/extensión caída → ESPERAR (no omitir).
        block = seller_channel_block(db, campaign, channel)
        if block:
            out["held"] = True
            out["block"] = block
            return out

        try:
            result = seq.execute_sequence_touch(
                db,
                user=actor,
                prospect=prospect,
                day=day_i,
                scheduled=False,
            )
        except Exception as exc:  # noqa: BLE001
            detail = getattr(exc, "detail", None) or str(exc)
            detail_s = str(detail)
            # Si el fallo huele a reconexión, hold (no avanzar).
            low = detail_s.lower()
            meow_reconnect = False
            if (channel or "") == "whatsapp":
                try:
                    from app.services.whatsapp_meow_reconcile import (
                        meow_is_recipient_unreachable,
                        meow_needs_qr_reconnect,
                        reconnect_detail_for_engine_error,
                    )

                    if meow_is_recipient_unreachable(detail_s):
                        # Número destino sin WA: omitir toque, NO bloquear la sesión.
                        try:
                            seq._auto_omit_sequence_touch(
                                db,
                                prospect=prospect,
                                day=day_i,
                                reason="whatsapp_numero_sin_cuenta",
                            )
                            out["omitted_days"].append(day_i)
                        except Exception:  # noqa: BLE001
                            pass
                        out["skipped"] = True
                        out["error"] = detail_s[:400]
                        return out
                    meow_reconnect = meow_needs_qr_reconnect(detail_s)
                    if meow_reconnect:
                        detail_s = reconnect_detail_for_engine_error(detail_s)
                except Exception:  # noqa: BLE001
                    meow_reconnect = False
            if meow_reconnect or any(
                token in low
                for token in (
                    "reconect",
                    "extensión",
                    "extension",
                    "gmail no está conectado",
                    "token",
                    "no autorizado",
                    "device jid",
                    "store doesn't contain",
                    "store does not contain",
                    "whatsapp se desconect",
                    "integraciones → whatsapp",
                    "integraciones -> whatsapp",
                    "escaneá el qr",
                    "escanea el qr",
                    "no hay número whatsapp conectado",
                )
            ):
                action = "reconnect_gmail" if (channel or "") == "email" else "reconnect_extension"
                out["held"] = True
                out["block"] = {
                    "channel": channel or "email",
                    "code": "integration_error",
                    "error": detail_s[:400],
                    "action": action,
                }
                out["error"] = detail_s[:400]
                return out
            _logger.warning(
                "assisted day kickoff failed campaign=%s prospect=%s day=%s: %s",
                campaign.id,
                prospect.id,
                day_i,
                detail_s[:300],
            )
            out["error"] = detail_s[:400]
            return out

        if result.get("omitted") or result.get("skipped"):
            out["omitted_days"].append(day_i)
            done = seq._completed_days(prospect, campaign)
            continue

        out["started"] = True
        out["delivered_day"] = day_i
        out["channel"] = result.get("channel") or channel
        if result.get("linkedin_assisted"):
            out["queued_linkedin"] = True
        if result.get("whatsapp_assisted") or result.get("whatsapp_sent"):
            out["queued_whatsapp"] = True
        return out

    if out["omitted_days"] and not out["started"]:
        out["skipped"] = True
        out["error"] = (
            "Sin canales disponibles para este prospecto "
            f"(días omitidos: {', '.join(str(d) for d in out['omitted_days'])})."
        )
    elif (
        not out["started"]
        and not out["held"]
        and not out.get("queued_linkedin")
        and not out.get("queued_whatsapp")
    ):
        out["skipped"] = True
        out["error"] = (
            "No se pudo ejecutar el primer toque (secuencia sin entrega ni cola). "
            "Revisá Integraciones o reintentá Iniciar."
        )
    return out


def kickoff_assisted_day1_for_prospects(
    db: Session,
    campaign: Campaign,
    *,
    actor: User | None,
    prospect_ids: Iterable[int] | None = None,
    max_batch: int = 50,
) -> dict[str, Any]:
    """
    Encola/arranca secuencia para prospectos de la campaña (todos o un lote de IDs).
    """
    out: dict[str, Any] = {
        "channel": _day_channel(campaign, 1),
        "started": 0,
        "queued_linkedin": 0,
        "queued_whatsapp": 0,
        "skipped": 0,
        "held": 0,
        "omitted_to_next": 0,
        "errors": [],
        "block": None,
    }
    if actor is None:
        out["errors"].append({"detail": "Sin vendedor asignado."})
        return out

    product = db.get(Product, int(campaign.product_id)) if campaign.product_id else None
    ids = [int(x) for x in (prospect_ids or []) if x]
    if ids:
        rows = db.scalars(
            select(Prospect)
            .where(
                Prospect.campaign_id == campaign.id,
                Prospect.id.in_(ids),
                Prospect.status.notin_(list(_TERMINAL)),
            )
            .order_by(Prospect.id.asc())
        ).all()
    else:
        rows = db.scalars(
            select(Prospect)
            .where(
                Prospect.campaign_id == campaign.id,
                Prospect.status.notin_(list(_TERMINAL)),
            )
            .order_by(Prospect.id.asc())
            .limit(max(1, min(max_batch, 200)))
        ).all()

    if not rows:
        total_n = len(
            db.scalars(
                select(Prospect.id).where(Prospect.campaign_id == campaign.id)
            ).all()
        )
        if total_n > 0:
            out["errors"].append(
                {
                    "detail": (
                        f"Hay {total_n} prospecto(s) en la campaña pero ninguno elegible "
                        "para día 1 (estado terminal o filtro). Revisá el estado del prospecto."
                    )
                }
            )
        else:
            out["errors"].append(
                {
                    "detail": (
                        "No hay prospectos persistidos en la campaña para arrancar el día 1. "
                        "Reintentá Iniciar o esperá a que termine la importación."
                    )
                }
            )
        _logger.warning(
            "assisted day1 kickoff empty rows campaign=%s total=%s",
            campaign.id,
            total_n,
        )
        return out

    held_block: dict[str, Any] | None = None
    held_count = 0
    for prospect in rows:
        result = kickoff_assisted_day1_for_prospect(
            db,
            campaign,
            prospect,
            actor=actor,
            product=product,
        )
        if result.get("held"):
            out["held"] += 1
            held_count += 1
            if held_block is None and result.get("block"):
                held_block = dict(result["block"])
            continue
        if result.get("omitted_days"):
            out["omitted_to_next"] += len(result["omitted_days"])
        if (
            result.get("started")
            or result.get("queued_linkedin")
            or result.get("queued_whatsapp")
        ):
            out["started"] += 1
            if result.get("queued_linkedin"):
                out["queued_linkedin"] += 1
            if result.get("queued_whatsapp"):
                out["queued_whatsapp"] += 1
            continue
        if result.get("error") and not result.get("started"):
            out["errors"].append(
                {"prospect_id": prospect.id, "detail": result["error"]}
            )
        if result.get("skipped") and not result.get("started"):
            out["skipped"] += 1
            continue

    if held_block:
        out["block"] = held_block
        set_campaign_integration_block(
            campaign,
            held_block,
            blocked_prospects=held_count,
        )
        label = channel_label(held_block.get("channel"))
        out["hold_message"] = (
            f"Secuencia en espera de {label}: {held_block.get('error')}"
        )

    return out


def kickoff_assisted_day1_for_campaign(
    db: Session,
    campaign: Campaign,
    *,
    actor: User | None,
    max_batch: int = 50,
) -> dict[str, Any]:
    """Compat: encola día 1 para hasta max_batch prospectos de la campaña."""
    return kickoff_assisted_day1_for_prospects(
        db,
        campaign,
        actor=actor,
        prospect_ids=None,
        max_batch=max_batch,
    )
