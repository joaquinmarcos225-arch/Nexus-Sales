"""Tipo de oferta del producto (producto / servicio / patrocinio) → reglas en prompt OpenAI."""

from __future__ import annotations

import re
from typing import Any

from app.models.enums import OfferingKind

_KIND_ALIASES = {
    "producto": OfferingKind.product,
    "product": OfferingKind.product,
    "servicio": OfferingKind.service,
    "service": OfferingKind.service,
    "services": OfferingKind.service,
    "patrocinio": OfferingKind.sponsorship,
    "sponsorship": OfferingKind.sponsorship,
    "sponsor": OfferingKind.sponsorship,
}


def normalize_offering_kind(value: str | OfferingKind | None) -> OfferingKind:
    if isinstance(value, OfferingKind):
        return value
    raw = (value or "").strip().lower()
    if not raw:
        return OfferingKind.product
    if raw in {e.value for e in OfferingKind}:
        return OfferingKind(raw)
    return _KIND_ALIASES.get(raw, OfferingKind.product)


def offering_kind_from_mapping(product: dict[str, Any] | None) -> OfferingKind:
    if not product:
        return OfferingKind.product
    return normalize_offering_kind(product.get("offering_kind"))


def offering_kind_label(kind: OfferingKind | str | None) -> str:
    k = normalize_offering_kind(kind)
    return {
        OfferingKind.product: "Producto",
        OfferingKind.service: "Servicio",
        OfferingKind.sponsorship: "Patrocinio / sponsorship",
    }[k]


def offering_kind_prompt_block(kind: OfferingKind | str | None) -> str:
    """Bloque fijo para user/system prompt outbound."""
    k = normalize_offering_kind(kind)
    label = offering_kind_label(k)
    common = (
        f"TIPO DE OFERTA (ficha del producto — obligatorio): {label} ({k.value}).\n"
        "Redactá el mensaje acorde a este tipo; no lo trates como otro.\n"
    )
    if k == OfferingKind.product:
        return (
            common
            + "- Es un PRODUCTO (software, plataforma, herramienta).\n"
            "- Podés hablar de funcionalidades, uso, implementación, lo que hace la herramienta.\n"
            "- PROHIBIDO sonar a paquete de patrocinio o servicio profesional genérico si la ficha es producto.\n"
        )
    if k == OfferingKind.service:
        return (
            common
            + "- Es un SERVICIO (lo contratan / activan; no es «una plataforma que usás»).\n"
            "- Preferí: trabajamos con ustedes, activamos, acompañamos, implementamos, gestionamos.\n"
            "- PROHIBIDO: «nuestra plataforma», «el software», «la herramienta», «licencia» salvo que la ficha "
            "diga explícitamente que hay plataforma.\n"
            "- PROHIBIDO frase tipo «con {nombre}, nosotros ofrecemos…» como si fuera un objeto empaquetado; "
            "mejor «desde {nombre}» / «con {nombre} ayudamos a…».\n"
        )
    return (
        common
        + "- OFRECÉS PATROCINIO / SPONSORSHIP (derechos, branding en evento, contenido, hospitality en F1 u otro "
        "deporte). Lo que importa es el OFRECIMIENTO (qué activan las marcas), no empaquetar un «producto».\n"
        "- El nombre en ficha suele ser la línea o programa interno: NO hace falta martillarlo; podés no nombrarlo "
        "(0 menciones) si con la VP alcanza. Máximo 1 mención breve si suma contexto.\n"
        "- Escribí el valor como: qué obtiene la marca (visibilidad, paddock, contenido, relaciones con decisores), "
        "usando hechos de description / value_proposition.\n"
        "- PROHIBIDO: plataforma, software, licencia, login, dashboard.\n"
        "- PROHIBIDO encadenar nombre del programa + verbo de catálogo: «desde X habilitamos…», «con X ofrecemos "
        "patrocinio en F1…» (redundante si X ya dice patrocinio y suena a SKU).\n"
        "- PROHIBIDO repetir la idea «te ofrecemos ser sponsor / patrocinar la F1» dos veces en la misma oración.\n"
        "- Mejor tras la ancla: «…y trabajamos patrocinio en Fórmula 1: branding en gran premio, contenido y "
        "hospitality para…» (sin «desde {nombre comercial}» al inicio del valor).\n"
        "- PROHIBIDO meta-frases vacías: «por eso te contacto»; uní ancla y valor en la misma idea.\n"
    )


def offering_product_name_prompt_line(product: dict[str, Any] | None) -> str:
    """Instrucción de nombre en mensaje según tipo de oferta."""
    from app.services.outreach_display_names import product_outreach_display_name

    short = product_outreach_display_name((product or {}).get("name")) or (product or {}).get("name") or ""
    k = offering_kind_from_mapping(product)
    if k == OfferingKind.sponsorship:
        return (
            f"Nombre en ficha (línea/programa «{short or '—'}»): opcional en el mensaje (0 o 1 vez). "
            "Prioridad = explicar el patrocinio y el valor; no vender el nombre como producto."
        )
    if k == OfferingKind.service:
        return (
            f"Nombre comercial (máx. 1 vez en el mensaje): {short or '—'}. "
            "Es un servicio: no lo trates como software empaquetado."
        )
    return f"Nombre comercial (usar en el mensaje, máx. 1 vez): {short or '—'}"


def offering_first_touch_name_system_rule(product: dict[str, Any] | None) -> str:
    short = (product or {}).get("name") or ""
    k = offering_kind_from_mapping(product)
    if k == OfferingKind.sponsorship:
        return (
            "- PATROCINIO: no exijas nombrar «" + short + "»; 0 menciones está bien. "
            "Si lo nombrás, una sola vez y sin «desde/con {nombre} habilitamos/ofrecemos patrocinio…».\n"
        )
    return (
        "- Nombre comercial del producto: OBLIGATORIO exactamente 1 vez "
        f"(nombre corto «{short}»). "
        "PROHIBIDO 0 menciones y PROHIBIDO el título largo con |.\n"
    )


