"""WA: nombre corto de producto + split de explicaciones largas."""

from __future__ import annotations

from app.services.outreach_display_names import scrub_piped_product_title_in_body
from app.services.whatsapp_meow_sequence import split_whatsapp_default_bubbles


def test_scrub_piped_product_title_in_body():
    long_name = (
        "Contractia | Plataforma integral de gestión documental y firma "
        "electrónica y digital"
    )
    body = (
        f"Vi que sos COO de Costguard, y con {long_name} sabemos que el "
        "desafío no está solamente en firmar digitalmente."
    )
    out = scrub_piped_product_title_in_body(body, product_name=long_name)
    assert "Contractia |" not in out
    assert "Plataforma integral" not in out
    assert "con Contractia sabemos" in out


def test_split_whatsapp_long_explanation_at_colon():
    body = (
        "Vi que sos COO de Costguard, y con Contractia sabemos que el desafío "
        "no está solamente en firmar digitalmente, sino en todo lo que sucede "
        "antes y después: aprobaciones internas, seguimiento de pendientes, "
        "coordinación entre áreas, validación de identidad y resguardo de la "
        "documentación."
    )
    parts = split_whatsapp_default_bubbles(body)
    assert len(parts) >= 2
    assert "Contractia |" not in " ".join(parts)
    assert parts[0].rstrip().endswith(".")
    assert "aprobaciones" in parts[1].lower() or "Aprobaciones" in parts[1]


def test_whatsapp_cold_packs_anchor_offer_cta_max_five():
    """Cold WA: saludo+soy | ancla | oferta corta | CTA (≤5; sin pitch triple)."""
    body = (
        "Hola Ivan,\n\n"
        "Soy Joaquin de CostGuard.\n\n"
        "Vi que sos COO en CostGuard, y entendemos que en organizaciones con "
        "múltiples áreas involucradas es fundamental mejorar el flujo documental.\n\n"
        "Contamos con una plataforma que unifica y automatiza el proceso completo "
        "de documentos y firmas electrónicas.\n\n"
        "Conectándose con las herramientas que ya utilizan para disminuir las "
        "tareas manuales y los gastos asociados.\n\n"
        "Con Contractia lo resolvemos de forma concreta.\n\n"
        "¿Podemos agendar una llamada breve esta semana o la próxima para "
        "conversar sobre esto?"
    )
    parts = split_whatsapp_default_bubbles(body)
    assert 3 <= len(parts) <= 5
    assert "Hola Ivan" in parts[0]
    assert "Soy Joaquin" in parts[0]
    assert "flujo documental" in parts[1].lower()
    # Oferta presente y corta (sin Conectándose / coletilla débil).
    joined_mid = " ".join(parts[1:-1])
    assert "unifica" in joined_mid.lower() or "Contractia" in joined_mid
    assert len(parts) <= 4
    assert "?" in parts[-1]
    assert "agendar" in parts[-1].lower() or "llamada" in parts[-1].lower()


def test_compact_whatsapp_first_touch_keeps_short_offer():
    from app.services.lead_sourcing.sdr_playbook_outreach import (
        compact_whatsapp_first_touch_body,
    )

    body = (
        "Hola Ivan,\n\nSoy Joaquin de CostGuard.\n\n"
        "Vi que sos COO en CostGuard, y es clave mejorar el flujo documental.\n\n"
        "Contamos con una plataforma que unifica documentos y firmas.\n\n"
        "Conectándose con las herramientas que ya usan.\n\n"
        "¿Podemos agendar una llamada breve esta semana?"
    )
    out = compact_whatsapp_first_touch_body(body)
    paras = [p for p in out.split("\n\n") if p.strip()]
    assert len(paras) == 4
    assert "flujo documental" in paras[1].lower()
    assert "unifica" in paras[2].lower()
    assert "Conectándose" not in out
    assert "?" in paras[3]


def test_clip_whatsapp_offer_does_not_truncate():
    from app.services.lead_sourcing.sdr_playbook_outreach import (
        _clip_whatsapp_offer_words,
    )

    long_offer = (
        "Contamos con una plataforma que unifica y automatiza el proceso completo "
        "de documentos y firmas electrónicas conectándose además con todas las "
        "herramientas internas para bajar costos operativos de forma concreta."
    )
    out = _clip_whatsapp_offer_words(long_offer, max_words=25)
    assert out == long_offer
    assert "herramientas internas" in out


