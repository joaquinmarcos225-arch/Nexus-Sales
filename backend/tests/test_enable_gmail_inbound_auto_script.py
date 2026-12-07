"""El helper local debe prender TODO el stack Gmail, no solo inbound/auto-send."""

from scripts.enable_gmail_inbound_auto import KEYS, upsert


def test_enable_script_covers_full_gmail_auto_stack():
    required = {
        "NEXUS_REAL_MODE",
        "NEXUS_AUTOMATION_SCHEDULER",
        "ENABLE_GMAIL_AUTOMATION",
        "NEXUS_AUTO_SEND_ENABLED",
        "NEXUS_INBOUND_AUTO_REPLY",
    }
    assert required <= set(KEYS)
    for key in required:
        assert KEYS[key] == "1"


def test_upsert_replaces_commented_and_active_lines():
    raw = "#NEXUS_REAL_MODE=0\nNEXUS_AUTO_SEND_ENABLED=0\n"
    out = upsert(raw, "NEXUS_REAL_MODE", "1")
    out = upsert(out, "NEXUS_AUTO_SEND_ENABLED", "1")
    assert "NEXUS_REAL_MODE=1" in out
    assert "#NEXUS_REAL_MODE" not in out
    assert "NEXUS_AUTO_SEND_ENABLED=1" in out
    assert "NEXUS_AUTO_SEND_ENABLED=0" not in out
