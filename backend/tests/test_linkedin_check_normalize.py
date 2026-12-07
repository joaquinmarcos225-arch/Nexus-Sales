"""Un solo checking activo por empresa (cola FIFO). LI-SAFE: libera probes."""

from unittest.mock import MagicMock

from app.models.prospect import Prospect
from app.services import linkedin_assisted_service as las


def _p(**kw) -> Prospect:
    base = dict(
        id=1,
        company_id=9,
        campaign_id=1,
        name="A",
        linkedin_url="https://www.linkedin.com/in/a/",
        status="imported",
        linkedin_connection_status="checking",
    )
    base.update(kw)
    return Prospect(**base)


def test_normalize_li_safe_clears_stuck_checking():
    a = _p(id=48, name="Luis", linkedin_connection_status="checking")
    b = _p(id=49, name="Marco", linkedin_connection_status="check_queued")
    c = _p(id=50, name="Maria", linkedin_connection_status="check_failed")
    db = MagicMock()
    db.scalars.return_value.all.return_value = [a, b, c]

    changed = las.normalize_company_connection_checks(db, 9)
    assert changed is True
    assert a.linkedin_connection_status == "none"
    assert b.linkedin_connection_status == "none"
    assert c.linkedin_connection_status == "none"


def test_normalize_legacy_demotes_extra_checking_to_queued(monkeypatch):
    monkeypatch.setattr(las, "LI_SAFE_NO_PROFILE_PROBE", False)
    a = _p(id=48, name="Luis")
    b = _p(id=49, name="Marco")
    c = _p(id=50, name="Maria")
    db = MagicMock()
    db.scalars.return_value.all.return_value = [c, b, a]
    db.scalar.return_value = 1

    changed = las.normalize_company_connection_checks(db, 9)
    assert changed is True
    assert c.linkedin_connection_status == "checking"
    assert b.linkedin_connection_status == "check_queued"
    assert a.linkedin_connection_status == "check_queued"
