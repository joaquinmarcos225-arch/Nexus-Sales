"""Reglas outbound en copy del banco cold (fallback compartido entre canales)."""

from __future__ import annotations

import re

# Frases legacy prohibidas por reglas de producto (presentación / valor / CTA).
_LEGACY_HOOK_SENTENCE_RE = re.compile(
    r"(?im)"
    r"te escribo porque me interesa entender[^.?\n]*\.?\s*"
    r"|no te escribo solo para presentarte[^.?\n]*\.?\s*"
    r"|me interesa conocer un poco el contexto[^.?\n]*\.?\s*"
    r"|quiero entender si \{?producto\}?[^.?\n]*\.?\s*"
    r"|no busco cerrar nada por mail[^.?\n]*\.?\s*"
)
_WEAK_CTA_RE = re.compile(
    r"(?im)"
    r"si te parece,\s*¿podemos charlar un rato[^?]*\?"
    r"|¿te parece útil una charla corta\?"
    r"|¿hablamos un rato\?"
)
_HOW_ARE_YOU_RE = re.compile(
    r"(?i)¿\s*(?:cómo estás|como estas|qué tal)\s*\?\s*"
)
_BROKEN_VALOR_BRIDGE_RE = re.compile(
    r"(?i)([.!])\s+(con esto\s+automatiz)"
)


_WA_FILLER_STANDALONE_RE = re.compile(
    r"(?im)^\s*quer[ií]a\s+(?:contactarte|comentarte)\b[^.!?\n]*[.!?]?\s*$"
)
_WA_FILLER_INLINE_CLAUSE_RE = re.compile(
    r"(?i)\s+y\s+quer[ií]a\s+(?:contactarte|comentarte)\b[^,.]*"
)


def enforce_bank_outbound_quality(body: str) -> str:
    """Idempotente: limpia plantillas cold viejas sin depender de OpenAI."""
    text = (body or "").replace("\r\n", "\n")
    text = _WA_FILLER_INLINE_CLAUSE_RE.sub("", text)
    text = "\n".join(
        ln
        for ln in text.split("\n")
        if not _WA_FILLER_STANDALONE_RE.match(ln.strip())
    ).strip()
    if not text:
        return text

    # Lista multicanal mal puntuada («email. LinkedIn») → coma.
    text = re.sub(
        r"(?i)\b(email|mail|linkedin|whatsapp)\.\s+(LinkedIn|WhatsApp|Email)\b",
        r"\1, \2",
        text,
    )
    text = _HOW_ARE_YOU_RE.sub("", text)
    text = _LEGACY_HOOK_SENTENCE_RE.sub("", text)
    text = _BROKEN_VALOR_BRIDGE_RE.sub(r", y \2", text)

    if _WEAK_CTA_RE.search(text):
        text = _WEAK_CTA_RE.sub(
            "¿Podemos agendar una llamada breve esta semana o la próxima?",
            text,
            count=1,
        )

    # «…algo concreto.» suelto antes del valor → sacar (el valor va en el bloque siguiente).
    text = re.sub(
        r"(?i)(?:desde\s+[\wÁÉÍÓÚÑ][\wÁÉÍÓÚÑ.\s-]{1,48}\s+)?podemos facilitar(?:les|te)? algo concreto\.\s*",
        "",
        text,
    )
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r" +\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def mandatory_outbound_polish(
    *,
    subject: str | None,
    body: str,
    channel: str,
    product: dict | None,
    company: str = "",
    seed: str = "",
    sequence_first_touch: bool,
) -> tuple[str | None, str]:
    """
    Paso final idempotente (siempre, incluso si el borrador venía de caché).
    Asunto con valor + cuerpo sin plantillas legacy del banco.
    """
    from app.services.openai_outbound_free import outbound_openai_mandatory

    if outbound_openai_mandatory():
        return subject, body

    ch = (channel or "").strip().lower()
    out_body = enforce_bank_outbound_quality(body)
    if sequence_first_touch:
        from app.services.sequence_anchor_bridge_guard import (
            enforce_anchor_value_bridge,
            repair_dangling_product_bridges_in_body,
        )

        out_body = repair_dangling_product_bridges_in_body(out_body)
        from app.services.sequence_cta_guard import enforce_one_meeting_cta_per_message
        from app.services.sequence_first_touch_value_guard import (
            body_has_clear_product_offer,
            enforce_first_touch_product_offer,
        )

        if not body_has_clear_product_offer(out_body):
            out_body = enforce_first_touch_product_offer(
                body=out_body,
                product=product,
                sequence_first_touch=True,
                seed=f"{seed}|ft-offer",
            )
        out_body = enforce_anchor_value_bridge(
            body=out_body,
            sequence_first_touch=True,
            seed=f"{seed}|anchor",
        )
        from app.services.sequence_close_guard import ensure_meeting_cta

        out_body = ensure_meeting_cta(out_body, prior_touches=None)
        out_body = enforce_one_meeting_cta_per_message(out_body)
    out_subj = subject
    if ch == "email" and sequence_first_touch:
        from app.services.sequence_email_subject_guard import enforce_value_email_subject

        out_subj = enforce_value_email_subject(
            subject=out_subj,
            product=product,
            company=company,
            seed=seed or "subject-final",
            sequence_first_touch=True,
            channel="email",
        )
    return out_subj, out_body