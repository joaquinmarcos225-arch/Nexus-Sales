"""Ficha etiquetada + extracción TXT/DOCX/PDF sin perder diferenciadores."""

from pathlib import Path

import pytest

from app.services.openai_service import interpret_product_document
from app.services.product_brief_parse import parse_structured_product_brief
from app.services.product_document_extract import DocumentExtractError, extract_document_text

FIXTURES = Path(__file__).resolve().parent / "fixtures"
BRIEF_TXT = FIXTURES / "nexus_sales_product_brief.txt"


def test_parse_labeled_brief_keeps_multichannel_and_sections():
    text = BRIEF_TXT.read_text(encoding="utf-8")
    brief = parse_structured_product_brief(text)
    assert brief.is_rich
    assert brief.suggested_name == "Nexus Sales"
    assert "60%" in brief.value_proposition and "90%" in brief.value_proposition
    assert "LinkedIn" in brief.value_proposition and "WhatsApp" in brief.value_proposition
    assert "interés real" in brief.value_proposition or "interes real" in brief.value_proposition.lower()
    assert "SDRs" in brief.pain_points
    assert "60-90%" in brief.main_benefits or "60%" in brief.main_benefits
    assert "Profesional" in brief.recommended_tone
    assert "outbound" in brief.use_cases.lower()


def test_interpret_uses_structured_parse_without_openai(monkeypatch):
    text = BRIEF_TXT.read_text(encoding="utf-8")

    def _boom(*_a, **_k):
        raise AssertionError("no debería llamar a OpenAI con brief etiquetado rico")

    monkeypatch.setattr("app.services.openai_service._raw_chat", _boom)
    out = interpret_product_document(text)
    assert out["suggested_name"] == "Nexus Sales"
    assert "LinkedIn" in out["value_proposition"]
    assert "WhatsApp" in out["value_proposition"]
    assert out["pain_points"]
    assert out["main_benefits"]
    assert out["common_objections"]
    assert out["recommended_tone"]


@pytest.mark.parametrize(
    "filename",
    [
        "nexus_sales_product_brief.txt",
        "nexus_sales_product_brief.docx",
        "nexus_sales_product_brief.pdf",
    ],
)
def test_extract_fixtures_roundtrip(filename):
    path = FIXTURES / filename
    assert path.exists(), f"falta fixture {path}"
    out = extract_document_text(filename=filename, data=path.read_bytes())
    assert out.chars >= 200
    brief = parse_structured_product_brief(out.text)
    assert brief.is_rich
    assert "Nexus" in brief.suggested_name
    # PDF puede perder acentos por Helvetica; canales y % deben sobrevivir.
    blob = (brief.value_proposition + "\n" + out.text).lower()
    assert "linkedin" in blob
    assert "whatsapp" in blob or "whats" in blob
    assert "60" in blob and "90" in blob


def test_empty_pdf_rejected():
    # PDF mínimo sin texto útil
    bare = b"%PDF-1.1\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
    with pytest.raises(DocumentExtractError):
        extract_document_text(filename="empty.pdf", data=bare)
