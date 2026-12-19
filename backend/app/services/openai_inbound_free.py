"""IA libre en inbound de producto/info (agenda sigue en orchestrator).

REGLA: OpenAI primero si está configurada; offline/plantilla solo si falla o agenda pura.
"""

from __future__ import annotations

import re

TENANT_PRODUCT_ISOLATION = (
    "AISLAMIENTO: usá ÚNICAMENTE el producto/ficha/educación de ESTA campaña. "
    "Prohibido mezclar otro cliente, Nexus genérico u ofertas ajenas.\n"
)

INBOUND_AI_PASSTHROUGH_RULE = (
    "ENTREGA (INBOUND):\n"
    "- Tu texto se envía TAL CUAL: Nexus no reordena, no parte ni reescribe párrafos después.\n"
    "- Aplicá vos desde el primer borrador el formato del canal (bloques con línea en blanco).\n"
    "- PROHIBIDO un solo párrafo/muro cuando la respuesta tiene más de una idea.\n"
)

INBOUND_PRODUCT_FINAL_BANNER = (
    "ENTREGA FINAL (INBOUND PRODUCTO / INFO):\n"
    "- Tu réplica es lo que envía Nexus. No la reescribimos después.\n"
    "- Usá SOLO la ficha del producto y educación; prohibido inventar.\n"
    "- Si el dato no está en ficha: reconocé el tema y ofrecé call (sin afirmar features).\n"
    "- PROHIBIDO decir reunión agendada/confirmada (eso lo hace Calendar aparte).\n"
    f"- {TENANT_PRODUCT_ISOLATION}"
)

WA_INBOUND_BUBBLE_FORMAT = (
    "FORMATO WhatsApp: 2–3 micro-párrafos cortos separados por línea en blanco "
    "(cada párrafo = una burbuja). Orden: respuesta al mensaje · (opcional) valor breve · "
    "CTA suave. Oración completa en cada bloque; no cortes a mitad de frase.\n"
)

LI_INBOUND_DM_FORMAT = (
    "FORMATO LinkedIn DM: 2–3 bloques cortos separados por línea en blanco "
    "(mismo criterio que outbound LI: respuesta · valor breve · CTA). Sin firma.\n"
)

EMAIL_INBOUND_BODY_FORMAT = (
    "FORMATO email: 2–4 párrafos con línea en blanco (\\n\\n) entre temas; oraciones completas; "
    "orden habitual: saludo · respuesta al mensaje · (opcional) cierre o CTA suave al final; "
    "contestá la pregunta antes de empujar agenda.\n"
)


def inbound_channel_structure_prompt(
    channel: str,
    *,
    scheduling: bool = False,
    include_passthrough_rule: bool = True,
) -> str:
    """Bloque de prompt: estructura del canal (sin post-proceso en código)."""
    ch = (channel or "email").strip().lower()
    parts: list[str] = []
    if include_passthrough_rule:
        parts.append(INBOUND_AI_PASSTHROUGH_RULE)
    if ch in ("whatsapp", "wa"):
        parts.append(WA_INBOUND_BUBBLE_FORMAT)
        if scheduling:
            parts.append(
                "Agenda en WA: 2 bloques (reconocimiento + día/hora o link); línea en blanco entre ellos.\n"
            )
    elif ch in ("linkedin", "li"):
        parts.append(LI_INBOUND_DM_FORMAT)
        if scheduling:
            parts.append(
                "Agenda en DM: 2 bloques (ack + propuesta de horario/link); línea en blanco entre ellos.\n"
            )
    else:
        parts.append(EMAIL_INBOUND_BODY_FORMAT)
        if scheduling:
            parts.append(
                "Agenda en mail: 2–3 párrafos cortos (saludo · coordinación · cierre); "
                "línea en blanco entre párrafos.\n"
            )
    return "\n".join(parts)


def email_inbound_product_passthrough(
    *,
    inbound_raw: str,
    substantive: bool,
    prospect_timing_soft: bool,
    prospect_booking_priority: bool,
    meeting_already_booked: bool,
) -> bool:
    """Consultivo producto/info en hilo mail (no agenda pura ni timing/postergación)."""
    return bool(
        inbound_raw.strip()
        and substantive
        and not prospect_timing_soft
        and not prospect_booking_priority
        and not meeting_already_booked
    )


def product_brief_for_inbound_prompt(product: dict | None) -> str:
    """Ficha amplia para QA (no truncar solo a 280 chars de VP)."""
    p = product or {}
    name = str(p.get("name") or "").strip() or "—"
    vp = str(p.get("value_proposition") or p.get("description") or "").strip()[:2000]
    desc = str(p.get("description") or "").strip()[:2000]
    extra = str(p.get("interpreted_summary") or p.get("extracted_benefits") or "").strip()[:1200]
    parts = [
        f"Producto: {name}",
        f"Propuesta de valor:\n{vp}" if vp else "",
        f"Descripción:\n{desc}" if desc and desc != vp else "",
        f"Más contexto:\n{extra}" if extra else "",
    ]
    return "\n\n".join(x for x in parts if x)


_PARA_SPLIT = re.compile(r"\n\s*\n+")


def whatsapp_inbound_bubbles_from_text(
    text: str | None,
    *,
    max_bubbles: int = 4,
) -> list[str] | None:
    """
    Si OpenAI ya partió en párrafos (IA libre), enviar esas burbujas sin re-split agresivo.
    """
    raw = (text or "").strip()
    if not raw:
        return None
    cap = max(2, min(int(max_bubbles), 5))
    parts = [p.strip() for p in _PARA_SPLIT.split(raw) if p.strip()]
    if len(parts) < 2 or len(parts) > cap:
        return None
    for p in parts:
        if len(p) < 12:
            return None
        tail = p.rstrip()
        if not (tail.endswith((".", "!", "?")) or "?" in tail[-48:]):
            return None
    return parts