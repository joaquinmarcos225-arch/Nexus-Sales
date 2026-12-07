"""Agenda de Soporte: cobrar, cargar proveedores, acreditar y pagos de Nexus."""

from datetime import UTC, date, datetime

from app.models.company import Company
from app.models.ops_agenda import OpsPayment
from app.services import billing_ops
from app.services import ops_agenda as oa
from app.services.credit_ledger import current_plan_cycle_key


def _client(db):
    from tests.test_explorar import _session, _setup

    db = _session()
    cid, uid = _setup(db)
    company = db.get(Company, cid)
    company.id  # noqa: B018
    company.plan = "starter"
    db.flush()
    return db, company, uid


def _kinds(card):
    return [t["kind"] for t in card["tasks"]]


def test_charge_then_top_up_then_grant(monkeypatch):
    db, company, uid = _client(None)
    monkeypatch.setenv("NEXUS_OPS_COMPANY_ID", "999999")
    today = datetime.now(UTC).date()
    oa.update_profile(db, company.id, {"billing_day": today.day if today.day <= 28 else 28})

    assert _kinds(oa.company_card(db, company)) == ["cobrar"]

    billing_ops.mark_paid(db, company.id, actor_user_id=uid)
    tasks = oa.company_card(db, company)["tasks"]
    assert _kinds({"tasks": tasks}) == ["pagar_proveedores"]
    assert set(tasks[0]["tools"]) == {"openai", "prospeo", "brave"}
    assert "OpenAI" in tasks[0]["title"] and "Prospeo" in tasks[0]["title"]

    for tool in ("openai", "prospeo", "brave"):
        billing_ops.mark_tool_top_up(db, company.id, tool, actor_user_id=uid)
    tasks = oa.company_card(db, company)["tasks"]
    assert _kinds({"tasks": tasks}) == ["acreditar"]

    billing_ops.grant_cycle_credits(db, company.id, actor_user_id=uid)
    card = oa.company_card(db, company)
    assert "pagar_proveedores" not in _kinds(card) and "acreditar" not in _kinds(card)
    assert card["paid_this_month"] and card["credits_granted"]


def test_new_signup_gets_credits_only_after_support_flow(monkeypatch):
    from app.models.credit_wallet import CreditWallet
    from app.services.onboarding import register_workspace

    from tests.test_explorar import _session

    monkeypatch.setenv("NEXUS_ALLOW_WORKSPACE_SIGNUP", "1")
    monkeypatch.setenv("NEXUS_OPS_COMPANY_ID", "999999")
    db = _session()
    company, user = register_workspace(
        db, company_name="Nueva", employee_count=5, plan="starter",
        first_name="A", last_name="B", email="a@nueva.com", password="secret12",
    )
    wallet = db.query(CreditWallet).filter_by(company_id=company.id).one()
    assert wallet.total_balance == 0

    billing_ops.mark_paid(db, company.id, actor_user_id=user.id)
    for tool in ("openai", "prospeo", "brave"):
        billing_ops.mark_tool_top_up(db, company.id, tool, actor_user_id=user.id)
    _, granted = billing_ops.grant_cycle_credits(db, company.id, actor_user_id=user.id)
    db.refresh(wallet)
    assert granted > 0 and wallet.total_balance == granted


def test_pay_by_is_five_days_before_credits():
    assert oa.pay_by_date("2026-11", 10) == date(2026, 11, 5)
    assert oa.pay_by_date("2026-11", 3) == date(2026, 10, 29)


def test_next_month_charged_ahead_of_time(monkeypatch):
    db, company, uid = _client(None)
    monkeypatch.setenv("NEXUS_OPS_COMPANY_ID", "999999")
    cycle = billing_ops.get_or_create_cycle(db, company.id, cycle_key="2026-10")
    cycle.paid = True
    cycle.credits_granted = True
    for tool in ("openai", "prospeo", "brave"):
        setattr(cycle, f"{tool}_topped_up_at", datetime.now(UTC))
    db.flush()
    tasks = oa.company_tasks(db, company, cycle=cycle, day=3, today=date(2026, 10, 27))
    assert [t["kind"] for t in tasks] == ["cobrar"]
    assert tasks[0]["cycle_key"] == "2026-11" and tasks[0]["due"] == "2026-10-29"


