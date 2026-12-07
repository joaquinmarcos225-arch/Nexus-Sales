from app.services import message_learning as ml
from app.services.cold_message_bank import (
    _BANKS,
    _stable_index,
    pick_bank_index,
    render_cold_bank_touch,
    used_bank_indices,
)


def _row(
    idx: int,
    sent: int,
    replied: int = 0,
    interested: int = 0,
    meetings: int = 0,
    ch: str = "email",
    kind: str = "cold",
):
    return {
        "variant_key": f"b2b-{ch}-{kind}-{idx + 1:02d}",
        "channel": ch,
        "touches_sent": sent,
        "prospects_replied": replied,
        "prospects_interested": interested,
        "meetings": meetings,
    }


def _with_rows(rows, **kw):
    data = ml.learning_from_variant_rows(rows, **kw)
    ml.set_learning_provider(lambda _cid: data)
    return data


def teardown_function(_fn):
    ml.set_learning_provider(None)


def _stable(pid: int, ch: str = "email") -> int:
    n = len(_BANKS[("b2b", ch, "cold")])
    return (_stable_index(seed=f"7|{ch}|b2b|cold|rot", n=n) + pid) % n


def test_no_data_keeps_stable_hash():
    _with_rows([])
    for pid in range(1, 40):
        got = pick_bank_index(market="b2b", channel="email", kind="cold", prospect_id=pid, campaign_id=7)
        assert got == _stable(pid)


def test_under_min_sample_no_preferred():
    data = ml.learning_from_variant_rows([_row(3, sent=10, replied=5, interested=4)])
    assert data[("b2b", "email", "cold")].preferred is None


def test_winner_gets_about_seventy_percent():
    _with_rows(
        [
            _row(3, sent=30, replied=8, interested=5, meetings=2),
            _row(1, sent=30, replied=3, interested=1),
            _row(0, sent=30, replied=4, interested=2),
        ]
    )
    picks = [
        pick_bank_index(market="b2b", channel="email", kind="cold", prospect_id=pid, campaign_id=7)
        for pid in range(1, 1001)
    ]
    share = picks.count(3) / len(picks)
    assert 0.62 <= share <= 0.78
    assert len(set(picks)) > 5


def test_choice_is_stable_per_prospect():
    _with_rows([_row(3, sent=30, replied=8, interested=5)])
    a = pick_bank_index(market="b2b", channel="email", kind="cold", prospect_id=42, campaign_id=7)
    b = pick_bank_index(market="b2b", channel="email", kind="cold", prospect_id=42, campaign_id=7)
    assert a == b


def test_losers_avoided_and_cold_data_does_not_touch_followups():
    losers = [_row(i, sent=30, replied=0) for i in range(len(_BANKS[("b2b", "email", "cold")])) if i != 5]
    _with_rows(losers)
    for pid in range(1, 60):
        assert pick_bank_index(market="b2b", channel="email", kind="cold", prospect_id=pid, campaign_id=7) == 5
    fu = pick_bank_index(market="b2b", channel="email", kind="fu", prospect_id=9, campaign_id=7, step_day=3)
    seed = "9|7|email|b2b|fu|3"
    assert fu == _stable_index(seed=seed, n=len(_BANKS[("b2b", "email", "fu")]))


def test_followups_learn_their_own_winner():
    _with_rows(
        [
            _row(2, sent=30, replied=9, interested=5, meetings=1, kind="fu"),
            _row(0, sent=30, replied=2, interested=0, kind="fu"),
        ]
    )
    picks = [
        pick_bank_index(market="b2b", channel="email", kind="fu", prospect_id=pid, campaign_id=7, step_day=4)
        for pid in range(1, 801)
    ]
    assert 0.62 <= picks.count(2) / len(picks) <= 0.8
    for pid in range(1, 40):
        assert pick_bank_index(market="b2b", channel="email", kind="cold", prospect_id=pid, campaign_id=7) == _stable(pid)


def test_followup_never_repeats_a_template_already_sent_to_the_prospect():
    _with_rows([_row(2, sent=40, replied=12, interested=6, meetings=2, kind="fu")])
    for pid in range(1, 200):
        got = pick_bank_index(
            market="b2b", channel="email", kind="fu", prospect_id=pid, campaign_id=7, step_day=5, avoid={2}
        )
        assert got != 2


def test_used_bank_indices_reads_prior_template_ids():
    prior = [
        {"channel": "email", "bank_template_id": "b2b-email-cold-03"},
        {"channel": "email", "bank_template_id": "b2b-email-fu-02"},
        {"channel": "whatsapp", "bank_template_id": "b2b-whatsapp-fu-01"},
        {"channel": "email"},
    ]
    assert used_bank_indices(prior, market="b2b", channel="email", kind="fu") == {1}
    assert used_bank_indices(prior, market="b2b", channel="email", kind="cold") == {2}


def test_render_followup_skips_template_used_in_previous_followup():
    prospect = {"id": 11, "name": "Ana Paz", "company_name": "Acme", "role": "CEO"}
    campaign = {"id": 7, "sender_name": "JoaquÃ­n", "outreach_mode": "b2b"}
    product = {"name": "Nexus", "value_proposition": "MÃ¡s reuniones con menos trabajo manual"}
    first = render_cold_bank_touch(
        channel="email", prospect=prospect, campaign=campaign, product=product,
        prior_touches=[{"channel": "email", "body": "hola", "bank_template_id": "b2b-email-cold-01"}],
        first_touch=False, step_day=3,
    )
    second = render_cold_bank_touch(
        channel="email", prospect=prospect, campaign=campaign, product=product,
        prior_touches=[
            {"channel": "email", "body": "hola", "bank_template_id": "b2b-email-cold-01"},
            {"channel": "email", "body": first.body, "bank_template_id": first.template_id},
        ],
        first_touch=False, step_day=3,
    )
    assert first.template_id.startswith("b2b-email-fu-")
    assert second.template_id != first.template_id


