"""Prospect ICP checklist UI data."""

from types import SimpleNamespace

from app.services.manual_prospect_channel_enrichment import format_channel_find_summary
from app.services.prospect_icp_checklist import build_prospect_icp_checklist


def test_icp_checklist_returns_dimensions_when_campaign_set():
    camp = SimpleNamespace(
        target_industry="SaaS",
        target_country="Argentina",
        target_role="CEO",
        target_company_size="11-50",
    )
    p = SimpleNamespace(
        industry="Software",
        industry_origin="prospeo",
        country="Argentina",
        role="CEO",
        company_size="11-50",
        employee_count=20,
        size_origin="prospeo",
        email="a@acme.com",
        phone="+54911",
        whatsapp=None,
        city=None,
    )
    items = build_prospect_icp_checklist(p, camp)
    assert len(items) >= 3
    assert all(i["state"] in {"match", "mismatch", "unknown"} for i in items)


def test_channel_summary_includes_linkedin_when_found():
    p = SimpleNamespace(
        email="a@b.com",
        phone="+549111",
        whatsapp=None,
        linkedin_url="https://www.linkedin.com/in/alberto-garcia",
        channel_enrich_status="done",
    )
    summary = format_channel_find_summary(
        needed={"email", "phone", "linkedin"},
        prospect=p,
        enrich_status="done",
    )
    assert "Gmail encontrado" in summary
    assert "LinkedIn encontrado" in summary
    assert "WhatsApp no encontrado" in summary


def test_channel_summary_linkedin_missing():
    p = SimpleNamespace(
        email="a@b.com",
        phone=None,
        whatsapp=None,
        linkedin_url=None,
        channel_enrich_status="done",
    )
    summary = format_channel_find_summary(
        needed={"email", "linkedin", "phone"},
        prospect=p,
        enrich_status="done",
    )
    assert "LinkedIn no encontrado" in summary
    assert "WhatsApp no encontrado" in summary


def test_channel_summary_before_search_only_email():
    p = SimpleNamespace(email="a@b.com", phone=None, whatsapp=None, linkedin_url=None, channel_enrich_status="none")
    summary = format_channel_find_summary(needed={"email"}, prospect=p, enrich_status="none")
    assert summary == "Gmail cargado · Falta LinkedIn · Falta WhatsApp"
