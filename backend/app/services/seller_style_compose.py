"""Compose determinístico guiado por ejemplos del SDR (sin LLM)."""

from __future__ import annotations

import re
from typing import Any

from app.models.campaign import Campaign
from app.models.prospect import Prospect
from app.models.user_outreach_style import UserOutreachStyle
from app.services.user_outreach_style import (
    examples_for_channel,
    extract_opening_lines,
    extract_question_cta,
)


def _pick_example(examples: list[str], seed: str) -> str:
    if not examples:
        return ""
    if len(examples) == 1:
        return examples[0]
    digest = 0
    for ch in (seed or "0").encode("utf-8"):
        digest = (digest * 31 + ch) % 0xFFFFFFFF
    return examples[digest % len(examples)]


def render_style_guided_linkedin(
    prospect: Prospect,
    campaign: Campaign,
    *,
    style: UserOutreachStyle,
) -> str | None:
    """
    Borrador LinkedIn basado en ejemplos del SDR + slots actuales.
    Retorna None si no hay ejemplos LinkedIn.
    """
    from app.services.openai_outbound_free import outbound_openai_mandatory

    if outbound_openai_mandatory():
        return None

    examples = examples_for_channel(style, "linkedin")
    if not examples:
        return None

    from app.services.linkedin_assisted_service import _crm_only_linkedin_draft

    base = _crm_only_linkedin_draft(prospect, campaign)
    ref = _pick_example(examples, f"{getattr(prospect, 'id', 0)}|{getattr(campaign, 'id', 0)}")
    opening = extract_opening_lines(ref, max_lines=2)
    cta = extract_question_cta(ref)

    lines = [ln.strip() for ln in base.splitlines()]
    if not lines:
        return base

    # Saludo / presentación: conservar estructura del ejemplo si empieza con Hola.
    if opening:
        greeting = _greeting_with_prospect_name(opening[0], lines[0])
        if greeting and _GREETING_NAME_RE.match(lines[0]):
            lines[0] = greeting

    # Valor: si el ejemplo tiene párrafo medio largo, usarlo como guía de extensión
    ref_paras = [p.strip() for p in ref.split("\n\n") if p.strip()]
    if len(ref_paras) >= 3:
        mid = ref_paras[1:-1]
        if mid and len(lines) >= 4:
            from app.services.outreach_human_anchor import has_outreach_human_anchor

            anchor_idx = next(
                (i for i, ln in enumerate(lines) if has_outreach_human_anchor(ln)),
                2,
            )
            cta_idx = next(
                (i for i, ln in enumerate(lines) if "?" in ln),
                len(lines) - 1,
            )
            if cta_idx > anchor_idx + 1:
                # Solo ajustar CTA; el cuerpo CRM ya está alineado al estilo acordado
                pass

    if cta:
        for i in range(len(lines) - 1, 0, -1):
            if "?" in lines[i]:
                lines[i] = cta
                break
        else:
            lines.extend(["", cta])

    return "\n".join(lines).strip()


def seller_template_for_channel(
    style: UserOutreachStyle | None,
    channel: str,
    seed: str = "",
    *,
    first_touch: bool = True,
    step_day: int = 0,
) -> str | None:
    """Ejemplo del SDR (primer contacto o seguimiento, según el toque) que se usa como estructura."""
    from app.services.seller_style_templates import example_kind

    wanted = "cold" if first_touch else "fu"
    from app.services.seller_style_ai import templated_example

    templates = [ex for ex in examples_for_channel(style, channel) if example_kind(ex) == wanted]
    if not templates:
        return None
    return templated_example(style, _pick_example(templates, f"{seed}|{step_day}"))


_GREETING_NAME_RE = re.compile(
    r"^(hola|buen d[ií]a|buenas tardes|buenas|buenos d[ií]as|qu[ée] tal)(\s+)([A-ZÁÉÍÓÚÑ][\wáéíóúñ]*)",
    re.I,
)


def _greeting_with_prospect_name(example_greeting: str, bank_greeting: str) -> str | None:
    """Saludo del ejemplo con el nombre del prospecto actual (nunca el nombre del ejemplo)."""
    bank = _GREETING_NAME_RE.match(bank_greeting or "")
    ex = _GREETING_NAME_RE.match(example_greeting or "")
    if not ex:
        return None
    if not bank:
        return f"{ex.group(1)}{example_greeting[ex.end():]}".strip()
    return f"{ex.group(1)}{ex.group(2)}{bank.group(3)}{example_greeting[ex.end():]}"


def render_style_guided_cold_body(
    *,
    channel: str,
    body: str,
    style: UserOutreachStyle | None,
    seed: str = "",
    first_touch: bool = True,
    known_terms: tuple[str, str, str] = ("", "", ""),
) -> str:
    """
    Ajusta saludo/CTA de un body cold bank según ejemplos del canal (mismo tipo de toque).
    Un CTA que nombra otra empresa/producto se descarta.
    """
    if style is None:
        return body
    from app.services.seller_style_templates import example_kind, line_is_portable

    wanted = "cold" if first_touch else "fu"
    examples = [ex for ex in examples_for_channel(style, channel) if example_kind(ex) == wanted]
    if not examples:
        return body
    ref = _pick_example(examples, seed)
    sender, brand, product = known_terms
    opening = extract_opening_lines(ref, max_lines=1)
    cta = extract_question_cta(ref)
    if cta and not line_is_portable(cta, sender=sender, brand=brand, product=product):
        cta = None
    lines = [ln.rstrip() for ln in (body or "").strip().splitlines()]
    if not lines:
        return body
    if opening:
        greeting = _greeting_with_prospect_name(opening[0], lines[0])
        if greeting and _GREETING_NAME_RE.match(lines[0]):
            lines[0] = greeting
    if cta:
        for i in range(len(lines) - 1, 0, -1):
            if "?" in lines[i]:
                lines[i] = cta
                return "\n".join(lines)
        lines.extend(["", cta])
    return "\n".join(lines)