def test_channels_learn_separately():
    _with_rows([_row(2, sent=30, replied=6, interested=4, ch="whatsapp")])
    for pid in range(1, 30):
        assert pick_bank_index(market="b2b", channel="email", kind="cold", prospect_id=pid, campaign_id=7) == _stable(pid)


def test_negative_replies_do_not_win():
    data = ml.learning_from_variant_rows(
        [_row(0, sent=30, replied=12, interested=0), _row(1, sent=30, replied=4, interested=3)]
    )
    assert data[("b2b", "email", "cold")].preferred.index == 1


def test_template_traits():
    traits = ml.traits_of_templates(
        [
            "Hola {nombre},\n\n{retomo}\nÂ¿Te viene mejor hoy o otro dÃ­a para 15 minutos?\n\nQuedo atento.",
            "Hola {nombre},\n\n{retomo}\nSin presiÃ³n. Si mÃ¡s adelante querÃ©s ver {producto}, escribime.\n\nQuedo atento.",
            "Hola {nombre},\n\n{retomo}\nÂ¿Tiene sentido para {empresa} seguir explorando {producto}? Lo charlamos y vemos.\n\nQuedo atento.",
        ]
    )
    assert [t["cta"] for t in traits] == ["horario", "puerta_abierta", "charla"]
    assert traits[2]["empresa"] == "si" and traits[0]["empresa"] == "no"
    assert {t["largo"] for t in traits} == {"corto", "largo"}


_FAKE_TRAITS = (
    {"cta": "horario", "largo": "corto", "empresa": "no"},
    {"cta": "horario", "largo": "largo", "empresa": "no"},
    {"cta": "puerta_abierta", "largo": "corto", "empresa": "no"},
    {"cta": "puerta_abierta", "largo": "largo", "empresa": "no"},
)


def test_structure_insight_pools_templates_before_any_single_winner():
    rows = [
        _row(0, sent=15, replied=4, interested=1, ch="whatsapp", kind="fu"),
        _row(1, sent=15, replied=4, interested=1, ch="whatsapp", kind="fu"),
        _row(2, sent=15, replied=1, interested=0, ch="whatsapp", kind="fu"),
        _row(3, sent=15, replied=1, interested=0, ch="whatsapp", kind="fu"),
    ]
    data = ml.learning_from_variant_rows(rows, traits_fn=lambda *_a: _FAKE_TRAITS)
    cl = data[("b2b", "whatsapp", "fu")]
    assert cl.preferred is None  # ninguna plantilla sola llega a 15 envÃ­os
    assert cl.structure is not None
    assert (cl.structure.trait, cl.structure.value) == ("cta", "horario")
    assert cl.structure.lift >= ml.STRUCT_MIN_LIFT


def test_structure_insight_biases_picks(monkeypatch):
    rows = [
        _row(0, sent=15, replied=4, interested=1, ch="whatsapp", kind="fu"),
        _row(1, sent=15, replied=4, interested=1, ch="whatsapp", kind="fu"),
        _row(2, sent=15, replied=1, interested=0, ch="whatsapp", kind="fu"),
        _row(3, sent=15, replied=1, interested=0, ch="whatsapp", kind="fu"),
    ]
    monkeypatch.setattr(ml, "bank_traits", lambda *_a: _FAKE_TRAITS)
    _with_rows(rows, traits_fn=lambda *_a: _FAKE_TRAITS)
    picks = [
        ml.learned_bank_index(
            market="b2b", channel="whatsapp", kind="fu", campaign_id=7,
            stable_index=pid % 4, bank_size=4, seed=f"s{pid}",
        )
        for pid in range(400)
    ]
    horario = sum(1 for p in picks if p in (0, 1)) / len(picks)
    assert horario >= 0.75


def test_no_structure_insight_without_enough_volume():
    rows = [_row(0, sent=10, replied=4, interested=2), _row(2, sent=10, replied=0)]
    data = ml.learning_from_variant_rows(rows, traits_fn=lambda *_a: _FAKE_TRAITS)
    assert data[("b2b", "email", "cold")].structure is None


def test_summary_shape():
    out = ml.learning_summary(
        [
            _row(3, sent=30, replied=8, interested=5, meetings=2),
            _row(1, sent=20, replied=3, interested=1, kind="fu"),
            {"variant_key": "structure:x", "touches_sent": 4},
        ]
    )
    assert [(c["kind"], c["kind_label"]) for c in out] == [("cold", "Primer mensaje"), ("fu", "Seguimientos")]
    ch = out[0]
    assert ch["status"] == "priorizando"
    assert ch["preferred_key"] == "b2b-email-cold-04"
    assert ch["arms"][0]["preferred"] is True
    assert ch["arms"][0]["preview"] and "{" not in ch["arms"][0]["preview"]
    assert ch["arms"][0]["traits"]
    assert out[1]["arms"][0]["preview"]
    assert isinstance(ch["structure_insights"], list)

