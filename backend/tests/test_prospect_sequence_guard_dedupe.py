"""prospect_sequence no re-aplica guards si el playbook ya los corrió."""

from __future__ import annotations

from app.services.lead_sourcing import sdr_playbook_outreach as sdr_pb
from app.services.lead_sourcing.sdr_playbook_outreach import generate_sdr_playbook_touch
from app.services import prospect_sequence as seq
from tests.test_openai_first_touch_offer_dedupe import _GAMING_OFFER, _PRODUCT


def test_bank_playbook_touch_marks_sequence_guards_complete(monkeypatch):
    monkeypatch.setattr(sdr_pb, "_try_openai_first_touch", lambda **kw: None)
    _, _, reason = generate_sdr_playbook_touch(
        channel="email",
        prospect={
            "id": "99",
            "name": "Carla",
            "company_name": "Gamma SA",
            "role": "Compras",
        },
        campaign={
            "id": "5",
            "sender_name": "Joaquin",
            "brand_name": "AutoParts",
            "outreach_mode": "b2b",
        },
        product={
            "name": "Repuestos Pro",
            "value_proposition": "Ayudamos a talleres a centralizar pedidos de repuestos.",
        },
        education="",
        step_day=1,
        step_objective="email",
        prior_touches=[],
    )
    assert reason.sequence_guards_complete is True


def test_should_skip_vp_inject_only_for_openai_with_clear_offer():
    assert seq._should_skip_first_touch_vp_inject(
        _GAMING_OFFER, openai_first_touch=True
    )
    assert not seq._should_skip_first_touch_vp_inject(
        _GAMING_OFFER, openai_first_touch=False
    )


def test_generate_real_touch_skips_second_guard_pass(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from app.schemas.mvp_outreach import SdrReasoningRead

    apply_calls: list[int] = []

    def _spy_apply(**kwargs):
        apply_calls.append(1)
        raise AssertionError("guards should be skipped when playbook marked complete")

    monkeypatch.setattr(seq, "_apply_outbound_sequence_guards", _spy_apply)
    monkeypatch.setattr(seq, "openai_configured", lambda: True)
    monkeypatch.setattr(seq, "campaign_education_blob", lambda db, c: "")
    monkeypatch.setattr(
        "app.services.outreach_prospect_research.resolve_research_depth",
        lambda **kw: "skip",
    )
    monkeypatch.setattr(
        "app.services.linkedin_sequence_policy.linkedin_mention_context",
        lambda *a, **k: "",
    )
    monkeypatch.setattr(
        seq,
        "_playbook_step",
        lambda day, campaign: SimpleNamespace(channel="email", day=day, objective="email"),
    )

    def _fake_playbook_touch(**kwargs):
        body = (
            "Hola Carla,\n\nSoy Joaquin. Vi que sos Compras en Gamma SA, "
            "y con Repuestos Pro ofrecemos centralizar pedidos.\n\n"
            "¿Coordinamos esta semana o la próxima?"
        )
        return (
            "Centralizá tus pedidos",
            body,
            SdrReasoningRead(
                bank_template_id="email-cold-1",
                sequence_guards_complete=True,
            ),
        )

    monkeypatch.setattr(sdr_pb, "generate_sdr_playbook_touch", _fake_playbook_touch)

    db = MagicMock()
    db.get.return_value = MagicMock()
    prospect = MagicMock(
        id=1,
        role="Compras",
        name="Carla",
        company_name="Gamma SA",
        email="c@gamma.com",
        source_provider=None,
        notes=None,
    )
    campaign = MagicMock(seller_id=1, tone="", id=1)
    product = MagicMock(name="Repuestos Pro", value_proposition="Centralizá pedidos.")

    out = seq._generate_real_touch_content(
        db,
        prospect=prospect,
        campaign=campaign,
        product=product,
        day=1,
        prior=[],
    )
    assert not apply_calls
    assert "Gamma" in out["body"]
    assert out["subject"]