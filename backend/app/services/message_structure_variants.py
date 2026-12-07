"""
Variantes de estructura outbound (primer toque + follow-up).

Selección automática y estable por prospecto/canal/campaña.
Bloques grandes editables — sin plantillas rígidas tipo
«ayudamos a equipos comerciales a {beneficio}».
"""

from __future__ import annotations

import hashlib
import re
from typing import Any, Literal

Channel = Literal["email", "linkedin", "whatsapp"]
FirstTouchVariant = Literal["problem_offer", "context_value", "direct_short", "sincere_fit"]
FollowUpVariant = Literal["soft_summary", "soft_invite"]

FIRST_TOUCH_VARIANTS: tuple[FirstTouchVariant, ...] = (
    "problem_offer",
    "context_value",
    "direct_short",
    "sincere_fit",
)
FOLLOW_UP_VARIANTS: tuple[FollowUpVariant, ...] = (
    "soft_summary",
    "soft_invite",
)

_FIRST_LABELS = {
    "problem_offer": "E1/L1/W1 — Problema → oferta → resultado → CTA",
    "context_value": "E2/L2/W2 — Contexto personalizado → valor → CTA",
    "direct_short": "E3/L3/W3 — Directo / corto → valor en una idea → CTA",
    "sincere_fit": "E4/L4/W4 — Producto → encaje sincero → CTA reunión humilde",
}
_FOLLOW_LABELS = {
    "soft_summary": "EF1/LF1/WF1 — Resumen corto + puerta abierta + quedo atento",
    "soft_invite": "EF2/LF2/WF2 — Invitación suave / pregunta + quedo atento",
}


def _stable_index(*, seed: str, n: int) -> int:
    if n <= 0:
        return 0
    digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()
    return int(digest[:12], 16) % n


def _seed_parts(
    *,
    prospect_id: int | str | None,
    channel: str,
    campaign_id: int | str | None = None,
    extra: str = "",
) -> str:
    pid = str(prospect_id if prospect_id is not None else "0")
    cid = str(campaign_id if campaign_id is not None else "0")
    ch = (channel or "email").strip().lower()
    return f"{pid}|{cid}|{ch}|{extra}"


def pick_first_touch_variant(
    *,
    channel: str,
    prospect_id: int | str | None = None,
    campaign_id: int | str | None = None,
) -> FirstTouchVariant:
    idx = _stable_index(
        seed=_seed_parts(
            prospect_id=prospect_id,
            channel=channel,
            campaign_id=campaign_id,
            extra="first",
        ),
        n=len(FIRST_TOUCH_VARIANTS),
    )
    return FIRST_TOUCH_VARIANTS[idx]


def pick_follow_up_variant(
    *,
    channel: str,
    prospect_id: int | str | None = None,
    campaign_id: int | str | None = None,
    step_day: int = 0,
) -> FollowUpVariant:
    # Semilla distinta al primer toque para no repetir siempre el mismo "estilo".
    idx = _stable_index(
        seed=_seed_parts(
            prospect_id=prospect_id,
            channel=channel,
            campaign_id=campaign_id,
            extra=f"follow|{int(step_day or 0)}",
        ),
        n=len(FOLLOW_UP_VARIANTS),
    )
    return FOLLOW_UP_VARIANTS[idx]


def _norm_channel(channel: str) -> Channel:
    ch = (channel or "email").strip().lower()
    if ch in ("linkedin", "li"):
        return "linkedin"
    if ch in ("whatsapp", "wa"):
        return "whatsapp"
    return "email"


