"""Support: eliminar una cuenta pasa su cartera al director, devuelve créditos y libera el mail."""

import pytest
from fastapi import HTTPException

from app.models.enums import UserRole
from app.models.prospect import Prospect
from app.models.seller_allocation import SellerCreditAllocation
from app.models.user import User
from app.services import ops_agenda as oa
from app.services.user_offboarding import delete_account


def _user(db, company_id, email, role):
    u = User(company_id=company_id, email=email, first_name=email, last_name="", name=email, role=role, password_hash="x")
    db.add(u)
    db.flush()
    return u


def _setup():
    from tests.test_explorar import _session, _setup

    db = _session()
    cid, sdr_id = _setup(db, credits=7)
    director = _user(db, cid, "dir@co.com", UserRole.gerente.value)
    ops = _user(db, cid, "ops@nexus.com", UserRole.owner.value)
    return db, cid, db.get(User, sdr_id), director, ops


def test_delete_hands_over_and_frees_email():
    db, cid, sdr, director, ops = _setup()
    p = Prospect(company_id=cid, campaign_id=0, owner_user_id=sdr.id, name="Ana", company_name="Acme",
                 role="CEO", status="contacted", compatibility_score=80, interest_probability=50)
    db.add(p)
    db.flush()

    out = delete_account(db, actor=director, user=sdr)

    db.refresh(p)
    assert p.owner_user_id == ops.id
    assert out["credits_returned"] == 7
    alloc = db.query(SellerCreditAllocation).filter_by(company_id=cid, seller_id=sdr.id).one()
    assert alloc.allocated_balance == 0
    assert not sdr.is_active and sdr.deleted_at is not None
    assert sdr.email != "sdr@test.com"
    assert all(u["id"] != sdr.id for u in oa.company_detail(db, db.get(type(sdr.company), cid))["team"])


def test_cannot_delete_self_or_only_director():
    db, cid, sdr, director, ops = _setup()
    with pytest.raises(HTTPException):
        delete_account(db, actor=director, user=director)
    delete_account(db, actor=director, user=ops)
    with pytest.raises(HTTPException) as e:
        delete_account(db, actor=sdr, user=director)
    assert "único director" in e.value.detail


def test_delete_last_user_hides_company_from_support_agenda(monkeypatch):
    from app.models.company import Company

    db, cid, sdr, director, ops = _setup()
    monkeypatch.setenv("NEXUS_OPS_COMPANY_ID", "1")
    other = Company(name="Cliente prueba", plan="custom")
    db.add(other)
    db.flush()
    solo = _user(db, other.id, "agus@cliente.com", UserRole.gerente.value)
    assert any(c.id == other.id for c in oa.all_companies(db))

    out = delete_account(db, actor=ops, user=solo)
    assert out["reassigned_to"] is None
    assert not solo.is_active and solo.deleted_at is not None
    assert all(c.id != other.id for c in oa.all_companies(db))
