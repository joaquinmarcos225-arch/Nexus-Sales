"""Regla 9 — asunto de email con valor del producto (no genérico frío).

Ej.: «Automatizá tu outbound» / «Propuesta breve: Automatizá tu outbound».
«Propuesta breve para {empresa}» solo, sin valor → se reescribe.
"""

from __future__ import annotations

import hashlib
import re

_GENERIC_SUBJECT_RE = re.compile(
    r"(?i)^\s*("
    r"seguimiento|consulta|ventas|hola|"
    r"una\s+idea(?:\s+para\s+.+)?|"
    r"idea\s+para\s+.+|"
    r"propuesta\s+breve(?:\s+para\s+.+)?|"
    r"propuesta\s+breve\s*:?\s*$|"
    r"automatizaci[oó]n\s+de\s+prospecci[oó]n\s+para\s+.+"
    r"|prospecci[oó]n(?:\s+manual)?\s+(?:en|para)\s+.+"
    r"|re:\s*.+"
    r")\s*$"
)

# Asunto genérico “{Producto} para {Empresa}” sin señal de valor.
_PRODUCT_FOR_COMPANY_RE = re.compile(
    r"(?i)^\s*.{2,40}\s+para\s+.{2,42}\s*$"
)

_VALUE_SIGNAL_RE = re.compile(
    r"(?i)\b("
    r"automatiz|outbound|prospecci|ahorr|reduc|tarea|manual|"
    r"secuen|multicanal|pipeline|conversi|entreg|env[ií]o|"
    r"log[ií]stic|costo|eficienc|agend|whatsapp|linkedin|"
    r"integr|orquest|centraliz|roi|simplific|aceler|digitaliz|"
    r"medible|firmas?|contratos?|hasta el \d+%|\d+\s*%"
    r")\b"
)

# Marca × empresa / «Producto para Empresa» sin beneficio claro.
_BRAND_X_COMPANY_RE = re.compile(
    r"(?i)(?:^|\s)[\wÁÉÍÓÚÑ][\wÁÉÍÓÚÑ.\-]{0,40}\s*[×x]\s*[\wÁÉÍÓÚÑ]"
)

_HOOK_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)automatiz\w*.{0,60}outbound"), "Automatizá tu outbound"),
    (re.compile(r"(?i)automatiz\w*.{0,60}prospecci"), "Automatizá tu prospección"),
    (re.compile(r"(?i)outbound\s+multicanal|multicanal.{0,40}outbound"), "Outbound multicanal"),
    (re.compile(r"(?i)60\s*%|90\s*%|tareas?\s+manual"), "Menos tareas manuales de outbound"),
    (re.compile(r"(?i)secuen\w*.{0,40}(email|linkedin|whatsapp)"), "Secuencias email + LinkedIn + WhatsApp"),
    (re.compile(r"(?i)entreg|env[ií]o|log[ií]stic|last\s*mile|uber\s*direct"), "Simplificá tus envíos"),
    (re.compile(r"(?i)costo|ahorr|reduc\w*\s+gasto"), "Bajá costos operativos"),
)

# Sin «Marca × empresa» ni «gancho para {empresa}»: el impacto es el beneficio.
_SUBJECT_SHAPES: tuple[str, ...] = (
    "{hook}",
    "Propuesta breve: {hook}",
    "Idea: {hook}",
)


def _product_blob(product: dict | None) -> str:
    if not product:
        return ""
    parts = [
        str(product.get("value_proposition") or ""),
        str(product.get("interpreted_summary") or ""),
        str(product.get("description") or ""),
        str(product.get("original_description") or ""),
        str(product.get("extracted_benefits") or ""),
        str(product.get("name") or ""),
    ]
    return "\n".join(p for p in parts if p.strip())


def _vos_imperative_from_vp(vp: str) -> str | None:
    """Extrae un imperativo voseo corto desde la VP (cualquier vertical)."""
    text = re.sub(r"\s+", " ", (vp or "").strip())
    if not text:
        return None

    pct_hi = 0
    for m in re.finditer(r"(?i)(\d+)\s*%", text):
        pct_hi = max(pct_hi, int(m.group(1)))
    verb = re.search(
        r"(?i)\b(automatiz\w*|centraliz\w*|reduc\w*|aceler\w*|digitaliz\w*|"
        r"simplific\w*|integr\w*|orquest\w*)\w*",
        text,
    )
    if verb and pct_hi >= 50:
        stem = verb.group(1).lower()
        if stem.startswith("automatiz"):
            return f"Automatizá tu outbound hasta el {pct_hi}%"
        if stem.startswith("reduc"):
            return f"Reducí costos hasta un {pct_hi}%"
        if stem.startswith("centraliz"):
            return f"Centralizá tu operación hasta el {pct_hi}%"

    m = re.match(r"(?i)ayudamos a .+? a (.+?)(?:\.|,|;|$)", text)
    if m:
        tail = m.group(1).strip()
        tail = re.sub(r"(?i)^llegar\b", "Llegá", tail)
        tail = re.sub(r"(?i)^centralizar\b", "Centralizá", tail)
        tail = re.sub(r"(?i)^automatizar\b", "Automatizá", tail)
        tail = re.sub(r"(?i)^reducir\b", "Reducí", tail)
        tail = re.sub(r"(?i)^acelerar\b", "Acelerá", tail)
        return tail[:48] if tail else None

    if verb:
        stem = verb.group(1).lower()
        if stem.startswith("automatiz"):
            return "Automatizá tu outbound al 100%" if pct_hi >= 90 else "Automatizá tu outbound"
        if stem.startswith("centraliz"):
            return "Centralizá tu operación en un solo lugar"
        if stem.startswith("simplific"):
            return "Simplificá tu operación diaria"

    return None


