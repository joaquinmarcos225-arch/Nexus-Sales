"""Tests herméticos: nunca llamar a proveedores pagos reales aunque haya claves en backend/.env."""

import pytest

_PAID_PROVIDER_KEYS = (
    "PROSPEO_API_KEY",
    "BRAVE_SEARCH_API_KEY",
    "OPENAI_API_KEY",
    "APOLLO_API_KEY",
    "GOOGLE_SEARCH_API_KEY",
    "GOOGLE_SEARCH_ENGINE_ID",
    "GUPSHUP_API_KEY",
)


@pytest.fixture(autouse=True)
def _no_real_paid_providers(monkeypatch):
    for key in _PAID_PROVIDER_KEYS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(
        "app.services.lead_sourcing.env_config.refresh_lead_sourcing_env",
        lambda: False,
    )
    # El paso «sitio de la empresa» abre webs reales; los tests que lo prueban lo re-parchean.
    monkeypatch.setattr(
        "app.services.lead_sourcing.company_site_contacts.find_contacts_on_company_site",
        lambda *a, **k: {},
    )
    monkeypatch.setattr(
        "app.services.manual_prospect_channel_enrichment._try_brave_phone",
        lambda *a, **k: {},
    )
    # La ventana horaria depende del reloj real; los tests que la prueban la reactivan.
    monkeypatch.setenv("NEXUS_SEND_WINDOW_ENABLED", "0")
    # El bloqueo por falta de pago depende de la fecha real; los tests que lo prueban lo reactivan.
    monkeypatch.setenv("NEXUS_CREDIT_BLOCK_FROM", "2999-01")
    # Tests del banco cold / guards legacy (suite sin OPENAI_API_KEY).
    monkeypatch.setenv("NEXUS_ALLOW_COLD_BANK", "1")
    # backend/.env local puede tener REAL_MODE o AUTO_SEND; la suite asume simulación salvo patch explícito.
    for key in (
        "NEXUS_REAL_MODE",
        "NEXUS_DISABLE_OUTREACH_SIMULATION",
        "NEXUS_AUTO_SEND_ENABLED",
        "NEXUS_AUTOMATION_SCHEDULER",
        "ENABLE_GMAIL_AUTOMATION",
        "NEXUS_ENABLE_SEQUENCE_TESTING",
        "NEXUS_WHATSAPP_MEOW_URL",
        "NEXUS_WHATSAPP_SIMULATE",
        "NEXUS_WHATSAPP_INTERNAL_TOKEN",
    ):
        monkeypatch.delenv(key, raising=False)
