"""Support da de alta empresas (sin créditos) y el plan a medida mantiene sus créditos mes a mes."""

from unittest.mock import patch

import pytest
from fastapi import HTTPException

from app.models.company import Company
from app.models.credit_wallet import CreditWallet
from app.models.user import User
from app.routes.support_companies import NewCompanyBody, create_client_company
from app.services.billing_ops import get_or_create_cycle


def _body(**kw):
    data = dict(company_name="ButtereX", plan="custom", custom_credits=50, billing_day=15,
                first_name="Bea", last_name="Butter", email="bea@butterex.com", password="secreto1")
    data.update(kw)
    return NewCompanyBody(**data)


def _session():
    from tests.test_explorar import _session

    return _session()


def test_support_creates_company_without_credits():
    db = _session()
    ops = User(company_id=1, email="ops@nexus.com", first_name="Ops", last_name="", name="Ops", role="owner", password_hash="x")
    with patch("app.routes.support_companies.is_nexus_support_ops", return_value=True):
        out = create_client_company(_body(), db=db, user=ops)
    company = db.get(Company, out["company_id"] if "company_id" in out else out["id"])
    assert company.plan == "custom"
    wallet = db.query(CreditWallet).filter_by(company_id=company.id).one()
    assert wallet.total_balance == 0
    director = db.query(User).filter_by(company_id=company.id).one()
    assert director.role == "owner" and director.email == "bea@butterex.com"
    assert get_or_create_cycle(db, company.id).credits_to_grant == 50


def test_only_ops_can_create_company():
    db = _session()
    someone = User(company_id=1, email="x@x.com", first_name="X", last_name="", name="X", role="owner", password_hash="x")
    with patch("app.routes.support_companies.is_nexus_support_ops", return_value=False):
        with pytest.raises(HTTPException) as e:
            create_client_company(_body(), db=db, user=someone)
    assert e.value.status_code == 403


def test_custom_plan_needs_credits():
    db = _session()
    ops = User(company_id=1, email="ops@nexus.com", first_name="Ops", last_name="", name="Ops", role="owner", password_hash="x")
    with patch("app.routes.support_companies.is_nexus_support_ops", return_value=True):
        with pytest.raises(HTTPException) as e:
            create_client_company(_body(custom_credits=None), db=db, user=ops)
    assert e.value.status_code == 400


def test_custom_plan_keeps_credits_next_month():
    db = _session()
    ops = User(company_id=1, email="ops@nexus.com", first_name="Ops", last_name="", name="Ops", role="owner", password_hash="x")
    with patch("app.routes.support_companies.is_nexus_support_ops", return_value=True):
        out = create_client_company(_body(), db=db, user=ops)
    cid = out["company_id"] if "company_id" in out else out["id"]
    current = get_or_create_cycle(db, cid)
    year, month = map(int, current.cycle_key.split("-"))
    nxt = f"{year + (month == 12)}-{1 if month == 12 else month + 1:02d}"
    assert get_or_create_cycle(db, cid, cycle_key=nxt).credits_to_grant == 50
