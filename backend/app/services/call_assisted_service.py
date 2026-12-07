"""Llamadas asistidas — cola manual con teléfono listo (sin dialer ni automatización)."""

from __future__ import annotations

import re
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.campaign import Campaign
from app.models.outreach import OutreachMessage
from app.models.prospect import Prospect
from app.schemas.call_assisted import CallAssistQueueRead, CallAssistTaskRead
from app.services import followup_engine
from app.services.multichannel_sequence import _append_log, _day_index_one_based, _update_group_for_prospect
from app.services.whatsapp_phone_validation import digits_only, sanitize_stored_phone

STATUS_NONE = "none"
STATUS_PENDING = "pending"
STATUS_DONE = "done"


def read_assist_status(prospect: Prospect) -> str:
    raw = (getattr(prospect, "call_assist_status", None) or "").strip().lower()
    if raw in {STATUS_PENDING, STATUS_DONE}:
        return raw
    if getattr(prospect, "call_sdr_marked_done_at", None):
        return STATUS_DONE
    if (getattr(prospect, "call_assisted_brief", None) or "").strip():
        return STATUS_PENDING
    return STATUS_NONE


def _set_assist_status(prospect: Prospect, status: str) -> None:
    prospect.call_assist_status = status


def _load_campaign(db: Session, prospect: Prospect) -> Campaign:
    campaign = db.scalars(
        select(Campaign)
        .where(Campaign.id == prospect.campaign_id)
        .options(selectinload(Campaign.product), selectinload(Campaign.seller))
    ).first()
    if campaign is None:
        raise ValueError("Campaña no encontrada")
    return campaign


def _log_activity(campaign: Campaign, message: str, *, kind: str) -> None:
    _append_log(campaign, message, kind=kind)


def _phone_from_raw_list(*raw_values: str | None) -> tuple[str, str] | None:
    for raw in raw_values:
        cleaned = sanitize_stored_phone(raw)
        if not cleaned:
            continue
        digits = digits_only(cleaned)
        if digits.startswith("00"):
            digits = digits[2:]
        if len(digits) < 10:
            continue
        tel = f"tel:+{digits}"
        return cleaned, tel
    return None


def callable_phone_from_fields(
    *,
    landline_phone: str | None = None,
    phone: str | None = None,
    whatsapp: str | None = None,
) -> tuple[str, str] | None:
    return _phone_from_raw_list(landline_phone, phone, whatsapp)


def prospect_callable_phone(prospect: Prospect) -> tuple[str, str] | None:
    """
    Devuelve (display, tel_href) — prioriza fijo, luego móvil genérico.
    """
    return _phone_from_raw_list(
        getattr(prospect, "landline_phone", None),
        getattr(prospect, "phone", None),
        getattr(prospect, "whatsapp", None),
    )


_CHANNEL_LABEL = {
    "email": "email",
    "linkedin": "LinkedIn",
    "whatsapp": "WhatsApp",
}


def _clip(text: str | None, n: int = 160) -> str:
    raw = " ".join(str(text or "").split()).strip()
    if not raw:
        return ""
    if len(raw) <= n:
        return raw
    return raw[: n - 1].rstrip() + "…"


def _first_name(name: str | None) -> str:
    parts = (name or "").strip().split()
    return parts[0] if parts else "hola"


_WEEKDAY_RE = re.compile(
    r"(?i)\b(lunes|martes|mi[eé]rcoles|jueves|viernes|s[áa]bado|domingo)\b"
)


def call_open_line(
    *,
    name: str | None,
    product_name: str | None = None,
    last_in_text: str | None = None,
) -> str:
    """Apertura para el SDR. Nunca el nombre interno de la campaña."""
    first = _first_name(name)
    inbound = re.sub(r"^\[[^\]]+\]\s*", "", (last_in_text or "").strip(), flags=re.M)
    inbound = " ".join(inbound.split())
    day = _WEEKDAY_RE.search(inbound)
    if day:
        return f"Hola {first}, te llamo por lo del {day.group(1).lower()}. ¿Tenés un minuto?"
    if inbound:
        return f"Hola {first}, te llamo por lo que me escribiste. ¿Tenés un minuto?"
    product = (product_name or "").strip()
    if product:
        return f"Hola {first}, te llamo por {product}. ¿Tenés un minuto?"
    return f"Hola {first}, te llamo un minuto. ¿Tenés un segundo?"


