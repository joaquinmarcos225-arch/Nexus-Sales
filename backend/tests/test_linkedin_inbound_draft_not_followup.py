"""Respondieron: el borrador debe ser réplica inbound, no follow-up del touch log."""

from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

from app.models.enums import ProspectStatus
from app.models.outreach import OutreachMessage
from app.services import linkedin_assisted_service as las
from app.services.linkedin_reply_compose import linkedin_inbound_draft_looks_like_outbound_followup


def test_followup_phrase_detected():
    bad = (
        "Hola Joaquin,\n\nSoy Joaquin de CostGuard.\n\n"
        "Vuelvo a contactarte para compartir que varios grupos…"
    )
    assert linkedin_inbound_draft_looks_like_outbound_followup(bad)


@patch.object(las, "_prospect_has_pending_linkedin_inbound", return_value=True)
@patch.object(las, "reconcile_linkedin_assisted_draft", return_value="OUTBOUND FOLLOW-UP FROM LOG")
@patch.object(las, "linkedin_openai_draft_is_ready", return_value=True)
@patch.object(las, "mark_draft_suggested")
@patch(
    "app.services.linkedin_reply_compose.compose_linkedin_inbound_reply",
    return_value="Gracias por escribir. Nexus unifica mail, LinkedIn y WhatsApp.\n\n¿Agendamos 10 min?",
)
def test_ensure_draft_skips_reconcile_when_inbound_pending(
    mock_compose,
    _mark,
    _ready,
    _reconcile,
    _pending,
):
    prospect = MagicMock()
    prospect.id = 71
    prospect.linkedin_url = "https://www.linkedin.com/in/joaquin/"
    prospect.linkedin_assisted_draft = None
    prospect.interest_level = "medium"
    prospect.name = "Joaquin"

    campaign = MagicMock()
    campaign.id = 5
    campaign.tone = "directo"
    campaign.timezone = "America/Argentina/Buenos_Aires"

    inbound = OutreachMessage(
        prospect_id=71,
        campaign_id=5,
        channel="linkedin",
        direction="inbound",
        message="[LinkedIn · respuesta real]\n¿Cómo funciona para mi equipo?",
        created_at=datetime.now(UTC),
    )

    db = MagicMock()
    history = [inbound]

    with patch.object(las, "_conversation_for_prospect", return_value=history), patch.object(
        las, "_latest_linkedin_inbound_body", return_value="¿Cómo funciona para mi equipo?"
    ), patch.object(
        las, "campaign_education_blob", return_value=""
    ), patch(
        "app.services.commercial_conversation_state.sync_commercial_facts"
    ), patch(
        "app.services.commercial_conversation_state.inbound_requires_orchestrator",
        return_value=False,
    ), patch(
        "app.services.inbound_turn_orchestrator.resolve_inbound_scheduling_reply",
    ) as mock_sched:
        from app.services.inbound_turn_orchestrator import InboundTurnDecision

        mock_sched.return_value = InboundTurnDecision(
            action="normal_reply",
            reply_objective="seguimiento",
            response_class="otro",
            reply_body="",
        )
        from app.services import conversation_intelligence as ci

        with patch.object(ci, "build_signals_from_keywords", return_value=None):
            out = las.ensure_linkedin_draft(db, prospect, campaign)

    _reconcile.assert_not_called()
    assert "Vuelvo a contactarte" not in out
    assert mock_compose.called