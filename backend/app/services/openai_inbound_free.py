"""IA libre en inbound de producto/info (agenda sigue en orchestrator).

REGLA: OpenAI primero si está configurada; offline/plantilla solo si falla o agenda pura.
"""

from __future__ import annotations

import re

TENANT_PRODUCT_ISOLATION = (
    "AISLAMIENTO: usá ÚNICAMENTE el producto/ficha/educación de ESTA campaña. "
    "Prohibido mezclar otro cliente, Nexus genérico u ofertas ajenas.\n"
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
    "(cada párrafo = una burbuja). Oración completa en cada uno; no cortes a mitad de frase.\n"
)

LI_INBOUND_DM_FORMAT = (
    "FORMATO LinkedIn DM: 2–3 bloques cortos separados por línea en blanco "
    "(mismo criterio que outbound LI: respuesta · valor breve · CTA). Sin firma.\n"
)

EMAIL_INBOUND_BODY_FORMAT = (
    "FORMATO email: 2–4 párrafos con línea en blanco entre temas; oraciones completas; "
    "contestá la pregunta antes del CTA suave al final.\n"
)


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