def compose_call_script(
    *,
    name: str | None,
    company_name: str | None = None,
    role: str | None = None,
    product_name: str | None = None,
    value: str | None = None,
    day: int | None = None,
    last_out_channel: str | None = None,
    last_out_text: str | None = None,
    last_in_channel: str | None = None,
    last_in_text: str | None = None,
) -> str:
    """Guion corto para el SDR, anclado a lo ya escrito."""
    product = (product_name or "").strip()
    lines = [
        f"Guion · {(name or 'Prospecto').strip()}",
        f"Empresa: {(company_name or '—').strip()}",
    ]
    if (role or "").strip():
        lines.append(f"Rol: {role.strip()}")
    if product:
        lines.append(f"Producto: {product}")
    if day:
        lines.append(f"Toque día {day}")
    lines.append("")
    lines.append(
        "Abrí: "
        + call_open_line(name=name, product_name=product, last_in_text=last_in_text)
    )
    out_snip = _clip(last_out_text)
    if out_snip:
        ch = _CHANNEL_LABEL.get((last_out_channel or "").lower(), last_out_channel or "escrito")
        lines.append(f"Ya le escribimos por {ch}: «{out_snip}»")
    else:
        lines.append("Todavía no hay un mensaje nuestro en el hilo: presentate y el producto.")
    in_snip = _clip(last_in_text)
    if in_snip:
        ch = _CHANNEL_LABEL.get((last_in_channel or "").lower(), last_in_channel or "escrito")
        lines.append(f"Respondió por {ch}: «{in_snip}»")
        lines.append("Retomá lo que dijo, no arranques de cero.")
    else:
        lines.append("No respondió por escrito. Tocá el último mensaje y pedí 15 minutos.")
    value_snip = _clip(value, 180)
    if value_snip:
        lines.append(f"Decí: {value_snip}")
    lines.append("Cierre: ¿agendamos 15 minutos esta semana?")
    return "\n".join(lines)


def _last_thread(db: Session, prospect_id: int) -> tuple[OutreachMessage | None, OutreachMessage | None]:
    rows = db.scalars(
        select(OutreachMessage)
        .where(OutreachMessage.prospect_id == prospect_id)
        .order_by(OutreachMessage.created_at.desc(), OutreachMessage.id.desc())
        .limit(40)
    ).all()
    last_out = next((m for m in rows if m.direction == "outbound" and (m.channel or "") != "call"), None)
    last_in = next((m for m in rows if m.direction == "inbound"), None)
    return last_out, last_in


def _build_brief(db: Session, prospect: Prospect, campaign: Campaign, *, day: int | None = None) -> str:
    product = getattr(campaign, "product", None)
    product_name = (getattr(product, "name", None) or "").strip()
    value = (
        getattr(product, "value_proposition", None) or getattr(product, "description", None) or ""
    ).strip()
    last_out, last_in = _last_thread(db, prospect.id)
    return compose_call_script(
        name=prospect.name,
        company_name=prospect.company_name,
        role=getattr(prospect, "role", None) or getattr(prospect, "title", None),
        product_name=product_name,
        value=value,
        day=day,
        last_out_channel=getattr(last_out, "channel", None),
        last_out_text=getattr(last_out, "message", None),
        last_in_channel=getattr(last_in, "channel", None),
        last_in_text=getattr(last_in, "message", None),
    )


def ensure_call_prepared(
    db: Session,
    prospect: Prospect,
    campaign: Campaign,
    *,
    day: int | None = None,
    log_event: bool = True,
) -> str:
    phone = prospect_callable_phone(prospect)
    if not phone:
        raise ValueError("Sin teléfono callable para este prospecto.")
    brief = _build_brief(db, prospect, campaign, day=day)
    prospect.call_assisted_brief = brief
    prospect.call_sdr_marked_done_at = None
    _set_assist_status(prospect, STATUS_PENDING)
    if log_event:
        name = prospect.name or f"Prospecto #{prospect.id}"
        _log_activity(
            campaign,
            f"Llamada preparada · {name} ({phone[0]}).",
            kind="call_prepared",
        )
    return brief


def queue_call_sequence_touch(
    db: Session,
    prospect: Prospect,
    campaign: Campaign,
    *,
    day: int,
    log_event: bool = True,
) -> str:
    """Encola toque de llamada. Devuelve 'queued' o 'skip'."""
    if not prospect_callable_phone(prospect):
        return "skip"
    ensure_call_prepared(db, prospect, campaign, day=day, log_event=log_event)
    return "queued"


