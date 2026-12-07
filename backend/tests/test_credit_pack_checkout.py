"""Tests de checkout one-shot de paquetes de créditos."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.models.company import Company
from app.services.billing.credit_pack_checkout import (
    fulfill_credit_pack_purchase,
    pack_external_reference,
    pack_purchase_already_fulfilled,
    parse_nexus_external_ref,
)
from app.services.credits import ensure_wallet, get_wallet_totals


def _session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def _company(db) -> Company:
    c = Company(name="PackCo", plan="starter", employee_count=3, billing_status="none")
    db.add(c)
    db.flush()
    ensure_wallet(db, c)
    db.refresh(c)
    return c


def test_pack_external_reference():
    assert pack_external_reference(42, "m") == "nexus-company-42-pack-m"


@pytest.mark.parametrize(
    "ref,company_id,ref_type,value",
    [
        ("nexus-company-7-pack-s", 7, "pack", "s"),
        ("nexus-company-3-plan-growth", 3, "plan", "growth"),
        ("invalid", None, None, None),
    ],
)
def test_parse_nexus_external_ref(ref, company_id, ref_type, value):
    assert parse_nexus_external_ref(ref) == (company_id, ref_type, value)


def test_fulfill_credit_pack_purchase():
    db = _session()
    company = _company(db)

    result = fulfill_credit_pack_purchase(
        db,
        company.id,
        "s",
        provider="dev",
        payment_ref="pay-test-1",
    )
    db.commit()

    assert result["ok"] is True
    assert result["credits"] == 100
    _, total, _, _ = get_wallet_totals(db, company.id)
    assert total == 100

    dup = fulfill_credit_pack_purchase(
        db,
        company.id,
        "s",
        provider="dev",
        payment_ref="pay-test-1",
    )
    assert dup["action"] == "already_fulfilled"
    _, total2, _, _ = get_wallet_totals(db, company.id)
    assert total2 == 100


def test_pack_purchase_already_fulfilled():
    db = _session()
    company = _company(db)
    fulfill_credit_pack_purchase(
        db,
        company.id,
        "m",
        provider="stripe",
        payment_ref="pi_abc",
    )
    db.commit()
    assert pack_purchase_already_fulfilled(
        db,
        company_id=company.id,
        payment_ref="pi_abc",
        provider="stripe",
    )
