"""Derivaciones: el prospecto dice «hablá con X» → Nexus pide el contacto, crea a X en la campaña y le escribe."""

from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.models.campaign import Campaign
from app.models.prospect import Prospect

logger = logging.getLogger(__name__)

PENDING_TTL_DAYS = 14

_NAME = r"([A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?:\s+(?:de\s+)?[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+){0,2})"
_NAME_TRIGGERS = re.compile(
    r"(?i:habl[aá]|contact[aá](?:te)?|escrib[ií]le|escribile|comunic[aá]te|consult[aá]le|te\s+paso\s+con|"
    r"(?:el|la)\s+(?:responsable|encargad[oa]|persona(?:\s+indicada)?|que\s+maneja\s+eso)\s+es|"
    r"se\s+encarga|lo\s+ve|lo\s+maneja|la\s+maneja|lo\s+lleva)\s+(?i:a\s+|con\s+)?" + _NAME
)
_NOT_NAMES = {
    "Él", "El", "Ella", "La", "Lo", "Mi", "Nuestro", "Nuestra", "Nosotros", "Alguien", "Otra", "Otro",
    "Gerente", "Director", "Directora", "Jefe", "Jefa", "Responsable", "Encargado", "Encargada", "Recursos",
}
_ROLE_RE = re.compile(
    r"\b(?:el|la|nuestr[oa]|mi)\s+("
    r"(?:gerente|director[a]?|jef[ea]|head|responsable|encargad[oa]|l[ií]der|coordinador[a]?|"
    r"ceo|cto|cfo|coo|cmo|cro|vp|due[nñ][oa]|socio|socia)"
    r"(?:\s+(?:de|del|of)\s+[a-záéíóúñ ]{2,30})?)",
    re.IGNORECASE,
)
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"(?<![\d@])\+?\d[\d\s\-().]{7,18}\d(?!\d)")
_LINKEDIN_RE = re.compile(r"https?://(?:[a-z]{2,3}\.)?linkedin\.com/in/[A-Za-z0-9\-_%]+/?", re.IGNORECASE)


def _load(prospect: Any) -> dict[str, Any]:
    raw = getattr(prospect, "referral_info", None)
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save(prospect: Any, data: dict[str, Any]) -> None:
    prospect.referral_info = json.dumps(data, ensure_ascii=False) if data else None


def extract_referral(text: str | None, *, exclude_emails: set[str] | None = None) -> dict[str, str]:
    """Nombre, cargo, mail, teléfono y LinkedIn de la persona derivada (lo que haya en el mensaje)."""
    raw = text or ""
    out: dict[str, str] = {}
    m = _NAME_TRIGGERS.search(raw)
    if m:
        name = m.group(1).strip()
        first = name.split()[0]
        if first not in _NOT_NAMES:
            out["name"] = name
    rm = _ROLE_RE.search(raw)
    if rm:
        out["role"] = re.sub(r"\s+", " ", rm.group(1)).strip()
    skip = {e.lower() for e in (exclude_emails or set()) if e}
    for em in _EMAIL_RE.findall(raw):
        em = em.strip(".").lower()
        if em not in skip:
            out["email"] = em
            break
    li = _LINKEDIN_RE.search(raw)
    if li:
        out["linkedin_url"] = li.group(0)
    for ph in _PHONE_RE.findall(raw):
        digits = re.sub(r"\D", "", ph)
        if 8 <= len(digits) <= 15:
            out["phone"] = ("+" if ph.strip().startswith("+") else "") + digits
            break
    return out


def has_contact(info: dict[str, str]) -> bool:
    return bool(info.get("email") or info.get("phone") or info.get("linkedin_url"))


def _name_from_email(email: str) -> str | None:
    local = email.split("@", 1)[0]
    parts = [p for p in re.split(r"[._\-]+", local) if p.isalpha() and len(p) > 1]
    if not parts or len(parts) > 3:
        return None
    return " ".join(p.capitalize() for p in parts)


def remember_pending(prospect: Prospect, info: dict[str, str]) -> None:
    data = _load(prospect)
    pending = {k: v for k, v in info.items() if k in ("name", "role") and v}
    pending["at"] = datetime.now(UTC).isoformat()
    data["pending"] = pending
    _save(prospect, data)


