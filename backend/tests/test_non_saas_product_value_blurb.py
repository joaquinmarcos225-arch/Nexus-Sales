"""El copy vende SOLO el Producto de la campaña — nunca Nexus ajeno."""

from __future__ import annotations

import re

from app.services.message_structure_variants import (
    _conversational_value_blurb,
    _ficha_claims_outbound_automation,
    _is_outbound_saas_product,
    _rewrite_product_value,
)

UBER_DIRECT = {
    "name": "Uber Direct",
    "description": (
        "Uber Direct es una solución logística de marca blanca (B2B). "
        "Permite utilizar la red de repartidores de Uber Eats para realizar "
        "entregas locales el mismo día desde los propios canales de venta del negocio."
    ),
    "value_proposition": (
        "Operar con la flota de Uber en Chile ofrece ventajas específicas enfocadas "
        "en la cobertura urbana. A diferencia de marketplaces (comisiones 20% a 30%), "
        "con Uber Direct el comercio conserva el 100% del margen."
    ),
}

OTHER_SAAS = {
    "name": "Acme Billing",
    "description": "Software de facturación para pymes.",
    "value_proposition": "Reduce un 20% el tiempo de cobranzas con recordatorios automáticos.",
}


def test_uber_direct_is_not_outbound_saas():
    assert _is_outbound_saas_product(UBER_DIRECT) is False
    assert _ficha_claims_outbound_automation(UBER_DIRECT) is False


def test_uber_direct_linkedin_blurb_not_nexus_prospecting():
    for seed in ("169|17", "170|17", "171|17", "1|1", "9|2"):
        blurb = _conversational_value_blurb(
            UBER_DIRECT,
            product_name="Uber Direct",
            channel="linkedin",
            seed=seed,
        )
        low = blurb.lower()
        assert "prospecci" not in low
        assert "outbound" not in low
        assert "nexus" not in low
        assert "ofrecemos uber" not in low
        assert "uber direct" in low or "cobertura" in low or "entreg" in low


def test_percent_in_non_saas_does_not_invent_outbound():
    blurb = _rewrite_product_value(
        UBER_DIRECT,
        product_name="Uber Direct",
        channel="email",
        seed="pct-trap",
    )
    low = blurb.lower()
    assert "prospección outbound" not in low
    assert "tareas manuales" not in low


def test_three_prospects_get_distinct_value_cores():
    """Con pocos mensajes, el desarrollo no puede ser copy-paste idéntico."""
    from app.services.message_structure_variants import (
        _conversational_value_blurb,
        _strip_product_value_prefix,
    )

    product = {
        **UBER_DIRECT,
        "description": (
            "Permite utilizar la red de repartidores de Uber Eats para realizar "
            "entregas locales el mismo día desde los propios canales de venta del negocio."
        ),
        "value_proposition": (
            "* **Liquidez y cobertura inmediata en zonas urbanas:** Al conectarse a la red.\n"
            "* **Variedad de vehículos según el tipo de carga:** La plataforma asigna bicis.\n"
            "* **Protección de márgenes:** Conserva el 100% del margen de sus productos.\n"
            "* **Ahorro en costos fijos:** Evita gastos de personal propio. Se paga por despacho.\n"
        ),
    }
    cores = []
    for pid in (169, 170, 171):
        blurb = _conversational_value_blurb(
            product,
            product_name="Uber Direct",
            channel="linkedin",
            seed=f"{pid}|17|valor",
        )
        core = _strip_product_value_prefix(blurb, "Uber Direct").lower()
        core = re.sub(r"[^a-záéíóúñ0-9]+", " ", core)
        core = re.sub(r"\s+", " ", core).strip()[:100]
        cores.append(core)
    assert len(set(cores)) >= 2, cores


def test_first_touch_avoids_payment_pitch_even_if_in_ficha():
    from app.services.message_structure_variants import (
        _conversational_value_blurb,
        _value_line_leads_with_payment,
    )

    product = {
        **UBER_DIRECT,
        "value_proposition": (
            "* **Ahorro en costos fijos:** Evita gastos de personal propio. "
            "Se paga estrictamente por cada despacho realizado.\n"
            "* **Liquidez y cobertura inmediata en zonas urbanas:** Al conectarse a la red.\n"
            "* **Variedad de vehículos según el tipo de carga:** La plataforma asigna bicis.\n"
        ),
    }
    for seed in ("169|17", "170|17", "171|17", "171|17|pay"):
        blurb = _conversational_value_blurb(
            product, product_name="Uber Direct", channel="linkedin", seed=seed
        )
        assert _value_line_leads_with_payment(blurb) is False
        assert "se paga" not in blurb.lower()
        assert "paga por" not in blurb.lower()


def test_vehicle_feature_alone_is_rejected_as_weak_offer():
    from app.services.message_structure_variants import _value_line_is_broken

    assert _value_line_is_broken(
        "Con Uber Direct asignamos el vehículo según el tipo de carga "
        "(bici, moto o auto) para entregas chicas o más voluminosas."
    )
    assert not _value_line_is_broken(
        "Con Uber Direct el comercio despacha desde su propio canal "
        "y asignamos bici, moto o auto según la carga, "
        "sin meter el local en un marketplace."
    )