def first_touch_structure_prompt(
    *,
    channel: str,
    variant: FirstTouchVariant,
    sender_name: str,
    brand_name: str,
    prospect_first_name: str,
    prospect_role: str = "",
    prospect_company: str = "",
) -> str:
    """Instrucciones de estructura para el LLM (bloques grandes, no slots chicos)."""
    ch = _norm_channel(channel)
    sender = (sender_name or "").strip() or "[nombre SDR]"
    brand = (brand_name or "").strip() or "[empresa]"
    first = (prospect_first_name or "").strip() or "[Nombre]"
    role = (prospect_role or "").strip() or "su rol"
    company = (prospect_company or "").strip() or "su empresa"
    label = _FIRST_LABELS[variant]

    common = f"""VARIANTE AUTOMÁTICA DE PRIMER TOQUE: {label}
Remitente: {sender} · Marca: {brand} · Prospecto: {first} ({role} · {company}).

REGLA CRÍTICA — BLOQUES GRANDES:
- NO uses plantillas rígidas con un hueco chico (PROHIBIDO: «Te escribo porque ayudamos a equipos comerciales a …»).
- Cada renglón de valor es un BLOQUE editable amplio: audiencia real, problema, producto y beneficio salen del PRODUCTO / ICP / research / rol-empresa del prospecto.
- No asumas «equipos comerciales» ni ninguna audiencia fija: usá la del producto/campaña/prospecto.
- VALOR = reescribí la ficha del producto en tus palabras (voz «nosotros…»), NUNCA copies
  value_proposition ni description literal ni casi literal. Sacá hechos concretos
  (%, canales, resultado medible) y redactalos conversacionalmente.
  PROHIBIDO conjugación rota («Con {{producto}} incrementa/automatiza…» → usá «incrementamos/automatizamos»).
  PROHIBIDO buzzwords vacíos («menos fricción operativa», «mejorar la eficiencia», «optimizar procesos»).
  PROHIBIDO que todos los mensajes repitan la misma explicación pegada de la ficha.
- Objetivo: agendar reunión breve. NUNCA cerrar la venta.
- sections.greeting: "Hola {first}," (o equivalente natural del canal).
- Firma email (si aplica): Saludos, {sender}
"""

    shape = f"""
ESTRUCTURA NEXUS (default — no la cambies salvo plantilla propia del SDR en Mi estilo):
sections.presentation: "Soy {sender} de {brand}. Vi que sos {role} de {company}."
sections.problem: vacío.
sections.solution: explicación clara del producto, voz «Nosotros…» (qué hace). Email 1–2 oraciones; LinkedIn 1; WhatsApp 1 corta.
sections.benefits: vacío.
sections.cta: UNA pregunta para agendar reunión/llamada breve (?).
body = greeting + presentation + solution + cta (+ firma email).
PROHIBIDO: «No te escribo solo», «sin forzar un encaje», «conocer un poco el contexto»,
«me pareció que esto les podría servir», «si estoy en lo correcto». El producto se explica.
Variante interna (solo CTA): {label}.
"""

    if ch == "email":
        length = (
            "Email: ideal 70-110 palabras (55-120 ok). SUBJECT breve, curiosidad, "
            "personalizado a la empresa del prospecto — sin spam.\n"
        )
    elif ch == "linkedin":
        length = (
            "LinkedIn: largo INTERMEDIO — más corto que email, más desarrollado que WhatsApp. "
            "Ideal ~260-420 caracteres (máx ~480). Sin subject.\n"
            "OBLIGATORIO: (1) «¿cómo estás?» o «¿cómo va?» en el renglón del saludo, tras una coma "
            "(«Hola Jorge, ¿cómo estás?»), no después de presentarte; "
            "(2) UNA línea de contexto humano sobre empresa/rol del prospecto "
            "(variada: «Vi [Empresa] y tu perfil como [rol]», «Te escribo por tu perfil como [rol] en [Empresa]» "
            "— NO repetir siempre «Te escribo por tu rol» ni «me pareció oportuno… por tu lugar como»; "
            "NO copies el headline de LinkedIn con la empresa pegada al cargo); "
            "(3) UNA oración de valor (producto una sola vez); (4) CTA reunión.\n"
            "PROHIBIDO nombrar la empresa del prospecto más de UNA vez.\n"
            "PROHIBIDO nombrar el producto más de UNA vez.\n"
            "Si ya dijiste que escribiste por mail/WhatsApp, NO vuelvas a nombrar el producto en esa frase.\n"
            "Presentación: «Soy {sender} de {brand}.» — no «Te contacto desde {brand}. Soy {sender}.»\n"
            "OBLIGATORIO párrafos cortos separados por línea en blanco.\n"
            "PROHIBIDO pegar o parafrasear casi literal la ficha Producto/servicio "
            "(value_proposition + description enteras). "
            "Reescribí valor conversacional. "
            "Si la ficha empieza con «Automatiza…», NO lo copies: "
            "decí p.ej. «Con {producto} automatizamos…» en una frase corta.\n"
        )
        length = length.replace("{sender}", sender).replace("{brand}", brand)
    else:
        length = (
            "WhatsApp: MÁS CORTO que LinkedIn. Informal, chill, según el país de Mi estilo. "
            "Ideal 20-35 palabras (máx ~45 / ~260 caracteres).\n"
            "OBLIGATORIO 2–3 micro-párrafos (línea en blanco): saludo; 1 idea de valor; CTA. "
            "PROHIBIDO párrafo muro y PROHIBIDO pegar la ficha de producto.\n"
        )

    return common + shape + length


