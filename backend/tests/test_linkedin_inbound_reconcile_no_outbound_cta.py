"""Reconcile no debe pegar CTA outbound sobre borrador inbound (pedir mail)."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.services import linkedin_assisted_service as las


@patch.object(las, "_prospect_has_pending_linkedin_inbound", return_value=True)
@patch.object(las, "_load_campaign", return_value=SimpleNamespace(id=5))
def test_reconcile_pending_inbound_strips_extra_meeting_cta(_load, _pending):
    bad = (
        "Genial, el lunes 21/12 a las 09:00 entonces.\n\n"
        "¿Me pasás tu mail así te mando la invitación?\n\n"
        "¿Te viene mejor esta semana o la próxima para una llamada breve?"
    )
    p = SimpleNamespace(
        id=71,
        linkedin_assisted_draft=bad,
        linkedin_url="https://www.linkedin.com/in/test-user/",
        campaign_id=5,
    )
    db = MagicMock()
    out = las.reconcile_linkedin_assisted_draft(db, p, SimpleNamespace(id=5))
    assert "¿Me pasás tu mail" in out
    assert "esta semana o la próxima" not in out
    assert p.linkedin_assisted_draft == out


@patch.object(las, "_prospect_has_pending_linkedin_inbound", return_value=True)
def test_reconcile_booking_confirm_strips_soft_cta(_pending):
    bad = (
        "Listo, te agendé el lunes 22/12 a las 10:00.\n"
        "https://outlook.live.com/calendar/item/example\n\n"
        "¿Te viene mejor esta semana o la próxima para una llamada breve?"
    )
    p = SimpleNamespace(
        id=71,
        linkedin_assisted_draft=bad,
        linkedin_url="https://www.linkedin.com/in/test-user/",
        campaign_id=5,
        meeting_scheduling_state=None,
    )
    db = MagicMock()
    out = las.reconcile_linkedin_assisted_draft(db, p, None)
    assert "te agendé" in out.lower()
    assert "esta semana o la próxima" not in out.lower()


@patch(
    "app.services.linkedin_reply_compose.compose_linkedin_inbound_reply",
    return_value="¿Te viene mejor esta semana o la próxima para una llamada breve?",
)
@patch.object(las, "_conversation_for_prospect", return_value=[])
@patch.object(las, "campaign_education_blob", return_value={})
@patch.object(las, "_prospect_has_pending_linkedin_inbound", return_value=True)
@patch.object(las, "_load_campaign", return_value=SimpleNamespace(id=5, product_id=None, product=None))
def test_ensure_linkedin_draft_skips_recompose_when_booking_copy_ready(
    _load, _pending, _edu, _hist, _compose
):
    good = (
        "Listo, te agendé el lunes 22/12 a las 10:00.\n"
        "https://outlook.live.com/calendar/item/example"
    )
    p = SimpleNamespace(
        id=71,
        linkedin_assisted_draft=good,
        linkedin_url="https://www.linkedin.com/in/test-user/",
        campaign_id=5,
        linkedin_assist_session_id="s1",
        meeting_scheduling_state='{"commercial":{"status":"booked"}}',
        sequence_touch_log=None,
    )
    db = MagicMock()
    out = las.ensure_linkedin_draft(db, p, SimpleNamespace(id=5, product_id=None, product=None))
    assert "te agendé" in out.lower()
    assert "esta semana o la próxima" not in out.lower()
    _compose.assert_not_called()