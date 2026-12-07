"""Base propia de contactos: solo equipo Nexus, búsqueda y export CSV."""

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.models.company import Company
from app.models.nexus_contact_cache import NexusContactCache
from app.models.user import User
from app.routes.contact_base import export_contact_base, list_contact_base


def _session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def _user(db, *, role):
    company = Company(name="Co", employee_count=5, plan="starter")
    db.add(company)
    db.flush()
    user = User(company_id=company.id, email=f"{role}@t.com", first_name="A", last_name="B", name="A B", role=role, password_hash="x")
    db.add(user)
    db.add_all(
        [
            NexusContactCache(full_name="Ana Paz", company_name="Acme", email="ana@acme.com", phone="+5491100000000"),
            NexusContactCache(full_name="Luis Gómez", company_name="Beta", linkedin_url="https://linkedin.com/in/luis"),
        ]
    )
    db.flush()
    return user


def test_only_nexus_team_can_see_the_base(monkeypatch):
    monkeypatch.delenv("NEXUS_SUPPORT_OPS_EMAILS", raising=False)
    monkeypatch.setenv("NEXUS_OPS_COMPANY_ID", "999")
    db = _session()
    user = _user(db, role="owner")
    with pytest.raises(HTTPException) as exc:
        list_contact_base(q=None, with_email=False, with_phone=False, page=1, page_size=50, db=db, user=user)
    assert exc.value.status_code == 403


def test_list_search_and_export(monkeypatch):
    monkeypatch.delenv("NEXUS_SUPPORT_OPS_EMAILS", raising=False)
    monkeypatch.setenv("NEXUS_OPS_COMPANY_ID", "1")
    db = _session()
    user = _user(db, role="owner")

    out = list_contact_base(q=None, with_email=False, with_phone=False, page=1, page_size=50, db=db, user=user)
    assert out["total"] == 2
    assert out["summary"] == {"contacts": 2, "with_email": 1, "with_phone": 1, "with_linkedin": 1}

    only_email = list_contact_base(q=None, with_email=True, with_phone=False, page=1, page_size=50, db=db, user=user)
    assert [r["full_name"] for r in only_email["results"]] == ["Ana Paz"]

    found = list_contact_base(q="beta", with_email=False, with_phone=False, page=1, page_size=50, db=db, user=user)
    assert [r["full_name"] for r in found["results"]] == ["Luis Gómez"]

    csv_text = export_contact_base(q=None, with_email=False, with_phone=False, db=db, user=user).body.decode("utf-8")
    assert csv_text.startswith("\ufeffNombre;Cargo;Empresa")
    assert "Ana Paz" in csv_text and "Luis Gómez" in csv_text
