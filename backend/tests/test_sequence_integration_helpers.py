"""Fixtures SQLite compartidas para tests de secuencia integrados."""

from __future__ import annotations

from app.models.enums import ProspectOwnershipStatus
from app.models.product import Product
from app.services import prospect_sequence as seq
from tests.test_explorar import _prospect


def sequence_ready_prospect(db, camp, seller_id: int, **kw):
    """Prospecto tomado + scaffold de playbook (listo para start_prospect_sequence)."""
    camp.allowed_channels = ["email", "linkedin", "whatsapp"]
    db.flush()
    product = db.get(Product, camp.product_id) if camp.product_id else None
    base = dict(
        owner_user_id=seller_id,
        ownership_status=ProspectOwnershipStatus.tomado.value,
    )
    base.update(kw)
    p = _prospect(db, camp, **base)
    seq.bootstrap_sequence_scaffold_fast(db, prospect=p, campaign=camp, product=product)
    db.flush()
    return p


def mock_touch_content(*, day: int, channel: str = "email") -> dict:
    body = f"Cuerpo del toque día {day} (test)."
    return {
        "day": day,
        "channel": channel,
        "subject": "Hola",
        "body": body,
        "message_body": body,
    }


def install_mock_touch_generation(monkeypatch) -> None:
    from app.services import outreach_metrics as om

    def _gen(db, *, prospect, campaign, product, day, prior):
        step = seq._playbook_step(day, campaign)
        channel = str(getattr(step, "channel", None) or "email")
        return mock_touch_content(day=int(day), channel=channel)

    monkeypatch.setattr(seq, "_generate_real_touch_content", _gen)
    monkeypatch.setattr(om, "is_real_mode", lambda: False)
