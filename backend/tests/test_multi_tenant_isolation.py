"""P1 multi-tenant: empresa A no accede a recursos de empresa B (API + webhook interno)."""

from __future__ import annotations

import os
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.security import create_access_token
from app.database.base import Base
from app.database.session import get_db
from app.main import app
from app.models.campaign import Campaign
from app.models.company import Company
from app.models.enums import CampaignStatus, UserRole
from app.models.meeting import Meeting
from app.models.outreach import OutreachMessage
from app.models.outreach_task import OutreachTask
from app.models.product import Product
from app.models.prospect import Prospect
from app.models.seller_allocation import SellerCreditAllocation
from app.models.user import User
from app.services import whatsapp_meow_service as wa_svc
from app.services.whatsapp_meow_simulate import reset_local_simulate_engine_for_tests


@pytest.fixture(autouse=True)
def _wa_sim(monkeypatch):
    monkeypatch.delenv("NEXUS_WHATSAPP_MEOW_URL", raising=False)
    monkeypatch.setenv("NEXUS_WHATSAPP_SIMULATE", "1")
    monkeypatch.setenv("NEXUS_WHATSAPP_INTERNAL_TOKEN", "tenant-test-internal-token")
    reset_local_simulate_engine_for_tests()


@pytest.fixture
def tenant_world(tmp_path):
    db_path = tmp_path / "mt.db"
    engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    db = Session()

    def _company(name: str) -> Company:
        c = Company(name=name, plan="starter", employee_count=5)
        db.add(c)
        db.flush()
        return c

    def _user(company: Company, email: str, *, role: UserRole = UserRole.gerente) -> User:
        u = User(
            company_id=company.id,
            email=email,
            first_name="T",
            last_name="U",
            name="TU",
            role=role.value,
            password_hash="x",
            is_active=True,
        )
        db.add(u)
        db.flush()
        db.add(
            SellerCreditAllocation(
                company_id=company.id,
                seller_id=u.id,
                allocated_balance=50,
                used_balance=0,
            )
        )
        return u

    def _campaign(company: Company, seller: User, name: str) -> Campaign:
        product = Product(
            company_id=company.id,
            name=f"Prod {name}",
            description="Producto test",
            is_active=True,
        )
        db.add(product)
        db.flush()
        camp = Campaign(
            company_id=company.id,
            seller_id=seller.id,
            product_id=product.id,
            name=name,
            prospect_count=10,
            calendar_link="https://cal.test/x",
            timezone="America/Argentina/Buenos_Aires",
            available_hours="9-18",
            tone="profesional",
            estimated_meetings_min=1,
            estimated_meetings_max=2,
            estimated_cost_min=1,
            estimated_cost_max=2,
            status=CampaignStatus.running.value,
        )
        db.add(camp)
        db.flush()
        return camp

    ca = _company("Empresa-A-Secret")
    cb = _company("Empresa-B-Secret")
    ua = _user(ca, "a@tenant.test")
    ub = _user(cb, "b@tenant.test")
    camp_a = _campaign(ca, ua, "Camp-A")
    camp_b = _campaign(cb, ub, "Camp-B")

    pa = Prospect(
        company_id=ca.id,
        campaign_id=camp_a.id,
        name="Prospecto A",
        company_name="Acme A",
        email="a@acme.com",
        status="imported",
        compatibility_score=50,
        interest_probability=50,
    )
    pb = Prospect(
        company_id=cb.id,
        campaign_id=camp_b.id,
        name="Prospecto B",
        company_name="Acme B",
        email="b@other.com",
        status="imported",
        compatibility_score=50,
        interest_probability=50,
    )
    db.add_all([pa, pb])
    db.flush()

    msg_b = OutreachMessage(
        prospect_id=pb.id,
        campaign_id=camp_b.id,
        sender_type="prospect",
        message="Secreto de B",
        channel="email",
        direction="inbound",
    )
    db.add(msg_b)

    meet_b = Meeting(
        company_id=cb.id,
        campaign_id=camp_b.id,
        prospect_id=pb.id,
        title="Reunión B",
        scheduled_for=datetime(2026, 6, 1, 15, 0, tzinfo=UTC),
        meeting_status="pending",
    )
    db.add(meet_b)

    task_b = OutreachTask(
        company_id=cb.id,
        campaign_id=camp_b.id,
        prospect_id=pb.id,
        task_kind="scheduled_followup",
        title="Follow B",
        due_at=datetime(2026, 6, 2, 12, 0, tzinfo=UTC),
        status="pending",
    )
    db.add(task_b)

    wa_row = wa_svc.create_pairing_session(db, company_id=cb.id, user_id=ub.id)
    db.commit()

    token_a = create_access_token(user_id=ua.id, company_id=ca.id, role=ua.role)
    token_b = create_access_token(user_id=ub.id, company_id=cb.id, role=ub.role)

    def _db():
        yield db

    app.dependency_overrides[get_db] = _db
    client = TestClient(app)

    world = {
        "db": db,
        "client": client,
        "ca": ca,
        "cb": cb,
        "ua": ua,
        "ub": ub,
        "camp_a": camp_a,
        "camp_b": camp_b,
        "pa": pa,
        "pb": pb,
        "meet_b": meet_b,
        "task_b": task_b,
        "wa_b": wa_row,
        "auth_a": {"Authorization": f"Bearer {token_a}"},
        "auth_b": {"Authorization": f"Bearer {token_b}"},
    }
    yield world
    app.dependency_overrides.clear()
    db.close()