def pending_referral(prospect: Prospect) -> dict[str, str] | None:
    pending = _load(prospect).get("pending")
    if not isinstance(pending, dict):
        return None
    try:
        at = datetime.fromisoformat(str(pending.get("at")))
    except (TypeError, ValueError):
        return None
    if datetime.now(UTC) - at > timedelta(days=PENDING_TTL_DAYS):
        return None
    return {k: v for k, v in pending.items() if k != "at"}


def referred_by(prospect: Any) -> dict[str, Any] | None:
    by = _load(prospect).get("by")
    return by if isinstance(by, dict) and by.get("name") else None


def create_referred_prospect(
    db: Session, *, campaign: Campaign, referrer: Prospect, info: dict[str, str]
) -> tuple[Prospect | None, str]:
    """Crea a la persona derivada en la misma campaña. Devuelve (prospecto, motivo si no se creó)."""
    from fastapi import HTTPException

    from app.models.enums import ProspectStatus
    from app.routes.prospects import _persist_new_prospect
    from app.schemas.prospect import ProspectCreate
    from app.services import prospect_ingestion as ingestion
    from app.services.postergados_campaign import is_postergados_campaign

    if is_postergados_campaign(campaign) and getattr(referrer, "origin_campaign_id", None):
        origin = db.get(Campaign, int(referrer.origin_campaign_id))
        if origin is not None:
            campaign = origin

    email = info.get("email")
    phone = info.get("phone")
    linkedin = info.get("linkedin_url")
    dup = ingestion.find_duplicate_in_company(
        db, company_id=int(campaign.company_id), linkedin_url=linkedin, email=email, phone=phone, whatsapp=phone
    )
    if dup is not None:
        return None, "duplicate"

    name = info.get("name") or (email and _name_from_email(email)) or f"Contacto de {referrer.company_name or 'la empresa'}"
    payload = ProspectCreate(
        name=name[:255],
        company_name=(referrer.company_name or "—")[:255],
        role=info.get("role"),
        industry=referrer.industry,
        country=referrer.country,
        linkedin_url=linkedin,
        email=email,
        phone=phone,
        whatsapp=phone,
        company_website=referrer.company_website,
        source_provider="referral",
    )
    try:
        row = _persist_new_prospect(db, campaign, payload)
    except HTTPException as exc:
        logger.info("referral_not_created referrer_id=%s reason=%s", referrer.id, str(exc.detail)[:200])
        return None, str(exc.detail)
    row.status = ProspectStatus.imported.value
    if email:
        row.email_source = "referral"
    if phone:
        row.phone_source = "referral"
    _save(row, {"by": {
        "prospect_id": referrer.id,
        "name": referrer.name,
        "role": referrer.role,
        "company": referrer.company_name,
    }})
    data = _load(referrer)
    data.pop("pending", None)
    data.setdefault("created", []).append(row.id)
    _save(referrer, data)
    db.flush()
    return row, ""


def stop_referrer_sequence(db: Session, referrer: Prospect) -> None:
    """Quien deriva no es la persona: no le seguimos mandando toques de la secuencia."""
    from app.services import followup_engine

    referrer.sequence_paused = True
    if getattr(referrer, "id", None):
        followup_engine.cancel_pending_followup_tasks(db, referrer.id)


def log_referral(
    campaign: Campaign,
    *,
    referrer: Prospect,
    referred: Prospect | None,
    info: dict[str, str],
    reason: str,
) -> None:
    from app.services import multichannel_sequence as mseq

    who = referrer.name or "Un prospecto"
    target = (referred.name if referred is not None else None) or info.get("name") or "otra persona"
    if referred is not None:
        msg = f"{who} derivó a {target} — Nexus le escribe mencionando a {_first(who) or who}."
    elif reason == "duplicate":
        msg = f"{who} derivó a {target}, que ya estaba en Nexus — no se duplica."
    else:
        msg = f"{who} derivó a {target}, pero no se pudo sumar a la campaña: {reason[:160]}"
    mseq._append_log(campaign, msg, kind="referral")


