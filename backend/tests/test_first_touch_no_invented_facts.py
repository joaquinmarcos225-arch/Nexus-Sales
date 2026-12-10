"""1º toque: sin inventar sector/país; sin oraciones truncadas."""

from app.services.first_touch_polish import (
    drop_broken_or_truncated_sentences,
    polish_first_touch,
    strip_unattested_company_claims,
)
from app.services.sequence_first_touch_value_guard import (
    body_has_clear_product_offer,
    enforce_first_touch_product_offer,
)


def test_strip_empresa_con_amplia_experiencia_fluff():
    body = (
        "Hola Juan Carlos,\n\n"
        "Soy Joaquin de CostGuard. Vi que sos Director Comercial en ID Consultores, "
        "una empresa con amplia experiencia en soluciones para identificación de productos.\n\n"
        "Contamos con una plataforma que unifica la prospección.\n\n"
        "¿Podemos agendar una llamada breve esta semana o la próxima?\n\n"
        "Con Nexus Sales ayudamos a conseguir más reuniones.\n\n"
        "Saludos, Joaquin"
    )
    from app.services.outbound_channel_contract import finalize_outbound_channel_body

    out = finalize_outbound_channel_body("email", body)
    low = out.lower()
    assert "amplia experiencia" not in low
    assert "identificación de productos" not in low
    # Valor no puede quedar después del CTA.
    cta_i = low.find("¿podemos agendar")
    nexus_i = low.find("con nexus sales ayudamos")
    assert cta_i > 0
    assert nexus_i < 0 or nexus_i < cta_i
    assert "saludos" in low


def test_strip_broadcasting_dominican_republic_not_in_crm():
    body = (
        "Hola Eduardo,\n\n"
        "Soy Joaquin de CostGuard.\n\n"
        "Noté que sos Director en Revista Prescribe, una empresa del sector "
        "broadcasting en República Dominicana.\n\n"
        "Contamos con una plataforma que centraliza documentos y firmas.\n\n"
        "¿Te parece si agendamos una llamada breve esta semana?"
    )
    out = polish_first_touch(body, industry=None, country="Argentina")
    low = out.lower()
    assert "broadcasting" not in low
    assert "dominicana" not in low
    assert "director" in low
    assert "revista prescribe" in low
    assert "vi que" in low  # Noté → Vi


def test_keep_sector_when_crm_has_industry():
    body = (
        "Vi que sos Director en Acme, una empresa del sector software en Argentina.\n\n"
        "Con Nexus automatizamos el outbound."
    )
    out = strip_unattested_company_claims(body, industry="software", country="Argentina")
    assert "software" in out.lower()
    assert "argentina" in out.lower()


def test_drop_truncated_sino_en_todo_lo_que():
    body = (
        "Hola Eduardo,\n\n"
        "En esto ayudamos a las empresas a transformar la manera en que gestionan "
        "sus documentos. Sabemos que el desafío no está solamente en firmar "
        "digitalmente, sino en todo lo que.\n\n"
        "¿Agendamos?"
    )
    out = drop_broken_or_truncated_sentences(body)
    assert "sino en todo lo que" not in out.lower()


def test_drop_broken_con_product_fragment():
    body = (
        "Contamos con una plataforma que reúne documentos, Con Contractia su "
        "creación hasta su almacenamiento, conectándose con las herramientas.\n\n"
        "¿Agendamos?"
    )
    out = drop_broken_or_truncated_sentences(body)
    assert "con contractia su creación" not in out.lower()


def test_enforce_offer_after_problem_only_truncation():
    body = (
        "Hola Eduardo,\n\nSoy Joaquin de CostGuard.\n\n"
        "Vi que sos Director en Revista Prescribe.\n\n"
        "Sabemos que el desafío no está solamente en firmar digitalmente, "
        "sino en todo lo que.\n\n"
        "¿Te parece si agendamos una llamada breve?"
    )
    assert not body_has_clear_product_offer(body)
    out = enforce_first_touch_product_offer(
        body=body,
        product={
            "name": "Contractia",
            "value_proposition": (
                "Con Contractia centralizamos y automatizamos el ciclo de "
                "documentos y firmas electrónicas."
            ),
            "description": "Plataforma de gestión documental y firma.",
        },
        sequence_first_touch=True,
        seed="eduardo-test",
    )
    low = out.lower()
    assert "sino en todo lo que" not in low or "centraliz" in low or "automatiz" in low
    assert body_has_clear_product_offer(out) or "centraliz" in low or "automatiz" in low
