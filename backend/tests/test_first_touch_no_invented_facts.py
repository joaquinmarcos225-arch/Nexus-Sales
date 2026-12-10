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


def test_email_finalize_passthrough_does_not_rewrite_openai_body():
    """IA libre: finalize email no reordena ni puentea el body de OpenAI."""
    body = (
        "Hola Yannick,\n\n"
        "Soy Joaquin de CostGuard.\n\n"
        "Vi que sos Director Comercial México de SIA Interactive.\n\n"
        "Con Nexus Sales contamos con una plataforma que unifica la prospección "
        "aplicando IA y supervisión humana.\n\n"
        "¿Podemos agendar una llamada breve esta semana o la próxima?\n\n"
        "Saludos, Joaquin"
    )
    from app.services.outbound_channel_contract import finalize_outbound_channel_body

    out = finalize_outbound_channel_body("email", body)
    assert "Con Nexus Sales contamos" in out
    assert "Con Nexus Sales, y contamos" not in out
    assert out.count("¿Podemos agendar") == 1


def test_strip_empresa_con_amplia_experiencia_fluff():
    body = (
        "Hola Juan Carlos,\n\n"
        "Soy Joaquin de CostGuard. Vi que sos Director Comercial en ID Consultores, "
        "una empresa con amplia experiencia en soluciones para identificación de productos.\n\n"
        "Contamos con una plataforma que unifica la prospección.\n\n"
        "¿Podemos agendar?\n\n"
        "Saludos, Joaquin"
    )
    out = strip_unattested_company_claims(body, industry=None, country=None)
    low = out.lower()
    assert "amplia experiencia" not in low
    assert "id consultores" in low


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