def referrals_awaiting_kickoff(db: Session, campaign: Campaign) -> list[Prospect]:
    """
    Derivados sin secuencia arrancada que el primer contacto por Gmail no va a tomar
    (sin mail usable o el día 1 de la campaña no es email).
    """
    from sqlalchemy import select

    from app.models.enums import ProspectStatus
    from app.services.campaign_sequence_channels import effective_channel_for_day
    from app.services.email_deliverability import is_real_deliverable_email

    rows = db.scalars(
        select(Prospect).where(
            Prospect.campaign_id == campaign.id,
            Prospect.source_provider == "referral",
            Prospect.sequence_started_at.is_(None),
            Prospect.status.in_((ProspectStatus.imported.value, ProspectStatus.compatible.value)),
        )
    ).all()
    day1_email = (effective_channel_for_day(campaign, 1) or "").strip().lower() == "email"
    out: list[Prospect] = []
    for p in rows:
        if getattr(p, "sequence_paused", False):
            continue
        email = (p.email or "").strip()
        if day1_email and email and is_real_deliverable_email(email):
            continue
        out.append(p)
    return out


def _first(name: str | None) -> str:
    raw = (name or "").strip()
    return raw.split()[0] if raw else ""


def referral_intro_line(prospect: Any) -> str | None:
    by = referred_by(prospect)
    if not by:
        return None
    who = _first(by.get("name"))
    if not who:
        return None
    role = (by.get("role") or "").strip()
    company = (by.get("company") or "").strip()
    detail = ", ".join(x for x in (role, company) if x)
    return f"{who} ({detail}) me pasó tu contacto." if detail else f"{who} me pasó tu contacto."


def referral_education(prospect: Any) -> str:
    by = referred_by(prospect)
    if not by:
        return ""
    who = (by.get("name") or "").strip()
    role = (by.get("role") or "").strip()
    company = (by.get("company") or "").strip()
    return (
        "\n\nCONTEXTO DE DERIVACIÓN (obligatorio): a esta persona la derivó "
        f"{who}{f' ({role})' if role else ''}{f' de {company}' if company else ''}, "
        "que nos pasó su contacto porque es quien ve este tema. Arrancá el mensaje diciendo que "
        f"{_first(who)} te pasó su contacto. No inventes nada más sobre esa conversación."
    )


def ensure_referral_mention(body: str, prospect: Any) -> str:
    """Si el primer mensaje no nombra a quien derivó, agrega la frase después del saludo."""
    line = referral_intro_line(prospect)
    text = (body or "").strip()
    by = referred_by(prospect)
    if not line or not text or not by:
        return body
    if _first(by.get("name")).lower() in text.lower():
        return body
    parts = text.split("\n", 1)
    if re.match(r"^(hola|buen[oa]s|qué tal|que tal|hi|hello)\b", parts[0].strip(), re.IGNORECASE):
        rest = parts[1].lstrip("\n") if len(parts) > 1 else ""
        return f"{parts[0]}\n\n{line}" + (f"\n\n{rest}" if rest else "")
    return f"{line}\n\n{text}"


def build_ask_contact_reply(*, referrer_name: str | None, referred_name: str | None) -> str:
    first = _first(referrer_name) or "ahí"
    who = referred_name or "esa persona"
    return (
        f"¡Gracias {first}! ¿Me pasás el mail o WhatsApp de {who} así le escribo directo? "
        "Le cuento que me pasaste su contacto."
    )


def build_ask_who_reply(*, referrer_name: str | None) -> str:
    first = _first(referrer_name) or "ahí"
    return (
        f"¡Gracias {first}! ¿Quién sería la persona indicada? "
        "Si me pasás su nombre y mail o WhatsApp, le escribo directo y le cuento que me pasaste su contacto."
    )


def build_will_write_reply(*, referrer_name: str | None, referred_name: str | None) -> str:
    first = _first(referrer_name) or "ahí"
    who = _first(referred_name) or "esa persona"
    return f"¡Genial, gracias {first}! Le escribo a {who} y le cuento que me pasaste su contacto."
