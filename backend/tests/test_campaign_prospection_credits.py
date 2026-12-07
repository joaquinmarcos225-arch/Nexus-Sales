"""Créditos comprometidos al crear campaña — 1 prospección = 1 crédito."""

from unittest.mock import MagicMock

from app.services.credits import (
    CreditError,
    adjust_campaign_prospection_credits,
    release_user_credits,
    reserve_campaign_prospection_credits,
)


def _allocation(allocated: int, used: int) -> MagicMock:
    row = MagicMock()
    row.allocated_balance = allocated
    row.used_balance = used
    return row


def _real_allocation(allocated: int, used: int):
    from app.models.seller_allocation import SellerCreditAllocation
    from tests.test_explorar import _session, _setup

    db = _session()
    cid, uid = _setup(db, credits=allocated)
    row = db.query(SellerCreditAllocation).filter_by(seller_id=uid).one()
    row.used_balance = used
    db.flush()
    return db, cid, uid, row


def test_reserve_campaign_prospection_credits():
    db, cid, uid, row = _real_allocation(100, 10)

    reserve_campaign_prospection_credits(db, cid, uid, 25, campaign_name="LATAM Q1")

    assert row.used_balance == 35


def test_adjust_campaign_increase_consumes_delta():
    db, cid, uid, row = _real_allocation(100, 50)

    adjust_campaign_prospection_credits(db, cid, uid, 50, 70, campaign_name="LATAM Q1")

    assert row.used_balance == 70


def test_stale_read_cannot_overspend():
    """Dos pedidos que leyeron el mismo saldo: el segundo no puede pasarse."""
    db, cid, uid, row = _real_allocation(10, 0)
    reserve_campaign_prospection_credits(db, cid, uid, 8, campaign_name="A")
    from sqlalchemy import update

    from app.models.seller_allocation import SellerCreditAllocation

    # Otro pedido gastó 1 más "por detrás": esta sesión sigue viendo used=8.
    db.execute(
        update(SellerCreditAllocation)
        .where(SellerCreditAllocation.id == row.id)
        .values(used_balance=9)
        .execution_options(synchronize_session=False)
    )
    try:
        reserve_campaign_prospection_credits(db, cid, uid, 5, campaign_name="B")
        assert False, "expected CreditError"
    except CreditError as e:
        assert "disponible 1" in str(e)
    db.expire_all()
    assert db.get(SellerCreditAllocation, row.id).used_balance == 9


def test_adjust_campaign_decrease_releases_delta():
    row = _allocation(100, 50)
    session = MagicMock()
    session.scalars.return_value.first.return_value = row

    adjust_campaign_prospection_credits(session, 1, 2, 50, 30, campaign_name="LATAM Q1")

    assert row.used_balance == 30


def test_release_user_credits_never_below_zero():
    row = _allocation(100, 5)
    session = MagicMock()
    session.scalars.return_value.first.return_value = row

    release_user_credits(session, 1, 2, 20, reason="test")

    assert row.used_balance == 0


def test_reserve_raises_without_allocation():
    session = MagicMock()
    session.get.return_value = None
    session.scalars.return_value.first.return_value = None
    try:
        reserve_campaign_prospection_credits(session, 1, 2, 5, campaign_name="X")
        assert False, "expected CreditError"
    except CreditError as e:
        assert "no hay créditos asignados" in str(e).lower()

    session.scalars.return_value.first.return_value = _allocation(0, 0)
    try:
        adjust_campaign_prospection_credits(session, 1, 2, 10, 50, campaign_name="X")
        assert False, "expected CreditError"
    except CreditError as e:
        assert "insuficientes" in str(e).lower()


def test_reserve_raises_when_insufficient():
    row = _allocation(10, 9)
    session = MagicMock()
    session.scalars.return_value.first.return_value = row

    try:
        reserve_campaign_prospection_credits(session, 1, 2, 5, campaign_name="X")
        assert False, "expected CreditError"
    except CreditError as e:
        assert "insuficientes" in str(e).lower()
