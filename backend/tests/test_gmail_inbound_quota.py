"""Inbound Gmail: cuota compartida, defer y invalid_grant."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.models.campaign import Campaign
from app.models.company import Company
from app.models.enums import ProspectStatus, UserRole
from app.models.outreach import OutreachMessage
from app.models.product import Product
from app.models.prospect import Prospect
from app.models.user import User
from app.services.gmail_api_quota import (
    GmailQuotaBudget,
    GmailQuotaContext,
    GmailQuotaExhausted,
    GmailRateLimitError,
    inbound_prospects_per_campaign,
)
from app.services.gmail_inbound_sync import sync_campaign_gmail_inbound
from app.services.sequence_gmail_draft_sent import reconcile_campaign_gmail_draft_sents


def _session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def _seed_nexus_email_thread(db, *, prospect: Prospect, campaign_id: int) -> None:
    """Gate Gmail: secuencia iniciada + outbound email Nexus."""
    prospect.sequence_started_at = datetime(2026, 1, 1, tzinfo=UTC)
    db.add(
        OutreachMessage(
            prospect_id=prospect.id,
            campaign_id=campaign_id,
            sender_type="system",
            message="[Gmail enviado · secuencia Día 1]\nHola",
            channel="email",
            direction="outbound",
            gmail_message_id=f"out-{prospect.id}",
        )
    )


def _bundle(db, *, n_prospects: int = 1):
    company = Company(name="Co", employee_count=5, plan="starter")
    db.add(company)
    db.flush()
    user = User(
        company_id=company.id,
        email="sdr@test.com",
        first_name="A",
        last_name="B",
        name="A B",
        role=UserRole.sdr.value,
        password_hash="x",
    )
    product = Product(company_id=company.id, name="P", description="d", is_active=True)
    db.add_all([user, product])
    db.flush()
    campaign = Campaign(
        company_id=company.id,
        seller_id=user.id,
        product_id=product.id,
        name="C",
        prospect_count=max(n_prospects, 1),
        calendar_link="https://cal.test",
        timezone="America/Argentina/Buenos_Aires",
        available_hours="9-18",
        tone="profesional",
        estimated_meetings_min=1,
        estimated_meetings_max=2,
        estimated_cost_min=1,
        estimated_cost_max=2,
    )
    db.add(campaign)
    db.flush()
    for i in range(n_prospects):
        p = Prospect(
            company_id=company.id,
            campaign_id=campaign.id,
            name=f"P{i}",
            company_name="Acme",
            email=f"p{i}@example.com",
            status=ProspectStatus.compatible.value,
            compatibility_score=50,
            interest_probability=50,
            gmail_thread_id=f"thread{i}" if i == 0 else None,
        )
        db.add(p)
        db.flush()
        _seed_nexus_email_thread(db, prospect=p, campaign_id=campaign.id)
    db.commit()
    return company, user, campaign


@patch("app.services.gmail_inbound_sync.gmail_automation_enabled", return_value=True)
@patch(
    "app.services.gmail_inbound_sync.mseq.reconcile_meeting_vs_postergado_for_campaign",
    return_value=0,
)
@patch("app.services.gmail_inbound_sync.inbound_auto_reply_enabled", return_value=False)
@patch(
    "app.services.gmail_inbound_sync.reconcile_campaign_gmail_draft_sents",
    return_value={"gmail_draft_sents_detected": 0, "by_prospect": {}},
)
def test_defer_prospects_over_per_campaign_limit(*_mocks):
    db = _session()
    company, user, campaign = _bundle(db, n_prospects=25)
    quota = GmailQuotaContext.for_tick()

    with patch(
        "app.services.gmail_inbound_sync.get_valid_gmail_connection",
        return_value=("access", MagicMock(external_email="sdr@test.com", status="connected")),
    ), patch("app.services.gmail_inbound_sync.httpx.Client") as mock_client:
        mock_client.return_value.__enter__.return_value = MagicMock()
        with patch(
            "app.services.gmail_inbound_sync._sync_prospect_via_thread",
            return_value=(0, 1, 0, 0, "skipped"),
        ):
            out = sync_campaign_gmail_inbound(
                db,
                company_id=company.id,
                user_id=user.id,
                campaign_id=campaign.id,
                quota_ctx=quota,
            )

    limit = inbound_prospects_per_campaign()
    assert out["prospects_scanned"] == limit
    assert out["prospects_deferred_count"] >= 25 - limit


@patch("app.services.gmail_inbound_sync.gmail_automation_enabled", return_value=True)
@patch(
    "app.services.gmail_inbound_sync.mseq.reconcile_meeting_vs_postergado_for_campaign",
    return_value=0,
)
def test_invalid_grant_no_prospect_scan(_mock_rec, _mock_flag):
    db = _session()
    company, user, campaign = _bundle(db)

    with patch(
        "app.services.gmail_inbound_sync.get_valid_gmail_connection",
        side_effect=RuntimeError("Google revocó el acceso (invalid_grant)."),
    ), patch(
        "app.services.gmail_inbound_sync._sync_prospect_via_thread",
    ) as mock_sync:
        out = sync_campaign_gmail_inbound(
            db,
            company_id=company.id,
            user_id=user.id,
            campaign_id=campaign.id,
            quota_ctx=GmailQuotaContext.for_tick(),
        )
    mock_sync.assert_not_called()
    assert out.get("oauth_invalid_grant") is True


@patch("app.services.gmail_inbound_sync.gmail_automation_enabled", return_value=True)
@patch(
    "app.services.gmail_inbound_sync.mseq.reconcile_meeting_vs_postergado_for_campaign",
    return_value=0,
)
@patch("app.services.gmail_inbound_sync.inbound_auto_reply_enabled", return_value=False)
@patch(
    "app.services.gmail_inbound_sync.reconcile_campaign_gmail_draft_sents",
    return_value={"gmail_draft_sents_detected": 0, "by_prospect": {}, "quota_stopped": False},
)
def test_rate_limit_preserves_prior_import_and_defers_rest(*_mocks):
    db = _session()
    company, user, campaign = _bundle(db, n_prospects=3)
    quota = GmailQuotaContext.for_tick()
    calls = {"n": 0}

    def _thread_side_effect(*_a, **kwargs):
        calls["n"] += 1
        prospect = kwargs.get("prospect")
        if calls["n"] == 1:
            return (1, 1, 1, 1, "skipped")
        if calls["n"] >= 2:
            raise GmailRateLimitError(http_status=403, reasons=["rateLimitExceeded"])
        return (0, 1, 0, 0, "skipped")

    with patch(
        "app.services.gmail_inbound_sync.get_valid_gmail_connection",
        return_value=("access", MagicMock(external_email="sdr@test.com", status="connected")),
    ), patch("app.services.gmail_inbound_sync.httpx.Client") as mock_client:
        mock_client.return_value.__enter__.return_value = MagicMock()
        with patch(
            "app.services.gmail_inbound_sync._sync_prospect_via_thread",
            side_effect=_thread_side_effect,
        ):
            out = sync_campaign_gmail_inbound(
                db,
                company_id=company.id,
                user_id=user.id,
                campaign_id=campaign.id,
                quota_ctx=quota,
            )

    assert out["imported"] == 1
    assert out.get("rate_limited") or quota.rate_limited
    assert out["prospects_deferred_count"] >= 1


def test_draft_reconcile_skipped_when_budget_low():
    db = _session()
    company, user, campaign = _bundle(db, n_prospects=1)
    quota = GmailQuotaContext.for_tick()
    quota.budget.try_charge(quota.budget.limit)

    with patch(
        "app.services.gmail_inbound_sync.gmail_automation_enabled",
        return_value=True,
    ), patch(
        "app.services.gmail_inbound_sync.mseq.reconcile_meeting_vs_postergado_for_campaign",
        return_value=0,
    ), patch(
        "app.services.gmail_inbound_sync.get_valid_gmail_connection",
        return_value=("access", MagicMock(external_email="sdr@test.com", status="connected")),
    ), patch("app.services.gmail_inbound_sync.httpx.Client") as mock_client, patch(
        "app.services.gmail_inbound_sync._sync_prospect_via_thread",
        return_value=(0, 0, 0, 0, "skipped"),
    ), patch(
        "app.services.gmail_inbound_sync.inbound_auto_reply_enabled",
        return_value=False,
    ):
        mock_client.return_value.__enter__.return_value = MagicMock()
        out = sync_campaign_gmail_inbound(
            db,
            company_id=company.id,
            user_id=user.id,
            campaign_id=campaign.id,
            quota_ctx=quota,
        )
    assert out.get("draft_reconcile_deferred") is True


def test_reconcile_draft_respects_shared_budget():
    quota = GmailQuotaContext(budget=GmailQuotaBudget(limit=3))

    with patch(
        "app.services.sequence_gmail_draft_sent.reconcile_prospect_gmail_draft_sents",
        side_effect=[[], GmailQuotaExhausted()],
    ):
        out = reconcile_campaign_gmail_draft_sents(
            db=MagicMock(),
            user=MagicMock(),
            campaign=MagicMock(),
            prospects=[MagicMock(id=1), MagicMock(id=2)],
            user_email="a@b.com",
            client=MagicMock(),
            access="tok",
            quota_ctx=quota,
        )
    assert out.get("quota_stopped") is True


@patch("app.services.gmail_inbound_sync.gmail_automation_enabled", return_value=True)
@patch(
    "app.services.gmail_inbound_sync.mseq.reconcile_meeting_vs_postergado_for_campaign",
    return_value=0,
)
@patch("app.services.gmail_inbound_sync.inbound_auto_reply_enabled", return_value=False)
@patch(
    "app.services.gmail_inbound_sync.reconcile_campaign_gmail_draft_sents",
    return_value={"gmail_draft_sents_detected": 0, "by_prospect": {}},
)
def test_three_campaigns_share_one_operator_budget(*_mocks):
    db = _session()
    company, user, campaign_a = _bundle(db, n_prospects=1)
    product = db.query(Product).filter(Product.company_id == company.id).one()
    campaigns = [campaign_a]
    for name in ("B", "C"):
        c = Campaign(
            company_id=company.id,
            seller_id=user.id,
            product_id=product.id,
            name=name,
            prospect_count=1,
            calendar_link="https://cal.test",
            timezone="America/Argentina/Buenos_Aires",
            available_hours="9-18",
            tone="profesional",
            estimated_meetings_min=1,
            estimated_meetings_max=2,
            estimated_cost_min=1,
            estimated_cost_max=2,
        )
        db.add(c)
        db.flush()
        p = Prospect(
            company_id=company.id,
            campaign_id=c.id,
            name=f"P-{name}",
            company_name="Acme",
            email=f"{name.lower()}@example.com",
            status=ProspectStatus.compatible.value,
            compatibility_score=50,
            interest_probability=50,
        )
        db.add(p)
        db.flush()
        _seed_nexus_email_thread(db, prospect=p, campaign_id=c.id)
        campaigns.append(c)
    db.commit()

    quota = GmailQuotaContext(budget=GmailQuotaBudget(limit=15))

    def _sync_side_effect(*_a, **kwargs):
        ctx = kwargs.get("quota_ctx")
        if ctx is not None and not ctx.budget.try_charge(6):
            raise GmailQuotaExhausted()
        return (0, 1, 0, 0, "skipped")

    with patch(
        "app.services.gmail_inbound_sync.get_valid_gmail_connection",
        return_value=("access", MagicMock(external_email="sdr@test.com", status="connected")),
    ), patch("app.services.gmail_inbound_sync.httpx.Client") as mock_client, patch(
        "app.services.gmail_inbound_sync._sync_prospect_via_thread",
        side_effect=_sync_side_effect,
    ):
        mock_client.return_value.__enter__.return_value = MagicMock()
        stats = []
        for camp in campaigns:
            stats.append(
                sync_campaign_gmail_inbound(
                    db,
                    company_id=company.id,
                    user_id=user.id,
                    campaign_id=camp.id,
                    quota_ctx=quota,
                )
            )

    assert quota.budget.used == 12
    assert stats[2].get("quota_exhausted") is True


def test_dedupe_gmail_message_id_no_double_import():
    from app.models.outreach import OutreachMessage
    from app.services.gmail_inbound_sync import process_gmail_inbound_for_prospect
    from tests.test_daily_send_limits import _seed

    db, _, camp, prospect_fn = _seed()
    p = prospect_fn(db, camp, name="Ana", email="ana@empresa.com")
    _seed_nexus_email_thread(db, prospect=p, campaign_id=camp.id)
    db.commit()

    assert process_gmail_inbound_for_prospect(
        db,
        prospect=p,
        campaign=camp,
        inbound_plain="Sí, hablemos el jueves.",
        gmail_message_id="gm-dedupe-1",
        subject="Re: Propuesta",
    )
    assert not process_gmail_inbound_for_prospect(
        db,
        prospect=p,
        campaign=camp,
        inbound_plain="Sí, hablemos el jueves.",
        gmail_message_id="gm-dedupe-1",
        subject="Re: Propuesta",
    )
    assert (
        db.query(OutreachMessage).filter(OutreachMessage.gmail_message_id == "gm-dedupe-1").count()
        == 1
    )