def follow_up_structure_prompt(
    *,
    channel: str,
    variant: FollowUpVariant,
    step_day: int = 0,
) -> str:
    """Follow-up outbound (sin respuesta): modo despedida suave + «quedo atento»."""
    ch = _norm_channel(channel)
    label = _FOLLOW_LABELS[variant]
    day = f"Día {step_day}" if step_day else "seguimiento"

    base = f"""VARIANTE AUTOMÁTICA DE FOLLOW-UP ({day}): {label}
MODO DESPEDIDA SUAVE (sin respuesta previa):
- NO re-pitchear el producto completo del Día 1.
- NO culpar («¿revisaste mi mensaje?», «sin respuesta»).
- Cierre respetuoso: dejar la puerta abierta y terminar con «Quedo atento» (o «Quedo atento a lo que te quede mejor»).
- Objetivo sigue siendo agendar si hay interés; sin presión agresiva.
"""

    if ch == "email" and variant == "soft_summary":
        return (
            base
            + """
EMAIL · EF1 — Resumen corto + puerta abierta:
1–2 oraciones que retoman el hilo (ángulo de valor breve, editable; sin plantilla fija).
Luego: si le parece útil, coordinar reunión breve.
Cierre: Quedo atento.
50-90 palabras. Preferí mismo hilo (Re:).
"""
        )
    if ch == "email":
        return (
            base
            + """
EMAIL · EF2 — Pregunta suave + disponibilidad:
1 oración de contexto («te había escrito por…» — libre, sin audiencia fija).
Pregunta: ¿tiene sentido una llamada corta en los próximos días?
Cierre: Quedo atento a lo que te quede mejor.
50-90 palabras. Preferí mismo hilo (Re:).
"""
        )
    if ch == "linkedin" and variant == "soft_summary":
        return (
            base
            + """
LINKEDIN · LF1 — Cierre en una idea:
1–2 oraciones en 2 párrafos cortos: recordatorio breve + valor en una línea.
Si encaja, charla corta.
Cierre: Quedo atento.
180-400 caracteres. Más espacio que WhatsApp; sin muro de texto.
"""
        )
    if ch == "linkedin":
        return (
            base
            + """
LINKEDIN · LF2 — Invitación sin presión (NO binaria agresiva):
1 oración anclada al rol/empresa o al hilo (párrafo 1).
Invitar: cuando le venga bien, 10–15 min (párrafo 2).
Cierre: Quedo atento.
180-380 caracteres.
"""
        )
    if ch == "whatsapp" and variant == "soft_summary":
        return (
            base
            + """
WHATSAPP · WF1 — Último toque corto y chill:
«te escribo por última vez sobre esto» (o equivalente natural).
1 idea de valor/contexto editable.
Si sirve, agendar unos minutos.
Cierre: Quedo atento.
2 micro-párrafos (~15-35 palabras). MÁS corto que LinkedIn.
"""
        )
    return (
        base
        + """
WHATSAPP · WF2 — Directo, liviano y chill:
Pregunta corta: ¿te calza una charla corta esta semana?
Opcional: media oración de contexto solo si aporta.
Cierre: Quedo atento.
Máxima brevedad (2 micro-párrafos).
"""
    )


# ---------------------------------------------------------------------------
# Deterministic CRM / OpenAI-fallback bodies (misma familia de variantes)
# ---------------------------------------------------------------------------


def _vp_clause(product: dict[str, Any] | None) -> str:
    name = ((product or {}).get("name") or "nuestra solución").strip() or "nuestra solución"
    return _rewrite_product_value(product, product_name=name, channel="email")


