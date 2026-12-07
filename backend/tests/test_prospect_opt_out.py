from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.services import prospect_opt_out as opt
from app.services.multichannel_sequence import SEQUENCE_GROUP_ENCAJONADO


@pytest.mark.parametrize(
    "text",
    [
        "Baja",
        "baja.",
        "STOP",
        "Unsubscribe",
        "Por favor darme de baja",
        "Denme de baja de esta lista",
        "Quiero la baja",
        "No me escriban más, gracias",
        "no nos contacten",
        "Dejen de escribirme",
        "Sacame de la lista por favor",
        "Sáquenme de su base",
        "No quiero recibir más mails",
        "Please remove me from your list",
        "Stop emailing me",
        "Don't contact me again",
        "No quiero que me escribas más",
        "No quiero hablar más",
        "Nunca más me escribas",
        "Bloqueame",
        "No me molestes",
        "Dejame en paz",
    ],
)
def test_detects_opt_out(text: str) -> None:
    assert opt.is_opt_out_request(text) is True


@pytest.mark.parametrize(
    "text",
    [
        "No me interesa, gracias",
        "Ahora no, escribime en marzo",
        "Dejamos de enviar facturas en papel el año pasado",
        "No quiero recibir una propuesta todavía, primero hablemos",
        "Bajamos los costos un 20% este año",
        "¿Cómo se da de baja un usuario en la plataforma?",
        "Me interesa, ¿tienen un plan para equipos chicos?",
        "",
    ],
)
def test_ignores_non_opt_out(text: str) -> None:
    assert opt.is_opt_out_request(text) is False


def test_quoted_footer_does_not_trigger_opt_out() -> None:
    text = (
        "Dale, contame más el jueves.\n\n"
        "El mar, 13 oct 2026 a las 10:00, Joaquín <j@x.com> escribió:\n"
        "> Si no querés recibir más mails, respondé BAJA."
    )
    assert opt.strip_quoted_reply(text) == "Dale, contame más el jueves."
    assert opt.is_opt_out_request(text) is False


def test_quoted_lines_are_stripped() -> None:
    assert opt.strip_quoted_reply("Baja\n> hola\n> chau") == "Baja"


def _prospect(**kw):
    base = dict(
        id=7,
        name="Ana",
        email="ana@acme.com",
        objection_type=None,
        objection_detected_at=None,
        status="contacted",
        interest_level="medium",
        sequence_group="follow_ups",
        sequence_paused=False,
        ai_paused=False,
        next_touch_at="x",
        defer_resume_at=None,
        sequence_playbook_draft="d",
        whatsapp_assisted_draft="wa",
        whatsapp_assist_session_id="s",
        linkedin_assisted_draft="li",
        linkedin_assist_session_id="s",
        next_best_action=None,
    )
    base.update(kw)
    return SimpleNamespace(**base)


def test_apply_opt_out_stops_everything_and_excludes_email() -> None:
    db = MagicMock()
    campaign = SimpleNamespace(id=3, company_id=1)
    prospect = _prospect()
    with (
        patch("app.services.pipeline_sync.sync_pipeline_from_status"),
        patch("app.services.ai_decision_log.record_ai_decision") as decision,
        patch("app.services.multichannel_sequence._append_log") as log,
        patch("app.services.crm.exclusions.merge_hits") as merge,
    ):
        opt.apply_opt_out(db, campaign=campaign, prospect=prospect, channel="email", inbound_text="baja")

    assert prospect.objection_type == opt.OPT_OUT_OBJECTION
    assert prospect.status == "not_interested"
    assert prospect.sequence_group == SEQUENCE_GROUP_ENCAJONADO
    assert prospect.sequence_paused is True
    assert prospect.ai_paused is True
    assert prospect.next_touch_at is None
    assert prospect.whatsapp_assisted_draft is None
    assert prospect.linkedin_assisted_draft is None
    db.execute.assert_called_once()
    hits = merge.call_args[0][3]
    assert [(h.match_type, h.match_value) for h in hits] == [("email", "ana@acme.com")]
    decision.assert_called_once()
    log.assert_called_once()
    assert opt.is_suppressed(prospect) is True


def test_reactivated_prospect_is_not_suppressed() -> None:
    prospect = _prospect(objection_type=opt.OPT_OUT_OBJECTION, sequence_group="follow_ups")
    assert opt.is_suppressed(prospect) is False
    assert opt.should_suppress_inbound(prospect, "Hola, sigamos") is False


def test_auto_reply_skips_opt_out_terminally(monkeypatch) -> None:
    from app.services import inbound_auto_reply as iar

    monkeypatch.setenv("NEXUS_INBOUND_AUTO_REPLY", "1")
    db = MagicMock()
    campaign = MagicMock(id=4, company_id=1, seller_id=6, automation_paused=False)
    prospect = _prospect()
    with (
        patch.object(iar, "get_auto_reply_receipt", return_value=None),
        patch.object(iar, "record_auto_reply_receipt") as record,
        patch.object(iar, "log_auto_reply_outcome_to_activity"),
        patch.object(iar, "_get_inbound_row", return_value=MagicMock(message="Por favor darme de baja")),
        patch.object(iar, "_classify_inbound") as classify,
        patch.object(opt, "apply_opt_out") as apply,
    ):
        out = iar.deliver_auto_reply_for_inbound(
            db, campaign=campaign, prospect=prospect, inbound_gmail_message_id="mid-1"
        )
    assert out == "skipped_opt_out"
    apply.assert_called_once()
    classify.assert_not_called()
    assert record.call_args.kwargs["outcome"] == "skipped_opt_out"
    assert "skipped_opt_out" in iar._TERMINAL_AUTO_REPLY_OUTCOMES


@patch("app.services.linkedin_inbound_sync.ci")
@patch("app.services.linkedin_inbound_sync.mseq")
@patch("app.services.linkedin_inbound_sync.followup_engine")
def test_linkedin_opt_out_skips_classification_and_draft(mock_followup, mock_mseq, mock_ci) -> None:
    from app.services.linkedin_inbound_sync import register_linkedin_inbound

    db = MagicMock()
    db.scalar.return_value = 0
    prospect = _prospect()
    campaign = SimpleNamespace(id=3, company_id=1)
    with (
        patch("app.services.linkedin_inbound_sync._is_echo_of_our_linkedin_outbound", return_value=False),
        patch.object(
            opt,
            "apply_opt_out",
            side_effect=lambda *a, **k: setattr(prospect, "objection_type", opt.OPT_OUT_OBJECTION)
            or setattr(prospect, "sequence_group", SEQUENCE_GROUP_ENCAJONADO),
        ),
        patch("app.services.linkedin_assisted_service.prepare_linkedin_reply_after_inbound") as prepare,
    ):
        out = register_linkedin_inbound(
            db, prospect=prospect, campaign=campaign, message="No me escriban más"
        )
    assert out["inserted"] is True
    assert out["reply_draft_ready"] is False
    mock_ci.classify_inbound_full.assert_not_called()
    prepare.assert_not_called()
