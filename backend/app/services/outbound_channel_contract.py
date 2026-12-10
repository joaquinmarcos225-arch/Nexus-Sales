"""Contrato outbound por canal: prompts, validación y saneado (sin mezclar mail/LI/WA)."""

from __future__ import annotations

import re

Channel = str

_SUBJECT_IN_BODY_RE = re.compile(r"(?im)^(?:subject|asunto)\s*:\s*.+\s*$")
_EMAIL_SIGNOFF_RE = re.compile(r"(?im)^saludos,?\s*$")


def _norm(channel: str) -> Channel:
    ch = (channel or "email").strip().lower()
    if ch in ("linkedin", "li"):
        return "linkedin"
    if ch in ("whatsapp", "wa"):
        return "whatsapp"
    return "email"


def _channel_label(channel: str) -> str:
    ch = _norm(channel)
    if ch == "linkedin":
        return "LINKEDIN (mensaje directo)"
    if ch == "whatsapp":
        return "WHATSAPP (chat)"
    return "EMAIL (correo)"


OUTBOUND_CHANNEL_ISOLATION = (
    "AISLAMIENTO DE CANAL (CRÍTICO — si mezclás formatos, el mensaje es INVÁLIDO):\n"
    "- Escribís para UN solo canal en este JSON. No reutilices un texto de otro canal.\n"
    "- Email ≠ LinkedIn DM ≠ WhatsApp chat (largo, tono y claves JSON distintos).\n"
)


def outbound_channel_system_rules(channel: str, *, first_touch: bool) -> str:
    """Bloque de system prompt exclusivo del canal."""
    ch = _norm(channel)
    touch = "primer toque de secuencia" if first_touch else "follow-up sin respuesta"
    head = (
        f"{OUTBOUND_CHANNEL_ISOLATION}"
        f"CANAL ACTIVO: {_channel_label(channel)} · {touch}.\n\n"
    )
    if ch == "email":
        ft = (
            "JSON: clave subject OBLIGATORIA (gancho corto de valor del producto). "
            "PROHIBIDO whatsapp_bubbles.\n"
            "body: 4 párrafos separados por línea en blanco (A saludo | B presentación | "
            "C valor desarrollado desde la ficha | D CTA con ?). "
            "Ideal 70–110 palabras en 1º toque.\n"
            "PROHIBIDO en body: línea «Subject:»/«Asunto:» (el asunto va solo en subject), "
            "formato chat/burbujas, copy pegado de LinkedIn de 400+ caracteres sin párrafos de mail.\n"
            "Cierre formal «Saludos,» permitido solo en email.\n"
        )
        fu = (
            "JSON: subject = Re: del hilo si hubo mail previo, o gancho breve. "
            "body: retomo del hilo + ángulo nuevo; 50–90 palabras; sin re-pitch Día 1.\n"
            "PROHIBIDO whatsapp_bubbles y tono WhatsApp.\n"
        )
        return head + (ft if first_touch else fu)
    if ch == "linkedin":
        ft = (
            "JSON: subject SIEMPRE null. PROHIBIDO whatsapp_bubbles.\n"
            "body: exactamente 4 párrafos CORTOS (\\n\\n); total ideal 260–420 caracteres (máx ~480).\n"
            "A) Hola [nombre], — B) Soy [SDR] de [marca]. — "
            "C) UNA oración (máx 2) «Vi que sos…» + valor — D) CTA reunión.\n"
            "PROHIBIDO: Subject/Asunto en body, firma «Saludos,», 3+ párrafos de pitch tipo email, "
            "¿cómo va?/plantilla banco, burbujas WA.\n"
        )
        fu = (
            "JSON: subject null. body: 3–4 párrafos cortos; retomo en C; sin «Vi que sos…».\n"
            "180–380 caracteres. PROHIBIDO asunto de mail y copy largo de email.\n"
        )
        return head + (ft if first_touch else fu)
    ft = (
        "JSON: subject null. whatsapp_bubbles OBLIGATORIO (1º toque: EXACTAMENTE 3 strings). "
        "body = join de burbujas con \\n\\n.\n"
        "Burbuja1 = Hola + Soy (corto). Burbuja2 = ancla+valor en 1–2 oraciones chat. "
        "Burbuja3 = CTA con ?.\n"
        "Ideal 35–70 palabras total. MÁS CORTO que LinkedIn y que email.\n"
        "PROHIBIDO: Subject/Asunto, «Saludos,» de email, párrafos largos de LinkedIn/mail, "
        "sections JSON pesadas.\n"
    )
    fu = (
        "JSON: subject null; whatsapp_bubbles 2–3 strings; body = join.\n"
        "Ultra chat: retomo + ángulo corto + CTA. PROHIBIDO pitch completo del Día 1.\n"
    )
    return head + (ft if first_touch else fu)


