"""Al eliminar/achicar una campaña solo vuelven créditos reservados en el mes en curso."""

from datetime import UTC, datetime, timedelta

from app.models.campaign import Campaign
from app.models.credit_ledger import CreditLedgerEntry
from app.models.seller_allocation import SellerCreditAllocation
from app.services.credits import release_campaign_unused_credits


def _setup(created_days_ago: int):
    from tests.test_explorar import _session, _setup as base

    db = _session()
    cid, uid = base(db, credits=10)
    from app.models.company import Company
    from app.services.credits import ensure_wallet

    wallet = ensure_wallet(db, db.get(Company, cid))
    wallet.plan_last_credited_at = datetime.now(UTC) - timedelta(days=8)
    alloc = db.query(SellerCreditAllocation).filter_by(company_id=cid, seller_id=uid).one()
    alloc.used_balance = 5
    camp = Campaign(company_id=cid, seller_id=uid, name="Test", prospect_count=5)
    camp.created_at = datetime.now(UTC) - timedelta(days=created_days_ago)
    db.flush()
    return db, alloc, camp


def test_campaign_from_this_month_refunds():
    db, alloc, camp = _setup(created_days_ago=2)
    assert release_campaign_unused_credits(db, camp, 5, action="eliminar") == 5
    db.refresh(alloc)
    assert alloc.used_balance == 0


def test_campaign_created_same_second_as_activation_refunds():
    db, alloc, camp = _setup(created_days_ago=0)
    from app.models.company import Company
    from app.services.credits import ensure_wallet

    activated = datetime(2026, 10, 14, 19, 0, 5, 800_000, tzinfo=UTC)
    ensure_wallet(db, db.get(Company, camp.company_id)).plan_last_credited_at = activated
    camp.created_at = activated.replace(microsecond=0)
    assert release_campaign_unused_credits(db, camp, 5, action="eliminar") == 5


def test_campaign_from_closed_month_does_not_refund():
    db, alloc, camp = _setup(created_days_ago=20)
    assert release_campaign_unused_credits(db, camp, 5, action="eliminar") == 0
    db.refresh(alloc)
    assert alloc.used_balance == 5
    note = db.query(CreditLedgerEntry).filter_by(kind="campaign_release_expired").one().note
    assert "mes ya cerrado" in note
