"""Presets de configuración de campaña."""

from app.services.campaign_presets import config_from_campaign, normalize_preset_config


class _FakeCampaign:
    def __init__(self):
        self.product_id = 7
        self.outreach_mode = "b2b"
        self.target_company_size = "51-200"
        self.target_industry = "SaaS"
        self.target_country = "Argentina"
        self.target_language = "Español"
        self.target_role = "Head of Sales"
        self.target_area = "Comercial"
        self.target_interests = None
        self.prospect_count = 40
        self.timezone = "America/Argentina/Buenos_Aires"
        self.available_hours = "Lun–Vie 10–18"
        self.tone = "Profesional cercano"
        self.allowed_channels = ["linkedin", "email", "whatsapp"]
        self.sequence_plan = {
            "template_id": "nexus_7",
            "template_name": "Nexus 7",
            "mode": "fixed",
            "steps": [{"day": 1, "channel": "email"}],
            "follow_up": {"enabled": True, "channel": "auto"},
        }
        self.calendar_link = ""
        self.ai_context = "Hablar de costos"
        self.sender_name = "Joaquín"
        self.sender_email = None
        self.followup_delay_days = None
        self.max_auto_followups = None
        self.post_sequence_followup_enabled = False
        self.outreach_email_mode = "auto_send"
        self.inbound_reply_mode = "auto_send"
        self.inbound_reply_delay_minutes = 2


def test_config_from_campaign_keeps_icp_and_channels():
    cfg = config_from_campaign(_FakeCampaign(), product_name="Nexus")
    assert cfg["product_id"] == 7
    assert cfg["product_name"] == "Nexus"
    assert cfg["target_role"] == "Head of Sales"
    assert "whatsapp" in cfg["allowed_channels"]
    assert cfg["prospect_count"] == 40
    assert cfg["tone"] == "Profesional cercano"


def test_normalize_preset_config_clamps_and_mode():
    out = normalize_preset_config(
        {
            "outreach_mode": "B2C",
            "prospect_count": 9999999,
            "allowed_channels": ["email", "linkedin"],
            "tone": "Directo",
        }
    )
    assert out["outreach_mode"] == "b2c"
    assert out["prospect_count"] == 200_000
    assert out["allowed_channels"] == ["linkedin", "email"] or set(out["allowed_channels"]) == {
        "linkedin",
        "email",
    }
