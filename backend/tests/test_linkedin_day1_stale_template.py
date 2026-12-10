"""Kickoff día 1 no reusa borrador LinkedIn de plantilla/banco."""

from app.models.campaign import Campaign
from app.models.prospect import Prospect
from app.services.campaign_day1_assisted import _linkedin_day1_already_queued


def test_linkedin_day1_not_queued_when_draft_is_bank_template():
    planilla = (
        "Hola Pablo, ¿cómo va?\nSoy Joaquin de CostGuard.\n\n"
        "Te escribo por tu rol como Head Of Operations en Bli. "
        "Para un rol como el tuyo, con Nexus Sales automatizamos outbound.\n\n"
        "¿Te parece bien si coordinamos una videollamada breve?"
    )
    p = Prospect(
        id=69,
        name="Pablo",
        linkedin_url="https://www.linkedin.com/in/pablo-test/",
        linkedin_connection_status="connected",
        linkedin_assisted_draft=planilla,
    )
    assert not _linkedin_day1_already_queued(p)
    assert not (p.linkedin_assisted_draft or "").strip()


def test_linkedin_day1_not_queued_on_connection_status_alone():
    """Antes: connected → skip OpenAI aunque no hubiera borrador IA."""
    p = Prospect(
        id=70,
        name="Ivan",
        linkedin_url="https://www.linkedin.com/in/ivan-test/",
        linkedin_connection_status="connected",
        linkedin_assisted_draft=None,
    )
    camp = Campaign(id=5, name="Test", company_id=1, seller_id=1)
    assert not _linkedin_day1_already_queued(p, camp)


def test_reconcile_prefers_touch_log_over_template_assisted_draft():
    import json
    from unittest.mock import MagicMock, patch

    from app.models.prospect import Prospect
    from app.services import prospect_sequence as seq
    from app.services.linkedin_assisted_service import reconcile_linkedin_assisted_draft

    planilla = (
        "Hola Ada, ¿cómo va?\nSoy Joaquin de CostGuard.\n\n"
        "Te escribo por tu rol como CTO en Acme. Para un rol como el tuyo, "
        "con Nexus Sales automatizamos outbound.\n\n"
        "¿Charlamos?"
    )
    ia = (
        "Hola Ada,\n\nSoy Joaquin de CostGuard.\n\n"
        "Vi que sos CTO en Acme, y con Patrocinio Formula 1 activamos visibilidad en F1.\n\n"
        "¿Podemos coordinar una llamada?"
    )
    camp = MagicMock()
    camp.id = 5
    step = MagicMock(channel="linkedin")
    p = Prospect(
        id=80,
        campaign_id=5,
        linkedin_assisted_draft=planilla,
        sequence_touch_log=json.dumps(
            {
                "1": {
                    "status": seq.TOUCH_GENERADO,
                    "channel": "linkedin",
                    "message_body": ia,
                    "body": ia,
                }
            }
        ),
    )
    db = MagicMock()
    with (
        patch.object(seq, "_planned_days", return_value=(1,)),
        patch.object(seq, "_playbook_step", return_value=step),
        patch.object(seq, "_resolve_campaign", return_value=camp),
    ):
        out = reconcile_linkedin_assisted_draft(db, p, camp)
    assert "Vi que sos CTO" in out
    assert "¿cómo va?" not in out.lower()
    assert "te escribo por tu rol" not in out.lower()


def test_linkedin_day1_queued_when_openai_draft_present(monkeypatch):
    monkeypatch.setattr(
        "app.services.openai_service.openai_configured",
        lambda: True,
    )
    ia = (
        "Hola Ivan,\n\nSoy Joaquin de CostGuard.\n\n"
        "Vi que sos Head of partnership en Acme, y desde Patrocinio Formula 1 "
        "activamos visibilidad en F1.\n\n"
        "¿Podemos coordinar una llamada esta semana o la próxima?"
    )
    p = Prospect(
        id=71,
        name="Ivan",
        linkedin_url="https://www.linkedin.com/in/ivan-test/",
        linkedin_connection_status="connected",
        linkedin_assisted_draft=ia,
    )
    camp = Campaign(id=5, name="Test", company_id=1, seller_id=1)
    assert _linkedin_day1_already_queued(p, camp)