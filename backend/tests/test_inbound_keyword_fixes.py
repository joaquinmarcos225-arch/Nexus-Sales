from types import SimpleNamespace

from app.services import conversation_intelligence as ci
from app.services.defer_timing import defer_ack_if_postergado
from app.services.prospect_referral import extract_referral


def _ref(text: str) -> bool:
    return ci._referral_probe(ci.normalize_inbound_text_for_classification(text))


def test_referral_phrases_detected():
    assert _ref("Hola, eso no lo veo yo. Lo maneja Martín Sosa, el gerente comercial.")
    assert _ref("Eso lo ve el gerente comercial")
    assert _ref("Tendrías que hablar con Ana de compras")
    assert _ref("lo maneja mi socio")


def test_referral_no_false_positives():
    assert not _ref("¿Cómo lo maneja el sistema?")
    assert not _ref("Me interesa, ¿cómo lo ves?")
    assert not _ref("¿Y cómo lo lleva la gente?")


def test_referral_name_keeps_accents_with_capital_trigger():
    assert extract_referral("Lo maneja Martín Sosa, el gerente.")["name"] == "Martín Sosa"


def test_busy_in_meeting_is_timing_not_meeting_request():
    text = "Gracias! Escribime más tarde que ahora estoy en reunión"
    norm = ci.normalize_inbound_text_for_classification(text)
    sig = ci.build_signals_from_keywords(norm, "low")
    assert not sig.prospect_wants_meeting
    assert ci.timing_deferral_should_apply(sig, inbound_text=text)


def test_porfavor_question_is_not_timing_hold():
    """'porfa' no debe matchear como substring de 'porfavor' en pedidos de info."""
    text = "Buenas,\n\nMe explicas un poco mas porfavor? automatiza la prospección?"
    norm = ci.normalize_inbound_text_for_classification(text)
    sig = ci.build_signals_from_keywords(norm, None)
    assert sig.objection_type != "timing"
    assert not sig.prospect_timing_hold
    assert not ci.timing_deferral_should_apply(sig, inbound_text=text)
    assert sig.asks_concrete_questions


def test_closure_reply_accepts_inbound_text_kwarg():
    body = ci.build_professional_closure_reply(
        prospect_name="Eduardo Test",
        closure_kind=ci.CLOSURE_KIND_NOT_PRIORITY,
        inbound_text="porfavor explicame",
    )
    assert "Eduardo" in body


def test_defer_ack_only_when_postergado():
    p = SimpleNamespace(name="Bruno Díaz", sequence_group="postergado")
    assert defer_ack_if_postergado(p, "escribime otro día") == "Dale Bruno, sin problema. Te escribo otro día. ¡Gracias!"
    p.sequence_group = "follow_ups"
    assert defer_ack_if_postergado(p, "escribime otro día") is None