def test_company_billing_stages_and_countdowns(monkeypatch):
    db, company, uid = _client(None)
    monkeypatch.setenv("NEXUS_OPS_COMPANY_ID", "999999")
    cycle = billing_ops.get_or_create_cycle(db, company.id, cycle_key="2026-11")

    b = oa.company_billing(db, company, cycle=cycle, day=20, today=date(2026, 11, 1))
    assert b["stage"] == "al_dia" and b["days_to_pay"] == 14 and b["pay_by"] == "2026-11-15"
    assert {t["label"] for t in b["providers"]} == {"OpenAI", "Prospeo", "Brave"}
    assert b["providers_by"] == "2026-11-19"

    b = oa.company_billing(db, company, cycle=cycle, day=20, today=date(2026, 11, 12))
    assert b["stage"] == "periodo_pago" and b["days_to_pay"] == 3

    billing_ops.mark_paid(db, company.id, actor_user_id=uid, cycle_key="2026-11")
    b = oa.company_billing(db, company, cycle=cycle, day=20, today=date(2026, 11, 14))
    assert b["stage"] == "pagar_proveedores" and b["days_to_providers"] == 5

    for tool in ("openai", "prospeo", "brave"):
        billing_ops.mark_tool_top_up(db, company.id, tool, actor_user_id=uid, cycle_key="2026-11")
    b = oa.company_billing(db, company, cycle=cycle, day=20, today=date(2026, 11, 15))
    assert b["stage"] == "activar" and b["days_to_credit"] == 5


def test_provider_rows_leave_nexus_fixed_payments():
    db, _, _ = _client(None)
    for name in ("Prospeo (plan)", "OpenAI (saldo)", "Brave Search (plan)"):
        db.add(OpsPayment(name=name, frequency="monthly", active=True))
    db.flush()
    names = {p.name for p in oa.list_payments(db)}
    assert not names & {"Prospeo (plan)", "OpenAI (saldo)", "Brave Search (plan)"}


def _sdr_spend(db, company, uid):
    from app.services.credits import consume_explorar_credit

    consume_explorar_credit(db, company.id, uid, kind="explorar_reveal", note="test")


def test_unpaid_after_credit_day_blocks_new_credits(monkeypatch):
    import pytest

    from app.services.credits import CreditError

    db, company, uid = _client(None)
    monkeypatch.setenv("NEXUS_OPS_COMPANY_ID", "999999")
    monkeypatch.setenv("NEXUS_CREDIT_BLOCK_FROM", "2000-01")
    oa.update_profile(db, company.id, {"billing_day": 1})

    assert oa.company_card(db, company)["credits_blocked"]
    with pytest.raises(CreditError, match="bloqueados"):
        _sdr_spend(db, company, uid)

    billing_ops.mark_paid(db, company.id, actor_user_id=uid)
    assert not oa.company_card(db, company)["credits_blocked"]
    _sdr_spend(db, company, uid)


def test_trial_company_never_blocked_for_plan_payment(monkeypatch):
    db, company, uid = _client(None)
    monkeypatch.setenv("NEXUS_OPS_COMPANY_ID", "999999")
    monkeypatch.setenv("NEXUS_CREDIT_BLOCK_FROM", "2000-01")
    oa.update_profile(db, company.id, {"billing_day": 1})
    company.billing_status = "trialing"
    company.billing_provider = "dev"
    db.flush()
    card = oa.company_card(db, company)
    assert not card["credits_blocked"]
    assert card["is_trial"] is True
    assert card["plan_label"] == "Plan de prueba"
    assert card["price_usd"] == 0.0
    assert card["billing"] is None
    assert card["tasks"] == []
    _sdr_spend(db, company, uid)


def test_no_block_before_start_month(monkeypatch):
    db, company, uid = _client(None)
    monkeypatch.setenv("NEXUS_OPS_COMPANY_ID", "999999")
    monkeypatch.setenv("NEXUS_CREDIT_BLOCK_FROM", "2999-01")
    oa.update_profile(db, company.id, {"billing_day": 1})
    assert not oa.company_card(db, company)["credits_blocked"]
    _sdr_spend(db, company, uid)


def test_charge_not_shown_too_early(monkeypatch):
    db, company, _ = _client(None)
    monkeypatch.setenv("NEXUS_OPS_COMPANY_ID", "999999")
    cycle = billing_ops.get_or_create_cycle(db, company.id, cycle_key=current_plan_cycle_key())
    tasks = oa.company_tasks(db, company, cycle=cycle, day=28, today=date(2026, 10, 1))
    assert tasks == []


def test_nexus_payments_seeded_and_advance_monthly():
    db, _, _ = _client(None)
    agenda = oa.agenda(db)
    railway = next(p for p in oa.list_payments(db) if p.name.startswith("Railway"))
    assert any(i["kind"] == "pago_nexus" and i["status"] == "sin_fecha" for i in agenda["items"])

    railway.next_due = date(2026, 1, 31)
    oa.mark_payment_paid(db, railway)
    assert railway.next_due == date(2026, 2, 28)
    assert railway.last_paid_at is not None

    once = OpsPayment(name="Dominio", frequency="once", next_due=date(2026, 3, 1), active=True)
    db.add(once)
    db.flush()
    oa.mark_payment_paid(db, once)
    assert not once.active


def test_company_detail_has_team_and_profile():
    db, company, _ = _client(None)
    oa.update_profile(db, company.id, {"contact_name": "Ana", "notes": "Paga por link el 5"})
    detail = oa.company_detail(db, company)
    assert detail["profile"]["contact_name"] == "Ana"
    assert detail["team"]
    assert "cycles" in detail
