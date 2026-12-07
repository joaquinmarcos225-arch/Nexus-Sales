from types import SimpleNamespace

import pytest

from app.services.conversation_history import conversation_payload, digest_from_payload, history_text
from app.services.meeting_slot_parser import strip_email_reply_quotes


def _m(message, *, direction="outbound", channel="email", sender_type="ai"):
    return SimpleNamespace(message=message, direction=direction, channel=channel, sender_type=sender_type)


def test_strip_quotes_handles_wrapped_gmail_header() -> None:
    text = (
        "Dale, el jueves me sirve.\n\n"
        "El mar, 13 oct 2026 a las 10:00, Joaquín Ray <\n"
        "joaquin@costguard.com.ar> escribió:\n"
        "> Hola Ana, te escribo por..."
    )
    assert strip_email_reply_quotes(text) == "Dale, el jueves me sirve."


def test_strip_quotes_outlook_header() -> None:
    text = "Perfecto\n\nDe: Joaquín <j@x.com>\nEnviado: martes\nPara: Ana\nAsunto: Idea"
    assert strip_email_reply_quotes(text) == "Perfecto"


def test_history_keeps_only_what_the_prospect_saw() -> None:
    msgs = [
        _m("[Gmail enviado · secuencia Día 1]\nAsunto: Idea\n\nHola Ana, te escribo por X.", sender_type="system"),
        _m("[Borrador Gmail · seguimiento]\nAsunto: Re\n\nBorrador que nunca salió", sender_type="system"),
        _m("[Nexus — día 4] Enviá la solicitud de conexión en LinkedIn", channel="linkedin", sender_type="system"),
        _m(
            "[Gmail · respuesta real]\nAsunto: Re: Idea\n\nMe interesa.\n\n"
            "El lun, 12 oct 2026, Joaquín <j@x.com> escribió:\n> Hola Ana, te escribo por X.",
            direction="inbound",
            sender_type="prospect",
        ),
        _m("[WhatsApp · secuencia Día 10]\nHola Ana, ¿pudiste ver el mail?", channel="whatsapp", sender_type="user"),
        _m("[auto-reply:gmail:abc]\n[Gmail · respuesta automática Nexus]\nAsunto: Re: Idea\n\nGenial Ana."),
    ]
    payload = conversation_payload(msgs)
    assert [p["message"] for p in payload] == [
        "Hola Ana, te escribo por X.",
        "Me interesa.",
        "Hola Ana, ¿pudiste ver el mail?",
        "Genial Ana.",
    ]
    assert payload[0]["sender_type"] == "ai"
    digest = digest_from_payload(payload)
    assert "- Nosotros por Mail: Hola Ana" in digest
    assert "- Prospecto por Mail: Me interesa." in digest
    assert "- Nosotros por WhatsApp:" in digest
    assert "Borrador" not in digest and "Nexus —" not in digest


def test_history_text_ignores_empty() -> None:
    assert history_text(_m("")) is None
    assert history_text(_m("[Borrador Gmail · x]\nAsunto: a\n\nhola", sender_type="system")) is None


def test_openai_digest_reads_payload_and_legacy_roles() -> None:
    from app.services.openai_service import _conversation_digest

    out = _conversation_digest(
        [
            {"direction": "outbound", "channel": "linkedin", "message": "Hola"},
            {"role": "prospect", "content": "Contame más"},
        ]
    )
    assert "- Nosotros por LinkedIn: Hola" in out
    assert "- Prospecto: Contame más" in out


def _campaign(vp: str = "") -> SimpleNamespace:
    product = SimpleNamespace(name="CostGuard", value_proposition=vp, description="")
    return SimpleNamespace(
        product=product,
        product_id=1,
        name="C",
        tone="",
        calendar_link="",
        sender_name="",
        seller=None,
        seller_id=None,
        target_role="",
        target_industry="",
        target_country="",
    )


@pytest.mark.parametrize(
    "inbound",
    [
        "¿En qué se diferencian de otros?",
        "¿Cómo funciona?",
        "¿Cuánto sale?",
    ],
)
def test_offline_drafts_never_claim_nexus_features(inbound: str) -> None:
    from app.services.linkedin_reply_compose import linkedin_inbound_offline_draft
    from app.services.whatsapp_reply_compose import whatsapp_inbound_offline_draft

    prospect = SimpleNamespace(id=1, name="Ana Pérez")
    camp = _campaign("Reduce el gasto en la nube un 30%. Más texto.")
    for draft in (
        linkedin_inbound_offline_draft(prospect, camp, inbound_text=inbound),
        whatsapp_inbound_offline_draft(prospect, camp, inbound_text=inbound),
    ):
        low = draft.lower()
        assert "búsqueda icp" not in low
        assert "multicanal" not in low
        assert "prospección" not in low
        assert "se ajusta al volumen" not in low


def test_offline_uses_campaign_value_proposition() -> None:
    from app.services.whatsapp_reply_compose import whatsapp_inbound_offline_draft

    draft = whatsapp_inbound_offline_draft(
        SimpleNamespace(id=1, name="Ana"),
        _campaign("Reduce el gasto en la nube un 30%."),
        inbound_text="¿Cómo funciona?",
    )
    assert "reduce el gasto en la nube un 30%" in draft.lower()


@pytest.mark.parametrize(
    "inbound",
    [
        "Vale, dale",
        "Usamos una planilla para eso",
        "En cuanto pueda lo veo",
        "Bajamos los costos este año",
    ],
)
def test_whole_word_matching_avoids_false_price_or_optout(inbound: str) -> None:
    from app.services.linkedin_reply_compose import price_asked
    from app.services.whatsapp_reply_compose import whatsapp_inbound_offline_draft

    assert price_asked(inbound) is False
    draft = whatsapp_inbound_offline_draft(SimpleNamespace(id=1, name="Ana"), _campaign(), inbound_text=inbound)
    assert "no te molesto" not in draft.lower()
    assert "números" not in draft.lower()


def test_time_hint_requires_real_time() -> None:
    from app.services.whatsapp_reply_compose import _extract_time_hint

    assert _extract_time_hint("Somos 20 vendedores, hablemos") is None
    assert _extract_time_hint("agendame a las 15") == "15:00"
    assert _extract_time_hint("mañana 10:30 va") == "10:30"
    assert _extract_time_hint("tipo 16hs") == "16:00"
