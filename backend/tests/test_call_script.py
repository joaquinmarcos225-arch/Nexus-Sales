from app.services.call_assisted_service import compose_call_script


def test_compose_call_script_uses_last_thread():
    text = compose_call_script(
        name="Alberto Garcia",
        company_name="Smart Tech",
        role="Director Comercial",
        product_name="Nexus Sales",
        value="Automatiza el outbound B2B.",
        day=7,
        last_out_channel="email",
        last_out_text="Hola Alberto, te escribo por Nexus.",
        last_in_channel="email",
        last_in_text="Escribime la semana que viene.",
    )
    assert "Guion · Alberto Garcia" in text
    assert "Abrí: Hola Alberto, te llamo por lo que me escribiste." in text
    assert "test 2" not in text
    assert "Ya le escribimos por email" in text
    assert "Respondió por email" in text
    assert "Retomá lo que dijo" in text
    assert "Cierre:" in text
    assert "Sin guion automático" not in text


def test_compose_call_script_without_thread():
    text = compose_call_script(name="Ana", product_name="Nexus Sales")
    assert "Abrí: Hola Ana, te llamo por Nexus Sales." in text
    assert "presentate y el producto" in text
    assert "No respondió por escrito" in text


def test_compose_call_script_open_uses_weekday_not_campaign():
    text = compose_call_script(
        name="Alberto Garcia",
        product_name="Nexus Sales",
        last_in_text="[WhatsApp · respuesta real] 🎤 Audio: Hola, ¿me sirve el martes a las diez?",
    )
    assert "te llamo por lo del martes" in text
    assert "test 2" not in text
    assert "te llamo por Nexus Sales" not in text
