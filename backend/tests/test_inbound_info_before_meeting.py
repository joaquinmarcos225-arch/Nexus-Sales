from app.services import conversation_intelligence as ci


def test_info_before_meeting_not_treated_as_agenda_request():
    t1 = "Contame un poco mas sobre el tema porfavor. Antes de agendar reunión."
    t2 = (
        "Nono, pero contame mas sobre el tema. Quiero saber de que se trata "
        "antes de decirte que si a la llamada."
    )
    assert ci.inbound_insists_info_before_meeting(t1)
    assert ci.inbound_insists_info_before_meeting(t2)
    assert not ci.inbound_requests_meeting_or_demo(t1)
    assert not ci.inbound_requests_meeting_or_demo(t2)
    assert ci.resolve_reply_objective(text=t2, sig=ci.build_signals_from_keywords(t2, "low")) == "informar"


def test_real_meeting_ask_still_agenda():
    t = "Dale, coordinemos una llamada el jueves si te queda bien."
    assert not ci.inbound_insists_info_before_meeting(t)
    assert ci.inbound_requests_meeting_or_demo(t)