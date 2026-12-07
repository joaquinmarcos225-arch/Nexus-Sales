"""Login de verificación para apps internas: confirma credenciales sin token ni cambios."""

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.security import hash_password
from app.database.base import Base
from app.models.company import Company
from app.models.user import User
from app.routes.auth import SupportLoginRequest, verify_login


def _session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def _user(db):
    company = Company(name="Co", employee_count=5, plan="starter")
    db.add(company)
    db.flush()
    user = User(
        company_id=company.id,
        email="ivan@t.com",
        first_name="Iván",
        last_name="Pérez",
        name="Iván Pérez",
        role="sdr",
        password_hash=hash_password("secreta123"),
    )
    db.add(user)
    db.flush()
    return user


def test_verify_login_confirms_without_token_or_name_change():
    db = _session()
    user = _user(db)
    out = verify_login(SupportLoginRequest(email="IVAN@t.com", password="secreta123"), db=db)
    assert out.user_id == user.id and out.company_id == user.company_id
    assert out.access_token is None
    assert db.get(User, user.id).name == "Iván Pérez"


def test_verify_login_rejects_wrong_password():
    db = _session()
    _user(db)
    with pytest.raises(HTTPException) as exc:
        verify_login(SupportLoginRequest(email="ivan@t.com", password="otra"), db=db)
    assert exc.value.status_code == 401
