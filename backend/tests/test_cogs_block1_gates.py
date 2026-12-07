"""L2 WA gate + L2 LI gate + L6 Brave caps + L1 progressive mobile."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.services.lead_sourcing.prospeo_phone import decide_enrich_mobile
from app.services.lead_sourcing.sourcing_efficiency import brave_search_limits
from app.services.manual_prospect_channel_enrichment import (
    apply_linkedin_channel_gate,
    apply_progressive_mobile_gate,
    apply_whatsapp_channel_gate,
    channels_needed_from_sequence_plan,
)


def test_brave_search_limits_cap_at_two():
    max_q, per_query = brave_search_limits(n_region_locs=1)
    assert max_q <= 2
    assert per_query <= 6
    max_q2, _ = brave_search_limits(n_region_locs=20)
    assert max_q2 <= 2


def test_apply_whatsapp_channel_gate_strips_phone_without_wa():
    camp = SimpleNamespace(allowed_channels=["email", "linkedin"], sequence_plan=None)
    needed = {"email", "phone", "linkedin"}
    out = apply_whatsapp_channel_gate(needed, campaign=camp)
    assert "phone" not in out
    assert "email" in out
    assert "linkedin" in out


def test_apply_whatsapp_channel_gate_keeps_phone_with_wa():
    camp = SimpleNamespace(allowed_channels=["email", "whatsapp"], sequence_plan=None)
    needed = {"email", "phone"}
    out = apply_whatsapp_channel_gate(needed, campaign=camp)
    assert "phone" in out


def test_apply_whatsapp_channel_gate_noop_without_campaign():
    needed = {"email", "phone"}
    assert apply_whatsapp_channel_gate(needed, campaign=None) == needed


def test_apply_linkedin_channel_gate_strips_li_without_linkedin():
    camp = SimpleNamespace(allowed_channels=["email", "whatsapp"], sequence_plan=None)
    needed = {"email", "phone", "linkedin"}
    out = apply_linkedin_channel_gate(needed, campaign=camp)
    assert "linkedin" not in out
    assert "email" in out
    assert "phone" in out


def test_apply_linkedin_channel_gate_keeps_li_with_plan_step():
    camp = SimpleNamespace(
        allowed_channels=["email"],
        sequence_plan={"steps": [{"channel": "email"}, {"channel": "linkedin"}]},
    )
    out = apply_linkedin_channel_gate({"email", "linkedin"}, campaign=camp)
    assert "linkedin" in out


def test_apply_linkedin_channel_gate_noop_without_campaign():
    needed = {"email", "linkedin"}
    assert apply_linkedin_channel_gate(needed, campaign=None) == needed


def test_channels_needed_from_plan_whatsapp_step():
    plan = {
        "steps": [
            {"channel": "email"},
            {"channel": "whatsapp"},
        ]
    }
    assert channels_needed_from_sequence_plan(plan) == {"email", "phone"}


def test_progressive_mobile_defers_phone_when_wa_not_first():
    camp = SimpleNamespace(
        allowed_channels=["email", "linkedin", "whatsapp"],
        sequence_plan={
            "mode": "fixed",
            "steps": [
                {"day": 1, "channel": "email"},
                {"day": 4, "channel": "linkedin"},
                {"day": 7, "channel": "whatsapp"},
            ],
        },
    )
    needed = {"email", "linkedin", "phone"}
    out = apply_progressive_mobile_gate(needed, campaign=camp)
    assert "phone" not in out
    assert "email" in out


def test_progressive_mobile_keeps_phone_when_forced():
    camp = SimpleNamespace(
        allowed_channels=["email", "whatsapp"],
        sequence_plan={"steps": [{"channel": "email"}, {"channel": "whatsapp"}]},
    )
    out = apply_progressive_mobile_gate(
        {"email", "phone"}, campaign=camp, force_mobile=True
    )
    assert "phone" in out


def test_decide_enrich_mobile_requires_email_unless_wa_only():
    person = {"person_id": "x"}
    assert decide_enrich_mobile(person, want_mobile=True, has_usable_email=False) is False
    assert (
        decide_enrich_mobile(
            person, want_mobile=True, has_usable_email=False, wa_only_sequence=True
        )
        is True
    )
    person_with_email = {"email": {"email": "a@b.com", "revealed": True}}
    assert (
        decide_enrich_mobile(person_with_email, want_mobile=True, has_usable_email=True)
        is True
    )


def test_search_pages_l5_default_one_page():
    from app.services.lead_sourcing.sourcing_efficiency import (
        search_cap_for_need,
        search_pages_for_need,
    )

    assert search_pages_for_need(exclude_pressure=0) == (1,)
    assert search_pages_for_need(exclude_pressure=5) == (1, 2)
    assert search_cap_for_need(limit=10, exclude_pressure=0) <= 40


def test_channels_needed_for_first_touch_linkedin_only():
    from app.services.manual_prospect_channel_enrichment import channels_needed_for_first_touch

    camp = SimpleNamespace(
        allowed_channels=["linkedin", "email", "whatsapp"],
        sequence_plan={
            "mode": "fixed",
            "steps": [
                {"day": 1, "channel": "linkedin"},
                {"day": 4, "channel": "email"},
                {"day": 7, "channel": "whatsapp"},
            ],
        },
    )
    assert channels_needed_for_first_touch(camp.sequence_plan, campaign=camp) == {
        "linkedin"
    }


def test_role_first_filter_variants_never_require_mobile_verified():
    from app.services.lead_sourcing.role_person_search import build_role_first_filter_variants

    camp = SimpleNamespace(target_role="Head of Sales", target_country="Argentina")
    with (
        patch(
            "app.services.lead_sourcing.role_person_search.resolve_canonical_locations",
            return_value=["Argentina"],
        ),
        patch(
            "app.services.lead_sourcing.role_person_search.prospeo_role_title_includes",
            return_value=["Head of Sales"],
        ),
    ):
        variants, meta = build_role_first_filter_variants(camp, require_mobile=True)
    assert meta.get("prefer_free_mobile") is True
    assert meta.get("require_mobile") is False
    for label, filt in variants:
        details = filt.get("person_contact_details") or {}
        mobile = details.get("mobile") if isinstance(details, dict) else None
        assert mobile not in ("VERIFIED", ["VERIFIED"])
        assert "+mobile" not in label


def test_b2c_filter_variants_never_require_mobile_verified():
    from app.services.lead_sourcing.b2c_person_search import build_b2c_filter_variants

    camp = SimpleNamespace(
        id=1,
        target_country="Argentina",
        target_role="Coach",
        target_area="",
        target_interests="fitness",
        target_language="Español",
    )
    with (
        patch(
            "app.services.lead_sourcing.b2c_person_search.suggest_locations",
            return_value=["Argentina"],
        ),
        patch(
            "app.services.lead_sourcing.b2c_person_search.suggest_job_titles",
            return_value=["Coach"],
        ),
    ):
        variants, _meta = build_b2c_filter_variants(camp, require_mobile=True)
    for label, filt in variants:
        details = filt.get("person_contact_details") or {}
        mobile = details.get("mobile") if isinstance(details, dict) else None
        assert mobile not in ("VERIFIED", ["VERIFIED"])
        assert "+mobile" not in label


def test_maybe_enrich_defers_email_when_flagged():
    from app.services.lead_sourcing import role_person_search as role

    person = {
        "person_id": "pid1",
        "linkedin_url": "https://linkedin.com/in/foo",
        "company": {"name": "Acme"},
    }
    with patch(
        "app.services.lead_sourcing.role_person_search.enrich_person_by_id"
    ) as enrich:
        out = role._maybe_enrich_if_needed(person, defer_email=True)
    enrich.assert_not_called()
    assert out.get("person_id") == "pid1"


def test_maybe_enrich_hydrates_cache_before_paid_call():
    from app.services.lead_sourcing import role_person_search as role

    person = {"person_id": "pid2", "company": {"name": "Acme"}}
    hydrated = {
        "person_id": "pid2",
        "company": {"name": "Acme"},
        "email": {"email": "a@acme.com", "revealed": True},
        "_nexus_from_cache": True,
    }
    db = MagicMock()
    with (
        patch(
            "app.services.nexus_contact_cache.hydrate_person_dict_from_cache",
            return_value=hydrated,
        ) as hydrate,
        patch(
            "app.services.lead_sourcing.role_person_search.enrich_person_by_id"
        ) as enrich,
    ):
        out = role._maybe_enrich_if_needed(person, db=db)
    hydrate.assert_called_once()
    enrich.assert_not_called()
    assert out.get("_nexus_from_cache") is True


def test_remember_company_domain_stores_employee_count():
    from app.database.session import SessionLocal
    from app.services.nexus_contact_cache import (
        find_company_employee_count,
        remember_company_domain,
    )

    db = SessionLocal()
    try:
        remember_company_domain(
            db,
            name="Firmo Co",
            domain="firmoco.com",
            employee_count=120,
            source_provider="test",
        )
        db.commit()
        assert (
            find_company_employee_count(
                db, company_name="Firmo Co", domain="firmoco.com"
            )
            == 120
        )
    finally:
        db.close()