def _clip_sentence(text: str, *, max_chars: int) -> str:
    """Recorte seguro: no cortar en coma ni dejar colas a medias (todos los canales)."""
    from app.services.linkedin_reply_compose import (
        _clip_complete_thought,
        _strip_dangling_tails,
        utterance_looks_truncated,
    )

    t = re.sub(r"\s+", " ", (text or "").strip()).rstrip(" .,;")
    if not t:
        return t
    if len(t) <= max_chars and not utterance_looks_truncated(t):
        return t
    # Misma política que réplicas: pensamiento completo > cupo estricto.
    out = _clip_complete_thought(t if t.endswith((".", "?", "!")) else t + ".", max_chars)
    out = out.rstrip()
    if utterance_looks_truncated(out):
        out = _strip_dangling_tails(out.rstrip(".!? ")) + "."
    return out.rstrip(" .,;")


def _strip_leading_product_name(text: str, product_name: str) -> str:
    from app.services.cold_message_bank import strip_filler_phrases

    t = strip_filler_phrases((text or "").strip())
    name = (product_name or "").strip()
    if name:
        t = re.sub(rf"^(?:con|desde|a\s+trav[eé]s\s+de)\s+{re.escape(name)}\s*,?\s*", "", t, flags=re.I)
    if name and t.lower().startswith(name.lower()):
        t = t[len(name) :].lstrip(" ,.-:")
    return t


# Frases de ficha que no deben llegar al mensaje (buzzwords / marketing interno).
# NO borrar «IA entrenada…»: es valor concreto del producto y al cortarlo queda
# conjugación rota («con entrenada»).
_GENERIC_FLUFF_RE = re.compile(
    r"\b(?:"
    r"reduc(?:iendo|e|ir)?\s+la\s+fricci[oó]n\s+operativa|"
    r"menos\s+fricci[oó]n\s+operativa|"
    r"mejorar(?:\s+la)?\s+eficiencia|"
    r"optimizar\s+(?:los\s+)?procesos|"
    r"automatizaci[oó]n\s+asistida|"
    r"control\s+humano|"
    r"plataforma\s+multicanal\s+de\s+outreach\s+comercial"
    r")\b[,.]?",
    re.I,
)

_BROKEN_VALUE_FRAGMENT_RE = re.compile(
    r"\b(?:con\s+entrenada|una\s+entrenada|por\s+entrenada)\b",
    re.I,
)

_THIRD_PERSON_START = re.compile(
    r"^(automatiza|orquesta|centraliza|integra|consolida|permite|reduce|"
    r"incrementa|aumenta|acelera|simplifica|facilita|genera|conecta|"
    r"organiza|gestiona|ofrece|ayuda|mejora|optimiza|elimina|ahorra|"
    r"multiplica|potencia|impulsa)\b",
    re.I,
)

_NOSOTROS_VERB = {
    "automatiza": "automatizamos",
    "orquesta": "orquestamos",
    "centraliza": "centralizamos",
    "integra": "integramos",
    "consolida": "consolidamos",
    "permite": "permitimos",
    "reduce": "reducimos",
    "incrementa": "incrementamos",
    "aumenta": "aumentamos",
    "acelera": "aceleramos",
    "simplifica": "simplificamos",
    "facilita": "facilitamos",
    "genera": "generamos",
    "conecta": "conectamos",
    "organiza": "organizamos",
    "gestiona": "gestionamos",
    "ofrece": "ofrecemos",
    "ayuda": "ayudamos",
    "mejora": "mejoramos",
    "optimiza": "optimizamos",
    "elimina": "eliminamos",
    "ahorra": "ahorramos",
    "multiplica": "multiplicamos",
    "potencia": "potenciamos",
    "impulsa": "impulsamos",
}


def _scrub_marketing_fluff(text: str) -> str:
    t = re.sub(r"\bmensajes\s+personalizados\s+generados\s+por\s+IA\b", "IA", text or "", flags=re.I)
    t = _GENERIC_FLUFF_RE.sub(" ", t)
    t = re.sub(r"\b(con|una|por)\s+entrenada\b", r"\1 IA entrenada", t, flags=re.I)
    t = re.sub(r"\s*,\s*,+", ", ", t)
    t = re.sub(r"\s{2,}", " ", t)
    t = re.sub(r"\s+,", ",", t)
    t = re.sub(r",\s*\.", ".", t)
    return t.strip(" ,.;")