def test_compact_whatsapp_keeps_second_sentence_after_email():
    from app.services.lead_sourcing.sdr_playbook_outreach import (
        compact_whatsapp_first_touch_body,
    )

    s1 = (
        "Vi que sos COO de CostGuard, y con Nexus Sales reducimos entre el 60% y 90% "
        "de las tareas manuales en prospección outbound unificando email."
    )
    s2 = "LinkedIn y WhatsApp en un solo proceso con IA."
    body = f"Hola Ivan,\n\nSoy Joaquin de CostGuard.\n\n{s1}\n\n{s2}\n\n¿Podemos agendar?"
    out = compact_whatsapp_first_touch_body(body)
    assert "linkedin" in out.lower() and "whatsapp" in out.lower()


def test_whatsapp_does_not_split_email_before_linkedin():
    body = (
        "Hola Ivan,\n\n"
        "Soy Joaquin de CostGuard.\n\n"
        "Vi que sos COO en CostGuard, y simplificamos gran parte del trabajo manual "
        "de prospección outbound al combinar email. LinkedIn y WhatsApp en un solo "
        "proceso para que tu equipo se concentre únicamente en los prospectos que "
        "realmente muestran interés.\n\n"
        "¿Podemos agendar una llamada breve esta semana o la próxima?"
    )
    parts = split_whatsapp_default_bubbles(body)
    assert len(parts) <= 4
    assert not any(p.strip().startswith("LinkedIn") for p in parts), (
        f"burbuja suelta con LinkedIn: {parts!r}"
    )
    mid = " ".join(parts[1:-1]).lower()
    assert "email" in mid and "linkedin" in mid and "whatsapp" in mid


def test_split_whatsapp_send_injects_cta_when_missing():
    from app.services.whatsapp_meow_sequence import (
        _ensure_whatsapp_outbound_cta,
        _is_whatsapp_cta_bubble,
        merge_channel_list_paragraphs_in_body,
        split_whatsapp_default_bubbles,
    )

    body = (
        "Hola Ivan,\n\n"
        "Soy Joaquin de CostGuard.\n\n"
        "Vi que sos COO.\n\n"
        "Nos dedicamos a automatizar la prospección integrando email, LinkedIn y WhatsApp."
    )
    t = _ensure_whatsapp_outbound_cta(body)
    parts = split_whatsapp_default_bubbles(
        merge_channel_list_paragraphs_in_body(t), pack_cold=True
    )
    assert len(parts) >= 3
    assert _is_whatsapp_cta_bubble(parts[-1])


def test_split_whatsapp_keeps_email_linkedin_together_on_resend():
    """Reenvío al mismo prospecto: merge + pack prod-like, sin cortar multicanal."""
    body = (
        "Hola Ivan,\n\n"
        "Soy Joaquin de CostGuard.\n\n"
        "Vi que sos COO en CostGuard, y automatizamos prospección unificando email.\n\n"
        "LinkedIn y WhatsApp en un solo proceso con IA.\n\n"
        "¿Podemos fijar una llamada breve esta semana o la próxima?"
    )
    from app.services.whatsapp_meow_sequence import (
        merge_channel_list_paragraphs_in_body,
        split_whatsapp_default_bubbles,
    )

    parts = split_whatsapp_default_bubbles(
        merge_channel_list_paragraphs_in_body(body), pack_cold=True
    )
    joined_mid = " ".join(parts[1:-1]).lower()
    assert "email" in joined_mid and "linkedin" in joined_mid
    assert "?" in parts[-1]


def test_plan_whatsapp_cold_one_value_bubble_no_email_linkedin_split():
    """Regresión 2:47 — no partir «unificar email.» / «LinkedIn…» en burbujas distintas."""
    body = (
        "Hola Ivan,\n\n"
        "Soy Joaquin de CostGuard.\n\n"
        "Vi que sos COO en CostGuard, y facilitamos entre 60% y 90% de las actividades "
        "manuales de prospección outbound al unificar email. LinkedIn y WhatsApp en un "
        "solo proceso con IA, permitiendo que el equipo actúe solo cuando el prospecto "
        "demuestra interés genuino.\n\n"
        "¿Podemos coordinar una llamada breve esta semana o la próxima?"
    )
    from app.services.whatsapp_meow_sequence import plan_whatsapp_cold_bubbles

    parts = plan_whatsapp_cold_bubbles(body)
    assert len(parts) == 3
    assert "Hola Ivan" in parts[0] and "Soy Joaquin" in parts[0]
    mid = parts[1].lower()
    assert "email" in mid and "linkedin" in mid and "whatsapp" in mid
    assert "?" in parts[2]


