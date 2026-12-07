"""Campaña pausada: no manda nada, pero sus respuestas se siguen leyendo."""

from app.services import automation_runner as ar
from tests.test_daily_send_limits import _seed


def test_paused_campaign_is_still_read_for_replies():
    db, _, camp, _ = _seed()
    camp.status = "paused"
    camp.automation_paused = True
    db.flush()
    assert camp.id not in {c.id for c in ar._active_campaigns(db)}
    assert camp.id in {c.id for c in ar._listening_campaigns(db)}


def test_draft_campaign_is_not_read():
    db, _, camp, _ = _seed()
    camp.status = "draft"
    db.flush()
    assert camp.id not in {c.id for c in ar._listening_campaigns(db)}
