from types import SimpleNamespace

from app.services.multichannel_sequence import _append_log, dedupe_outreach_activity_log


def test_append_log_keeps_one_linkedin_suggested_per_message():
    camp = SimpleNamespace(outreach_activity_log=[])
    msg = "LinkedIn sugerido · mensaje listo para Edgardo Correa."
    _append_log(camp, msg, kind="linkedin_suggested")
    _append_log(camp, msg, kind="linkedin_suggested")
    _append_log(camp, msg, kind="linkedin_suggested")
    log = camp.outreach_activity_log
    assert len([e for e in log if e.get("kind") == "linkedin_suggested"]) == 1


def test_dedupe_outreach_activity_log_keeps_newest_singleton():
    log = [
        {"at": "2026-11-16T10:00:00Z", "kind": "linkedin_suggested", "message": "LinkedIn sugerido · Ana."},
        {"at": "2026-11-16T11:00:00Z", "kind": "sequence", "message": "Nexus inició secuencia."},
        {"at": "2026-11-16T12:00:00Z", "kind": "linkedin_suggested", "message": "LinkedIn sugerido · Ana."},
        {"at": "2026-11-16T13:00:00Z", "kind": "whatsapp_draft", "message": "Borrador WhatsApp listo · Ana."},
        {"at": "2026-11-16T14:00:00Z", "kind": "whatsapp_draft", "message": "Borrador WhatsApp listo · Ana."},
    ]
    out = dedupe_outreach_activity_log(log)
    assert out is not None
    li = [e for e in out if e["kind"] == "linkedin_suggested"]
    wa = [e for e in out if e["kind"] == "whatsapp_draft"]
    assert len(li) == 1
    assert li[0]["at"] == "2026-11-16T12:00:00Z"
    assert len(wa) == 1
    assert wa[0]["at"] == "2026-11-16T14:00:00Z"
    assert any(e["kind"] == "sequence" for e in out)
