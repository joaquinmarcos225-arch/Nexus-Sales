"""Regla 3b — puente ancla («Vi que sos…») → valor del producto.

En el 1º toque: no dejar ancla y valor cortados en párrafos secos.
Si detecta el corte, los une con puente natural. La IA no puede saltearlo.
"""

from __future__ import annotations

import re

_ANCHOR_PARA_RE = re.compile(
    r"(?is)^\s*("
    r"Vi que sos\b[^.!?\n]*[.!]?"
    r"|Vi que est[aá]s en\b[^.!?\n]*[.!]?"
    r"|Vi tu lugar como\b[^.!?\n]*[.!]?"
    r"|Me cruz[eé] con tu perfil\b[^.!?\n]*[.!]?"
    r")\s*$"
)

_VALUE_OPEN_RE = re.compile(
    r"(?i)^\s*("
    r"(?:nosotros\s+)?(?:con|desde)\b|"
    r"te\s+resumo\b|"
    r"en\s+la\s+pr[aá]ctica\b|"
    r"la\s+idea\b|"
    r"hoy\b|"
    r"lo\s+que\s+buscamos\b|"
    r"(?:nosotros\s+)?(?:habilitamos|automatizamos|ayudamos|centralizamos|orquestamos|facilitamos|unificamos|integrando)\b"
    r")"
)

# «Vi que sos X. Con Producto…» en el mismo párrafo (típico tras split_linkedin).
_INLINE_VI_QUE_VALUE_RE = re.compile(
    r"(?is)(\bVi que sos\b[^.!?\n]+[.!])\s+((?:nosotros\s+)?(?:con|desde)\b.+)$"
)

# «…, y con Nexus Sales.» sin verbo de oferta — tira la oferta al piso en el split WA.
_DANGLING_Y_CON_TAIL_RE = re.compile(
    r"(?is)(?:,\s*y\s+quer[ií]a\s+comentarte[^.!?]*)?\s*,\s*y\s+(?:con|desde)\s+[^.!?]+\.\s*$"
)


def _paras(body: str) -> list[str]:
    text = (body or "").replace("\r\n", "\n").strip()
    if not text:
        return []
    return [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]


def has_disconnected_anchor_value(body: str) -> bool:
    """True si hay ancla en un párrafo y valor en el siguiente, sin puente."""
    paras = _paras(body)
    for i in range(len(paras) - 1):
        if _ANCHOR_PARA_RE.match(paras[i]) and _VALUE_OPEN_RE.match(paras[i + 1]):
            return True
    # Misma línea / mismo párrafo: «Vi que sos X. Con Producto…» (punto + valor, sin conector)
    for para in paras:
        if _INLINE_VI_QUE_VALUE_RE.search(para):
            return True
    if re.search(
        r"(?i)\bVi que sos\b[^.!?\n]+[.!]\s+(?:nosotros\s+)?(?:con|desde)\b",
        body or "",
    ):
        return True
    return False


def _comma_bridge_anchor_value(anchor: str, value: str) -> str:
    """Puente ancla→valor sin romper copy IA («Con X contamos…»)."""
    a = (anchor or "").rstrip(".!? ,;").strip()
    v = (value or "").strip()
    if not a:
        return v
    if not v:
        return (anchor or "").strip()
    # Si el valor ya abre con Con/Desde producto, no forzar «, y con… contamos»
    # (eso generaba «Con Nexus Sales, y contamos» / gramática rota).
    if re.match(r"(?i)^(?:nosotros\s+)?(?:con|desde)\b", v):
        return f"{a}, y {v[0].lower() + v[1:] if v[0].isupper() else v}"
    if v[0].isupper():
        v = v[0].lower() + v[1:]
    return f"{a}, y {v}"


def _bridge_inline_vi_que_in_paragraphs(text: str, *, seed: str) -> str:
    """Une «Vi que sos…». + «Con Producto…» dentro del mismo párrafo."""
    paras = _paras(text)
    if not paras:
        return text
    out: list[str] = []
    for para in paras:
        m = _INLINE_VI_QUE_VALUE_RE.search(para)
        if not m:
            out.append(para)
            continue
        bridged = _comma_bridge_anchor_value(m.group(1).strip(), m.group(2).strip())
        out.append((para[: m.start()] + bridged + para[m.end() :]).strip())
    return "\n\n".join(out).strip()


def bridge_anchor_to_value_in_body(
    body: str,
    *,
    seed: str = "",
) -> str:
    """Une párrafos ancla→valor desconectados."""
    text = (body or "").replace("\r\n", "\n").strip()
    if not text:
        return text

    # Primero: cortes dentro del mismo párrafo (no los detecta _ANCHOR_PARA_RE).
    text = _bridge_inline_vi_que_in_paragraphs(text, seed=seed or "inline")

    paras = _paras(text)
    if len(paras) < 2:
        return text

    out: list[str] = []
    i = 0
    while i < len(paras):
        if (
            i + 1 < len(paras)
            and _ANCHOR_PARA_RE.match(paras[i])
            and _VALUE_OPEN_RE.match(paras[i + 1])
        ):
            bridged = _comma_bridge_anchor_value(paras[i], paras[i + 1])
            out.append(bridged)
            i += 2
            continue
        out.append(paras[i])
        i += 1
    return "\n\n".join(out).strip()


def strip_dangling_y_con_product_tail(text: str) -> str:
    """Quita «, y con Producto.» colgante si el párrafo aún no tiene oferta clara."""
    from app.services.sequence_first_touch_value_guard import body_has_clear_product_offer

    t = (text or "").strip()
    if not t or body_has_clear_product_offer(t):
        return t
    if not _DANGLING_Y_CON_TAIL_RE.search(t):
        return t
    new = _DANGLING_Y_CON_TAIL_RE.sub("", t).rstrip(" ,;")
    if new and not new.endswith((".", "!", "?")):
        new += "."
    return new.strip() or t


def repair_dangling_product_bridges_in_body(body: str) -> str:
    """Párrafo por párrafo: sin puentes muertos antes de compactar/partir burbujas."""
    paras = _paras(body)
    if not paras:
        return (body or "").strip()
    return "\n\n".join(strip_dangling_y_con_product_tail(p) for p in paras).strip()


def enforce_anchor_value_bridge(
    *,
    body: str,
    sequence_first_touch: bool,
    seed: str = "",
) -> str:
    """Solo en 1º toque: si ancla y valor están cortados, los conecta."""
    text = (body or "").strip()
    if not text or not sequence_first_touch:
        return text
    text = repair_dangling_product_bridges_in_body(text)
    if not has_disconnected_anchor_value(text):
        return text
    bridged = bridge_anchor_to_value_in_body(text, seed=seed)
    # Idempotente: una pasada extra por si quedó corte tras reordenar párrafos.
    if has_disconnected_anchor_value(bridged):
        bridged = bridge_anchor_to_value_in_body(bridged, seed=f"{seed}|2")
    return bridged


def anchor_bridge_rules_for_prompt(*, sequence_first_touch: bool) -> str:
    if not sequence_first_touch:
        return ""
    return (
        "REGLA DURA PUENTE ANCLA→VALOR: si usás «Vi que sos {rol} de/en {empresa}», "
        "lo que sigue tiene que conectar en la misma idea "
        "(ej. «Vi que sos {rol} en {empresa}, y con {producto}…»). "
        "PROHIBIDO corte seco: ancla sola + párrafo nuevo «Con {producto}…». "
        "No inventes dolores del rol.\n"
    )
