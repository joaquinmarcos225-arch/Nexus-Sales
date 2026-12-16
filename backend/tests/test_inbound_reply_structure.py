"""Inbound: mismo criterio de párrafos que outbound (sin muro)."""

from app.services.outbound_text_normalize import normalize_inbound_reply_body


def test_inbound_email_wall_splits_greeting_body_closing():
    raw = (
        "Valeria, gracias por avisar. Voy a esperar que me contactes cuando "
        "tengas un momento. Quedo atento para cuando sea el mejor momento para vos. "
        "Saludos, Joaquin"
    )
    out = normalize_inbound_reply_body(raw, channel="email")
    parts = [p for p in out.split("\n\n") if p.strip()]
    assert len(parts) >= 2
    assert "gracias por avisar" in parts[0].lower() or "Valeria" in parts[0]


def test_inbound_email_product_reply_ack_value_cta_paragraphs():
    raw = (
        "Gracias por tu interés. Nexus Sales automatiza la mayoría de las tareas "
        "manuales en prospección outbound integrando LinkedIn, email y WhatsApp en un "
        "solo flujo con IA. Esto permite que tu equipo de ventas solo intervenga cuando "
        "el prospecto muestra interés real, optimizando tiempo y eficiencia. Si querés, "
        "puedo contarte cómo se adapta específicamente a equipos comerciales como el "
        "tuyo en CostGuard y resolver cualquier duda que tengas. Saludos, Joaquin"
    )
    out = normalize_inbound_reply_body(raw, channel="email")
    parts = [p for p in out.split("\n\n") if p.strip()]
    assert len(parts) >= 4
    assert parts[0].lower().startswith("gracias")
    assert "nexus sales" in parts[1].lower()
    assert "si querés" in parts[-1].lower() or any("si querés" in p.lower() for p in parts)


def test_inbound_email_comparison_splits_sentences_and_cta():
    raw = (
        "Observa esto: Nexus Sales automatiza gran parte del acercamiento outbound, "
        "combinando email, LinkedIn y WhatsApp en un único flujo potenciado por IA para "
        "facilitar todo el proceso. Apollo, en cambio, pone foco en inteligencia "
        "comercial y en secuencias de mail y llamadas. ¿Te gustaría que organicemos una "
        "charla para mostrarte cómo Nexus encaja con tu forma de trabajar? "
        "Saludos, Joaquin "
    )
    out = normalize_inbound_reply_body(raw, channel="email")
    parts = [p for p in out.split("\n\n") if p.strip()]
    assert len(parts) >= 3
    assert "observa esto" in parts[0].lower()
    assert any("apollo" in p.lower() for p in parts)
    assert any("¿te gustaría" in p.lower() for p in parts)


def test_inbound_whatsapp_splits_on_meeting_cta():
    raw = (
        "Hola Ana, Nexus automatiza mail, LinkedIn y WhatsApp en un solo flujo "
        "para que el equipo no pierda tiempo en tareas repetitivas. "
        "¿Te sirve una charla breve esta semana?"
    )
    out = normalize_inbound_reply_body(raw, channel="whatsapp")
    assert "\n\n" in out
    assert "¿Te sirve" in out