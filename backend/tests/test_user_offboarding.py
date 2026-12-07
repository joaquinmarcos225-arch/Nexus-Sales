"""Permisos para desvincular usuarios y elegir quién recibe la cartera."""

from app.models.enums import UserRole
from app.models.user import User
from app.services.user_offboarding import can_offboard, can_receive_portfolio


def _user(uid: int, role: str, team_id: int | None = None, *, active: bool = True, company_id: int = 1) -> User:
    return User(
        id=uid,
        company_id=company_id,
        team_id=team_id,
        first_name="T",
        last_name="U",
        name=f"User {uid}",
        email=f"u{uid}@test.com",
        role=role,
        password_hash="x",
        is_active=active,
    )


def test_director_can_offboard_anyone_but_owner_and_self():
    director = _user(1, UserRole.gerente.value)
    assert can_offboard(director, _user(2, UserRole.sdr.value, 10))
    assert can_offboard(director, _user(3, UserRole.manager.value, 10))
    assert not can_offboard(director, _user(4, UserRole.owner.value))
    assert not can_offboard(director, director)


def test_owner_can_offboard_other_owner():
    owner = _user(1, UserRole.owner.value)
    assert can_offboard(owner, _user(2, UserRole.owner.value))


def test_manager_only_offboards_sdrs_of_own_team():
    manager = _user(1, UserRole.manager.value, team_id=10)
    assert can_offboard(manager, _user(2, UserRole.sdr.value, team_id=10))
    assert not can_offboard(manager, _user(3, UserRole.sdr.value, team_id=99))
    assert not can_offboard(manager, _user(4, UserRole.manager.value, team_id=10))
    assert not can_offboard(_user(5, UserRole.manager.value), _user(6, UserRole.sdr.value))


def test_sdr_cannot_offboard():
    sdr = _user(1, UserRole.sdr.value, team_id=10)
    assert not can_offboard(sdr, _user(2, UserRole.sdr.value, team_id=10))


def test_cannot_offboard_inactive_or_other_company():
    director = _user(1, UserRole.gerente.value)
    assert not can_offboard(director, _user(2, UserRole.sdr.value, active=False))
    assert not can_offboard(director, _user(3, UserRole.sdr.value, company_id=2))


def test_manager_receiver_must_be_self_or_own_team():
    manager = _user(1, UserRole.manager.value, team_id=10)
    departing = _user(2, UserRole.sdr.value, team_id=10)
    assert can_receive_portfolio(manager, departing, manager)
    assert can_receive_portfolio(manager, departing, _user(3, UserRole.sdr.value, team_id=10))
    assert not can_receive_portfolio(manager, departing, _user(4, UserRole.sdr.value, team_id=99))
    assert not can_receive_portfolio(manager, departing, departing)


def test_receiver_must_be_active():
    director = _user(1, UserRole.gerente.value)
    departing = _user(2, UserRole.sdr.value, team_id=10)
    assert not can_receive_portfolio(director, departing, _user(3, UserRole.sdr.value, active=False))
    assert can_receive_portfolio(director, departing, _user(4, UserRole.sdr.value, team_id=99))
