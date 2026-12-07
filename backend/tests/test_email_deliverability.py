from unittest.mock import patch

from app.services.email_deliverability import (
    clear_mx_cache,
    deliverable_email_skip_reason,
    is_real_deliverable_email,
    lookup_mx_hosts,
)


def test_demo_local_email_blocked():
    em = "demo.prospect.3.1@mail.nexus-sales.local"
    assert not is_real_deliverable_email(em)
    assert deliverable_email_skip_reason(em) is not None


def test_real_gmail_allowed_without_mx_check():
    em = "fernandezjoaquinjose@gmail.com"
    assert deliverable_email_skip_reason(em, check_mx=False) is None


def test_dot_local_blocked():
    assert not is_real_deliverable_email("user@company.local")


def test_noreply_blocked():
    reason = deliverable_email_skip_reason("noreply@acme.com", check_mx=False)
    assert reason and "no humana" in reason


def test_disposable_blocked():
    reason = deliverable_email_skip_reason("x@mailinator.com", check_mx=False)
    assert reason and "descartable" in reason


def test_no_mx_blocked_when_empty():
    clear_mx_cache()
    with patch("app.services.email_deliverability.lookup_mx_hosts", return_value=[]):
        reason = deliverable_email_skip_reason("ceo@empresa-sin-mx.com", check_mx=True)
    assert reason and "MX" in reason


def test_mx_lookup_failure_does_not_block():
    clear_mx_cache()
    with patch("app.services.email_deliverability.lookup_mx_hosts", return_value=None):
        reason = deliverable_email_skip_reason("ceo@empresa-rara.com", check_mx=True)
    assert reason is None


def test_lookup_mx_hosts_caches_empty():
    clear_mx_cache()
    with patch("app.services.email_deliverability._mx_via_doh", return_value=[]):
        with patch("app.services.email_deliverability._mx_via_dnspython", return_value=[]):
            a = lookup_mx_hosts("dominio-sin-mx-xyz.invalid")
            b = lookup_mx_hosts("dominio-sin-mx-xyz.invalid")
    assert a == []
    assert b == []