def test_whatsapp_does_not_drop_offer_after_dangling_y_con_product():
    """«…y con Nexus Sales.» en ancla no puede comerse la oración de oferta."""
    body = (
        "Hola Ivan,\n\n"
        "Soy Joaquin de CostGuard.\n\n"
        "Vi que sos COO en CostGuard y quería comentarte algo que puede ser útil, "
        "y con Nexus Sales.\n\n"
        "Automatizamos la prospección outbound con email, LinkedIn y WhatsApp "
        "para que tu equipo se enfoque en quienes responden.\n\n"
        "¿Podemos coordinar una llamada breve esta semana o la próxima?"
    )
    from app.services.sequence_bank_copy_guard import mandatory_outbound_polish

    product = {
        "name": "Nexus Sales",
        "value_proposition": (
            "Automatizamos la prospección outbound con email, LinkedIn y WhatsApp."
        ),
    }
    _, out = mandatory_outbound_polish(
        subject=None,
        body=body,
        channel="whatsapp",
        product=product,
        company="CostGuard",
        seed="regression|dangling-y-con",
        sequence_first_touch=True,
    )
    parts = split_whatsapp_default_bubbles(out)
    mid = " ".join(parts[1:-1]).lower()
    assert "automatis" in mid or "outbound" in mid or "prospecci" in mid
    assert not mid.rstrip().endswith("y con nexus sales.")


def test_whatsapp_mandatory_polish_fixes_anchor_only_cold():
    """Regresión: ancla «Vi que sos…» sola + CTA (sin valor) → se repara."""
    from app.services.sequence_bank_copy_guard import mandatory_outbound_polish
    from app.services.sequence_first_touch_value_guard import body_has_clear_product_offer

    body = (
        "Hola Ivan,\n\n"
        "Soy Joaquin de CostGuard.\n\n"
        "Vi que sos COO de CostGuard.\n\n"
        "¿Podemos agendar una llamada breve esta semana o la próxima?"
    )
    product = {
        "name": "Nexus Sales",
        "value_proposition": (
            "Automatizamos la prospección outbound combinando email, LinkedIn y WhatsApp."
        ),
    }
    _, out = mandatory_outbound_polish(
        subject=None,
        body=body,
        channel="whatsapp",
        product=product,
        company="CostGuard",
        seed="regression|ivan",
        sequence_first_touch=True,
    )
    assert body_has_clear_product_offer(out)
    parts = split_whatsapp_default_bubbles(out)
    assert len(parts) >= 3
    mid_text = " ".join(parts[1:-1]).lower()
    assert "vi que sos" in mid_text
    assert any(
        w in mid_text
        for w in ("automatiz", "outbound", "prospecci", "nexus", "email", "whatsapp")
    )


def test_inbound_reply_hola_precio_splits_into_bubbles():
    """Réplica tipo precio: no un choclo; 2–3 burbujas (sin pack cold)."""
    from app.services.whatsapp_meow_sequence import _WA_BUBBLE_MAX_INBOUND

    text = (
        "Hola Iván, sobre el precio y detalles me gusta más charlarlo para "
        "entender bien tu contexto y no dar info genérica por acá. "
        "¿Te parece si coordinamos una llamada corta y te cuento todo con "
        "ejemplos concretos? Así ajustamos bien a lo que necesitás."
    )
    parts = split_whatsapp_default_bubbles(
        text,
        max_bubbles=_WA_BUBBLE_MAX_INBOUND,
        pack_cold=False,
    )
    assert 2 <= len(parts) <= 3
    assert "precio" in parts[0].lower() or "Hola" in parts[0]
    assert any("?" in p for p in parts)
    assert sum(len(p) for p in parts) >= 100
