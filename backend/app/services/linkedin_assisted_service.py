"""
LinkedIn Assisted Layer — MVP asistido con arquitectura lista para extensión Chrome.

Estados (prospect.linkedin_assist_status):
  suggested → prepared → opened → sent
  (abandon desde opened vuelve a suggested con borrador intacto)

LI-SAFE: sin probe de grado ni abrir perfiles en background. Solo borrador + click humano.
"""

from __future__ import annotations

import logging
import re
import threading
import uuid
from datetime import UTC, datetime
from urllib.parse import quote, urlparse

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from app.models.campaign import Campaign
from app.models.enums import ProspectStatus
from app.models.outreach import OutreachMessage
from app.models.outreach_task import OutreachTask
from app.models.prospect import Prospect
from app.schemas.linkedin_assisted import LinkedInAssistQueueRead, LinkedInAssistTaskRead
from app.services.linkedin_reply_delay import apply_reply_queue_delay, reply_visible_in_queue
from app.services.sdr_outreach_compose import (
    generate_playbook_touch_for_prospect,
    prior_touches_from_history,
)
from app.services.ai_instruction_context import campaign_education_blob
from app.services import followup_engine
from app.services.multichannel_sequence import (
    _append_log,
    _day_index_one_based,
    _product_payload,
    _prospect_payload,
    _update_group_for_prospect,
)

logger = logging.getLogger(__name__)

# Sin abrir perfiles / Voyager / verify 1º. No reactivar probes sin permiso explícito.
LI_SAFE_NO_PROFILE_PROBE = True

STATUS_NONE = "none"
STATUS_SUGGESTED = "suggested"
STATUS_PREPARED = "prepared"
STATUS_OPENED = "opened"
STATUS_SENT = "sent"

# Estado del flujo "Conectar" (solicitud de conexión antes del DM).
CONN_NONE = "none"
CONN_CHECKING = "checking"
CONN_CHECK_QUEUED = "check_queued"
CONN_CHECK_FAILED = "check_failed"  # verificación 1/2/3 no resolvió en el plazo
CONN_INVITE_PENDING = "invite_pending"
CONN_INVITE_SENT = "invite_sent"
CONN_CONNECTED = "connected"
CONN_DECLINED = "declined"
CONN_EXPIRED = "expired"

# Solo 1 perfil en checking activo por empresa → la extensión visita de a uno.
_MAX_ACTIVE_CHECKS_PER_COMPANY = 1
_CONN_VALUES = {
    CONN_NONE,
    CONN_CHECKING,
    CONN_CHECK_QUEUED,
    CONN_CHECK_FAILED,
    CONN_INVITE_PENDING,
    CONN_INVITE_SENT,
    CONN_CONNECTED,
    CONN_DECLINED,
    CONN_EXPIRED,
}
# Estados que la extensión puede reportar (incluye not_connected → pasa a Conectar).
_CONN_REPORTABLE = _CONN_VALUES | {"not_connected"}

# Compose research+IA en background (no colgar POST de conexión / cola).
_draft_compose_inflight: set[int] = set()
_draft_compose_lock = threading.Lock()


def read_connection_status(prospect: Prospect) -> str:
    raw = (getattr(prospect, "linkedin_connection_status", None) or "").strip().lower()
    return raw if raw in _CONN_VALUES else CONN_NONE

_DEMO_LI_PATH_RE = (
    re.compile(r"/in/demo[-_]", re.I),
    re.compile(r"/in/test[-_]", re.I),
    re.compile(r"/in/fake[-_]", re.I),
    re.compile(r"/in/mock[-_]", re.I),
    re.compile(r"/in/sample[-_]", re.I),
    re.compile(r"/in/example", re.I),
)


def is_real_linkedin_profile_url(raw: str | None) -> bool:
    url = (raw or "").strip()
    if not url:
        return False
    if not url.startswith(("http://", "https://")):
        url = f"https://{url}"
    try:
        parsed = urlparse(url)
    except Exception:
        return False
    host = (parsed.hostname or "").lower()
    if "linkedin.com" not in host:
        return False
    path = (parsed.path or "").lower()
    if not path.startswith("/in/") and not path.startswith("/sales/"):
        return False
    if any(rx.search(path) or rx.search(url) for rx in _DEMO_LI_PATH_RE):
        return False
    # Perfiles seed/demo de la app: no ocupan el sondeo real de la extensión.
    if "nexus-demo" in path or "nexus-demo" in url.lower():
        return False
    slug = path.removeprefix("/in/").split("/")[0]
    return bool(slug and len(slug) >= 2)


def require_real_linkedin(prospect: Prospect) -> None:
    if not is_real_linkedin_profile_url(prospect.linkedin_url):
        raise ValueError(
            "Este prospecto no tiene un perfil LinkedIn real configurado. "
            "Agregá linkedin.com/in/... válido."
        )


def read_assist_status(prospect: Prospect) -> str:
    raw = (getattr(prospect, "linkedin_assist_status", None) or "").strip().lower()
    if raw in {STATUS_SUGGESTED, STATUS_PREPARED, STATUS_OPENED, STATUS_SENT}:
        return raw
    if getattr(prospect, "linkedin_sdr_marked_sent_at", None):
        return STATUS_SENT
    draft = (prospect.linkedin_assisted_draft or "").strip()
    if not draft:
        return STATUS_NONE
    if getattr(prospect, "linkedin_last_assisted_at", None):
        return STATUS_OPENED
    return STATUS_SUGGESTED


def _set_assist_status(prospect: Prospect, status: str) -> None:
    prospect.linkedin_assist_status = status


def _campaign_payload(campaign: Campaign) -> dict[str, str]:
    from app.services.multichannel_sequence import _campaign_payload as _cp

    return _cp(campaign)


def _conversation_for_prospect(db: Session, prospect_id: int) -> list[OutreachMessage]:
    return list(
        db.scalars(
            select(OutreachMessage)
            .where(OutreachMessage.prospect_id == prospect_id)
            .order_by(OutreachMessage.created_at.asc(), OutreachMessage.id.asc())
        ).all()
    )


def _plain_linkedin_inbound_message(raw: str | None) -> str:
    text = (raw or "").strip()
    if text.startswith("[LinkedIn · respuesta real]"):
        text = text.split("\n", 1)[-1].strip()
    return text


def _latest_linkedin_inbound_body(db: Session, prospect_id: int) -> str:
    row = db.scalar(
        select(OutreachMessage.message)
        .where(
            OutreachMessage.prospect_id == prospect_id,
            OutreachMessage.channel == "linkedin",
            OutreachMessage.direction == "inbound",
        )
        .order_by(OutreachMessage.created_at.desc(), OutreachMessage.id.desc())
        .limit(1)
    )
    return _plain_linkedin_inbound_message(row)


def _has_pending_followup(db: Session, prospect_id: int) -> bool:
    n = db.scalar(
        select(func.count())
        .select_from(OutreachTask)
        .where(
            OutreachTask.prospect_id == prospect_id,
            OutreachTask.status == "pending",
        )
    )
    return int(n or 0) > 0


def _load_campaign(db: Session, prospect: Prospect) -> Campaign:
    campaign = db.scalars(
        select(Campaign)
        .where(Campaign.id == prospect.campaign_id)
        .options(
            selectinload(Campaign.product),
            selectinload(Campaign.seller),
            selectinload(Campaign.company),
        )
    ).first()
    if campaign is None:
        raise ValueError("Campaña no encontrada")
    return campaign


def _log_activity(campaign: Campaign, message: str, *, kind: str) -> None:
    _append_log(campaign, message, kind=kind)


def _priority_for(prospect: Prospect) -> str:
    level = (getattr(prospect, "interest_level", None) or "").lower()
    if level in {"high", "alta"}:
        return "alta"
    if level in {"medium", "media"}:
        return "media"
    group = (prospect.sequence_group or "").lower()
    if group in {"proximo_follow_up", "follow_ups"}:
        return "alta"
    return "baja"


def _store_linkedin_assisted_draft(
    prospect: Prospect,
    draft: str | None,
    *,
    product: dict | None = None,
    prior_touches: list | None = None,
    inbound_reply: bool = False,
) -> str:
    """
    Persiste borrador LinkedIn. Con OpenAI: nunca reemplazar copy IA por plantilla/banco.
    """
    from app.services.outbound_channel_contract import finalize_outbound_channel_body

    from app.services.sequence_cta_guard import (
        polish_linkedin_assisted_queue_draft,
        scheduling_agenda_cta_satisfied,
        strip_extraneous_outbound_meeting_ctas,
    )

    prev = (prospect.linkedin_assisted_draft or "").strip()
    raw = (draft or "").strip()
    inbound_style = inbound_reply or scheduling_agenda_cta_satisfied(raw)
    if inbound_style:
        from app.services.linkedin_reply_compose import strip_linkedin_chat_signoff
        from app.services.sequence_cta_guard import enforce_one_meeting_cta_per_message

        text = enforce_one_meeting_cta_per_message(
            strip_extraneous_outbound_meeting_ctas(strip_linkedin_chat_signoff(raw))
        )
    else:
        text = finalize_outbound_channel_body(
            "linkedin",
            raw,
            product=product,
            prior_touches=prior_touches,
        )
    # Siempre: plantilla banco cold/CRM → no es borrador válido en cola (copy IA pasa).
    if _linkedin_template_draft_not_allowed(text):
        if prev and not _linkedin_template_draft_not_allowed(prev):
            logger.warning(
                "linkedin_assisted_draft blocked template overwrite prospect_id=%s",
                getattr(prospect, "id", None),
            )
            return prev
        logger.warning(
            "linkedin_assisted_draft rejected template prospect_id=%s",
            getattr(prospect, "id", None),
        )
        prospect.linkedin_assisted_draft = None
        return ""
    text = polish_linkedin_assisted_queue_draft(text, prospect=prospect)
    prospect.linkedin_assisted_draft = text or None
    return text


def _linkedin_queue_draft_should_not_recompose(prospect: Prospect, *, draft: str) -> bool:
    from app.services.sequence_cta_guard import scheduling_agenda_cta_satisfied

    if not (draft or "").strip():
        return False
    if scheduling_agenda_cta_satisfied(draft):
        return True
    comm = (getattr(prospect, "meeting_scheduling_state", None) or "").strip()
    if not comm:
        return False
    try:
        import json

        block = json.loads(comm).get("commercial") or {}
        return block.get("status") in {"collecting_email", "booked", "ready_to_book"}
    except Exception:
        return False


def mark_draft_suggested(
    db: Session,
    prospect: Prospect,
    campaign: Campaign,
    draft: str,
    *,
    log_event: bool = True,
    first_touch: bool = False,
    inbound_reply: bool | None = None,
) -> None:
    """Secuencia o prepare: Nexus sugirió contacto LinkedIn."""
    from app.services.sequence_cta_guard import scheduling_agenda_cta_satisfied

    if inbound_reply is None:
        inbound_reply = _prospect_has_pending_linkedin_inbound(db, prospect.id)
    stored = _store_linkedin_assisted_draft(
        prospect,
        draft,
        inbound_reply=inbound_reply,
    )
    if not stored:
        return
    # Reabrir cola tras mark-sent (réplica inbound): sent + marked_sent_at ocultan el item.
    prospect.linkedin_sdr_marked_sent_at = None
    _set_assist_status(prospect, STATUS_SUGGESTED)
    if log_event:
        name = prospect.name or f"Prospecto #{prospect.id}"
        _log_activity(
            campaign,
            f"LinkedIn sugerido · mensaje listo para {name}.",
            kind="linkedin_suggested",
        )


def _li_safe_clear_probe_status(prospect: Prospect) -> bool:
    """Saca checking/queued/failed → none. True si cambió."""
    conn = read_connection_status(prospect)
    if conn in (CONN_CHECKING, CONN_CHECK_QUEUED, CONN_CHECK_FAILED):
        prospect.linkedin_connection_status = CONN_NONE
        return True
    return False


