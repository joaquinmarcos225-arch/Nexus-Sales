from app.services.sequence_bank_copy_guard import enforce_bank_outbound_quality


def test_scrubs_standalone_filler_paragraph():
    body = (
        "Hola Ivan,\n\nSoy Joaquin de CostGuard.\n\n"
        "Quería contactarte para comentarte algo relevante.\n\n"
        "Automatizamos outbound con email y LinkedIn.\n\n"
        "¿Podemos agendar?"
    )
    out = enforce_bank_outbound_quality(body)
    assert "quería contactarte" not in out.lower()
    assert "automatiz" in out.lower()


def test_scrubs_inline_filler_clause_keeps_anchor():
    body = (
        "Vi que sos COO en CostGuard y quería comentarte algo útil, y con Nexus Sales."
    )
    out = enforce_bank_outbound_quality(body)
    assert "vi que sos" in out.lower()
    assert "quería comentarte" not in out.lower()