def _has_broken_value_fragment(text: str | None) -> bool:
    return bool(_BROKEN_VALUE_FRAGMENT_RE.search(text or ""))


def _safe_linkedin_value_blurb(
    product: dict[str, Any] | None,
    *,
    product_name: str,
    seed: str = "",
) -> str:
    """
    Valor LinkedIn sin pegar ficha a medias.
    Oraciones completas (estilo SDR) — no scrap de VP.
    """
    name = (product_name or "Nexus Sales").strip() or "Nexus Sales"
    ficha = " ".join(
        str((product or {}).get(k) or "") for k in ("name", "description", "value_proposition")
    ).lower()
    if product and "nexus" not in ficha and not re.search(r"reuni|prospecci", ficha):
        return _rewrite_product_value(product, product_name=name, channel="linkedin", seed=seed)
    safe = [
        (
            f"Con {name} armamos la prospección y el contacto "
            "(mail, WhatsApp y LinkedIn) para conseguir más reuniones"
        ),
        (
            f"Con {name} centralizamos la prospección y el contacto "
            "para que consigan más reuniones comerciales"
        ),
        (
            f"Con {name} ayudamos a conseguir más reuniones "
            "con la prospección y el contacto en un solo lugar"
        ),
    ]
    idx = 0
    if seed:
        digest = 0
        for ch_i in seed.encode("utf-8"):
            digest = (digest * 31 + ch_i) & 0xFFFFFFFF
        idx = digest % len(safe)
    return safe[idx]


def _to_nosotros_verb(verb: str) -> str:
    key = (verb or "").lower()
    if key in _NOSOTROS_VERB:
        return _NOSOTROS_VERB[key]
    if key.endswith("a") and not key.endswith("amos"):
        return key[:-1] + "amos"
    if key.endswith("e") and not key.endswith(("emos", "imos")):
        return key[:-1] + "imos"
    return key


def _concrete_hooks(text: str) -> list[str]:
    """Saca ganchos concretos (%, canales, reuniones) sin pegar la ficha."""
    t = text or ""
    hooks: list[str] = []
    for m in re.finditer(r"\d{1,3}\s*%(?:\s*(?:a|y|-|–)\s*\d{1,3}\s*%)?", t, re.I):
        hooks.append(m.group(0).replace("–", "-"))
    low = t.lower()
    channels = [ch for ch in ("email", "linkedin", "whatsapp") if ch in low]
    if len(channels) >= 2:
        pretty = {"email": "email", "linkedin": "LinkedIn", "whatsapp": "WhatsApp"}
        hooks.append(", ".join(pretty[c] for c in channels))
    if re.search(r"\breuni(ones|ón|on)\b", t, re.I):
        hooks.append("más reuniones")
    if re.search(r"\bprospecci[oó]n\b", t, re.I):
        hooks.append("prospección")
    # dedupe preserving order
    seen: set[str] = set()
    out: list[str] = []
    for h in hooks:
        k = h.lower()
        if k not in seen:
            seen.add(k)
            out.append(h)
    return out