def mark_connection_check_pending(
    db: Session,
    prospect: Prospect,
    campaign: Campaign,
    *,
    log_event: bool = True,
    pending_draft: str | None = None,
) -> None:
    """
    Histórico: encolaba verify 1º grado vía extensión.

    LI-SAFE: nunca checking. Guarda borrador y deja la tarea en cola de mensaje.
    """
    if LI_SAFE_NO_PROFILE_PROBE:
        draft = (pending_draft or "").strip() or (prospect.linkedin_assisted_draft or "").strip()
        _li_safe_clear_probe_status(prospect)
        if draft:
            mark_draft_suggested(db, prospect, campaign, draft, log_event=log_event)
        else:
            prospect.linkedin_assist_session_id = None
            if read_assist_status(prospect) != STATUS_SENT:
                _set_assist_status(prospect, STATUS_SUGGESTED)
            try:
                schedule_linkedin_quality_draft(int(prospect.id))
            except Exception:
                logger.debug("prefetch linkedin draft on li-safe skip-check failed", exc_info=True)
        return

    # Conservar borrador existente si no pasan uno nuevo (evita borrarlo en re-intentos).
    if pending_draft is not None:
        _store_linkedin_assisted_draft(prospect, pending_draft)
    prospect.linkedin_assist_session_id = None
    if read_assist_status(prospect) != STATUS_SENT:
        _set_assist_status(prospect, STATUS_SUGGESTED)

    already = read_connection_status(prospect) == CONN_CHECKING
    if already:
        # No reiniciar el reloj de 120s en cada refresh.
        if pending_draft is not None and (pending_draft or "").strip():
            _store_linkedin_assisted_draft(prospect, pending_draft)
        return

    active = _count_company_checking(db, int(prospect.company_id))
    if active >= _MAX_ACTIVE_CHECKS_PER_COMPANY:
        prospect.linkedin_connection_status = CONN_CHECK_QUEUED
        try:
            schedule_linkedin_quality_draft(int(prospect.id))
        except Exception:
            logger.debug("prefetch linkedin draft on check_queued failed", exc_info=True)
        if log_event:
            name = prospect.name or f"Prospecto #{prospect.id}"
            _log_activity(
                campaign,
                f"LinkedIn · {name} en cola de verificación (de a uno, sin saturar LinkedIn).",
                kind="linkedin_connection_check",
            )
        return

    prospect.linkedin_connection_status = CONN_CHECKING
    # Reloj de verificación: máximo CHECKING_FALLBACK_SECONDS (120s) sin reinicios.
    prospect.linkedin_last_assisted_at = datetime.now(UTC)
    # Research+compose en paralelo al verify → mensaje listo al resolver grado.
    try:
        schedule_linkedin_quality_draft(int(prospect.id))
    except Exception:
        logger.debug("prefetch linkedin draft on checking failed", exc_info=True)
    if log_event:
        name = prospect.name or f"Prospecto #{prospect.id}"
        _log_activity(
            campaign,
            f"LinkedIn · verificando si {name} ya es contacto antes de conectar.",
            kind="linkedin_connection_check",
        )


def _count_company_checking(db: Session, company_id: int) -> int:
    from sqlalchemy import func

    n = db.scalar(
        select(func.count())
        .select_from(Prospect)
        .where(
            Prospect.company_id == int(company_id),
            Prospect.linkedin_connection_status == CONN_CHECKING,
        )
    )
    return int(n or 0)


def normalize_company_connection_checks(db: Session, company_id: int) -> bool:
    """
    Garantiza 1 solo `checking` activo por empresa.
    LI-SAFE: libera todos los checking/queued → none.
    """
    if LI_SAFE_NO_PROFILE_PROBE:
        changed = False
        rows = db.scalars(
            select(Prospect).where(
                Prospect.company_id == int(company_id),
                Prospect.linkedin_connection_status.in_(
                    (CONN_CHECKING, CONN_CHECK_QUEUED, CONN_CHECK_FAILED)
                ),
            )
        ).all()
        for p in rows:
            if _li_safe_clear_probe_status(p):
                changed = True
        return changed
    changed = False
    rows = db.scalars(
        select(Prospect)
        .where(
            Prospect.company_id == int(company_id),
            Prospect.linkedin_connection_status == CONN_CHECKING,
        )
        .order_by(Prospect.id.desc())
    ).all()
    if len(rows) > _MAX_ACTIVE_CHECKS_PER_COMPANY:
        keep = rows[:_MAX_ACTIVE_CHECKS_PER_COMPANY]
        for p in rows[_MAX_ACTIVE_CHECKS_PER_COMPANY:]:
            p.linkedin_connection_status = CONN_CHECK_QUEUED
            changed = True
        for p in keep:
            if getattr(p, "linkedin_last_assisted_at", None) is None:
                p.linkedin_last_assisted_at = datetime.now(UTC)
                changed = True
    if _count_company_checking(db, company_id) < _MAX_ACTIVE_CHECKS_PER_COMPANY:
        if promote_next_linkedin_connection_check(db, int(company_id)) is not None:
            changed = True
    return changed


def promote_next_linkedin_connection_check(db: Session, company_id: int) -> Prospect | None:
    """Pasa el siguiente check_queued → checking (más nuevo primero)."""
    if LI_SAFE_NO_PROFILE_PROBE:
        return None
    if _count_company_checking(db, company_id) >= _MAX_ACTIVE_CHECKS_PER_COMPANY:
        return None
    nxt_rows = db.scalars(
        select(Prospect)
        .where(
            Prospect.company_id == int(company_id),
            Prospect.linkedin_connection_status == CONN_CHECK_QUEUED,
        )
        .order_by(Prospect.id.desc())
        .limit(1)
    ).all()
    nxt = nxt_rows[0] if nxt_rows else None
    if nxt is None:
        return None
    campaign = _load_campaign(db, nxt)
    nxt.linkedin_connection_status = CONN_CHECKING
    nxt.linkedin_last_assisted_at = datetime.now(UTC)
    try:
        schedule_linkedin_quality_draft(int(nxt.id))
    except Exception:
        logger.debug("prefetch linkedin draft on promote failed", exc_info=True)
    if campaign is not None:
        name = nxt.name or f"Prospecto #{nxt.id}"
        _log_activity(
            campaign,
            f"LinkedIn · verificando si {name} ya es contacto antes de conectar.",
            kind="linkedin_connection_check",
        )
    return nxt


def mark_connect_suggested(
    db: Session,
    prospect: Prospect,
    campaign: Campaign,
    *,
    log_event: bool = True,
    pending_draft: str | None = None,
) -> None:
    """Encola 'Enviar Conectar'. Guarda el DM compuesto para mostrarlo al aceptar (nunca InMail)."""
    prospect.linkedin_connection_status = CONN_INVITE_PENDING
    # Conservamos el borrador del toque para post-aceptación; no se ofrece como InMail.
    draft = (pending_draft or "").strip() or None
    if draft:
        _store_linkedin_assisted_draft(prospect, draft)
    elif not (prospect.linkedin_assisted_draft or "").strip():
        prospect.linkedin_assisted_draft = None
    prospect.linkedin_assist_session_id = None
    # NO borrar linkedin_last_assisted_at: es el reloj de verificación (evidencia de check).
    if read_assist_status(prospect) != STATUS_SENT:
        _set_assist_status(prospect, STATUS_SUGGESTED)
    if log_event:
        name = prospect.name or f"Prospecto #{prospect.id}"
        note = (
            f"LinkedIn · enviar solicitud de conexión a {name}."
            + (
                " Tras enviar Contactar, el mensaje queda listo en la cola."
                if (prospect.linkedin_assisted_draft or "").strip()
                else ""
            )
        )
        _log_activity(
            campaign,
            note,
            kind="linkedin_connect_suggested",
        )


def queue_linkedin_sequence_touch(
    db: Session,
    prospect: Prospect,
    campaign: Campaign,
    draft_body: str,
    *,
    log_event: bool = True,
) -> str:
    text_in = (draft_body or "").strip()
    if text_in and _linkedin_template_draft_not_allowed(text_in):
        from fastapi import HTTPException

        raise HTTPException(
            status_code=503,
            detail={
                "message": (
                    "LinkedIn: plantilla/banco rechazada. "
                    "Solo se encola copy de OpenAI."
                ),
                "openai_required": True,
                "channel": "linkedin",
            },
        )
    draft_body = text_in
    """
    Decide qué acción de LinkedIn encolar.

    LI-SAFE: siempre 'message' (borrador en bandeja). Sin checking/probe.

    Legacy (LI_SAFE off):
    - Conectados / inbound → Mensaje
    - invite_sent → Mensaje
    - invite_pending → Contactar
    - checking / desconocido → checking

    Devuelve: 'connect' | 'message' | 'hold' | 'skip' | 'checking'.
    """
    from app.services.linkedin_sequence_policy import (
        is_linkedin_connected,
        is_post_connect_draft,
        linkedin_connect_failed,
        mark_post_connect_draft_prepared,
        refresh_linkedin_sequence_state,
    )

    refresh_linkedin_sequence_state(prospect)

    if LI_SAFE_NO_PROFILE_PROBE:
        if linkedin_connect_failed(prospect):
            return "skip"
        _li_safe_clear_probe_status(prospect)
        # Un solo canal asistido vivo: al pasar a LI, WhatsApp sale de la bandeja.
        from app.services.prospect_sequence import _clear_assisted_live_queue

        _clear_assisted_live_queue(prospect, "whatsapp")
        mark_draft_suggested(db, prospect, campaign, draft_body, log_event=log_event)
        return "message"

    if _prospect_has_pending_linkedin_inbound(db, prospect.id):
        mark_draft_suggested(db, prospect, campaign, draft_body, log_event=log_event)
        return "message"

    if is_linkedin_connected(prospect):
        mark_draft_suggested(db, prospect, campaign, draft_body, log_event=log_event)
        return "message"

    status = read_connection_status(prospect)
    if status == CONN_INVITE_SENT and not linkedin_connect_failed(prospect):
        mark_draft_suggested(db, prospect, campaign, draft_body, log_event=log_event)
        if not is_post_connect_draft(prospect):
            mark_post_connect_draft_prepared(prospect)
        return "message"

    if linkedin_connect_failed(prospect):
        return "skip"

    if status == CONN_INVITE_PENDING:
        draft = (draft_body or "").strip()
        if draft:
            _store_linkedin_assisted_draft(prospect, draft)
        return "connect"

    if status == CONN_CHECKING:
        draft = (draft_body or "").strip()
        if draft:
            _store_linkedin_assisted_draft(prospect, draft)
        return "checking"

    if status == CONN_CHECK_QUEUED:
        draft = (draft_body or "").strip()
        if draft:
            _store_linkedin_assisted_draft(prospect, draft)
        return "checking"

    if status == CONN_CHECK_FAILED:
        # Reintentar verificación (no encolar Contactar/Mensaje a ciegas).
        mark_connection_check_pending(
            db,
            prospect,
            campaign,
            log_event=True,
            pending_draft=draft_body,
        )
        return "checking"

    # Desconocido: verificar 1º grado (badge 1er / 2º / 3er) antes de encolar.
    mark_connection_check_pending(
        db,
        prospect,
        campaign,
        log_event=log_event,
        pending_draft=draft_body,
    )
    return "checking"