def _assert_not_found(r, *, forbid_substrings: tuple[str, ...] = ()):
    assert r.status_code == 404, r.text
    body = (r.text or "").lower()
    for s in forbid_substrings:
        assert s.lower() not in body


def test_cross_tenant_campaign_read(tenant_world):
    c = tenant_world["client"]
    auth = tenant_world["auth_a"]
    camp_b = tenant_world["camp_b"]
    r = c.get(f"/campaigns/{camp_b.id}", headers=auth)
    _assert_not_found(r, forbid_substrings=("Empresa-B-Secret", "Camp-B"))


def test_cross_tenant_campaign_patch_and_delete(tenant_world):
    c = tenant_world["client"]
    auth = tenant_world["auth_a"]
    camp_b = tenant_world["camp_b"]
    r = c.patch(f"/campaigns/{camp_b.id}", json={"name": "Hackeado"}, headers=auth)
    _assert_not_found(r)
    r2 = c.delete(f"/campaigns/{camp_b.id}", headers=auth)
    assert r2.status_code == 404


def test_cross_tenant_prospect_conversation(tenant_world):
    c = tenant_world["client"]
    auth = tenant_world["auth_a"]
    pb = tenant_world["pb"]
    r = c.get(f"/prospects/{pb.id}/conversation", headers=auth)
    _assert_not_found(r, forbid_substrings=("Secreto de B", "Prospecto B"))


def test_cross_tenant_company_listings_and_analytics(tenant_world):
    c = tenant_world["client"]
    auth = tenant_world["auth_a"]
    cb = tenant_world["cb"]
    r = c.get(f"/companies/{cb.id}/campaigns", headers=auth)
    _assert_not_found(r, forbid_substrings=("Empresa-B-Secret",))
    r2 = c.get("/analytics", params={"company_id": cb.id}, headers=auth)
    _assert_not_found(r2)


def test_cross_tenant_meeting_and_operations(tenant_world):
    c = tenant_world["client"]
    auth = tenant_world["auth_a"]
    cb = tenant_world["cb"]
    meet_b = tenant_world["meet_b"]
    pb = tenant_world["pb"]
    task_b = tenant_world["task_b"]
    r = c.patch(
        f"/companies/{cb.id}/meetings/{meet_b.id}",
        json={"title": "Robo"},
        headers=auth,
    )
    _assert_not_found(r)
    r2 = c.get(f"/companies/{cb.id}/operations/overview", headers=auth)
    _assert_not_found(r2)
    r3 = c.get(
        f"/companies/{cb.id}/prospects/{pb.id}/ai-timeline",
        headers=auth,
    )
    _assert_not_found(r3)
    r4 = c.post(
        f"/companies/{cb.id}/outreach-tasks/{task_b.id}/retry",
        headers=auth,
    )
    _assert_not_found(r4)


def test_cross_tenant_whatsapp_session_path(tenant_world):
    c = tenant_world["client"]
    auth = tenant_world["auth_a"]
    cb = tenant_world["cb"]
    ub = tenant_world["ub"]
    r = c.get(
        f"/companies/{cb.id}/users/{ub.id}/whatsapp/sessions",
        headers=auth,
    )
    _assert_not_found(r)


def test_internal_webhook_rejects_foreign_session_tenant(tenant_world):
    c = tenant_world["client"]
    wa_b = tenant_world["wa_b"]
    ca = tenant_world["ca"]
    ua = tenant_world["ua"]
    token = os.environ["NEXUS_WHATSAPP_INTERNAL_TOKEN"]
    r = c.post(
        "/internal/whatsapp/meow/events",
        headers={"X-Nexus-Internal-Token": token},
        json={
            "session_id": wa_b.session_uuid,
            "company_id": ca.id,
            "user_id": ua.id,
            "from": "5491112223333@s.whatsapp.net",
            "body": "inject",
            "whatsapp_msg_id": "evil-1",
        },
    )
    assert r.status_code == 404
    assert "Secreto" not in (r.text or "")