def _rewrite_product_value(
    product: dict[str, Any] | None,
    *,
    product_name: str,
    channel: str = "email",
    seed: str = "",
    explain_more: bool = False,
) -> str:
    """
    Reescribe el valor del producto en voz de SDR (nosotros…), sin copiar la ficha.
    Evita conjugaciones rotas («Con X incrementa…») y buzzwords vacíos.
    explain_more (1.er mail): usa la propuesta completa conjugada, sin recortarla a una frase corta.
    """
    ch = _norm_channel(channel)
    max_chars = 200 if ch == "email" else (170 if ch == "linkedin" else 150)
    if explain_more and ch == "email":
        max_chars = 320
    raw_vp = re.sub(r"\s+", " ", ((product or {}).get("value_proposition") or "").strip()).rstrip(".")
    raw_vp = _strip_leading_product_name(raw_vp, product_name)
    cleaned = _scrub_marketing_fluff(raw_vp)

    hooks = _concrete_hooks(cleaned) or _concrete_hooks(raw_vp)
    pct = next((h for h in hooks if "%" in h), "")
    channels = next(
        (h for h in hooks if "linkedin" in h.lower() or "whatsapp" in h.lower()),
        "",
    )

    # Variantes cortas ancladas a hechos concretos (no a la prosa de la ficha).
    variants: list[str] = []
    if pct and channels:
        variants.append(
            f"Con {product_name} automatizamos entre {pct} del trabajo manual de "
            f"prospección y contacto por {channels}"
        )
        variants.append(
            f"Con {product_name} bajamos el trabajo manual de outbound "
            f"(cerca de {pct}) unificando {channels}"
        )
    elif pct:
        variants.append(
            f"Con {product_name} automatizamos alrededor de {pct} de las tareas "
            "manuales de prospección outbound"
        )
    elif channels:
        variants.append(
            f"Con {product_name} centralizamos la prospección y el contacto por {channels} "
            "para agendar más reuniones"
        )
        variants.append(
            f"Con {product_name} orquestamos el outreach por {channels} "
            "sin perseguir cada lead a mano"
        )

    if re.search(r"\breuni", cleaned, re.I) or re.search(r"\breuni", raw_vp, re.I):
        variants.append(
            f"Con {product_name} ayudamos a conseguir más reuniones comerciales "
            "con menos seguimiento manual"
        )

    # Si quedó texto usable tras scrub: conjugar a «nosotros» (nunca pegar 3ª persona cruda).
    full_vp = ""
    if cleaned and len(cleaned) >= 18:
        m = _THIRD_PERSON_START.match(cleaned)
        if m:
            verb = _to_nosotros_verb(m.group(1))
            rest = cleaned[m.end() :].strip(" ,")
            if rest:
                full_vp = f"Con {product_name} {verb} {rest}"
                variants.append(full_vp)
        elif re.match(r"^[a-záéíóúñ]+(?:amos|emos|imos)\b", cleaned, re.I):
            rest = cleaned[0].lower() + cleaned[1:] if cleaned else cleaned
            full_vp = f"Con {product_name} {rest}"
            variants.append(full_vp)
        else:
            # Ficha descriptiva (ej. producto físico): no inventar pitch SaaS.
            low_c = cleaned[0].lower() + cleaned[1:] if cleaned else cleaned
            variants.append(f"Con {product_name} ofrecemos {low_c}")
            variants.append(f"{product_name}: {cleaned[0].upper() + cleaned[1:]}")

    if not variants:
        variants.append(
            f"Con {product_name} aportamos valor concreto según lo que necesitás"
        )

    idx = 0
    if seed and len(variants) > 1:
        digest = 0
        for ch_i in seed.encode("utf-8"):
            digest = (digest * 31 + ch_i) & 0xFFFFFFFF
        idx = digest % len(variants)
    blurb = full_vp if (explain_more and ch == "email" and full_vp) else variants[idx]
    # Seguridad: nunca dejar 3ª persona pegada tras «Con {producto}».
    bad = re.search(
        rf"^Con\s+{re.escape(product_name)}\s+"
        r"(automatiza|incrementa|aumenta|centraliza|reduce|permite|integra)\b",
        blurb,
        re.I,
    )
    if bad:
        blurb = re.sub(
            rf"(Con\s+{re.escape(product_name)}\s+){bad.group(1)}\b",
            rf"\1{_to_nosotros_verb(bad.group(1))}",
            blurb,
            count=1,
            flags=re.I,
        )
    return _clip_sentence(blurb, max_chars=max_chars)


def _how_clause(product: dict[str, Any] | None, *, product_name: str) -> str:
    """Una frase corta del mecanismo — nunca la ficha completa del producto."""
    return _rewrite_product_value(product, product_name=product_name, channel="linkedin")


def _outcome_clause(product: dict[str, Any] | None) -> str:
    name = ((product or {}).get("name") or "nuestra solución").strip() or "nuestra solución"
    return _rewrite_product_value(product, product_name=name, channel="email")