def mark_connect_sent(db: Session, prospect: Prospect) -> str:
    """El SDR envió Contactar: guarda el DM y lo deja listo en Mensajes (envío humano)."""
    require_real_linkedin(prospect)
    campaign = _load_campaign(db, prospect)
    prospect.linkedin_connection_status = CONN_INVITE_SENT
    prospect.linkedin_invite_sent_at = datetime.now(UTC)
    prospect.linkedin_assist_session_id = None
    prospect.linkedin_last_assisted_at = None
    # El DM aún no se envió.
    prospect.linkedin_sdr_marked_sent_at = None

    draft = (prospect.linkedin_assisted_draft or "").strip() or None
    if draft and (
        _is_generic_linkedin_stub(draft) or _is_interim_linkedin_draft(draft, prospect)
    ):
        draft = None
        prospect.linkedin_assisted_draft = None
    if draft:
        _store_linkedin_assisted_draft(prospect, draft)
        _set_assist_status(prospect, STATUS_SUGGESTED)
        from app.services.linkedin_sequence_policy import mark_post_connect_draft_prepared

        mark_post_connect_draft_prepared(prospect)
        _sync_pending_linkedin_touch_body(db, prospect, draft)
    else:
        if read_assist_status(prospect) not in (STATUS_SUGGESTED, STATUS_SENT, STATUS_OPENED):
            _set_assist_status(prospect, STATUS_SUGGESTED)
        from app.services.linkedin_sequence_policy import mark_post_connect_draft_prepared

        mark_post_connect_draft_prepared(prospect)
        schedule_linkedin_quality_draft(int(prospect.id))

    if prospect.status in {
        ProspectStatus.imported.value,
        ProspectStatus.compatible.value,
    }:
        prospect.status = ProspectStatus.contacted.value

    name = prospect.name or f"Prospecto #{prospect.id}"
    ready = bool((prospect.linkedin_assisted_draft or "").strip())
    _log_activity(
        campaign,
        (
            f"Solicitud de conexión enviada · {name}. Mensaje listo en cola (envío cuando acepte)."
            if ready
            else f"Solicitud de conexión enviada · {name}. Preparando mensaje LinkedIn."
        ),
        kind="linkedin_connect_sent",
    )
    if ready:
        return (
            "Solicitud registrada. El mensaje quedó en la cola: envialo en LinkedIn cuando acepte."
        )
    return (
        "Solicitud registrada. Estamos preparando el mensaje; aparecerá en la cola cuando esté listo."
    )


def _has_pending_linkedin_sequence_touch(db: Session | None, prospect: Prospect) -> bool:
    try:
        from app.services.prospect_sequence import (
            TOUCH_FALLIDO,
            TOUCH_GENERADO,
            TOUCH_PENDIENTE,
            _playbook_step,
            _planned_days,
            _resolve_campaign,
            _touch_log,
        )

        campaign = None
        if db is not None:
            try:
                campaign = _resolve_campaign(db, prospect)
            except Exception:  # noqa: BLE001
                campaign = None
        log = _touch_log(prospect)
        for day in _planned_days(prospect, campaign):
            entry = log.get(str(day), {})
            status = entry.get("status")
            if status not in (TOUCH_GENERADO, TOUCH_PENDIENTE, TOUCH_FALLIDO):
                continue
            ch = str(entry.get("channel") or "").strip().lower()
            if ch == "linkedin":
                return True
            step = _playbook_step(day, campaign)
            if step is not None and step.channel == "linkedin":
                return True
    except Exception:  # noqa: BLE001
        return False
    return False


def _purge_template_linkedin_touch_log(
    db: Session,
    prospect: Prospect,
    campaign: Campaign | None,
) -> None:
    """Quita copy de banco del touch log para forzar regeneración OpenAI."""
    from app.services.prospect_sequence import (
        TOUCH_GENERADO,
        _playbook_step,
        _planned_days,
        _save_touch_log,
        _touch_log,
    )

    if campaign is None:
        return
    log = _touch_log(prospect)
    changed = False
    for day in _planned_days(prospect, campaign):
        entry = dict(log.get(str(day)) or {})
        if entry.get("status") != TOUCH_GENERADO:
            continue
        step = _playbook_step(day, campaign)
        if step is None or step.channel != "linkedin":
            continue
        body = (entry.get("message_body") or entry.get("body") or "").strip()
        if body and _linkedin_template_draft_not_allowed(body):
            entry.pop("message_body", None)
            entry.pop("body", None)
            entry["error"] = None
            log[str(day)] = entry
            changed = True
            break
    if changed:
        _save_touch_log(prospect, log)


def _sync_pending_linkedin_touch_body(
    db: Session,
    prospect: Prospect,
    body: str | None,
) -> None:
    """Actualiza el toque LinkedIn pendiente con el cuerpo generado post-verificación."""
    text = (body or "").strip() or None
    if not text:
        return
    if _linkedin_template_draft_not_allowed(text):
        logger.warning(
            "sync linkedin touch skipped template body prospect_id=%s",
            getattr(prospect, "id", None),
        )
        return
    try:
        from app.services.prospect_sequence import (
            TOUCH_GENERADO,
            _playbook_step,
            _planned_days,
            _resolve_campaign,
            _save_touch_log,
            _touch_log,
        )

        campaign = _resolve_campaign(db, prospect)
        log = _touch_log(prospect)
        changed = False
        for day in _planned_days(prospect, campaign):
            entry = dict(log.get(str(day)) or {})
            if entry.get("status") != TOUCH_GENERADO:
                continue
            step = _playbook_step(day, campaign)
            if step is None or step.channel != "linkedin":
                continue
            entry["message_body"] = text
            entry["body"] = text
            entry.pop("awaiting_connection_check", None)
            entry["error"] = None
            log[str(day)] = entry
            changed = True
            break
        if changed:
            _save_touch_log(prospect, log)
    except Exception:  # noqa: BLE001
        logger.exception(
            "sync pending linkedin touch body failed prospect_id=%s",
            getattr(prospect, "id", None),
        )


def apply_connection_status(db: Session, prospect: Prospect, status: str) -> tuple[str, str | None]:
    """
    La extensión reporta el estado de conexión (1º grado = connected).

    Orden: verificar → encolar acción → dejar mensaje listo (sin bloquear en OpenAI).
    not_connected → Contactar; connected → Mensajes.
    """
    prior = read_connection_status(prospect)
    company_id = int(prospect.company_id or 0)
    try:
        return _apply_connection_status_body(db, prospect, status)
    finally:
        # Liberó un cupo de checking → promover el siguiente de la cola lenta.
        if prior == CONN_CHECKING and company_id:
            promote_next_linkedin_connection_check(db, company_id)


def _apply_connection_status_body(
    db: Session, prospect: Prospect, status: str
) -> tuple[str, str | None]:
    status = (status or "").strip().lower()
    if status not in _CONN_REPORTABLE:
        raise ValueError("Estado de conexión inválido.")
    campaign = _load_campaign(db, prospect)
    name = prospect.name or f"Prospecto #{prospect.id}"

    if status == "not_connected":
        prior = read_connection_status(prospect)
        if prior == CONN_INVITE_SENT:
            return CONN_INVITE_SENT, None
        if prior == CONN_CONNECTED and (
            getattr(prospect, "linkedin_sdr_marked_sent_at", None)
            or read_assist_status(prospect) == STATUS_SENT
        ):
            return CONN_CONNECTED, (prospect.linkedin_assisted_draft or "").strip() or None
        # SOLO desde checking: evidencia de lectura 1/2/3. Cualquier otro estado → (re)verificar.
        if prior != CONN_CHECKING:
            mark_connection_check_pending(
                db,
                prospect,
                campaign,
                log_event=prior not in (CONN_CHECKING, CONN_CHECK_QUEUED),
                pending_draft=(prospect.linkedin_assisted_draft or "").strip() or None,
            )
            return read_connection_status(prospect), None
        existing = (prospect.linkedin_assisted_draft or "").strip() or None
        mark_connect_suggested(
            db,
            prospect,
            campaign,
            log_event=True,
            pending_draft=existing,
        )
        # Post-aceptación: compose en background; Contactar no espera research/IA.
        pending_draft = _queue_ready_linkedin_draft(db, prospect, campaign, existing=existing)
        if pending_draft:
            _store_linkedin_assisted_draft(prospect, pending_draft)
            _sync_pending_linkedin_touch_body(db, prospect, pending_draft)
        return CONN_INVITE_PENDING, None

    if status == CONN_CONNECTED:
        prior = read_connection_status(prospect)
        # connected solo con evidencia: checking, o ya en flujo post-Contactar.
        if prior not in (
            CONN_CHECKING,
            CONN_INVITE_PENDING,
            CONN_INVITE_SENT,
            CONN_CONNECTED,
            CONN_CHECK_FAILED,
        ):
            mark_connection_check_pending(
                db,
                prospect,
                campaign,
                log_event=True,
                pending_draft=(prospect.linkedin_assisted_draft or "").strip() or None,
            )
            return read_connection_status(prospect), None
        prospect.linkedin_connection_status = CONN_CONNECTED
        if prospect.linkedin_connected_at is None:
            prospect.linkedin_connected_at = datetime.now(UTC)

        # No plantar stub: research+IA en background; Mensajes aparece cuando esté listo.
        prospect.linkedin_sdr_marked_sent_at = None
        if read_assist_status(prospect) != STATUS_SENT:
            _set_assist_status(prospect, STATUS_SUGGESTED)

        existing = (prospect.linkedin_assisted_draft or "").strip() or None
        draft = _queue_ready_linkedin_draft(db, prospect, campaign, existing=existing)
        if draft:
            _store_linkedin_assisted_draft(prospect, draft)
        else:
            prospect.linkedin_assisted_draft = None
        from app.services.linkedin_sequence_policy import mark_post_connect_draft_prepared

        mark_post_connect_draft_prepared(prospect)
        if draft:
            _sync_pending_linkedin_touch_body(db, prospect, draft)
        if prior in (
            CONN_INVITE_SENT,
            CONN_INVITE_PENDING,
            CONN_CHECKING,
            CONN_CHECK_QUEUED,
            CONN_NONE,
        ):
            ready = bool((draft or "").strip())
            _log_activity(
                campaign,
                (
                    f"Conexión detectada · {name}. Mensaje listo para enviar."
                    if ready
                    else f"Conexión detectada · {name}. Preparando mensaje LinkedIn."
                ),
                kind="linkedin_connected",
            )
        return CONN_CONNECTED, (prospect.linkedin_assisted_draft or "").strip() or None

    if status == CONN_DECLINED:
        prospect.linkedin_connection_status = CONN_DECLINED
        _log_activity(
            campaign,
            f"Conexión no concretada · {name}.",
            kind="linkedin_connect_declined",
        )
        return CONN_DECLINED, None

    if status == CONN_INVITE_SENT:
        if read_connection_status(prospect) != CONN_CONNECTED:
            prospect.linkedin_connection_status = CONN_INVITE_SENT
            if prospect.linkedin_invite_sent_at is None:
                prospect.linkedin_invite_sent_at = datetime.now(UTC)
        return read_connection_status(prospect), None

    if status == CONN_CHECKING:
        if read_connection_status(prospect) not in (CONN_CONNECTED, CONN_INVITE_SENT):
            prospect.linkedin_connection_status = CONN_CHECKING
        return read_connection_status(prospect), None

    return read_connection_status(prospect), None


def _is_generic_linkedin_stub(text: str | None) -> bool:
    """Stub rápido post-conexión: no sirve como mensaje real."""
    t = (text or "").strip().lower()
    if not t:
        return True
    # Variantes del stub histórico que el usuario no quiere ver nunca más.
    if "tenés 10 minutos" in t or "tenes 10 minutos" in t:
        return True
    if "tendrías 10 minutos" in t or "tendrias 10 minutos" in t:
        # Solo si el mensaje es casi solo saludo+CTA (sin valor real).
        lines = [ln.strip() for ln in t.splitlines() if ln.strip()]
        if len(lines) <= 4 and "soy " not in t:
            return True
    lines = [ln.strip() for ln in t.splitlines() if ln.strip()]
    if len(lines) <= 3 and "llamada corta" in t and "soy " not in t:
        return True
    return False


def linkedin_openai_draft_is_ready(
    prospect: Prospect,
    *,
    touch_log_body: str | None = None,
) -> bool:
    """True solo si hay copy usable de OpenAI (no plantilla/banco/stub)."""
    draft = (prospect.linkedin_assisted_draft or "").strip()
    if draft:
        if _linkedin_template_draft_not_allowed(draft):
            return False
        if _linkedin_draft_needs_openai_compose(draft, prospect):
            return False
        return True
    body = (touch_log_body or "").strip()
    if body:
        if _linkedin_template_draft_not_allowed(body):
            return False
        if _linkedin_draft_needs_openai_compose(body, prospect):
            return False
        return True
    return False