def test_tenant_a_list_does_not_include_b(tenant_world):
    c = tenant_world["client"]
    auth = tenant_world["auth_a"]
    ca = tenant_world["ca"]
    r = c.get(f"/companies/{ca.id}/campaigns", headers=auth)
    assert r.status_code == 200
    names = {row.get("name") for row in r.json()}
    assert "Camp-B" not in names
    assert "Camp-A" in names


def test_cross_tenant_prospect_patch_and_delete(tenant_world):
    c = tenant_world["client"]
    auth = tenant_world["auth_a"]
    pb = tenant_world["pb"]
    r = c.patch(f"/prospects/{pb.id}", json={"name": "Robado"}, headers=auth)
    _assert_not_found(r, forbid_substrings=("Prospecto B", "Robado"))
    r2 = c.delete(f"/prospects/{pb.id}", headers=auth)
    assert r2.status_code == 404


def test_cross_tenant_product_mutations(tenant_world):
    c = tenant_world["client"]
    auth = tenant_world["auth_a"]
    camp_b = tenant_world["camp_b"]
    pid = camp_b.product_id
    assert pid is not None
    r = c.patch(f"/products/{pid}", json={"name": "Robo producto"}, headers=auth)
    _assert_not_found(r, forbid_substrings=("Robo producto",))
    r2 = c.delete(f"/products/{pid}", headers=auth)
    assert r2.status_code == 404


def test_cross_tenant_gmail_payload_ids(tenant_world):
    c = tenant_world["client"]
    auth = tenant_world["auth_a"]
    ca = tenant_world["ca"]
    ua = tenant_world["ua"]
    camp_b = tenant_world["camp_b"]
    pb = tenant_world["pb"]
    r = c.post(
        "/gmail/drafts",
        headers=auth,
        json={
            "company_id": ca.id,
            "user_id": ua.id,
            "campaign_id": camp_b.id,
            "prospect_id": pb.id,
            "subject": "X",
            "body": "Y",
        },
    )
    assert r.status_code == 404
    assert "Secreto" not in (r.text or "")


def test_cross_tenant_gmail_wrong_company_in_payload(tenant_world):
    c = tenant_world["client"]
    auth = tenant_world["auth_a"]
    cb = tenant_world["cb"]
    ua = tenant_world["ua"]
    r = c.post(
        "/gmail/sync-inbound",
        headers=auth,
        json={
            "company_id": cb.id,
            "user_id": ua.id,
            "campaign_id": 1,
        },
    )
    assert r.status_code == 404
    assert "Empresa-B-Secret" not in (r.text or "")


def test_cross_tenant_whatsapp_foreign_user_in_path(tenant_world):
    """Usuario A no puede usar user_id de B aunque adivine el id (404, no filtrar tenant)."""
    c = tenant_world["client"]
    auth = tenant_world["auth_a"]
    ca = tenant_world["ca"]
    ub = tenant_world["ub"]
    r = c.get(
        f"/companies/{ca.id}/users/{ub.id}/whatsapp/sessions",
        headers=auth,
    )
    _assert_not_found(r)


def test_cross_tenant_whatsapp_session_uuid(tenant_world):
    c = tenant_world["client"]
    auth = tenant_world["auth_a"]
    ca = tenant_world["ca"]
    ua = tenant_world["ua"]
    wa_b = tenant_world["wa_b"]
    r = c.get(
        f"/companies/{ca.id}/users/{ua.id}/whatsapp/sessions/{wa_b.session_uuid}",
        headers=auth,
    )
    assert r.status_code == 404
    assert "Secreto" not in (r.text or "")


def test_cross_tenant_outreach_tasks_list(tenant_world):
    c = tenant_world["client"]
    auth = tenant_world["auth_a"]
    cb = tenant_world["cb"]
    r = c.get(f"/companies/{cb.id}/outreach-tasks", headers=auth)
    _assert_not_found(r)


def test_cross_tenant_meetings_list(tenant_world):
    c = tenant_world["client"]
    auth = tenant_world["auth_a"]
    cb = tenant_world["cb"]
    r = c.get(f"/companies/{cb.id}/meetings", headers=auth)
    _assert_not_found(r, forbid_substrings=("Reunión B", "Prospecto B"))


def test_cross_tenant_sequence_pause(tenant_world):
    c = tenant_world["client"]
    auth = tenant_world["auth_a"]
    pb = tenant_world["pb"]
    r = c.post(f"/prospects/{pb.id}/sequence/pause", headers=auth)
    _assert_not_found(r)
