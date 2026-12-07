"""Humanización WhatsApp: timings, texto, IA y personalización."""

import random

from app.services import whatsapp_humanize as h


def test_inbound_delay_is_random_between_8_and_22():
    rng = random.Random(7)
    samples = {h.inbound_reply_delay_seconds(rng) for _ in range(40)}
    assert min(samples) >= 8
    assert max(samples) <= 22
    assert len(samples) > 3


def test_inbound_delay_can_be_disabled_via_env(monkeypatch):
    monkeypatch.setenv("NEXUS_WA_REPLY_WAIT_MIN_SEC", "0")
    monkeypatch.setenv("NEXUS_WA_REPLY_WAIT_MAX_SEC", "0")
    assert h.inbound_reply_delay_seconds() == 0


def test_typing_is_ten_chars_per_second():
    assert h.typing_seconds("abcdefghij") == 1.0
    assert h.typing_seconds("a" * 30) == 3.0


def test_send_ritual_thinks_types_and_pauses():
    sleeps: list[float] = []
    states: list[str] = []
    rng = random.Random(1)
    out = h.perform_send_ritual(
        "hola che",
        set_typing=states.append,
        sleep_fn=sleeps.append,
        rng=rng,
    )
    assert out["typing"] == h.typing_seconds("hola che")
    assert out["mid_pause"] >= 0.5
    assert states == ["composing", "paused", "composing", "paused"]
    assert len(sleeps) == 4  # think + half type + mid + rest


def test_annotate_link_adds_short_lead():
    text = h.annotate_links("https://cal.example/x", inbound_text="te paso el mail")
    assert "https://cal.example/x" in text
    assert "invitación" in text.lower() or "enlace" in text.lower()


def test_annotate_link_does_not_repeat_if_already_explained():
    raw = "Te dejo la invitación: https://cal.example/x"
    assert h.annotate_links(raw) == raw


def test_composing_flag_expires():
    h.note_prospect_composing("5491158071674", composing=True, now_fn=lambda: 100.0)
    assert h.prospect_is_composing("5491158071674", now_fn=lambda: 101.0)
    assert not h.prospect_is_composing("5491158071674", now_fn=lambda: 120.0)
    h.note_prospect_composing("5491158071674", composing=True, now_fn=lambda: 200.0)
    h.note_prospect_composing("5491158071674", composing=False, now_fn=lambda: 201.0)
    assert not h.prospect_is_composing("5491158071674", now_fn=lambda: 202.0)


def test_pace_aborts_remaining_bubbles():
    sent: list[str] = []

    h.pace_outbound_bubbles(
        ["uno", "dos", "tres"],
        send_fn=lambda i, b: sent.append(b),
        should_abort=lambda: len(sent) >= 1,
    )
    assert sent == ["uno"]


def test_pace_aborts_before_first_bubble_if_typing():
    sent: list[str] = []
    h.pace_outbound_bubbles(
        ["uno", "dos"],
        send_fn=lambda i, b: sent.append(b),
        should_abort=lambda: True,
    )
    assert sent == []


def test_ensure_personalized_injects_name():
    prospect = type("P", (), {"name": "Odille Marcos", "title": "CEO", "company_name": "Fuego"})()
    out = h.ensure_personalized("¿Qué día te queda bien?", prospect)
    assert out.startswith("Odille")


def test_ensure_personalized_keeps_existing_name():
    prospect = type("P", (), {"name": "Odille Marcos", "title": "CEO", "company_name": "Fuego"})()
    raw = "Genial Odille. ¿Qué día te queda?"
    assert h.ensure_personalized(raw, prospect) == raw


def test_prepare_outbound_personalizes_only_when_cold():
    prospect = type("P", (), {"name": "Odille Marcos", "title": "CEO", "company_name": "Fuego"})()
    cold = h.prepare_outbound_text("¿Qué día te queda bien?", prospect=prospect, cold=True)
    assert cold.startswith("Odille")
    reply = h.prepare_outbound_text("¿Qué día te queda bien?", prospect=prospect, cold=False)
    assert "Odille" not in reply


def test_strip_chat_name_vocative():
    prospect = type("P", (), {"name": "Juan Pérez"})()
    assert h.strip_chat_name_vocative("Juan, buena pregunta. Depende.", prospect).startswith("Buena")
    assert h.strip_chat_name_vocative("Genial Juan. ¿Qué día?", prospect).startswith("Genial")


def test_inter_person_gap_is_random_30_to_60():
    rng = random.Random(3)
    samples = {h.inter_person_gap_seconds(rng) for _ in range(40)}
    assert min(samples) >= 30
    assert max(samples) <= 60
    assert len(samples) > 3


def test_same_person_does_not_wait_between_sends():
    h.reset_person_send_gaps_for_tests()
    sleeps: list[float] = []
    clock = {"t": 0.0}
    rng = random.Random(1)
    h.note_person_sent(14, 67, now_fn=lambda: clock["t"], rng=rng)
    clock["t"] = 2.0
    wait = h.wait_before_other_person(
        14, 67, sleep_fn=sleeps.append, now_fn=lambda: clock["t"], rng=rng
    )
    assert wait == 0.0
    assert sleeps == []


def test_other_person_waits_remaining_gap():
    h.reset_person_send_gaps_for_tests()
    sleeps: list[float] = []
    clock = {"t": 100.0}
    rng = random.Random(1)
    h.note_person_sent(14, 67, now_fn=lambda: clock["t"], rng=rng)
    clock["t"] = 110.0
    wait = h.wait_before_other_person(
        14, 99, sleep_fn=sleeps.append, now_fn=lambda: clock["t"], rng=rng
    )
    assert 20.0 <= wait <= 50.0
    assert sleeps == [wait]


def test_composing_hold_and_clear():
    h.note_prospect_composing("5491158071674", composing=True, now_fn=lambda: 100.0)
    assert h.prospect_is_composing("5491158071674", now_fn=lambda: 101.0)
    assert not h.prospect_is_composing("5491158071674", now_fn=lambda: 120.0)
    h.note_prospect_composing("5491158071674", composing=True, now_fn=lambda: 200.0)
    h.note_prospect_composing("5491158071674", composing=False, now_fn=lambda: 201.0)
    assert not h.prospect_is_composing("5491158071674", now_fn=lambda: 202.0)


def test_detects_ai_question_and_denies():
    assert h.is_ai_identity_question("sos una IA?")
    assert h.is_ai_identity_question("are you a bot?")
    assert not h.is_ai_identity_question("me sirve una llamada?")
    reply = h.ai_denial_reply(
        prospect=type("P", (), {"name": "Mia"})(),
        operator_first="Joaquín",
    )
    assert "no" in reply.lower()
    assert "Joaquín" in reply
    assert "Mia" not in reply
    assert "IA" not in reply
    assert "ayudar" not in reply.lower()
    assert "horario" in reply.lower()