def purge_invalid_linkedin_assisted_draft(prospect: Prospect) -> bool:
    """Borra borrador banco/plantilla. True si había algo inválido."""
    draft = (prospect.linkedin_assisted_draft or "").strip()
    if not draft:
        return False
    if _linkedin_template_draft_not_allowed(draft) or _linkedin_draft_needs_openai_compose(
        draft, prospect
    ):
        prospect.linkedin_assisted_draft = None
        prospect.linkedin_assist_session_id = None
        return True
    return False


def _linkedin_product_dict_for_guards(db: Session, campaign: Campaign | None) -> dict:
    if campaign is None:
        return {}
    try:
        if getattr(campaign, "product", None) is None and getattr(campaign, "product_id", None):
            from app.models.product import Product

            campaign.product = db.get(Product, int(campaign.product_id))
        from app.services.lead_sourcing.nexus_outreach_mvp import _product_dict

        return _product_dict(campaign)
    except Exception:
        return {"offering_kind": "product"}


def _sync_linkedin_pending_touch_body(db: Session, prospect: Prospect, body: str) -> None:
    """Alinea touch log día pendiente LinkedIn con el borrador mostrado en cola."""
    try:
        from app.services.prospect_sequence import (
            TOUCH_GENERADO,
            _playbook_step,
            _planned_days,
            _resolve_campaign,
            _save_touch_log,
            _touch_log,
        )

        campaign = _resolve_campaign(db, prospect)
        log = _touch_log(prospect)
        polished = (body or "").strip()
        if not polished:
            return
        for day in _planned_days(prospect, campaign):
            entry = dict(log.get(str(day)) or {})
            if entry.get("status") != TOUCH_GENERADO:
                continue
            step = _playbook_step(day, campaign)
            if step is None or step.channel != "linkedin":
                continue
            prev = (entry.get("message_body") or entry.get("body") or "").strip()
            if prev == polished:
                return
            entry["message_body"] = polished
            entry["body"] = polished
            log[str(day)] = entry
            _save_touch_log(prospect, log)
            return
    except Exception:
        pass


def _deliver_linkedin_body_for_queue(
    db: Session,
    prospect: Prospect,
    campaign: Campaign | None,
    body: str,
    *,
    prior_touches: list | None = None,
) -> str:
    from app.services.linkedin_copy_quality import apply_linkedin_openai_delivery_guards

    raw = (body or "").strip()
    if not raw or _linkedin_template_draft_not_allowed(raw):
        return ""
    from app.services.sequence_cta_guard import (
        enforce_one_meeting_cta_per_message,
        polish_linkedin_assisted_queue_draft,
        scheduling_agenda_cta_satisfied,
        strip_extraneous_outbound_meeting_ctas,
    )

    if _prospect_has_pending_linkedin_inbound(
        db, prospect.id
    ) or scheduling_agenda_cta_satisfied(raw):
        from app.services.linkedin_reply_compose import strip_linkedin_chat_signoff

        return polish_linkedin_assisted_queue_draft(
            enforce_one_meeting_cta_per_message(
                strip_extraneous_outbound_meeting_ctas(
                    strip_linkedin_chat_signoff(raw),
                    prospect=prospect,
                )
            ),
            prospect=prospect,
        )
    product = _linkedin_product_dict_for_guards(db, campaign)
    delivered = apply_linkedin_openai_delivery_guards(
        raw,
        product=product,
        prior_touches=prior_touches or [],
    )
    if delivered and delivered != raw:
        _sync_linkedin_pending_touch_body(db, prospect, delivered)
    return delivered


def _prospect_linkedin_draft_dirty(
    prospect: Prospect,
    *,
    before_draft: str,
    before_touch_log: str | None,
) -> bool:
    after_draft = (prospect.linkedin_assisted_draft or "").strip()
    if after_draft != (before_draft or "").strip():
        return True
    if (prospect.sequence_touch_log or None) != before_touch_log:
        return True
    return False


def reconcile_linkedin_assisted_draft(
    db: Session,
    prospect: Prospect,
    campaign: Campaign | None = None,
    *,
    preferred_body: str | None = None,
) -> str:
    """
    assisted_draft alineado al touch log / execute: nunca plantilla/banco en cola.
    Devuelve el texto usable (puede quedar vacío).
    """
    product = _linkedin_product_dict_for_guards(db, campaign)

    from app.services.sequence_cta_guard import scheduling_agenda_cta_satisfied

    cur = (preferred_body or prospect.linkedin_assisted_draft or "").strip()
    if cur and not _linkedin_template_draft_not_allowed(cur):
        if _prospect_has_pending_linkedin_inbound(
            db, prospect.id
        ) or scheduling_agenda_cta_satisfied(cur):
            return _store_linkedin_assisted_draft(
                prospect,
                cur,
                product=product,
                inbound_reply=True,
            )

    preferred = (preferred_body or "").strip()
    if preferred and not _linkedin_template_draft_not_allowed(preferred):
        delivered = _deliver_linkedin_body_for_queue(db, prospect, campaign, preferred)
        if delivered:
            return _store_linkedin_assisted_draft(
                prospect,
                delivered,
                product=product,
                inbound_reply=_prospect_has_pending_linkedin_inbound(db, prospect.id),
            )
        return ""

    current = (prospect.linkedin_assisted_draft or "").strip()
    if current and not _linkedin_template_draft_not_allowed(current):
        delivered = _deliver_linkedin_body_for_queue(db, prospect, campaign, current)
        if delivered:
            if delivered != current:
                return _store_linkedin_assisted_draft(
                    prospect,
                    delivered,
                    product=product,
                    inbound_reply=_prospect_has_pending_linkedin_inbound(db, prospect.id),
                )
            if linkedin_openai_draft_is_ready(prospect):
                polished = polish_linkedin_assisted_queue_draft(current, prospect=prospect)
                if polished != current:
                    return _store_linkedin_assisted_draft(
                        prospect,
                        polished,
                        product=product,
                        inbound_reply=True,
                    )
                return polished
        elif linkedin_openai_draft_is_ready(prospect):
            return current

    if current:
        prospect.linkedin_assisted_draft = None
        prospect.linkedin_assist_session_id = None

    recovered = _linkedin_usable_body_from_touch_log(db, prospect)
    if recovered:
        delivered = _deliver_linkedin_body_for_queue(db, prospect, campaign, recovered)
        if delivered:
            from app.services.product_offering import sponsorship_outbound_copy_needs_retry

            if sponsorship_outbound_copy_needs_retry(delivered, product) and campaign is not None:
                try:
                    regen = _compose_linkedin_sequence_draft_via_sequence(
                        db,
                        prospect=prospect,
                        campaign=campaign,
                    )
                except Exception:
                    regen = ""
                regen = (regen or "").strip()
                if regen and not _linkedin_template_draft_not_allowed(regen):
                    regen = _deliver_linkedin_body_for_queue(
                        db, prospect, campaign, regen
                    )
                    if regen:
                        return _store_linkedin_assisted_draft(
                            prospect,
                            regen,
                            product=product,
                        )
            stored = _store_linkedin_assisted_draft(
                prospect,
                delivered,
                product=product,
            )
            return stored or ""

    return ""


def linkedin_draft_display_text(db: Session, prospect: Prospect) -> str | None:
    """Texto seguro para API/UI: plantilla → touch log IA o None."""
    campaign = None
    try:
        campaign = _load_campaign(db, prospect)
    except ValueError:
        pass
    draft = (prospect.linkedin_assisted_draft or "").strip()
    if draft and not _linkedin_template_draft_not_allowed(draft):
        delivered = _deliver_linkedin_body_for_queue(db, prospect, campaign, draft)
        return delivered or draft
    recovered = _linkedin_usable_body_from_touch_log(db, prospect)
    if recovered:
        delivered = _deliver_linkedin_body_for_queue(db, prospect, campaign, recovered)
        return delivered or recovered
    return None


def _linkedin_template_draft_not_allowed(text: str | None) -> bool:
    """Plantilla / piso CRM / banco — prohibido en cola LinkedIn (solo IA)."""
    t = (text or "").strip()
    if not t:
        return False
    if _is_crm_instant_floor_draft(t):
        return True
    if _is_stale_linkedin_crm_floor(t):
        return True
    low = t.lower()
    if "la propuesta con" in low:
        return True
    if "vi tu lugar como" in low:
        return True
    if "te escribo por tu rol" in low:
        return True
    if "para un rol como el tuyo" in low:
        return True
    if re.search(r"hola\s+\w+,?\s*¿cómo\s+va\b", low):
        return True
    if re.search(r"hola\s+\w+,?\s*¿c[oó]mo\s+est[aá]s\b", low):
        return True
    if "sabemos que el desafío" in low or "sabemos que el desafio" in low:
        return True
    return False


def _linkedin_draft_needs_openai_compose(
    draft: str | None,
    prospect: Prospect | None = None,
) -> bool:
    from app.services.prospect_sequence import _is_placeholder_message

    text = (draft or "").strip()
    if not text or _is_placeholder_message(text) or _is_generic_linkedin_stub(text):
        return True
    from app.services import openai_service

    if _linkedin_template_draft_not_allowed(text):
        return True
    from app.services import openai_service

    if not openai_service.openai_configured():
        return True
    if prospect is not None and _is_crm_instant_floor_draft(text):
        return True
    return False


def _is_crm_instant_floor_draft(text: str | None) -> bool:
    """Piso `_crm_only_linkedin_draft`: no es copy IA libre (reemplazar por playbook OpenAI)."""
    t = (text or "").strip().lower()
    if not t:
        return False
    if "la propuesta con" in t:
        return True
    if "vi tu lugar como" in t:
        return True
    # NO marcar saludo «¿cómo andás?» como piso CRM: la IA lo usa mucho y el poll
    # de cola lo regeneraba en loop (fuga OpenAI).
    return False


def _is_stale_linkedin_crm_floor(text: str | None) -> bool:
    """Detecta el piso CRM viejo: ficha pegada, sin cómo estás / rol / empresa del prospecto."""
    if not isinstance(text, str):
        return False
    t = text.strip().lower()
    if not t:
        return False
    if "lo hacemos mediante" in t:
        return True
    if "esto les permite reducir el trabajo manual de prospección" in t:
        return True
    if "plataforma multicanal de outreach" in t:
        return True
    if "con entrenada" in t or "una entrenada" in t:
        return True
    if "te escribo por tu rol" in t:
        return True
    if "me pareció oportuno" in t or "me parecio oportuno" in t:
        return True
    if re.search(r"te contacto desde .+\.\s*soy ", t):
        return True
    if any(
        bad in t
        for bad in (
            "sin ir directo al pitch",
            "sin ir directo",
            "no te vengo a vender",
            "antes de proponerte nada",
            "no te escribo solo",
            "sin forzar un encaje",
            "conocer un poco el contexto",
            "conocer un poco tu contexto",
        )
    ):
        return True
    # Primer contacto estilo "Soy X" + pitch Nexus, pero sin ancla del prospecto.
    # NO exigir «cómo estás/va»: la IA suele ir Hola → Soy → Vi que sos… → valor.
    # Exigir el saludo informal marcaba copy OpenAI bueno como piso CRM y dejaba
    # la cola en «Generando mensaje…» eterno (prepare → None → draft vacío).
    if "soy " in t and ("te escribo porque" in t or "con nexus" in t):
        has_anchor = any(
            x in t
            for x in (
                "te escribo por tu rol",
                "te escribo por tu trabajo",
                "por tu rol como",
            )
        )
        from app.services.outreach_human_anchor import has_outreach_human_anchor

        has_anchor = has_anchor or has_outreach_human_anchor(t)
        if not has_anchor:
            return True
    if len(t) > 520:
        return True
    return False


