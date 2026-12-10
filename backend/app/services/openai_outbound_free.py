from __future__ import annotations

"""IA libre: el JSON de OpenAI es el mensaje final; reglas van en el prompt.

REGLA DE COMPOSICIÓN OUTBOUND (todos los canales):
1) Con OPENAI_API_KEY: SOLO OpenAI (mail, WhatsApp, LinkedIn). Sin banco/plantilla/CRM.
2) Sin key: el entorno de desarrollo puede usar mock; prod debe tener key.
"""

OUTBOUND_AI_FIRST_POLICY = (
    "Con OpenAI configurada: mensaje outbound = únicamente OpenAI. "
    "Prohibido banco cold, Mi estilo y piso CRM si OpenAI no respondió."
)


def outbound_openai_mandatory() -> bool:
    from app.services import openai_service

    return openai_service.openai_configured()


_OPENAI_REQUIRED_DETAIL = {
    "message": (
        "OpenAI es obligatorio para mensajes outbound. "
        "No usamos banco cold, plantillas ni piso CRM."
    ),
    "openai_required": True,
}


def block_outbound_template_fallback(*, channel: str | None = None) -> None:
    """Prohibido banco/plantilla/CRM en outbound (solo OpenAI). Tests: NEXUS_ALLOW_COLD_BANK=1."""
    import os

    if (os.getenv("NEXUS_ALLOW_COLD_BANK") or "").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    ):
        return
    from fastapi import HTTPException

    detail = dict(_OPENAI_REQUIRED_DETAIL)
    if channel:
        detail["channel"] = channel
    raise HTTPException(status_code=503, detail=detail)

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.schemas.mvp_outreach import SdrReasoningRead

Channel = str  # email | linkedin | whatsapp


OPENAI_FREE_FINAL_COPY_BANNER = (
    "ENTREGA FINAL (IA LIBRE):\n"
    "- Lo que devolvés en JSON es lo que lee el prospecto. Nexus NO reescribe, "
    "no compacta ni reordena tu copy después.\n"
    "- Poné en el prompt interno toda la calidad: canal, estructura, ficha del producto, "
    "CTA, retomo en follow-ups.\n"
    "- PROHIBIDO inventar hechos fuera de la ficha del producto / educación.\n"
    "- AISLAMIENTO: solo el producto de ESTA campaña; nunca otro cliente ni pitch Nexus genérico.\n"
)

# Misma estructura lógica en todos los canales; el separador cambia por canal.
OUTBOUND_STRUCTURE_PARTS = (
    "ESTRUCTURA OBLIGATORIA (mismo orden A→B→C→D en todos los canales; la CANTIDAD de texto en C "
    "cambia por canal):\n"
    "A) Saludo — «Hola [nombre],»\n"
    "B) Presentación — «Soy [nombre] de [marca].» (sin «Me presento», sin «¿cómo andás?»)\n"
    "C) Valor — en 1º toque: UNA idea continua «Vi que sos [rol] en [empresa], y con [producto]…» "
    "+ oferta de la ficha (email/LI: desarrollada; WA: 1–2 oraciones chat). "
    "PROHIBIDO cortar en «Vi que sos…,» + párrafo nuevo «Con [producto], y contamos…» "
    "(suena roto). PROHIBIDO inventar descripción de la empresa del prospecto.\n"
    "En follow-up: retomo del hilo + un ángulo nuevo (sin «Vi que sos…»)\n"
    "D) CTA — un solo pedido de reunión/llamada con ? y 2 opciones blandas (sin inventar día/hora)\n"
)

OUTBOUND_FORMAT_BY_CHANNEL = (
    "FORMATO POR CANAL — leé SOLO el bloque del canal que estás escribiendo:\n"
    "· EMAIL: JSON con subject + body. Body = correo (4 párrafos, valor desarrollado, ~70–110 palabras). "
    "Sin whatsapp_bubbles. Sin tono chat.\n"
    "· LINKEDIN: JSON subject=null, body = DM corto (4 párrafos, ~260–420 caracteres). "
    "Sin asunto en body. Sin burbujas WA. Sin longitud de mail.\n"
    "· WHATSAPP: JSON subject=null, whatsapp_bubbles obligatorio, body = join de burbujas. "
    "Chat corto (~35–70 palabras). Sin asunto. Sin párrafos de mail/LinkedIn.\n"
    "PROHIBIDO GLOBAL: pegar Subject:/Asunto: en body (salvo que el canal sea email y el asunto "
    "vaya en la clave subject del JSON, nunca como línea Subject: en body).\n"
)


def is_openai_outbound_passthrough(reasoning: "SdrReasoningRead | None") -> bool:
    if reasoning is None:
        return False
    bid = (getattr(reasoning, "bank_template_id", None) or "").strip()
    if not bid.startswith("openai_product"):
        return False
    return bool(getattr(reasoning, "sequence_guards_complete", False))


def openai_json_output_instruction(
    channel: Channel,
    *,
    first_touch: bool,
) -> str:
    ch = (channel or "").strip().lower()
    touch = "primer toque de secuencia" if first_touch else "follow-up de secuencia"
    from app.services.outbound_channel_contract import (
        outbound_channel_system_rules,
    )

    common = (
        f"{OPENAI_FREE_FINAL_COPY_BANNER}\n"
        f"{outbound_channel_system_rules(ch, first_touch=first_touch)}\n"
        f"{OUTBOUND_STRUCTURE_PARTS}\n"
        f"{OUTBOUND_FORMAT_BY_CHANNEL}\n"
        f"Respondé SOLO un JSON válido (sin markdown). Toque: {touch}.\n"
        "Claves: internal (campos de razonamiento), "
    )
    if ch == "email":
        return (
            common
            + "subject (obligatorio: gancho corto de VALOR del producto; "
            "prohibido solo «Propuesta para {empresa}»), "
            "body (4 párrafos con \\n\\n entre cada uno: A | B | C | D; "
            "C = valor completo de la ficha; D = CTA reunión con ?).\n"
        )
    if ch == "linkedin":
        touch_note = (
            "primer toque de secuencia"
            if first_touch
            else "follow-up de secuencia"
        )
        return (
            common
            + f"subject SIEMPRE null (LinkedIn no tiene asunto). body (toque: {touch_note}). "
            "PROHIBIDO Subject/Asunto en body. "
            "OBLIGATORIO exactamente 4 párrafos (\\n\\n): A | B | C | D — mensaje CORTO tipo DM. "
            "En 1º toque, C = UNA oración ancla+valor (no varios párrafos de producto). "
            "En follow-up, C = retomo + ángulo nuevo (sin «Vi que sos…»). "
            "D = CTA con 2 opciones blandas (esta semana o la próxima).\n"
        )
    # whatsapp
    if first_touch:
        return (
            common
            + "subject (null), body (join de burbujas con \\n\\n), "
            "whatsapp_bubbles (OBLIGATORIO: array de EXACTAMENTE 3 strings — "
            "burbuja1 = A+B (Hola + Soy, corto); burbuja2 = C (ancla+valor CONDENSADO: "
            "1–2 oraciones chat; misma oferta entendible pero MÁS CORTA que LinkedIn; "
            "si nombrás canales, todos en esa frase; PROHIBIDO cortar tras «email.»); "
            "burbuja3 = D (CTA corto con ?)). "
            "Sin clave sections; internal ultra breve.\n"
        )
    return (
        common
        + "subject (null), body (join burbujas con \\n\\n), "
        "whatsapp_bubbles (OBLIGATORIO 2–3 strings: cada string = una parte — "
        "típico: retomo (A+B) | ángulo nuevo (C) | CTA (D)).\n"
    )