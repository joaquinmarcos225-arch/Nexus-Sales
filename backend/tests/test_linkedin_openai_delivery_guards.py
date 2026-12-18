from app.services.linkedin_copy_quality import apply_linkedin_openai_delivery_guards
from app.services.product_offering import scrub_sponsorship_linkedin_body
from app.services.sequence_cta_guard import extract_meeting_ctas


def test_scrub_sponsorship_removes_con_x_ofrecemos():
    product = {"name": "Patrocinio Formula 1", "offering_kind": "sponsorship"}
    bad = (
        "Vi que sos Head of partnership en CostGuard, y con Patrocinio Formula 1 "
        "ofrecemos espacios de patrocinio en Formula 1 que habilitan visibilidad "
        "internacional en broadcasts."
    )
    out = scrub_sponsorship_linkedin_body(bad, product)
    assert "con Patrocinio Formula 1 ofrecemos" not in out
    assert "trabajamos patrocinio en Fórmula 1" in out


def test_scrub_sponsorship_nosotros_ofrecemos_espacios():
    product = {"name": "Patrocinio Formula 1", "offering_kind": "sponsorship"}
    bad = (
        "Vi que sos Head en Acme, y con Patrocinio Formula 1, nosotros ofrecemos "
        "espacios de patrocinio en Formula 1 que permiten visibilidad internacional."
    )
    out = scrub_sponsorship_linkedin_body(bad, product)
    assert "nosotros ofrecemos espacios" not in out.lower()
    assert "trabajamos patrocinio" in out.lower()


def test_apply_delivery_guards_does_not_add_second_cta_on_booking_confirm():
    body = (
        "Listo Joaquin, te agendé para el lunes 21/12 a las 09:00.\n\n"
        "Te mandé la invitación a j@outlook.com por correo. Aceptala para que figure en tu agenda.\n\n"
        "Link por acá:\nhttps://outlook.live.com/owa/?itemid=abc\n\n"
        "Gracias Joaquin, nos vemos ahí."
    )
    out = apply_linkedin_openai_delivery_guards(body, product={}, prior_touches=[])
    assert "nos vemos ahí" in out
    assert "esta semana o la próxima" not in out


def test_apply_delivery_guards_does_not_add_second_cta_when_asking_email():
    body = (
        "Genial, el lunes 21/12 a las 09:00 entonces.\n\n"
        "¿Me pasás tu mail así te mando la invitación?"
    )
    out = apply_linkedin_openai_delivery_guards(body, product={}, prior_touches=[])
    assert "¿Me pasás tu mail" in out
    assert "esta semana o la próxima" not in out
    assert len(extract_meeting_ctas(out)) == 0


def test_apply_delivery_guards_adds_cta_for_sponsorship_linkedin():
    product = {"name": "Patrocinio Formula 1", "offering_kind": "sponsorship"}
    body = (
        "Hola Pablo,\n\n"
        "Soy Joaquin de CostGuard.\n\n"
        "Vi que sos Head of partnership en CostGuard, y con Patrocinio Formula 1 "
        "ofrecemos espacios de patrocinio en Formula 1 que habilitan visibilidad "
        "internacional en broadcasts y digitales."
    )
    out = apply_linkedin_openai_delivery_guards(body, product=product, prior_touches=[])
    assert extract_meeting_ctas(out)
    assert "con Patrocinio Formula 1 ofrecemos" not in out.lower()