def _draft_mentions_unverified_company(text: str | None, prospect: Prospect | None) -> bool:
    """Borrador cita empresa CRM/Prospeo que no pasó verificación de empleo actual."""
    if prospect is None:
        return False
    from app.services.outreach_display_names import (
        prospect_company_display,
        prospect_company_for_outreach,
    )

    raw = prospect_company_display(getattr(prospect, "company_name", None))
    if not raw:
        return False
    verified = prospect_company_for_outreach(
        company_name=prospect.company_name,
        email=getattr(prospect, "email", None),
        website=getattr(prospect, "company_website", None),
        source_provider=getattr(prospect, "source_provider", None),
    )
    if verified:
        return False
    return raw.lower() in (text or "").lower()


def _is_interim_linkedin_draft(
    text: str | None, prospect: Prospect | None = None
) -> bool:
    """Borrador no listo para Enviar: vacío, placeholder, stub o piso CRM obsoleto."""
    from app.services.prospect_sequence import _is_placeholder_message

    if not (text or "").strip():
        return True
    if _is_placeholder_message(text):
        return True
    if _is_generic_linkedin_stub(text):
        return True
    if _is_crm_instant_floor_draft(text):
        return True
    if _is_stale_linkedin_crm_floor(text):
        return True
    if _draft_mentions_unverified_company(text, prospect):
        return True
    if prospect is not None:
        from app.services.linkedin_copy_quality import linkedin_copy_is_repetitive
        from app.services.outreach_display_names import prospect_company_display

        company = prospect_company_display(getattr(prospect, "company_name", None))
        if linkedin_copy_is_repetitive(text, company=company or ""):
            return True
    if _linkedin_template_draft_not_allowed(text):
        return True
    return False


def _queue_ready_linkedin_draft(
    db: Session,
    prospect: Prospect,
    campaign: Campaign,
    *,
    existing: str | None,
) -> str:
    """
    Borrador para la cola YA.
    - Si hay draft usable (aunque interim/stale) → conservarlo.
    - Si no → piso CRM inmediato (Contactar/Mensajes visibles).
    Nunca dispara OpenAI desde el poll de cola (gasto fantasma).
    """
    from app.services.prospect_sequence import _is_placeholder_message

    text = (existing if existing is not None else (prospect.linkedin_assisted_draft or "")).strip()
    # Solo vaciar stubs/placeholders. NO borrar drafts "stale/interim": eso regeneraba
    # OpenAI en cada poll de la cola LinkedIn (~$0.02–0.03/min con el front abiertos).
    if text and (_is_placeholder_message(text) or _is_generic_linkedin_stub(text)):
        prospect.linkedin_assisted_draft = None
        text = ""

    if text and _linkedin_template_draft_not_allowed(text):
        prospect.linkedin_assisted_draft = None
        text = _linkedin_usable_body_from_touch_log(db, prospect) or ""

    if (
        text
        and not _is_interim_linkedin_draft(text, prospect)
        and not _is_placeholder_message(text)
        and not _linkedin_template_draft_not_allowed(text)
    ):
        _set_assist_status(prospect, STATUS_SUGGESTED)
        return text

    # Poll de cola: NUNCA OpenAI. Devolver lo usable / touch-log / vacío.
    # ensure_linkedin_draft solo en acciones explícitas (compose / día 1 / reply).
    if text:
        return text
    return ""


def _seeded_pick(variants: tuple[str, ...] | list[str], seed: str) -> str:
    """Elige variante estable por seed (inicio / desarrollo / cierre distintos)."""
    if not variants:
        return ""
    digest = 0
    for ch_i in (seed or "0").encode("utf-8"):
        digest = (digest * 31 + ch_i) & 0xFFFFFFFF
    return variants[digest % len(variants)]


def _meeting_cta_variants(prospect: Prospect, *, campaign_id: int | None = None) -> str:
    """CTA siempre orientado a agendar llamada; vos/tu, no plural genérico."""
    variants = (
        "¿Te parece bien si coordinamos una videollamada breve para ver si aplica?",
        "¿Te queda bien una llamada corta esta semana para ver si aplica?",
        "¿Coordinamos una videollamada breve para ver si encaja para vos?",
        "¿Podemos coordinar una llamada corta para ver si te suma?",
        "¿Tendrás 10–15 minutos esta semana para ver si les sirve?",
        "Si te parece, ¿agendamos una charla corta y lo vemos juntos?",
        "¿Te calza una llamada breve para chequear si encaja?",
        "¿Podemos vernos un ratito en una videollamada corta?",
    )
    pid = int(getattr(prospect, "id", 0) or 0)
    cid = int(campaign_id or 0)
    return _seeded_pick(variants, f"{pid}|{cid}|cta")


def _crm_only_linkedin_draft(prospect: Prospect, campaign: Campaign) -> str:
    """Eliminado: outbound LinkedIn solo OpenAI (sin piso CRM/plantilla)."""
    del prospect, campaign
    return ""


def _simple_linkedin_outreach_draft(prospect: Prospect, campaign: Campaign | None = None) -> str:
    """Eliminado: solo OpenAI genera copy LinkedIn."""
    del prospect, campaign
    return ""


_draft_compose_cooldown: dict[int, float] = {}
# Corto: el front ahora dispara prepare; el background es respaldo.
_DRAFT_COMPOSE_COOLDOWN_SEC = 45.0


def schedule_linkedin_quality_draft(prospect_id: int) -> None:
    """Research + compose OpenAI en hilo daemon (no bloquea el poll HTTP).

    Se puede llamar en cada poll: inflight + cooldown evitan la fuga de créditos.
    Opt-out duro: NEXUS_LI_BACKGROUND_DRAFT=0.
    """
    import os
    import time

    raw = (os.getenv("NEXUS_LI_BACKGROUND_DRAFT") or "1").strip().lower()
    if raw in ("0", "false", "no", "off"):
        return
    pid = int(prospect_id)
    now = time.monotonic()
    with _draft_compose_lock:
        if pid in _draft_compose_inflight:
            return
        last = float(_draft_compose_cooldown.get(pid) or 0.0)
        if now - last < _DRAFT_COMPOSE_COOLDOWN_SEC:
            return
        _draft_compose_cooldown[pid] = now
        _draft_compose_inflight.add(pid)

    def _run() -> None:
        from app.database.session import SessionLocal
        from app.models.product import Product

        db = SessionLocal()
        try:
            p = db.get(Prospect, pid)
            if p is None:
                return
            if getattr(p, "linkedin_sdr_marked_sent_at", None):
                return
            if read_assist_status(p) == STATUS_SENT:
                return
            existing = (p.linkedin_assisted_draft or "").strip()
            if existing and _linkedin_queue_draft_should_not_recompose(p, draft=existing):
                return
            if not p.campaign_id:
                return
            try:
                camp = _load_campaign(db, p)
            except ValueError:
                return
            if camp.product_id and getattr(camp, "product", None) is None:
                camp.product = db.get(Product, int(camp.product_id))
            ensure_linkedin_draft(db, p, camp)
            db.commit()
        except Exception:
            logger.exception("linkedin quality draft failed prospect_id=%s", pid)
            try:
                db.rollback()
            except Exception:
                pass
        finally:
            try:
                db.close()
            except Exception:
                pass
            with _draft_compose_lock:
                _draft_compose_inflight.discard(pid)

    threading.Thread(target=_run, daemon=True, name=f"li-draft-{pid}").start()


def linkedin_reply_fallback_draft(
    prospect: Prospect,
    campaign: Campaign,
    *,
    inbound_text: str,
) -> str:
    """Compat: delegado al compositor contextual."""
    from app.services.linkedin_reply_compose import linkedin_reply_fallback_draft as _fallback

    return _fallback(prospect, campaign, inbound_text=inbound_text)


def _compose_linkedin_sequence_draft_via_sequence(
    db: Session,
    *,
    prospect: Prospect,
    campaign: Campaign,
) -> str:
    """Mismo pipeline que execute_sequence_touch (research + generate_sdr_playbook_touch)."""
    from app.models.product import Product
    from app.services.prospect_sequence import (
        _generate_real_touch_content,
        _planned_days,
        _playbook_step,
        _prior_sent_touches,
        _touch_log,
        TOUCH_GENERADO,
    )

    if getattr(campaign, "product", None) is None and campaign.product_id:
        campaign.product = db.get(Product, int(campaign.product_id))
    product = getattr(campaign, "product", None)
    day = 1
    for planned in _planned_days(prospect, campaign):
        step = _playbook_step(planned, campaign)
        if step is None or step.channel != "linkedin":
            continue
        entry = _touch_log(prospect).get(str(planned), {})
        if entry.get("status") == TOUCH_GENERADO or planned == 1:
            day = int(planned)
            break
    try:
        content = _generate_real_touch_content(
            db,
            prospect=prospect,
            campaign=campaign,
            product=product,
            day=day,
            prior=_prior_sent_touches(prospect, day, campaign),
        )
    except Exception:
        logger.exception(
            "linkedin sequence draft via generate_real_touch failed prospect_id=%s",
            getattr(prospect, "id", None),
        )
        return ""
    return (content.get("body") or content.get("message_body") or "").strip()