def test_clipped_letter_artifact_is_broken():
    """Nunca pasar «… Direct e. comercio…» / letra suelta + punto a mitad de frase."""
    from app.services.message_structure_variants import _value_line_is_broken

    assert _value_line_is_broken(
        "Nosotros con Uber Direct e. comercio despacha desde su propio canal "
        "y asignamos bici, moto o auto según la carga."
    )
    assert _value_line_is_broken(
        "Con Uber Direct e. comercio despacha desde su propio canal "
        "sin meter el local en un marketplace."
    )
    assert not _value_line_is_broken(
        "Con Uber Direct el comercio despacha desde su propio canal "
        "y asignamos bici, moto o auto según la carga, "
        "sin meter el local en un marketplace."
    )


def test_anchor_bridges_to_value_when_natural():
    from app.services.message_structure_variants import connect_prospect_anchor_to_value

    anchor = "Vi que sos Gerente de operaciones en South Wind."
    value = (
        "Con Uber Direct habilitamos entregas locales el mismo día "
        "con repartidores de Uber, pero vendiendo desde el canal propio del negocio."
    )
    outs = {
        connect_prospect_anchor_to_value(anchor, value, seed=f"{i}|bridge")
        for i in range(169, 178)
    }
    assert any(", y con uber direct" in o.lower() for o in outs)
    assert any("para un rol como el tuyo" in o.lower() for o in outs)
    assert any("\n\n" in o for o in outs)
    for o in outs:
        assert "nosotros con" not in o.lower()
        assert "e. comercio" not in o.lower()
        assert "uber direct" in o.lower()


def test_value_opener_varies_and_not_always_nosotros_con():
    from app.services.message_structure_variants import _vary_value_opener

    base = (
        "Con Uber Direct el comercio despacha desde su propio canal "
        "y asignamos bici, moto o auto según la carga, "
        "sin meter el local en un marketplace."
    )
    opens = {
        _vary_value_opener(base, product_name="Uber Direct", seed=f"{i}|17")
        for i in range(169, 176)
    }
    assert len(opens) >= 3
    assert not all(o.lower().startswith("nosotros con uber direct") for o in opens)
    assert not all(o.lower().startswith("con uber direct") for o in opens)


def test_other_saas_does_not_inherit_nexus_pitch():
    assert _ficha_claims_outbound_automation(OTHER_SAAS) is False
    blurb = _conversational_value_blurb(
        OTHER_SAAS,
        product_name="Acme Billing",
        channel="linkedin",
        seed="saas|1",
    )
    low = blurb.lower()
    assert "nexus" not in low
    assert "prospecci" not in low
    assert "outbound" not in low
    assert "linkedin" not in low
    assert "acme billing" in low or "cobran" in low or "factur" in low


def test_linkedin_blurb_never_ends_hanging_exclusivamente():
    from app.services.linkedin_reply_compose import utterance_looks_truncated
    from app.services.message_structure_variants import _value_line_is_broken

    assert utterance_looks_truncated(
        "ofrecemos cobertura frente a mantener repartidores propios o depender exclusivamente."
    )
    assert _value_line_is_broken(
        "Nosotros desde Uber Direct, la plataforma asigna bicicletas o motos."
    )
    assert _value_line_is_broken(
        "Nosotros con Uber Direct ofrecemos la plataforma asigna bicicletas."
    )
    product = {
        **UBER_DIRECT,
        "value_proposition": (
            "Operar con la flota de Uber ofrece cobertura urbana, costos y experiencia "
            "frente a mantener repartidores propios o depender exclusivamente de marketplaces.\n\n"
            "* **Liquidez y cobertura inmediata en zonas urbanas:** Al conectarse a la red activa.\n"
            "* **Variedad de vehículos según el tipo de carga:** La plataforma asigna bicicletas o motos.\n"
            "* **Protección de márgenes:** Conserva el 100% del margen de sus productos.\n"
        ),
    }
    blurbs = {
        _conversational_value_blurb(
            product, product_name="Uber Direct", channel="linkedin", seed=f"{i}|17"
        )
        for i in range(169, 178)
    }
    assert len(blurbs) >= 3
    for b in blurbs:
        low = b.lower().rstrip(".!? ")
        assert not low.endswith("exclusivamente")
        assert "exclusivamente." not in b.lower()
        assert utterance_looks_truncated(b) is False
        assert _value_line_is_broken(b) is False
        assert "aportamos conserva" not in low
        assert "la plataforma asigna" not in low or "nosotros" not in low
        assert "qué hacemos" not in low
        # Debe sonar a valor, no a feature suelta.
        assert any(
            w in low
            for w in (
                "permitimos",
                "damos",
                "asignamos",
                "conservamos",
                "evitamos",
                "utiliz",
                "cobertura",
                "margen",
                "entreg",
            )
        )


def test_nexus_only_from_its_own_product_ficha():
    product = {
        "name": "Nexus Sales",
        "value_proposition": (
            "Automatiza entre 60% y 90% de tareas manuales de prospección outbound "
            "integrando email, LinkedIn y WhatsApp"
        ),
    }
    assert _is_outbound_saas_product(product) is True
    blurb = _rewrite_product_value(
        product, product_name="Nexus Sales", channel="email", seed="1"
    )
    low = blurb.lower()
    assert "prospecci" in low or "outbound" in low or "60%" in low
    # Nombre vacío / sin ficha: no inventar pitch Nexus por defecto.
    empty = _rewrite_product_value(
        {"name": "Nexus Sales", "value_proposition": "", "description": ""},
        product_name="Nexus Sales",
        channel="linkedin",
        seed="empty",
    )
    assert "prospección outbound" not in empty.lower() or "aportamos valor" in empty.lower()
