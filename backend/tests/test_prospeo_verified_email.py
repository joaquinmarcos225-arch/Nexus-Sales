from types import SimpleNamespace

from app.services.lead_sourcing.icp_import_gate import contact_quality_rank, icp_lead_rank_key
from app.services.lead_sourcing.prospeo_phone import person_email_verified
from app.services.lead_sourcing.providers.prospeo_mvp import extract_email_phone


def _person(status: str | None) -> dict:
    email = {"email": "ana@acme.com", "revealed": True}
    if status is not None:
        email["status"] = status
    return {"full_name": "Ana Paz", "email": email}


def test_unverified_email_is_still_used() -> None:
    assert extract_email_phone(_person("UNVERIFIED"))[0] == "ana@acme.com"
    assert person_email_verified(_person("VERIFIED"))
    assert not person_email_verified(_person("UNVERIFIED"))
    assert not person_email_verified(_person(None))


def _lead(*, email_ok: bool, mobile_ok: bool, score: int = 80) -> SimpleNamespace:
    return SimpleNamespace(
        email_verified=email_ok,
        mobile_verified=mobile_ok,
        compatibility_score=score,
        industry="SaaS",
        country="Argentina",
        company_size=None,
        employee_count=None,
    )


def test_contact_quality_groups() -> None:
    assert contact_quality_rank(_lead(email_ok=True, mobile_ok=True)) == 0
    assert contact_quality_rank(_lead(email_ok=True, mobile_ok=False)) == 1
    assert contact_quality_rank(_lead(email_ok=False, mobile_ok=True)) == 1
    assert contact_quality_rank(_lead(email_ok=False, mobile_ok=False)) == 2


def test_groups_first_then_best_icp_inside_each_group() -> None:
    camp = SimpleNamespace(target_industry="SaaS", target_country="Argentina", target_company_size=None)
    both_80 = _lead(email_ok=True, mobile_ok=True, score=80)
    both_90 = _lead(email_ok=True, mobile_ok=True, score=90)
    mail_only_85 = _lead(email_ok=True, mobile_ok=False, score=85)
    wa_only_95 = _lead(email_ok=False, mobile_ok=True, score=95)
    none_99 = _lead(email_ok=False, mobile_ok=False, score=99)
    ranked = sorted(
        [none_99, mail_only_85, both_80, wa_only_95, both_90],
        key=lambda x: icp_lead_rank_key(x, camp),
    )
    assert ranked == [both_90, both_80, wa_only_95, mail_only_85, none_99]
