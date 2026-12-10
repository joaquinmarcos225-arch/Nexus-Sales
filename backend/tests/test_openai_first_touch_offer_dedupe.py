"""OpenAI 1er toque: guards no duplican la oferta si ya está clara."""

from __future__ import annotations

from app.services.sequence_first_touch_value_guard import (
    body_has_clear_product_offer,
    enforce_first_touch_product_offer,
)

_GAMING_OFFER = (
    "Soy Heber de Gun Dynasty. Vi que sos Head of Marketing en Acme.\n\n"
    "Con Patrocinio Gun Dynasty Esports ofrecemos patrocinio en esports con "
    "competencias, streams en vivo y reportes de alcance.\n\n"
    "¿Coordinamos una llamada esta semana o la próxima?"
)

_PRODUCT = {
    "name": "Patrocinio Gun Dynasty Esports",
    "value_proposition": "Ayudamos a marcas a llegar a audiencias gaming con patrocinio medible.",
}


def test_gaming_body_counts_as_clear_offer():
    assert body_has_clear_product_offer(_GAMING_OFFER)


def test_enforce_does_not_append_second_vp_block():
    out = enforce_first_touch_product_offer(
        body=_GAMING_OFFER,
        product=_PRODUCT,
        sequence_first_touch=True,
        seed="dedupe-test",
    )
    assert out.count("Patrocinio Gun Dynasty Esports") <= 1
    assert "En la práctica" not in out
    assert out.count("patrocinio medible") <= 1