def ensure_linkedin_draft(db: Session, prospect: Prospect, campaign: Campaign) -> str:
    pending_inbound_reply = _prospect_has_pending_linkedin_inbound(db, prospect.id)
    if not pending_inbound_reply:
        ready = reconcile_linkedin_assisted_draft(db, prospect, campaign)
        if ready and linkedin_openai_draft_is_ready(prospect):
            return ready
    else:
        existing_reply_draft = (prospect.linkedin_assisted_draft or "").strip()
        if existing_reply_draft and _linkedin_queue_draft_should_not_recompose(
            prospect, draft=existing_reply_draft
        ):
            return _store_linkedin_assisted_draft(
                prospect,
                existing_reply_draft,
                product=_linkedin_product_dict_for_guards(db, campaign),
                inbound_reply=True,
            )
        # Respondieron: nunca reutilizar touch log / borrador outbound previo.
        prospect.linkedin_assisted_draft = None
        prospect.linkedin_assist_session_id = None

    draft = ""
    from app.services.prospect_sequence import _is_placeholder_message
    history = _conversation_for_prospect(db, prospect.id)
    last_inbound = next(
        (m for m in reversed(history) if m.direction == "inbound" and m.channel == "linkedin"),
        None,
    )
    is_reply = last_inbound is not None or pending_inbound_reply
    last_text = _plain_linkedin_inbound_message(last_inbound.message if last_inbound else "")
    if is_reply and not last_text.strip():
        last_text = _latest_linkedin_inbound_body(db, prospect.id)
    blob = campaign_education_blob(db, campaign, channel="linkedin")
    first_touch = False
    inbound_reply_mode = bool(is_reply and last_text.strip())
    if inbound_reply_mode:
        from app.services.linkedin_reply_compose import compose_linkedin_inbound_reply
        from app.services.commercial_conversation_state import (
            inbound_requires_orchestrator,
            sync_commercial_facts,
        )
        from app.services.inbound_turn_orchestrator import resolve_inbound_scheduling_reply
        from app.services import conversation_intelligence as ci

        tz = (getattr(campaign, "timezone", None) or "America/Argentina/Buenos_Aires").strip()
        sync_commercial_facts(prospect, last_text, timezone=tz)

        prior = (prospect.interest_level or "low").strip() or "low"
        try:
            sig = ci.build_signals_from_keywords(
                ci.normalize_inbound_text_for_classification(last_text),
                prior,
            )
        except Exception:
            sig = None
        response_class = "otro"
        reply_objective = "seguimiento"
        if sig is not None:
            response_class, _ = ci.classify_commercial_response(last_text, sig)
            reply_objective = ci.resolve_reply_objective(
                text=last_text,
                sig=sig,
                response_class=response_class,
            )

        scheduling_turn = inbound_requires_orchestrator(prospect, last_text)
        if scheduling_turn:
            decision = resolve_inbound_scheduling_reply(
                db,
                campaign=campaign,
                prospect=prospect,
                inbound_text=last_text,
                reply_objective=reply_objective,
                sig=sig,
                suggested_reply="",
                testing=False,
                channel="linkedin",
            )
            if decision.action != "skip_autoresponder" and (decision.reply_body or "").strip():
                draft = decision.reply_body.strip()
            elif (
                decision.action == "skip_autoresponder"
                and getattr(decision, "skip_reason", None) == "waiting_for_email"
            ):
                from app.services import meeting_scheduling_extras as _sched_extras
                from app.services.commercial_conversation_state import _commercial

                waiting = _sched_extras.pending_slot(
                    prospect
                ) or _sched_extras.reserved_slot_for_email_booking(prospect)
                slot_at = (waiting or {}).get("at")
                if slot_at is not None:
                    tz = (
                        getattr(campaign, "timezone", None)
                        or "America/Argentina/Buenos_Aires"
                    ).strip()
                    known = (getattr(prospect, "email", None) or "").strip() or None
                    already = _commercial(prospect).get("status") == "collecting_email"
                    draft = _sched_extras.build_ask_email_reply(
                        prospect_name=prospect.name,
                        slot=slot_at,
                        timezone=tz,
                        known_email=known,
                        already_asked=already,
                    )
                else:
                    draft = compose_linkedin_inbound_reply(
                        db,
                        prospect=prospect,
                        campaign=campaign,
                        inbound_text=last_text,
                        history=history,
                    )
            else:
                draft = compose_linkedin_inbound_reply(
                    db,
                    prospect=prospect,
                    campaign=campaign,
                    inbound_text=last_text,
                    history=history,
                )
        else:
            draft = compose_linkedin_inbound_reply(
                db,
                prospect=prospect,
                campaign=campaign,
                inbound_text=last_text,
                history=history,
            )
            decision = resolve_inbound_scheduling_reply(
                db,
                campaign=campaign,
                prospect=prospect,
                inbound_text=last_text,
                reply_objective=reply_objective,
                sig=sig,
                suggested_reply=draft or "",
                testing=False,
                channel="linkedin",
            )
            if (
                decision.action not in ("skip_autoresponder", "normal_reply")
                and (decision.reply_body or "").strip()
            ):
                draft = decision.reply_body.strip()
        if decision.action == "normal_reply":
            from app.services.defer_timing import defer_ack_if_postergado

            draft = defer_ack_if_postergado(prospect, last_text) or draft
    else:
        prior = prior_touches_from_history(history)
        first_touch = not prior
        from app.services import openai_service as oai_cfg

        if oai_cfg.openai_configured():
            # OpenAI primero: no pasar por playbook/banco (evita flash plantilla → cola).
            from app.services.lead_sourcing.sdr_playbook_outreach import (
                _try_openai_first_touch,
                _try_openai_follow_up,
            )
            from app.services.sdr_outreach_compose import (
                campaign_dict_for_sdr,
                prospect_dict_for_sdr,
                _product_dict,
            )

            product_copy = _product_dict(campaign) or {}
            prospect_d = prospect_dict_for_sdr(prospect)
            campaign_d = campaign_dict_for_sdr(db, campaign)
            if first_touch:
                openai_hit = _try_openai_first_touch(
                    channel="linkedin",
                    prospect=prospect_d,
                    campaign=campaign_d,
                    product=product_copy,
                    education=blob,
                    step_day=1,
                    step_objective="linkedin",
                    prior_touches=prior,
                    tone=campaign.tone or "",
                )
            else:
                openai_hit = _try_openai_follow_up(
                    channel="linkedin",
                    prospect=prospect_d,
                    campaign=campaign_d,
                    product=product_copy,
                    education=blob,
                    step_day=1,
                    step_objective="linkedin follow-up",
                    prior_touches=prior,
                    tone=campaign.tone or "",
                )
            draft = (openai_hit[1] or "").strip() if openai_hit is not None else ""
            if not draft and first_touch and not is_reply:
                draft = _compose_linkedin_sequence_draft_via_sequence(
                    db,
                    prospect=prospect,
                    campaign=campaign,
                )
        else:
            draft = ""
    draft = (draft or "").strip()
    from app.services import openai_service as oai_cfg

    def _fallback_ia_from_touch_log() -> str:
        recovered = _linkedin_usable_body_from_touch_log(db, prospect)
        if recovered:
            logger.info(
                "linkedin draft recovered from touch log prospect_id=%s",
                getattr(prospect, "id", None),
            )
        return recovered

    if inbound_reply_mode:
        from app.services.linkedin_reply_compose import (
            compose_linkedin_inbound_reply,
            linkedin_inbound_draft_looks_like_outbound_followup,
            strip_linkedin_chat_signoff,
        )

        draft = strip_linkedin_chat_signoff(draft)
        if (
            not draft
            or _is_placeholder_message(draft)
            or _is_generic_linkedin_stub(draft)
            or linkedin_inbound_draft_looks_like_outbound_followup(draft)
        ):
            logger.warning(
                "linkedin inbound draft invalid or follow-up-ish prospect_id=%s — recomposing",
                getattr(prospect, "id", None),
            )
            draft = compose_linkedin_inbound_reply(
                db,
                prospect=prospect,
                campaign=campaign,
                inbound_text=last_text,
                history=history,
            )
        first_touch = False
    else:
        from app.services.outbound_channel_contract import finalize_outbound_channel_body

        draft = finalize_outbound_channel_body("linkedin", draft)
        if (
            not draft
            or _is_placeholder_message(draft)
            or _is_generic_linkedin_stub(draft)
        ):
            logger.warning(
                "linkedin draft empty after OpenAI prospect_id=%s — no CRM/banco",
                getattr(prospect, "id", None),
            )
            draft = _fallback_ia_from_touch_log() or ""
        elif oai_cfg.openai_configured() and _linkedin_template_draft_not_allowed(draft):
            logger.warning(
                "linkedin draft still template after compose prospect_id=%s",
                getattr(prospect, "id", None),
            )
            draft = _fallback_ia_from_touch_log() or ""
    mark_draft_suggested(
        db,
        prospect,
        campaign,
        draft,
        log_event=True,
        first_touch=first_touch,
        inbound_reply=inbound_reply_mode,
    )
    return (prospect.linkedin_assisted_draft or "").strip()


def prepare_linkedin_reply_after_inbound(
    db: Session,
    prospect: Prospect,
    campaign: Campaign,
) -> str | None:
    """Tras inbound LinkedIn: limpia borrador viejo y genera réplica para la cola SDR."""
    if not is_real_linkedin_profile_url(prospect.linkedin_url):
        return None
    prospect.linkedin_assisted_draft = None
    prospect.linkedin_assist_session_id = None
    prospect.linkedin_last_assisted_at = None
    prospect.linkedin_sdr_marked_sent_at = None
    # Obligatorio: mark-sent deja status=sent y is_queue_eligible lo oculta.
    _set_assist_status(prospect, STATUS_SUGGESTED)
    return ensure_linkedin_draft(db, prospect, campaign)


def regenerate_linkedin_reply_draft(
    db: Session,
    prospect: Prospect,
    campaign: Campaign,
) -> str | None:
    """Fuerza nueva réplica LinkedIn (p. ej. tras configurar OpenAI)."""
    if not _prospect_has_pending_linkedin_inbound(db, prospect.id):
        raise ValueError("No hay respuesta LinkedIn pendiente de contestar.")
    return prepare_linkedin_reply_after_inbound(db, prospect, campaign)


def _prospect_has_pending_linkedin_inbound(db: Session, prospect_id: int) -> bool:
    last_out = db.scalar(
        select(OutreachMessage.created_at)
        .where(
            OutreachMessage.prospect_id == prospect_id,
            OutreachMessage.channel == "linkedin",
            OutreachMessage.direction == "outbound",
        )
        .order_by(OutreachMessage.created_at.desc(), OutreachMessage.id.desc())
        .limit(1)
    )
    last_in = db.scalar(
        select(OutreachMessage.created_at)
        .where(
            OutreachMessage.prospect_id == prospect_id,
            OutreachMessage.channel == "linkedin",
            OutreachMessage.direction == "inbound",
        )
        .order_by(OutreachMessage.created_at.desc(), OutreachMessage.id.desc())
        .limit(1)
    )
    if last_in is None:
        return False
    if last_out is None:
        return True
    return last_in >= last_out


def begin_assist_session(
    db: Session,
    prospect: Prospect,
    campaign: Campaign,
) -> tuple[str, str]:
    """
    Inicia sesión asistida. Retorna (draft, session_id).
    NO marca enviado — solo prepara + abre + copia (logs separados).
    """
    from app.services.linkedin_message_bubbles import linkedin_full_clipboard_text

    require_real_linkedin(prospect)
    had_draft = bool((prospect.linkedin_assisted_draft or "").strip())
    from app.services import openai_service

    draft = reconcile_linkedin_assisted_draft(db, prospect, campaign)
    if not draft:
        draft = ensure_linkedin_draft(db, prospect, campaign)
    # Siempre devolver el mensaje completo (legacy con ⏵ también se junta).
    draft = linkedin_full_clipboard_text(draft)
    name = prospect.name or f"Prospecto #{prospect.id}"
    now = datetime.now(UTC)

    if not had_draft or read_assist_status(prospect) == STATUS_SUGGESTED:
        _set_assist_status(prospect, STATUS_PREPARED)
        _log_activity(
            campaign,
            f"Mensaje preparado para LinkedIn · {name}.",
            kind="linkedin_prepared",
        )

    session_id = str(uuid.uuid4())
    prospect.linkedin_assist_session_id = session_id
    prospect.linkedin_last_assisted_at = now
    _set_assist_status(prospect, STATUS_OPENED)

    _log_activity(
        campaign,
        f"LinkedIn abierto · {name} (esperando envío manual del SDR).",
        kind="linkedin_opened",
    )
    _log_activity(
        campaign,
        f"Mensaje copiado al portapapeles · {name}.",
        kind="linkedin_copy",
    )
    return draft, session_id


def abandon_assist_session(db: Session, prospect: Prospect, campaign: Campaign) -> str:
    name = prospect.name or f"Prospecto #{prospect.id}"
    if (prospect.linkedin_assisted_draft or "").strip():
        _set_assist_status(prospect, STATUS_SUGGESTED)
    prospect.linkedin_assist_session_id = None
    prospect.linkedin_last_assisted_at = None
    _log_activity(
        campaign,
        f"LinkedIn sin confirmar envío · {name} (sigue en cola).",
        kind="linkedin_pending",
    )
    return STATUS_SUGGESTED


