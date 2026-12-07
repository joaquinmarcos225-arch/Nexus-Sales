"""Import de cupo: oleadas por canal del plan (toque 1, luego 2, …)."""

from types import SimpleNamespace

from app.schemas.lead_sourcing import LeadCandidateRead
from app.services.lead_sourcing.auto_bootstrap import _importable_external_ids
from app.services.lead_sourcing.prospecting_lead import (
    is_prospecting_importable_for_touch,
    lead_matches_sequence_touch_channel,
    ordered_sequence_touch_channels,
)


def _lead(**kw) -> LeadCandidateRead:
    base = dict(
        external_id="ext-1",
        name="Ana Test",
        company_name="Acme SA",
        role="Director Comercial",
        compatibility_score=70,
        linkedin_url="https://www.linkedin.com/in/anatest",
        email=None,
        phone=None,
        whatsapp=None,
    )
    base.update(kw)
    return LeadCandidateRead.model_validate(base)


def test_ordered_touches_from_plan_steps():
    campaign = SimpleNamespace(
        sequence_plan={
            "mode": "fixed",
            "steps": [
                {"day": 1, "channel": "email"},
                {"day": 4, "channel": "linkedin"},
            ],
        },
        allowed_channels=["linkedin", "email", "whatsapp"],
        name="Campaña test",
    )
    assert ordered_sequence_touch_channels(campaign) == [(1, "email"), (4, "linkedin")]


def test_importable_for_touch_email_vs_linkedin():
    campaign = SimpleNamespace(
        sequence_plan={"mode": "fixed", "steps": [{"day": 1, "channel": "email"}]},
        allowed_channels=["email", "linkedin"],
        name="C",
        target_roles=None,
        target_industries=None,
        target_country=None,
        icp_notes=None,
    )
    no_mail = _lead(email=None, linkedin_url="https://www.linkedin.com/in/anatest")
    with_mail = _lead(email="ana@acme.com", company_domain="acme.com")

    assert not is_prospecting_importable_for_touch(
        no_mail, campaign, "email", fit_threshold=55
    )
    assert is_prospecting_importable_for_touch(
        with_mail, campaign, "email", fit_threshold=55
    )
    assert lead_matches_sequence_touch_channel(no_mail, "linkedin")
    assert is_prospecting_importable_for_touch(
        no_mail, campaign, "linkedin", fit_threshold=55
    )


def test_importable_external_ids_falls_back_to_later_touch():
    from unittest.mock import patch

    from tests.test_explorar import _session, _setup as base

    from app.models.campaign import Campaign
    from app.models.product import Product
    from app.services.lead_sourcing import pipeline_store as store

    db = _session()
    company_id, user_id = base(db)
    product = Product(company_id=company_id, name="P", description="x", is_active=True)
    db.add(product)
    db.flush()
    camp = Campaign(
        company_id=company_id,
        seller_id=user_id,
        product_id=product.id,
        name="Oleadas",
        prospect_count=1,
        status="ready",
        calendar_link="https://calendar.google.com/",
        timezone="America/Argentina/Buenos_Aires",
        available_hours="Lun-Vie",
        tone="profesional",
        allowed_channels=["email", "linkedin"],
        sequence_plan={
            "mode": "fixed",
            "steps": [
                {"day": 1, "channel": "email"},
                {"day": 4, "channel": "linkedin"},
            ],
        },
        estimated_meetings_min=0,
        estimated_meetings_max=0,
        estimated_cost_min=0,
        estimated_cost_max=0,
        estimated_avg_cost_per_meeting=0.0,
    )
    db.add(camp)
    db.flush()
    row = store.get_or_create(db, camp.id)
    person = _lead(
        external_id="prospeo-oleada-1",
        email=None,
        linkedin_url="https://www.linkedin.com/in/oleada1",
        compatibility_score=80,
    )
    store.save_people(row, [person])
    db.commit()

    with patch(
        "app.services.lead_sourcing.icp_import_gate.lead_passes_icp_import_gate",
        return_value=True,
    ):
        ids = _importable_external_ids(db, camp, max_slots=1)
    assert ids == ["prospeo-oleada-1"]


def test_importable_external_ids_skips_no_mail_then_takes_linkedin_on_day4():
    from unittest.mock import patch

    from tests.test_explorar import _session, _setup as base

    from app.models.campaign import Campaign
    from app.models.product import Product
    from app.services.lead_sourcing import pipeline_store as store

    db = _session()
    company_id, user_id = base(db)
    product = Product(company_id=company_id, name="P2", description="x", is_active=True)
    db.add(product)
    db.flush()
    camp = Campaign(
        company_id=company_id,
        seller_id=user_id,
        product_id=product.id,
        name="Oleadas2",
        prospect_count=1,
        status="ready",
        calendar_link="https://calendar.google.com/",
        timezone="America/Argentina/Buenos_Aires",
        available_hours="Lun-Vie",
        tone="profesional",
        allowed_channels=["email", "linkedin"],
        sequence_plan={
            "mode": "fixed",
            "steps": [
                {"day": 1, "channel": "email"},
                {"day": 4, "channel": "linkedin"},
            ],
        },
        estimated_meetings_min=0,
        estimated_meetings_max=0,
        estimated_cost_min=0,
        estimated_cost_max=0,
        estimated_avg_cost_per_meeting=0.0,
    )
    db.add(camp)
    db.flush()
    row = store.get_or_create(db, camp.id)
    li_only = _lead(
        external_id="li-tier2",
        email=None,
        linkedin_url="https://www.linkedin.com/in/tier2lead",
        compatibility_score=75,
    )
    store.save_people(row, [li_only])
    db.commit()

    with patch(
        "app.services.lead_sourcing.icp_import_gate.lead_passes_icp_import_gate",
        return_value=True,
    ):
        ids = _importable_external_ids(db, camp, max_slots=1)
    assert ids == ["li-tier2"]