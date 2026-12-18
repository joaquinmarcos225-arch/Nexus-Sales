"""Lint y recorte de copy LinkedIn: empresa y producto, una vez cada uno."""

from __future__ import annotations

import re

from app.services.outreach_display_names import company_label_for_outreach

_SUBJECT_LINE_RE = re.compile(r"(?im)^(?:subject|asunto)\s*:\s*.+\s*$")

_OPORTUNO_RE = re.compile(
    r"(?i)me pareci[oó] oportuno escribirte por tu lugar como"
)
_TWO_BEAT_INTRO_RE = re.compile(
    r"(?i)te contacto desde [^.\n]+\.\s*soy [^.\n]+\."
)


def company_aliases(company: str | None) -> list[str]:
    """Formas con las que el copy puede nombrar la misma empresa."""
    raw = re.sub(r"\s+", " ", (company or "").strip())
    if not raw:
        return []
    label = company_label_for_outreach(raw) or raw
    out: list[str] = []
    for term in (raw, label):
        if term and term not in out:
            out.append(term)
    m = re.match(r"^([A-ZÁÉÍÓÚÑ0-9]{2,8})\s*[-–—|:]", raw)
    if m:
        acr = m.group(1)
        if acr not in out:
            out.append(acr)
    m2 = re.match(r"^(.+?)\s+([A-ZÁÉÍÓÚÑ]{2,8})$", raw)
    if m2:
        acr = m2.group(2)
        if acr not in out:
            out.append(acr)
    if label != raw:
        m3 = re.match(r"^(.+?)\s+([A-ZÁÉÍÓÚÑ]{2,8})$", label)
        if m3 and m3.group(2) not in out:
            out.append(m3.group(2))
        initials = "".join(w[0] for w in re.findall(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]+", label))
        if 2 <= len(initials) <= 8 and initials.upper() not in {a.upper() for a in out}:
            out.append(initials.upper())
    return out


def mention_count(text: str, terms: list[str]) -> int:
    """Apariciones no superpuestas; gana el término más largo."""
    low = text or ""
    if not low:
        return 0
    cleaned = [t.strip() for t in terms if t and len(t.strip()) >= 2]
    if not cleaned:
        return 0
    spans: list[tuple[int, int]] = []
    for term in sorted(set(cleaned), key=len, reverse=True):
        for m in re.finditer(rf"(?<!\w){re.escape(term)}(?!\w)", low, flags=re.I):
            start, end = m.span()
            if any(start < pe and end > ps for ps, pe in spans):
                continue
            spans.append((start, end))
    return len(spans)


def linkedin_copy_issues(
    text: str | None,
    *,
    company: str = "",
    product: str = "",
) -> list[str]:
    """Motivos por los que el mensaje de LinkedIn suena raro / repetido."""
    if not isinstance(text, str):
        return []
    body = text.strip()
    company = company if isinstance(company, str) else ""
    product = product if isinstance(product, str) else ""
    if not body:
        return []
    issues: list[str] = []
    if _OPORTUNO_RE.search(body):
        issues.append("linkedin: ancla robótica («me pareció oportuno… por tu lugar como»)")
    if _TWO_BEAT_INTRO_RE.search(body):
        issues.append("linkedin: presentación partida («Te contacto desde X. Soy Y.»)")
    product_name = (product or "").strip()
    if product_name and mention_count(body, [product_name]) >= 2:
        issues.append(f"linkedin: el producto «{product_name}» se nombra más de una vez")
    else:
        offered = _offered_product_name(body)
        if offered and mention_count(body, [offered]) >= 2:
            issues.append(f"linkedin: el producto «{offered}» se nombra más de una vez")
    aliases = company_aliases(company)
    if aliases and mention_count(body, aliases) >= 2:
        issues.append("linkedin: la empresa del prospecto se nombra más de una vez")
    return issues


def linkedin_copy_is_repetitive(
    text: str | None,
    *,
    company: str = "",
    product: str = "",
) -> bool:
    return bool(linkedin_copy_issues(text, company=company, product=product))


def strip_email_artifacts_from_linkedin_body(text: str | None) -> str:
    """Quita asunto de mail que la IA a veces pega en un DM de LinkedIn."""
    raw = (text or "").replace("\r\n", "\n").strip()
    if not raw:
        return ""
    lines = raw.split("\n")
    kept: list[str] = []
    for ln in lines:
        if _SUBJECT_LINE_RE.match(ln.strip()):
            continue
        kept.append(ln)
    out = "\n".join(kept).strip()
    return re.sub(r"\n{3,}", "\n\n", out)


def linkedin_body_looks_like_email(text: str | None) -> bool:
    """True si el copy no respeta formato DM (asunto, longitud, párrafos extra)."""
    body = (text or "").strip()
    if not body:
        return True
    if _SUBJECT_LINE_RE.search(body):
        return True
    if len(body) > 520:
        return True
    paras = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
    return len(paras) > 4


def collapse_linkedin_excess_paragraphs(text: str | None) -> str:
    """Reduce copy tipo email a 4 párrafos: A | B | C | D."""
    body = strip_email_artifacts_from_linkedin_body(text)
    paras = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
    if len(paras) <= 4:
        return body
    cta_idx = next((i for i in range(len(paras) - 1, -1, -1) if "?" in paras[i]), len(paras) - 1)
    cta = paras[cta_idx]
    a = paras[0] if paras else ""
    b = paras[1] if len(paras) > 1 else ""
    middle = paras[2:cta_idx] if cta_idx > 2 else []
    if not middle:
        return body
    anchor = next((p for p in middle if re.search(r"(?i)\bvi que sos\b", p)), middle[0])
    if len(middle) > 1:
        rest = " ".join(middle[1:])
        if rest and len(anchor) < 320:
            anchor = f"{anchor.rstrip('.!? ')}. {rest.strip()}"
    anchor = anchor.strip()
    if len(anchor) > 480:
        anchor = anchor[:477].rsplit(" ", 1)[0] + "…"
    parts = [p for p in (a, b, anchor, cta) if p]
    return "\n\n".join(parts[:4])


def finalize_linkedin_openai_body(text: str | None) -> str:
    """Post-IA: DM LinkedIn, no mail."""
    return collapse_linkedin_excess_paragraphs(text)


def apply_linkedin_openai_delivery_guards(
    text: str | None,
    *,
    product: dict | None = None,
    prior_touches: list | None = None,
) -> str:
    """
    Post-IA obligatorio en cola LinkedIn: tono patrocinio, CTA reunión, párrafos DM.
    Idempotente: se puede ejecutar en cada poll sin romper copy ya válido.
    """
    prod = dict(product or {})
    prior = list(prior_touches or [])
    body = finalize_linkedin_openai_body(text)
    if not body:
        return ""
    from app.services.product_offering import scrub_sponsorship_linkedin_body

    body = scrub_sponsorship_linkedin_body(body, prod)
    from app.services.sequence_close_guard import ensure_meeting_cta
    from app.services.sequence_cta_guard import (
        enforce_cta_repeat_limit,
        polish_outbound_meeting_cta,
        scheduling_agenda_cta_satisfied,
    )

    if scheduling_agenda_cta_satisfied(body):
        from app.services.sequence_cta_guard import strip_extraneous_outbound_meeting_ctas

        return strip_extraneous_outbound_meeting_ctas(
            split_linkedin_paragraphs_if_muro(body)
        ).strip()

    body = ensure_meeting_cta(body, prior_touches=prior)
    body = polish_outbound_meeting_cta(body)
    if prior:
        body = enforce_cta_repeat_limit(body=body, prior_touches=prior)
    body = split_linkedin_paragraphs_if_muro(body)
    return body.strip()


def polish_linkedin_outbound(
    text: str | None,
    *,
    company: str = "",
    product: str = "",
    sequence_first_touch: bool = False,
    anchor_bridge_seed: str = "",
) -> str:
    """
    Recorte mecánico: una mención de empresa, una de producto.
    No reescribe el mensaje entero; eso lo hace la generación.
    """
    if not isinstance(text, str):
        return text or ""
    body = finalize_linkedin_openai_body(text)
    company = company if isinstance(company, str) else ""
    product = product if isinstance(product, str) else ""
    if not body:
        return body
    label = company_label_for_outreach(company)
    raw = re.sub(r"\s+", " ", (company or "").strip())
    if raw and label and raw != label:
        body = re.sub(re.escape(raw), label, body, flags=re.I)

    product_name = (product or "").strip() or _offered_product_name(body)
    if product_name and mention_count(body, [product_name]) >= 2:
        body = _strip_product_from_retomo(body, product_name)
        if mention_count(body, [product_name]) >= 2:
            body = re.sub(
                rf"(?i)nosotros ofrecemos {re.escape(product_name)} para",
                "Ayudamos a",
                body,
                count=1,
            )

    body = re.sub(r"[ \t]+\n", "\n", body)
    body = re.sub(r" {2,}", " ", body)
    body = re.sub(r"\n{3,}", "\n\n", body)
    body = split_linkedin_paragraphs_if_muro(body)
    if sequence_first_touch:
        from app.services.sequence_anchor_bridge_guard import enforce_anchor_value_bridge

        body = enforce_anchor_value_bridge(
            body=body,
            sequence_first_touch=True,
            seed=anchor_bridge_seed or "li-polish",
        )
    return body.strip()


_CTA_SENTENCE_RE = re.compile(
    r"(?is)(¿[^?]*(?:agend|llamada|reuni|coordin|charla|videollamada)[^?]*\?)\s*$"
)


def split_linkedin_paragraphs_if_muro(text: str) -> str:
    """Si el mensaje es un solo bloque, parte en saludo | valor | CTA."""
    raw = (text or "").replace("\r\n", "\n").strip()
    if not raw or "\n\n" in raw:
        return raw
    if len(raw) < 180:
        return raw
    cta_m = _CTA_SENTENCE_RE.search(raw)
    if not cta_m:
        return raw
    cta = cta_m.group(1).strip()
    lead = raw[: cta_m.start()].strip()
    if not lead:
        return raw
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", lead) if s.strip()]
    if len(sents) < 2:
        return f"{lead}\n\n{cta}"
    opening = " ".join(sents[:2]).strip()
    middle = " ".join(sents[2:]).strip() if len(sents) > 2 else ""
    parts = [p for p in (opening, middle, cta) if p]
    return "\n\n".join(parts)


_GREETING_LINE_RE = re.compile(r"(?i)^(hola|buen|buenas|qu[eé]\s+tal)")


def _offered_product_name(text: str) -> str:
    m = re.search(
        r"(?i)(?:nosotros ofrecemos|con)\s+([A-ZÁÉÍÓÚÑ][\wÁÉÍÓÚÑáéíóúñ]+(?:\s+[A-ZÁÉÍÓÚÑ][\wÁÉÍÓÚÑáéíóúñ]+){0,3})\s+"
        r"(?:para|ayudamos|armamos|centralizamos|increment)",
        text or "",
    )
    return (m.group(1).strip() if m else "")


def _strip_product_from_retomo(text: str, product: str) -> str:
    escaped = re.escape(product)
    patterns = (
        rf"(?i)(te hab[ií]a escrito por \w+) sobre {escaped}\.?",
        rf"(?i)(retomo lo que te (?:dec[ií]a|comentaba)(?: por \w+)?) sobre {escaped}\.?",
        rf"(?i)(retomo el mail anterior) sobre {escaped}\.?",
        rf"(?i)(vuelvo sobre el mensaje anterior)(?: de {escaped})?\.?",
    )
    out = text
    for pat in patterns:
        out = re.sub(pat, r"\1.", out)
    return out
