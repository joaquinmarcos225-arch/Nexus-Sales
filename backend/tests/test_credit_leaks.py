"""Fugas de créditos: traspaso de reserva al cambiar vendedor, cupo por histórico."""

from app.models.seller_allocation import SellerCreditAllocation
from app.models.user import User
from app.services.credits import get_wallet_totals, transfer_campaign_reservation


def _env():
    from tests.test_explorar import _campaign, _prospect, _session, _setup

    db = _session()
    cid, uid = _setup(db, credits=100)
    camp = _campaign(db, cid, uid, prospect_count=30)
    alloc = db.query(SellerCreditAllocation).filter_by(seller_id=uid).one()
    alloc.used_balance = 30
    for i in range(10):
        _prospect(db, camp, name=f"P{i}", company_name=f"Co{i}")
    db.flush()
    return db, cid, uid, camp, alloc


def _user(db, cid, *, role, email):
    u = User(
        company_id=cid,
        email=email,
        first_name="N",
        last_name="U",
        name="N U",
        role=role,
        password_hash="x",
    )
    db.add(u)
    db.flush()
    return u


def test_reservation_moves_to_new_seller_without_new_charge():
    db, cid, uid, camp, alloc = _env()
    other = _user(db, cid, role="sdr", email="b@test.com")
    db.add(SellerCreditAllocation(company_id=cid, seller_id=other.id, allocated_balance=50, used_balance=0))
    db.flush()

    moved = transfer_campaign_reservation(db, camp, uid, other.id)

    assert moved == 20
    assert (alloc.allocated_balance, alloc.used_balance) == (80, 10)
    new = db.query(SellerCreditAllocation).filter_by(seller_id=other.id).one()
    assert (new.allocated_balance, new.used_balance) == (70, 20)


def test_reservation_moves_to_director_pool_keeps_free_pool_equal():
    db, cid, uid, camp, alloc = _env()
    director = _user(db, cid, role="gerente", email="dir@test.com")
    from app.models.company import Company
    from app.services.credits import ensure_wallet

    wallet = ensure_wallet(db, db.get(Company, cid))
    wallet.total_balance = 200
    db.flush()
    _, _, _, free_before = get_wallet_totals(db, cid)

    moved = transfer_campaign_reservation(db, camp, uid, director.id)

    assert moved == 20
    _, _, _, free_after = get_wallet_totals(db, cid)
    assert free_after == free_before
    assert (alloc.allocated_balance, alloc.used_balance) == (80, 10)


def test_deleted_prospects_keep_their_paid_slot():
    from app.models.prospect import Prospect
    from app.services.campaign_prospects import get_campaign_prospects_found_total

    db, cid, uid, camp, alloc = _env()
    for p in db.query(Prospect).filter_by(campaign_id=camp.id).limit(4).all():
        db.delete(p)
    db.flush()
    assert get_campaign_prospects_found_total(db, camp.id, campaign=camp) == 10