def short_value_subject_hook(product: dict | None) -> str:
    """Gancho corto de valor para asunto (máx ~48 chars), desde la ficha."""
    blob = _product_blob(product)
    for pat, hook in _HOOK_RULES:
        if pat.search(blob):
            return hook[:48]
    vp = str((product or {}).get("value_proposition") or "").strip()
    imp = _vos_imperative_from_vp(vp)
    if imp:
        return imp[:48]
    # Fallback: primeras palabras útiles de la VP / description (no nombre de producto solo).
    raw = vp or str((product or {}).get("description") or "").strip()
    if not raw or raw == str((product or {}).get("name") or "").strip():
        raw = str((product or {}).get("description") or "") or "Una idea breve"
    raw = re.sub(r"\s+", " ", raw).strip()
    raw = re.sub(
        r"(?i)^(con\s+\w+\s+|nosotros\s+|desde\s+\w+\s+|nuestra\s+plataforma\s+|ayudamos a .+? a )",
        "",
        raw,
    ).strip()
    words = raw.split()
    if not words:
        return "Una idea breve"
    clip = " ".join(words[:7])
    if len(clip) > 48:
        clip = clip[:45].rstrip() + "…"
    return clip[:1].upper() + clip[1:] if clip else "Una idea breve"


def subject_has_value_signal(subject: str) -> bool:
    return bool(_VALUE_SIGNAL_RE.search(subject or ""))


def is_weak_email_subject(subject: str | None, *, allow_re_thread: bool = False) -> bool:
    s = (subject or "").strip()
    if not s:
        return True
    if allow_re_thread and re.match(r"(?i)^re:\s*", s):
        return False
    if subject_has_value_signal(s):
        # «Propuesta breve: Automatizá…» OK
        return False
    if _GENERIC_SUBJECT_RE.match(s):
        return True
    # «Propuesta breve: {nombre de producto}» sin ángulo de valor → débil
    if re.match(r"(?i)^propuesta\s+breve\s*:", s):
        return True
    # "{Algo} para {Empresa}" sin señal de valor → débil
    if _PRODUCT_FOR_COMPANY_RE.match(s):
        return True
    if "×" in s or _BRAND_X_COMPANY_RE.search(s):
        return True
    if re.match(r"(?i)^[\wÁÉÍÓÚÑ][\w\s\-]{1,42}\s+x\s+[\wÁÉÍÓÚÑ]", s):
        return True
    return False


def build_value_email_subject(
    *,
    product: dict | None,
    company: str = "",
    seed: str = "",
) -> str:
    hook = short_value_subject_hook(product)
    idx = int(hashlib.md5((seed or hook).encode("utf-8")).hexdigest()[:8], 16) % len(
        _SUBJECT_SHAPES
    )
    shape = _SUBJECT_SHAPES[idx]
    out = shape.format(hook=hook).strip()
    return out[:72]


def enforce_value_email_subject(
    *,
    subject: str | None,
    product: dict | None,
    company: str = "",
    seed: str = "",
    sequence_first_touch: bool = True,
    channel: str = "email",
) -> str | None:
    """
    Email: si el asunto es genérico/frío, lo reemplaza por uno con valor del producto.
    En follow-ups con Re: se respeta el hilo.
    """
    ch = (channel or "").strip().lower()
    if ch and ch != "email":
        return subject
    allow_re = not sequence_first_touch
    if not is_weak_email_subject(subject, allow_re_thread=allow_re):
        return (subject or "").strip() or None
    return build_value_email_subject(product=product, company=company, seed=seed)


def email_subject_rules_for_prompt(product: dict | None) -> str:
    hook = short_value_subject_hook(product)
    return (
        "REGLA DURA ASUNTO EMAIL: el subject es el beneficio más fuerte de la ficha "
        "(imperativo corto, impactante), ej. «Automatizá tu outbound al 100%». "
        "PROHIBIDO: «Marca × empresa», «Producto para Empresa», solo nombre del producto, "
        "«Propuesta breve para {empresa}» sin valor. "
        f"Gancho sugerido desde la ficha: «{hook}». "
        "Variantes OK: el gancho solo, «Propuesta breve: {gancho}», «Idea: {gancho}».\n"
    )