def strip_subject_lines_from_body(text: str | None) -> str:
    raw = (text or "").replace("\r\n", "\n").strip()
    if not raw:
        return ""
    kept = [ln for ln in raw.split("\n") if not _SUBJECT_IN_BODY_RE.match(ln.strip())]
    out = "\n".join(kept).strip()
    return re.sub(r"\n{3,}", "\n\n", out)


def outbound_channel_body_invalid(
    channel: str,
    body: str | None,
    *,
    subject: str | None = None,
    whatsapp_bubbles: list[str] | None = None,
    first_touch: bool = True,
) -> bool:
    """True si el texto parece de otro canal o incumple el contrato."""
    ch = _norm(channel)
    text = strip_subject_lines_from_body(body)
    if len(text) < 25:
        return True
    raw = (body or "")
    if _SUBJECT_IN_BODY_RE.search(raw):
        return True

    if ch == "email":
        if whatsapp_bubbles and len([b for b in whatsapp_bubbles if str(b).strip()]) >= 2:
            return True
        paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
        if first_touch and len(paras) < 3:
            return True
        if first_touch and len(text) < 120:
            return True
        return False

    if ch == "linkedin":
        from app.services.linkedin_assisted_service import (
            _linkedin_template_draft_not_allowed,
        )
        from app.services.linkedin_copy_quality import linkedin_body_looks_like_email
        from app.services.sequence_cta_guard import extract_meeting_ctas

        if _linkedin_template_draft_not_allowed(text):
            return True
        if first_touch and not extract_meeting_ctas(text):
            return True
        return linkedin_body_looks_like_email(text)

    # WhatsApp
    if (subject or "").strip():
        return True
    if len(text) > 680:
        return True
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    if len(paras) > 5:
        return True
    if _EMAIL_SIGNOFF_RE.search(text):
        return True
    bubbles = [str(b).strip() for b in (whatsapp_bubbles or []) if str(b).strip()]
    if first_touch:
        if len(bubbles) != 3:
            return True
    elif len(bubbles) not in (0, 2, 3):
        if len(bubbles) > 4:
            return True
    return False


def outbound_channel_correction_prompt(channel: str, *, first_touch: bool) -> str:
    ch = _norm(channel)
    label = _channel_label(channel)
    if ch == "email":
        return (
            f"\n\nCORRECCIÓN OBLIGATORIA — {label}: "
            "subject en JSON (gancho valor); body 4 párrafos mail (~70–110 palabras). "
            "PROHIBIDO Subject/Asunto dentro del body; PROHIBIDO whatsapp_bubbles."
        )
    if ch == "linkedin":
        return (
            f"\n\nCORRECCIÓN OBLIGATORIA — {label}: "
            "subject=null; 4 párrafos CORTOS (~420 caracteres máx); "
            "C=una oración ancla+valor; D=UNA pregunta de reunión (¿…?); "
            "PROHIBIDO copy de email y línea Subject/Asunto."
        )
    return (
        f"\n\nCORRECCIÓN OBLIGATORIA — {label}: "
        "subject=null; whatsapp_bubbles (3 en 1º toque); mensaje CORTO tipo chat. "
        "PROHIBIDO Subject/Asunto, Saludos de mail y párrafos largos de LinkedIn/email."
    )


def finalize_outbound_channel_body(
    channel: str,
    body: str | None,
    *,
    whatsapp_bubbles: list[str] | None = None,
    product: dict | None = None,
    prior_touches: list | None = None,
    industry: str | None = None,
    country: str | None = None,
) -> str:
    ch = _norm(channel)
    if ch == "linkedin":
        from app.services.linkedin_copy_quality import apply_linkedin_openai_delivery_guards

        return apply_linkedin_openai_delivery_guards(
            body,
            product=product,
            prior_touches=prior_touches,
        )
    text = strip_subject_lines_from_body(body)
    if ch == "email":
        text = re.sub(r"(?im)\nwhatsapp_bubbles\s*:.*$", "", text).strip()
        # Red de seguridad: aunque el playbook diga guards_complete, email
        # no puede salir con inventos de empresa ni valor después del CTA.
        from app.services.first_touch_polish import (
            strip_invented_observation_hooks,
            strip_unattested_company_claims,
        )
        from app.services.sequence_cta_guard import enforce_one_meeting_cta_per_message
        from app.services.sequence_structure_order_guard import (
            enforce_outbound_structure_order,
        )

        text = strip_invented_observation_hooks(text)
        text = strip_unattested_company_claims(
            text,
            industry=(industry or None),
            country=(country or None),
        )
        text = enforce_one_meeting_cta_per_message(text or "")
        text = enforce_outbound_structure_order(text or "")
        return text
    if whatsapp_bubbles:
        cleaned = [strip_subject_lines_from_body(b) for b in whatsapp_bubbles]
        cleaned = [b for b in cleaned if b]
        if cleaned:
            return "\n\n".join(cleaned)
    return text