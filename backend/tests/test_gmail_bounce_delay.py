"""Un delay de Gmail no puede marcar el mail como rebote definitivo."""

from app.services.gmail_inbound_sync import (
    _dsn_skip_inbound,
    _is_gmail_delivery_bounce,
)
from app.services import daily_send_limits as dsl
from app.services.mailbox_health import is_temporary_delay
from tests.test_daily_send_limits import _seed


def test_delay_subject_is_dsn_but_temporary():
    subject = "Delivery Status Notification (Delay)"
    assert _is_gmail_delivery_bounce(subject=subject, body="")
    assert is_temporary_delay(subject, "")


def test_failure_subject_is_hard_bounce():
    subject = "Delivery Status Notification (Failure)"
    assert _is_gmail_delivery_bounce(subject=subject, body="Your message wasn't delivered")
    assert not is_temporary_delay(subject, "")


def test_delay_dsn_does_not_record_bounce():
    db, uid, camp, prospect = _seed()
    p = prospect(db, camp, name="Ana", email="ana@empresa.com")
    trace: list[str] = []
    skipped = _dsn_skip_inbound(
        db,
        campaign=camp,
        prospect=p,
        gmail_message_id="delay-1",
        subject="Delivery Status Notification (Delay)",
        body="The message will retry later.",
        from_header="Mail Delivery Subsystem <mailer-daemon@googlemail.com>",
        trace=trace,
    )
    assert skipped is True
    assert any("delay_skipped" in line for line in trace)
    assert not dsl.email_address_bounced(db, "ana@empresa.com")


def test_failure_dsn_records_bounce_and_blocks_address():
    db, uid, camp, prospect = _seed()
    p = prospect(db, camp, name="Ana", email="ana@empresa.com")
    trace: list[str] = []
    skipped = _dsn_skip_inbound(
        db,
        campaign=camp,
        prospect=p,
        gmail_message_id="fail-1",
        subject="Delivery Status Notification (Failure)",
        body="Your message wasn't delivered to ana@empresa.com because the address wasn't found.",
        from_header="Mail Delivery Subsystem <mailer-daemon@googlemail.com>",
        trace=trace,
    )
    assert skipped is True
    assert any("bounce_skipped" in line for line in trace)
    assert dsl.email_address_bounced(db, "ana@empresa.com")


def test_real_reply_is_not_a_dsn():
    db, uid, camp, prospect = _seed()
    p = prospect(db, camp, name="Ana", email="ana@empresa.com")
    skipped = _dsn_skip_inbound(
        db,
        campaign=camp,
        prospect=p,
        gmail_message_id="reply-1",
        subject="Re: stock",
        body="Dale, hablemos el martes",
        from_header="Ana <ana@empresa.com>",
    )
    assert skipped is False
    assert not dsl.email_address_bounced(db, "ana@empresa.com")