_SPONSOR_CON_OFRECEMOS = re.compile(
    r"(?is)\b(y\s+)?con\s+.+?\s+ofrecemos\b|\bnosotros\s+ofrecemos\s+oportunidades\s+de\s+patrocinio\b"
)
_SPONSOR_DESDE_NOMBRE_HABILITAMOS = re.compile(
    r"(?is)\bdesde\s+[^\n.]{0,80}\bhabilitamos\b"
)


def scrub_sponsorship_linkedin_body(body: str | None, product: dict[str, Any] | None) -> str:
    """
    Repara copy patrocinio que suena a SKU («con X ofrecemos espacios de patrocinio…»).
    No reemplaza generación OpenAI; corrección mecánica al mostrar/persistir.
    """
    if offering_kind_from_mapping(product) != OfferingKind.sponsorship:
        return (body or "").strip()
    text = (body or "").replace("\r\n", "\n").strip()
    if not text:
        return ""
    text = re.sub(
        r"(?is)(,\s*y\s+)con\s+[^,\n.]+?\s+ofrecemos\s+espacios\s+de\s+patrocinio\s+en\s+formula\s+1\s+que\s+",
        r"\1trabajamos patrocinio en Fórmula 1: ",
        text,
        count=1,
    )
    text = re.sub(
        r"(?is)(,\s*y\s+)con\s+[^,\n.]+?\s+ofrecemos\s+oportunidades\s+de\s+patrocinio\s+en\s+",
        r"\1trabajamos patrocinio en Fórmula 1: ",
        text,
        count=1,
    )
    text = re.sub(
        r"(?is)(,\s*y\s+)con\s+[^,\n.]+?\s+ofrecemos\s+",
        r"\1trabajamos patrocinio en Fórmula 1: ",
        text,
        count=1,
    )
    text = re.sub(
        r"(?is)\bnosotros\s+ofrecemos\s+oportunidades\s+de\s+patrocinio\s+en\s+formula\s+1\b",
        "trabajamos patrocinio en Fórmula 1",
        text,
        count=1,
    )
    text = re.sub(
        r"(?is),\s*y\s+con\s+[^,\n.]+,\s*nosotros\s+ofrecemos\s+espacios\s+de\s+patrocinio\s+en\s+formula\s+1\s+que\s+",
        ", y trabajamos patrocinio en Fórmula 1: ",
        text,
        count=1,
    )
    text = re.sub(
        r"(?is)\bnosotros\s+ofrecemos\s+espacios\s+de\s+patrocinio\s+en\s+formula\s+1\s+que\s+",
        "trabajamos patrocinio en Fórmula 1: ",
        text,
        count=1,
    )
    return text.strip()


def sponsorship_outbound_copy_needs_retry(body: str | None, product: dict[str, Any] | None) -> bool:
    """True si patrocinio suena a «producto con X ofrecemos patrocinio…»."""
    if offering_kind_from_mapping(product) != OfferingKind.sponsorship:
        return False
    text = (body or "").strip()
    if not text:
        return False
    if _SPONSOR_CON_OFRECEMOS.search(text):
        return True
    if re.search(r"(?is)\bnosotros\s+ofrecemos\s+espacios\s+de\s+patrocinio\b", text):
        return True
    if _SPONSOR_DESDE_NOMBRE_HABILITAMOS.search(text):
        return True
    from app.services.outreach_display_names import product_outreach_display_name

    short = product_outreach_display_name((product or {}).get("name")) or (product or {}).get("name") or ""
    low = text.lower()
    if short and short.lower() in low and re.search(r"(?i)\bofrecemos\b", text):
        if re.search(r"(?i)\bcon\s+" + re.escape(short[:12]), text):
            return True
    if "patrocinio" in short.lower() and re.search(r"(?i)oportunidades\s+de\s+patrocinio", text):
        return True
    return False


def sponsorship_openai_correction_prompt(*, product_name: str = "") -> str:
    label = (product_name or "").strip()
    forbid = f"«desde {label} habilitamos…»" if label else "«desde [nombre programa] habilitamos…»"
    return (
        "\n\nCORRECCIÓN OBLIGATORIA — PATROCINIO (ofrecimiento, no nombre-producto):\n"
        f"- PROHIBIDO: {forbid} / «con X ofrecemos patrocinio en F1…»\n"
        "- BIEN: «Vi que sos [rol] en [empresa], y trabajamos patrocinio en Fórmula 1: branding en "
        "gran premio, contenido y hospitality para conectar con decisores.»\n"
        "- El nombre del programa en ficha es opcional; no repitas patrocinio+F1 dos veces.\n"
    )


def sponsorship_first_touch_system_extra(product: dict[str, Any] | None) -> str:
    if offering_kind_from_mapping(product) != OfferingKind.sponsorship:
        return ""
    from app.services.outreach_display_names import product_outreach_display_name

    short = product_outreach_display_name((product or {}).get("name")) or (product or {}).get("name") or ""
    extra = (
        "\nPATROCINIO — prioridad OFRECIMIENTO (VP de la ficha), no el nombre como producto.\n"
        "MAL: «…y desde Patrocinio Formula 1 habilitamos paquetes de patrocinio en Formula 1…»\n"
        "BIEN: «…y trabajamos patrocinio en Fórmula 1: branding, contenido y hospitality en "
        "evento para marcas que buscan visibilidad global.»\n"
    )
    if short:
        extra += f"(Nombre en ficha «{short}»: opcional; si aparece, sin «desde {short} habilitamos…».)\n"
    return extra