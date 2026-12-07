"""Resumen conversacional persistido."""

from app.services.conversation_summary import (
    assemble_conversation_summary_parts,
    conversation_summary_prompt_block,
    format_conversation_summary,
    infer_prospect_promise,
    refresh_conversation_summary,
)


class _FakeProspect:
    def __init__(self, **kwargs):
        self.name = kwargs.get("name", "Ana")
        self.interest_level = kwargs.get("interest_level", "medium")
        self.objection_type = kwargs.get("objection_type")
        self.conversation_state = kwargs.get("conversation_state", "calificando")
        self.next_best_action = kwargs.get("next_best_action")
        self.status = kwargs.get("status", "replied")
        self.outreach_touch_count = kwargs.get("outreach_touch_count", 2)
        self.last_inbound_at = kwargs.get("last_inbound_at", "x")
        self.conversation_summary = None
        self.conversation_summary_updated_at = None


def test_infer_promise_from_inbound():
    assert infer_prospect_promise("Dale, te confirmo el lunes") is not None
    assert infer_prospect_promise("No me interesa") is None


def test_assemble_and_format_includes_core_fields():
    parts = assemble_conversation_summary_parts(
        prospect_name="Ana",
        interest_level="high",
        objection_type="send_info",
        conversation_state="negociando",
        next_best_action="Enviar one-pager y pedir reunión",
        last_inbound_text="Mandame info y la semana que viene vemos",
        last_inbound_channel="whatsapp",
        outbound_count=3,
        inbound_count=2,
    )
    assert parts["interest_level"] == "high"
    assert parts["objection"] == "send_info"
    assert parts["promise"]
    text = format_conversation_summary(parts)
    assert "Interés alto" in text
    assert "objeción" in text.lower()
    assert "Próximo paso" in text
    assert "Promesa" in text


def test_prompt_block_empty_when_missing():
    assert conversation_summary_prompt_block(None) == ""
    assert conversation_summary_prompt_block("  ") == ""
    assert "Resumen del hilo" in conversation_summary_prompt_block("Interés medio. Próximo paso: responder.")


def test_refresh_persists_on_prospect():
    p = _FakeProspect(interest_level="high", objection_type="timing", next_best_action="Esperar a la fecha")
    text = refresh_conversation_summary(
        None,
        p,
        last_inbound_text="Ahora no, escribime la semana que viene",
        last_inbound_channel="email",
    )
    assert text
    assert p.conversation_summary == text
    assert p.conversation_summary_updated_at is not None
    assert "Interés alto" in text
    assert "timing" in text.lower() or "mal timing" in text.lower()