def is_queue_eligible(prospect: Prospect, campaign: Campaign | None = None) -> bool:
    if not prospect_callable_phone(prospect):
        return False
    try:
        from app.services.prospect_sequence import (
            TOUCH_ENVIADO,
            TOUCH_RESPONDIDO,
            _touch_log,
            next_executable_day,
            next_touch_due_for_channel,
        )

        if not next_touch_due_for_channel(prospect, "call", campaign):
            return False
        nxt = next_executable_day(prospect, campaign)
        if nxt is None:
            return False
        entry = _touch_log(prospect).get(str(nxt), {})
        status = str(entry.get("status") or "").lower()
        if status in (TOUCH_ENVIADO, TOUCH_RESPONDIDO):
            return False
    except Exception:  # noqa: BLE001
        return False
    return True


def build_task_read(
    db: Session,
    prospect: Prospect,
    campaign: Campaign,
) -> CallAssistTaskRead:
    from app.services.prospect_sequence import next_executable_day

    phone = prospect_callable_phone(prospect)
    if not phone:
        raise ValueError("Sin teléfono")
    display, tel = phone
    day = next_executable_day(prospect, campaign)
    brief = _build_brief(db, prospect, campaign, day=day)
    prospect.call_assisted_brief = brief
    if read_assist_status(prospect) == STATUS_NONE:
        _set_assist_status(prospect, STATUS_PENDING)
    return CallAssistTaskRead(
        prospect_id=prospect.id,
        prospect_name=prospect.name or f"Prospecto #{prospect.id}",
        company_name=prospect.company_name,
        role=(getattr(prospect, "role", None) or getattr(prospect, "title", None) or None),
        phone_display=display,
        phone_tel=tel,
        brief=(prospect.call_assisted_brief or "").strip() or None,
        assist_status=read_assist_status(prospect),
        sequence_group=getattr(prospect, "sequence_group", None),
        sequence_day=day,
    )


def build_campaign_queue(db: Session, campaign_id: int, viewer=None) -> CallAssistQueueRead:
    campaign = db.get(Campaign, campaign_id)
    rows = db.scalars(select(Prospect).where(Prospect.campaign_id == campaign_id)).all()
    if viewer is not None and campaign is not None:
        from app.services.campaign_visibility import filter_prospects_for_viewer

        rows = filter_prospects_for_viewer(viewer, campaign, list(rows))

    tasks: list[CallAssistTaskRead] = []
    changed = False
    for p in rows:
        if not is_queue_eligible(p, campaign):
            continue
        try:
            tasks.append(build_task_read(db, p, campaign))  # type: ignore[arg-type]
            changed = True
        except ValueError:
            continue

    if changed:
        db.commit()

    tasks.sort(key=lambda t: (t.prospect_name or "").lower())
    return CallAssistQueueRead(
        campaign_id=campaign_id,
        tasks=tasks,
        total_pending=len(tasks),
    )


def confirm_call_done(db: Session, prospect: Prospect) -> str:
    phone = prospect_callable_phone(prospect)
    if not phone:
        raise ValueError("Sin teléfono para registrar la llamada.")
    campaign = _load_campaign(db, prospect)
    name = prospect.name or f"Prospecto #{prospect.id}"
    brief = (prospect.call_assisted_brief or "").strip()
    body = f"[Llamada · registrada por SDR]\n{brief or phone[0]}"

    recent_same = db.scalars(
        select(OutreachMessage)
        .where(
            OutreachMessage.prospect_id == prospect.id,
            OutreachMessage.channel == "call",
            OutreachMessage.direction == "outbound",
            OutreachMessage.message == body,
        )
        .order_by(OutreachMessage.id.desc())
        .limit(1)
    ).first()

    prospect.call_assisted_brief = None
    db.flush()

    if not recent_same:
        db.add(
            OutreachMessage(
                prospect_id=prospect.id,
                campaign_id=campaign.id,
                sender_type="user",
                message=body,
                channel="call",
                direction="outbound",
            )
        )
        if brief:
            followup_engine.record_ai_outbound(
                db,
                prospect,
                campaign_calendar_link=campaign.calendar_link or "",
                outbound_text=brief,
            )

    prospect.call_sdr_marked_done_at = datetime.now(UTC)
    _set_assist_status(prospect, STATUS_DONE)

    from app.services.prospect_sequence import complete_pending_call_sequence_touch

    complete_pending_call_sequence_touch(db, prospect=prospect)

    day = _day_index_one_based(prospect.sequence_started_at)
    _update_group_for_prospect(
        prospect,
        day,
        False,
    )

    _log_activity(
        campaign,
        f"Llamada registrada · {name}.",
        kind="call_done",
    )
    return "Llamada registrada."