def _conversational_value_blurb(
    product: dict[str, Any] | None,
    *,
    product_name: str,
    channel: str,
    seed: str = "",
    explain_more: bool = False,
) -> str:
    """
    Valor corto para CRM/fallback: reescribe la ficha, no la pega.
    LinkedIn usa plantillas seguras (sin conjugaciones rotas).
    """
    if _norm_channel(channel) == "linkedin":
        return _safe_linkedin_value_blurb(
            product, product_name=product_name, seed=seed
        )
    return _rewrite_product_value(
        product,
        product_name=product_name,
        channel=channel,
        seed=seed,
        explain_more=explain_more,
    )


def _product_label(product: dict[str, Any] | None, *, brand: str) -> str:
    name = ((product or {}).get("name") or "").strip()
    if name:
        return name
    return brand or "nuestra solución"


def _cta_meeting() -> str:
    return "¿Te interesaría coordinar una reunión breve para ver si encaja?"


def build_first_touch_sections(
    *,
    channel: str,
    variant: FirstTouchVariant,
    prospect: dict[str, Any],
    campaign: dict[str, Any],
    product: dict[str, Any] | None,
) -> dict[str, str]:
    """Sections desde banco cold (callers legacy / CRM floor)."""
    from app.services.cold_message_bank import render_cold_bank_touch
    from app.services.outreach_display_names import (
        outreach_company_display,
        prospect_greeting_name,
        sender_first_name,
    )

    rendered = render_cold_bank_touch(
        channel=channel,
        prospect=prospect,
        campaign=campaign,
        product=product,
        prior_touches=[],
        first_touch=True,
        step_day=1,
    )
    first = prospect_greeting_name(prospect)
    sender = sender_first_name(
        campaign_sender=campaign.get("sender_name"),
        fallback="el equipo",
    )
    brand = ""
    for key in ("brand_name", "company_name", "seller_company_name"):
        brand = outreach_company_display(campaign.get(key)) or ""
        if brand:
            break
    if not brand:
        brand = "nuestro equipo"
    company = (prospect.get("company_name") or "tu empresa").strip()
    role = (prospect.get("role") or prospect.get("selling_to_role") or "").strip()
    product_name = ((product or {}).get("name") or "").strip() or brand
    ch = _norm_channel(channel)
    body = rendered.body
    lines = [ln.strip() for ln in body.splitlines() if ln.strip()]
    greeting = lines[0] if lines else (f"Hola {first}," if first else "Hola,")
    return {
        "greeting": greeting,
        "presentation": "",
        "problem": "",
        "solution": "",
        "benefits": "",
        "cta": "",
        "_role": role,
        "_product_name": product_name,
        "_company": company,
        "_sender": sender,
        "_brand": brand,
        "_variant": variant,
        "_channel": ch,
        "_bank_body": body,
        "_bank_id": rendered.template_id,
    }


def assemble_first_touch_body_from_sections(sections: dict[str, Any]) -> str:
    from app.services.outbound_text_normalize import normalize_outbound_email_body

    bank_body = str(sections.get("_bank_body") or "").strip()
    if bank_body:
        return normalize_outbound_email_body(bank_body)

    opening: list[str] = []
    for key in ("greeting", "presentation"):
        val = str(sections.get(key) or "").strip()
        if val:
            opening.append(val)
    value_bits: list[str] = []
    for key in ("problem", "solution", "benefits"):
        val = str(sections.get(key) or "").strip()
        if not val:
            continue
        value_bits.append(val if val.endswith((".", "?", "!")) else f"{val}.")
    parts: list[str] = []
    if opening:
        parts.append("\n".join(opening))
    if value_bits:
        parts.append("\n\n".join(value_bits))
    cta = str(sections.get("cta") or "").strip()
    if cta:
        parts.append(cta)
    return normalize_outbound_email_body("\n\n".join(parts))


def build_follow_up_body(
    *,
    channel: str,
    variant: FollowUpVariant,
    prospect: dict[str, Any],
    campaign: dict[str, Any] | None = None,
    product: dict[str, Any] | None = None,
    step_day: int = 0,
) -> str:
    """Follow-up desde el banco determinístico."""
    del variant
    from app.services.cold_message_bank import render_cold_bank_touch

    campaign = campaign or {}
    rendered = render_cold_bank_touch(
        channel=channel,
        prospect=prospect,
        campaign=campaign,
        product=product,
        prior_touches=[{"channel": channel, "body": "prior"}],
        first_touch=False,
        step_day=step_day,
    )
    return rendered.body