def confirm_linkedin_sent(db: Session, prospect: Prospect) -> str:
    locked = db.scalars(
        select(Prospect).where(Prospect.id == prospect.id).with_for_update()
    ).one_or_none()
    if locked is None:
        raise ValueError("Prospecto no encontrado.")
    prospect = locked

    require_real_linkedin(prospect)
    campaign = _load_campaign(db, prospect)
    draft = (prospect.linkedin_assisted_draft or "").strip()
    if not draft:
        if getattr(prospect, "linkedin_sdr_marked_sent_at", None):
            raise ValueError("El envío LinkedIn ya fue confirmado.")
        raise ValueError("No hay borrador LinkedIn pendiente para este prospecto.")

    # Reclamar borrador en DB: una sola confirmación gana (SQLite + Postgres).
    claimed = db.execute(
        update(Prospect)
        .where(
            Prospect.id == prospect.id,
            func.trim(func.coalesce(Prospect.linkedin_assisted_draft, "")) == draft,
        )
        .values(linkedin_assisted_draft=None)
    )
    if claimed.rowcount != 1:
        db.refresh(prospect)
        if getattr(prospect, "linkedin_sdr_marked_sent_at", None):
            raise ValueError("El envío LinkedIn ya fue confirmado.")
        raise ValueError("No hay borrador LinkedIn pendiente para este prospecto.")
    prospect.linkedin_assisted_draft = None

    name = prospect.name or f"Prospecto #{prospect.id}"
    body = f"[LinkedIn · enviado por SDR]\n{draft}"
    sent_at = datetime.now(UTC)
    inbound_reply_send = _prospect_has_pending_linkedin_inbound(db, prospect.id)

    followup_engine.record_ai_outbound(
        db,
        prospect,
        campaign_calendar_link=campaign.calendar_link or "",
        outbound_text=draft,
        closes_inbound_review=followup_engine.should_close_inbound_review_on_outbound(prospect),
    )

    if prospect.status in {
        ProspectStatus.imported.value,
        ProspectStatus.compatible.value,
    }:
        prospect.status = ProspectStatus.contacted.value

    from app.services.linkedin_sequence_policy import (
        clear_post_connect_draft_meta,
        reset_sequence_clock_after_post_connect_dm,
    )

    # Si pudieron mandar el DM, ya son (o actúan como) contacto.
    prospect.linkedin_connection_status = CONN_CONNECTED
    if prospect.linkedin_connected_at is None:
        prospect.linkedin_connected_at = sent_at

    prospect.linkedin_sdr_marked_sent_at = sent_at
    prospect.linkedin_last_assisted_at = None
    prospect.linkedin_assist_session_id = None
    prospect.linkedin_reply_available_at = None
    _set_assist_status(prospect, STATUS_SENT)

    clear_post_connect_draft_meta(prospect)

    # Réplica inbound: no reanclar reloj. Solo el DM que cierra un toque GENERADO lo mueve.
    if not inbound_reply_send:
        from app.services.prospect_sequence import complete_pending_linkedin_sequence_touch

        touched_day = complete_pending_linkedin_sequence_touch(
            db, prospect=prospect, sent_at=sent_at
        )
        if touched_day is not None:
            reset_sequence_clock_after_post_connect_dm(prospect, sent_at)
    db.add(
        OutreachMessage(
            prospect_id=prospect.id,
            campaign_id=campaign.id,
            sender_type="user",
            message=body,
            channel="linkedin",
            direction="outbound",
            created_at=sent_at,
        )
    )

    day = _day_index_one_based(prospect.sequence_started_at)
    _update_group_for_prospect(
        prospect,
        day,
        _has_pending_followup(db, prospect.id),
    )

    _log_activity(
        campaign,
        f"Mensaje confirmado enviado en LinkedIn · {name}.",
        kind="linkedin_sent",
    )

    return "Envío confirmado en LinkedIn."


def is_queue_eligible(prospect: Prospect, db: Session | None = None) -> bool:
    if not is_real_linkedin_profile_url(prospect.linkedin_url):
        return False
    try:
        from app.services.prospect_opt_out import is_suppressed

        if is_suppressed(prospect):
            return False
    except Exception:  # noqa: BLE001
        pass
    if getattr(prospect, "linkedin_sdr_marked_sent_at", None):
        return False
    if read_assist_status(prospect) == STATUS_SENT:
        return False

    # Conversación activa: se queda en LinkedIn (Responder / paused).
    try:
        from app.services.prospect_sequence import _sequence_held_for_conversation

        held = _sequence_held_for_conversation(prospect)
    except Exception:  # noqa: BLE001
        held = bool(getattr(prospect, "sequence_paused", False))

    conn = read_connection_status(prospect)
    # Flujo de conexión / post-Contactar: visible aunque el día de secuencia no sea LinkedIn.
    if conn in (CONN_CHECKING, CONN_CHECK_QUEUED, CONN_CHECK_FAILED, CONN_INVITE_PENDING):
        return True
    if conn in (CONN_CONNECTED, CONN_INVITE_SENT):
        return reply_visible_in_queue(prospect)

    campaign = None
    if db is not None:
        try:
            from app.services.prospect_sequence import _resolve_campaign

            campaign = _resolve_campaign(db, prospect)
        except Exception:  # noqa: BLE001
            campaign = None

    if campaign is not None:
        try:
            from app.services.campaign_sequence_channels import campaign_requires_linkedin

            if not campaign_requires_linkedin(campaign):
                if db is not None and _prospect_has_pending_linkedin_inbound(db, prospect.id):
                    return reply_visible_in_queue(prospect)
                return False
        except Exception:  # noqa: BLE001
            pass

    draft = (prospect.linkedin_assisted_draft or "").strip()
    if draft and not _linkedin_template_draft_not_allowed(draft):
        if db is not None and _has_pending_linkedin_sequence_touch(db, prospect):
            return reply_visible_in_queue(prospect)
        st = (read_assist_status(prospect) or "").strip().lower()
        if st in (STATUS_SUGGESTED, STATUS_PREPARED, STATUS_OPENED):
            return reply_visible_in_queue(prospect)

    if not held:
        # Solo mostrar LI si el proximo toque ejecutable es LinkedIn.
        try:
            from app.services.prospect_sequence import next_touch_due_for_channel

            if not next_touch_due_for_channel(prospect, "linkedin", campaign):
                if db is not None and _prospect_has_pending_linkedin_inbound(db, prospect.id):
                    return reply_visible_in_queue(prospect)
                return False
        except Exception:  # noqa: BLE001
            # Fail-closed: sin esta guarda, campañas WA-only armaban cola LinkedIn.
            if db is not None and _prospect_has_pending_linkedin_inbound(db, prospect.id):
                return reply_visible_in_queue(prospect)
            return False

    started = getattr(prospect, "sequence_started_at", None)
    if isinstance(started, datetime) and not _has_pending_linkedin_sequence_touch(db, prospect):
        if db is not None and _prospect_has_pending_linkedin_inbound(db, prospect.id):
            return reply_visible_in_queue(prospect)
        return False
    if not reply_visible_in_queue(prospect):
        return False
    return True


def linkedin_connect_failed_safe(prospect: Prospect) -> bool:
    try:
        from app.services.linkedin_sequence_policy import linkedin_connect_failed

        return bool(linkedin_connect_failed(prospect))
    except Exception:  # noqa: BLE001
        return False


def _task_action(db: Session, prospect: Prospect) -> tuple[str, bool]:
    """Devuelve (action, is_reply) para la tarea de cola."""
    is_reply = _prospect_has_pending_linkedin_inbound(db, prospect.id)
    if LI_SAFE_NO_PROFILE_PROBE:
        # Una sola bandeja: mensaje (+ Contactar humano en UI). Sin verify/connect auto.
        return ("reply" if is_reply else "message"), is_reply
    conn = read_connection_status(prospect)
    if conn in (CONN_CHECKING, CONN_CHECK_QUEUED, CONN_CHECK_FAILED):
        # Aún no sabemos / falló lectura: NUNCA mostrar como Conectar ni Mensaje.
        return "verify_connect", False
    if conn == CONN_INVITE_PENDING:
        return "connect", False
    # invite_sent: DM preparado → Mensajes (el SDR envía cuando acepte; sin re-sondeo).
    return ("reply" if is_reply else "message"), is_reply


def parse_linkedin_fsd_profile_urn(raw: str | None) -> str | None:
    """Extrae el ID ACoAA… desde URN crudo o URL de /messaging/compose."""
    from urllib.parse import unquote, urlparse, parse_qs

    value = (raw or "").strip()
    if not value:
        return None
    m = re.search(r"urn:li:fsd_profile:([A-Za-z0-9_-]+)", value, flags=re.I)
    if m:
        return m.group(1)
    if re.fullmatch(r"[A-Za-z0-9_-]{10,}", value):
        return value
    if "messaging/compose" in value or "profileUrn=" in value or "recipient=" in value:
        try:
            parsed = urlparse(value if "://" in value else f"https://www.linkedin.com/{value.lstrip('/')}")
            qs = parse_qs(parsed.query)
            for key in ("recipient", "profileUrn"):
                for item in qs.get(key) or []:
                    found = parse_linkedin_fsd_profile_urn(unquote(item))
                    if found:
                        return found
        except Exception:
            return None
    return None


def build_linkedin_compose_url(urn: str | None) -> str | None:
    profile_id = parse_linkedin_fsd_profile_urn(urn)
    if not profile_id:
        return None
    encoded = quote(f"urn:li:fsd_profile:{profile_id}", safe="")
    return (
        "https://www.linkedin.com/messaging/compose/"
        f"?profileUrn={encoded}"
        f"&recipient={quote(profile_id, safe='')}"
        "&screenContext=NON_SELF_PROFILE_VIEW"
        "&interop=msgOverlay"
    )


def save_linkedin_profile_urn(
    prospect: Prospect,
    *,
    urn: str | None = None,
    compose_url: str | None = None,
) -> str:
    profile_id = parse_linkedin_fsd_profile_urn(urn) or parse_linkedin_fsd_profile_urn(compose_url)
    if not profile_id:
        raise ValueError("URN de LinkedIn inválido")
    prospect.linkedin_profile_urn = profile_id
    return profile_id


def _linkedin_usable_body_from_touch_log(
    db: Session,
    prospect: Prospect,
    *,
    apply_delivery_guards: bool = False,
    campaign: Campaign | None = None,
) -> str:
    """Si el assisted_draft es plantilla, recuperar el cuerpo IA del touch log pendiente."""
    try:
        from app.services.prospect_sequence import (
            TOUCH_GENERADO,
            _playbook_step,
            _planned_days,
            _resolve_campaign,
            _touch_log,
        )

        campaign = _resolve_campaign(db, prospect)
        log = _touch_log(prospect)
        for day in _planned_days(prospect, campaign):
            entry = log.get(str(day), {})
            if entry.get("status") != TOUCH_GENERADO:
                continue
            step = _playbook_step(day, campaign)
            if step is None or step.channel != "linkedin":
                continue
            body = (entry.get("message_body") or entry.get("body") or "").strip()
            if body and not _linkedin_template_draft_not_allowed(body):
                if apply_delivery_guards:
                    return _deliver_linkedin_body_for_queue(
                        db,
                        prospect,
                        campaign or _resolve_campaign(db, prospect),
                        body,
                    )
                return body
    except Exception:
        pass
    return ""


def build_task_read(db: Session, prospect: Prospect) -> LinkedInAssistTaskRead:
    from app.services.linkedin_message_bubbles import linkedin_full_clipboard_text

    status = read_assist_status(prospect)
    action, is_reply = _task_action(db, prospect)
    conn = read_connection_status(prospect)
    # Sin reconcile/OpenAI acá: se llama en cada poll de cola (fuga de créditos).
    from app.services.sequence_cta_guard import polish_linkedin_assisted_queue_draft

    raw = (prospect.linkedin_assisted_draft or "").strip()
    if raw and _linkedin_template_draft_not_allowed(raw):
        raw = _linkedin_usable_body_from_touch_log(db, prospect) or ""
    polished = polish_linkedin_assisted_queue_draft(raw, prospect=prospect) if raw else ""
    if polished and polished != raw:
        raw = _store_linkedin_assisted_draft(prospect, polished, inbound_reply=True)
        try:
            db.commit()
        except Exception:
            db.rollback()
    draft = linkedin_full_clipboard_text(raw or polished)
    if action == "connect":
        # Conectar: no mostrar el DM (se envía cuando acepten / ya conectados).
        message = ""
        priority = "alta"
    elif action == "verify_connect":
        # Verificando: mostrar preview del mensaje listo (aún no es "Conectar").
        message = draft
        priority = "alta"
    else:
        message = draft
        priority = "alta" if is_reply else _priority_for(prospect)
    return LinkedInAssistTaskRead(
        prospect_id=prospect.id,
        prospect_name=prospect.name or f"Prospecto #{prospect.id}",
        company_name=prospect.company_name,
        linkedin_url=(prospect.linkedin_url or "").strip(),
        linkedin_profile_urn=(getattr(prospect, "linkedin_profile_urn", None) or "").strip() or None,
        message=message,
        assist_status=status,
        session_id=getattr(prospect, "linkedin_assist_session_id", None),
        priority=priority,
        sequence_group=getattr(prospect, "sequence_group", None),
        opened_at=getattr(prospect, "linkedin_last_assisted_at", None),
        suggested_at=getattr(prospect, "created_at", None),
        is_reply=is_reply,
        action=action,
        connection_status=conn,
    )


