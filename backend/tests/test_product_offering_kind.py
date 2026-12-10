from app.models.enums import OfferingKind
from app.services.product_offering import (
    normalize_offering_kind,
    offering_kind_prompt_block,
    sponsorship_outbound_copy_needs_retry,
)


def test_normalize_offering_kind_aliases():
    assert normalize_offering_kind("patrocinio") == OfferingKind.sponsorship
    assert normalize_offering_kind("service") == OfferingKind.service


def test_prompt_block_sponsorship_forbids_platform():
    block = offering_kind_prompt_block(OfferingKind.sponsorship)
    assert "PATROCINIO" in block
    assert "plataforma" in block.lower()


def test_product_context_includes_offering_kind():
    from app.services.lead_sourcing.sdr_playbook_outreach import _product_context_block

    block = _product_context_block(
        {
            "name": "Patrocinio Formula 1",
            "description": "Sponsorship en F1",
            "value_proposition": "Branding y hospitality",
            "offering_kind": "sponsorship",
        }
    )
    assert "TIPO DE OFERTA" in block
    assert "sponsorship" in block


def test_sponsorship_retry_detects_desde_nombre_habilitamos():
    product = {"name": "Patrocinio Formula 1", "offering_kind": "sponsorship"}
    bad = (
        "Hola.\n\nSoy X.\n\n"
        "Vi que sos Head en Acme, y desde Patrocinio Formula 1 habilitamos paquetes en F1.\n\n"
        "¿Charlamos?"
    )
    assert sponsorship_outbound_copy_needs_retry(bad, product)


def test_sponsorship_retry_detects_con_x_ofrecemos():
    product = {"name": "Patrocinio Formula 1", "offering_kind": "sponsorship"}
    bad = (
        "Hola.\n\nSoy X.\n\n"
        "Vi que sos Head en Acme, y con Patrocinio Formula 1 ofrecemos oportunidades "
        "de patrocinio en Formula 1.\n\n¿Charlamos?"
    )
    assert sponsorship_outbound_copy_needs_retry(bad, product)
    good = (
        "Hola.\n\nSoy X.\n\n"
        "Vi que sos Head en Acme, y desde Patrocinio Formula 1 activamos visibilidad "
        "en F1 con branding y hospitality.\n\n¿Charlamos?"
    )
    assert not sponsorship_outbound_copy_needs_retry(good, product)