def linkedin_profile_slug(raw: str | None) -> str | None:
    from urllib.parse import unquote

    url = (raw or "").strip()
    if not url:
        return None
    if not url.startswith(("http://", "https://")):
        url = f"https://{url}"
    try:
        parsed = urlparse(url)
    except Exception:
        return None
    path = (parsed.path or "").lower()
    if path.startswith("/sales/people/"):
        slug = path.removeprefix("/sales/people/").split("/")[0].strip()
        return unquote(slug) if slug else None
    if not path.startswith("/in/"):
        return None
    slug = path.removeprefix("/in/").split("/")[0].strip()
    return unquote(slug) if slug else None


def resolve_prospect_by_linkedin_url(
    db: Session,
    *,
    company_id: int,
    url: str,
) -> Prospect | None:
    from urllib.parse import unquote
    import unicodedata

    from app.services.lead_sourcing.linkedin_identity import (
        is_personal_linkedin_url,
        normalize_linkedin_url,
    )

    def _slug_key(raw: str | None) -> str:
        s = unquote(str(raw or "")).strip().lower()
        try:
            s = "".join(
                c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn"
            )
        except Exception:
            pass
        return s

    normalized = normalize_linkedin_url(url)
    if not normalized:
        return None
    target_slug = linkedin_profile_slug(normalized)
    if not target_slug:
        return None
    target_key = _slug_key(target_slug)

    matches: list[Prospect] = []
    rows = db.scalars(select(Prospect).where(Prospect.company_id == company_id)).all()
    for prospect in rows:
        li = (prospect.linkedin_url or "").strip()
        if not li or not is_personal_linkedin_url(li):
            continue
        slug = linkedin_profile_slug(li)
        if slug and _slug_key(slug) == target_key:
            matches.append(prospect)
    if not matches:
        return None

    # Preferir el que acabamos de marcar enviado / con borrador reciente / id más alto
    # (evita registrar inbound en un Mia viejo de otra campaña).
    def _rank(p: Prospect) -> tuple:
        marked = getattr(p, "linkedin_sdr_marked_sent_at", None)
        assist = (getattr(p, "linkedin_assist_status", None) or "").strip().lower()
        return (
            0 if marked is not None else 1,
            0 if assist == "sent" else 1,
            -int(getattr(p, "id", 0) or 0),
        )

    matches.sort(key=_rank)
    return matches[0]


def build_campaign_queue(db: Session, campaign_id: int, viewer=None) -> LinkedInAssistQueueRead:
    from app.services import daily_send_limits as dsl

    campaign = db.get(Campaign, campaign_id)
    seller_id = int(getattr(campaign, "seller_id", 0) or 0)

    from app.services.campaign_sequence_channels import campaign_requires_linkedin

    if campaign is not None and not campaign_requires_linkedin(campaign):
        invites_limit = dsl.limit_for(dsl.KIND_LINKEDIN_INVITE)
        dms_limit = dsl.limit_for(dsl.KIND_LINKEDIN_DM)
        return LinkedInAssistQueueRead(
            campaign_id=campaign_id,
            tasks=[],
            total_pending=0,
            invites_remaining=invites_limit,
            invites_limit=invites_limit,
            dms_remaining=dms_limit,
            dms_limit=dms_limit,
            hidden_by_cap=0,
            days=[],
            pending_verify=0,
        )

    rows = db.scalars(select(Prospect).where(Prospect.campaign_id == campaign_id)).all()
    if viewer is not None and campaign is not None:
        from app.services.campaign_visibility import filter_prospects_for_viewer

        rows = filter_prospects_for_viewer(viewer, campaign, list(rows))
    tasks: list[LinkedInAssistTaskRead] = []
    from app.services.linkedin_sequence_policy import refresh_linkedin_sequence_state

    state_changed = False
    company_id = int(getattr(campaign, "company_id", 0) or 0)
    if not LI_SAFE_NO_PROFILE_PROBE and company_id and normalize_company_connection_checks(
        db, company_id
    ):
        state_changed = True
    for p in rows:
        if LI_SAFE_NO_PROFILE_PROBE and _li_safe_clear_probe_status(p):
            state_changed = True
        if refresh_linkedin_sequence_state(p):
            state_changed = True
        if LI_SAFE_NO_PROFILE_PROBE and _li_safe_clear_probe_status(p):
            # refresh puede reencolar checking; volver a liberar.
            state_changed = True
        try:
            from app.services.prospect_sequence import expire_unsent_assisted_touches_for_calendar

            expired = expire_unsent_assisted_touches_for_calendar(
                db, prospect=p, campaign=campaign
            )
            if expired:
                state_changed = True
            from app.services.prospect_sequence import ensure_single_assisted_live_queue

            if ensure_single_assisted_live_queue(p, campaign):
                state_changed = True
        except Exception:  # noqa: BLE001
            pass
        # Poll: nunca ensure síncrono (fuga). Si falta borrador, una compose
        # en background (inflight+cooldown).
        if not is_queue_eligible(p, db):
            continue
        if not (p.linkedin_assisted_draft or "").strip():
            try:
                schedule_linkedin_quality_draft(int(p.id))
            except Exception:
                logger.debug(
                    "schedule LI draft on queue poll failed prospect_id=%s",
                    getattr(p, "id", None),
                    exc_info=True,
                )
        tasks.append(build_task_read(db, p))

    if state_changed or tasks:
        db.commit()

    priority_order = {"alta": 0, "media": 1, "baja": 2}
    status_order = {STATUS_OPENED: 0, STATUS_PREPARED: 1, STATUS_SUGGESTED: 2}
    tasks.sort(
        key=lambda t: (
            priority_order.get(t.priority, 9),
            status_order.get(t.assist_status, 9),
            t.prospect_name,
        )
    )

    # Cupo diario por SDR (anti-bloqueo) — repartir en días en lugar de ocultar.
    from app.services import queue_day_schedule as qds
    from app.schemas.linkedin_assisted import LinkedInAssistDayBucket

    invites_limit = dsl.limit_for(dsl.KIND_LINKEDIN_INVITE)
    dms_limit = dsl.limit_for(dsl.KIND_LINKEDIN_DM)
    invites_remaining = dsl.remaining(db, seller_id, dsl.KIND_LINKEDIN_INVITE) if seller_id else invites_limit
    dms_remaining = dsl.remaining(db, seller_id, dsl.KIND_LINKEDIN_DM) if seller_id else dms_limit

    reply_tasks: list[LinkedInAssistTaskRead] = []
    schedulable: list[LinkedInAssistTaskRead] = []
    pending_verify = 0
    for t in tasks:
        if t.action == "verify_connect":
            if not LI_SAFE_NO_PROFILE_PROBE:
                pending_verify += 1
            continue
        # Responder (inbound): siempre hoy, fuera del cupo Contactar/DM.
        if t.is_reply or t.action == "reply":
            reply_tasks.append(t)
            continue
        schedulable.append(t)

    def _li_kind(task: LinkedInAssistTaskRead) -> str:
        return "connect" if task.action == "connect" else "message"

    day_rows = qds.schedule_dual_budget(
        schedulable,
        classify=_li_kind,
        primary_limit=invites_limit,
        primary_remaining_today=invites_remaining,
        secondary_limit=dms_limit,
        secondary_remaining_today=dms_remaining,
        primary_kinds=frozenset({"connect"}),
    )

    day_buckets: list[LinkedInAssistDayBucket] = []
    for day_offset, day_tasks in day_rows:
        inv_sched = sum(1 for t in day_tasks if t.action == "connect")
        dm_sched = sum(1 for t in day_tasks if t.action != "connect")
        day_buckets.append(
            LinkedInAssistDayBucket(
                day_offset=day_offset,
                label=qds.day_label(day_offset),
                actionable=day_offset == 0,
                invites_limit=invites_limit,
                invites_scheduled=inv_sched,
                dms_limit=dms_limit,
                dms_scheduled=dm_sched,
                tasks=day_tasks,
            )
        )

    hidden = qds.deferred_count(day_rows)

    # Contactar → Mensajes dentro de cada día.
    action_order = {"connect": 0, "reply": 1, "message": 2}
    for bucket in day_buckets:
        bucket.tasks.sort(
            key=lambda t: (
                action_order.get(t.action, 9),
                priority_order.get(t.priority, 9),
                t.prospect_name,
            )
        )

    # Pegar inbound (Respondieron) → card Responder; no es Handoff.
    if reply_tasks:
        reply_tasks.sort(
            key=lambda t: (
                priority_order.get(t.priority, 9),
                t.prospect_name,
            )
        )
        if day_buckets:
            day_buckets[0].tasks = reply_tasks + list(day_buckets[0].tasks)
        else:
            day_buckets.append(
                LinkedInAssistDayBucket(
                    day_offset=0,
                    label=qds.day_label(0),
                    actionable=True,
                    invites_limit=invites_limit,
                    invites_scheduled=0,
                    dms_limit=dms_limit,
                    dms_scheduled=0,
                    tasks=list(reply_tasks),
                )
            )

    visible = day_buckets[0].tasks if day_buckets else []

    return LinkedInAssistQueueRead(
        campaign_id=campaign_id,
        tasks=visible,
        total_pending=len(schedulable) + len(reply_tasks),
        invites_remaining=invites_remaining,
        invites_limit=invites_limit,
        dms_remaining=dms_remaining,
        dms_limit=dms_limit,
        hidden_by_cap=hidden,
        days=day_buckets,
        pending_verify=pending_verify,
    )


def list_pending_connect_checks(
    db: Session,
    *,
    company_id: int,
    limit: int = 20,
) -> list[dict]:
    """Solo checking: verificar 1º grado. LI-SAFE: vacío + libera checking stuck."""
    if LI_SAFE_NO_PROFILE_PROBE:
        changed = False
        for p in db.scalars(
            select(Prospect).where(Prospect.company_id == int(company_id)).limit(500)
        ).all():
            if _li_safe_clear_probe_status(p):
                changed = True
        if changed:
            db.commit()
        return []

    from app.services.linkedin_sequence_policy import refresh_linkedin_sequence_state

    changed = normalize_company_connection_checks(db, int(company_id))

    rows = db.scalars(
        select(Prospect)
        .where(Prospect.company_id == int(company_id))
        .order_by(Prospect.id.asc())
        .limit(300)
    ).all()
    for p in rows:
        if refresh_linkedin_sequence_state(p):
            changed = True

    # Siempre re-normalizar: refresh puede reencolar/timeout y dejar >1 checking.
    if normalize_company_connection_checks(db, int(company_id)):
        changed = True

    checking_first: list[dict] = []
    for p in db.scalars(
        select(Prospect)
        .where(
            Prospect.company_id == int(company_id),
            Prospect.linkedin_connection_status == CONN_CHECKING,
            Prospect.sequence_started_at.is_not(None),
        )
        .order_by(Prospect.id.desc())
        .limit(5)
    ).all():
        if not is_real_linkedin_profile_url(p.linkedin_url):
            continue
        if not getattr(p, "sequence_started_at", None):
            continue
        camp = db.get(Campaign, int(p.campaign_id)) if p.campaign_id else None
        if camp is None:
            continue
        if (getattr(camp, "status", None) or "").strip().lower() != "running":
            continue
        if bool(getattr(camp, "automation_paused", False)):
            continue
        # Prefetch mensaje mientras la extensión lee el grado.
        try:
            schedule_linkedin_quality_draft(int(p.id))
        except Exception:
            logger.debug("prefetch draft on pending check failed", exc_info=True)
        checking_first.append(
            {
                "prospect_id": p.id,
                "campaign_id": p.campaign_id,
                "prospect_name": p.name or f"Prospecto #{p.id}",
                "linkedin_url": (p.linkedin_url or "").strip(),
                "connection_status": CONN_CHECKING,
            }
        )
    # Hard cap: la extensión solo sondea de a uno.
    out = checking_first[:1]
    if changed:
        db.commit()
    return out


# Compat aliases usados por routes previos
def log_assist_session(db: Session, prospect: Prospect, campaign: Campaign, **kwargs) -> None:
    begin_assist_session(db, prospect, campaign)


def log_assist_abandoned(db: Session, prospect: Prospect, campaign: Campaign) -> None:
    abandon_assist_session(db, prospect, campaign)
