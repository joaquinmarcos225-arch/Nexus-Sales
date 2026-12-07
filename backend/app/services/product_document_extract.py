"""Extrae texto de documentos de producto (PDF, DOCX, texto plano, etc.)."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass


class DocumentExtractError(Exception):
    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


@dataclass(frozen=True)
class ExtractedDocument:
    text: str
    filename: str
    format: str
    chars: int


_TEXT_EXT = {
    ".txt",
    ".md",
    ".markdown",
    ".csv",
    ".tsv",
    ".json",
    ".html",
    ".htm",
    ".xml",
    ".rtf",
    ".log",
}


def _clean_text(raw: str) -> str:
    """Normaliza whitespace; no recorta por cantidad de caracteres."""
    text = (raw or "").replace("\x00", " ")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _ext(filename: str) -> str:
    name = (filename or "").strip().lower()
    if "." not in name:
        return ""
    return "." + name.rsplit(".", 1)[-1]


def _from_pdf_pypdf(data: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    parts: list[str] = []
    for page in reader.pages:
        try:
            parts.append(page.extract_text() or "")
        except Exception:
            continue
    return "\n\n".join(parts)


def _from_pdf_pdfminer(data: bytes) -> str:
    try:
        from pdfminer.high_level import extract_text as pdfminer_extract
    except ImportError as exc:
        raise DocumentExtractError(
            "PDF casi vacío con pypdf y falta pdfminer.six. "
            "Ejecutá: pip install pdfminer.six"
        ) from exc
    return pdfminer_extract(io.BytesIO(data)) or ""


def _from_pdf(data: bytes) -> str:
    try:
        from pypdf import PdfReader  # noqa: F401
    except ImportError as exc:
        raise DocumentExtractError(
            "Falta dependencia pypdf. Ejecutá: pip install pypdf"
        ) from exc
    try:
        primary = _from_pdf_pypdf(data)
    except Exception as exc:
        raise DocumentExtractError(f"No se pudo leer el PDF: {exc}") from exc
    cleaned = _clean_text(primary)
    if len(cleaned) >= 40:
        return primary
    # PDFs raros / layout raro: segundo motor.
    try:
        secondary = _from_pdf_pdfminer(data)
    except DocumentExtractError:
        return primary
    except Exception:
        return primary
    return secondary if len(_clean_text(secondary)) > len(cleaned) else primary


def _from_docx(data: bytes) -> str:
    try:
        from docx import Document
    except ImportError as exc:
        raise DocumentExtractError(
            "Falta dependencia python-docx. Ejecutá: pip install python-docx"
        ) from exc
    try:
        doc = Document(io.BytesIO(data))
    except Exception as exc:
        raise DocumentExtractError(f"No se pudo leer el DOCX: {exc}") from exc
    parts = [p.text for p in doc.paragraphs if (p.text or "").strip()]
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text and c.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    # Encabezados / pies (a veces la ficha va ahí).
    for sec in doc.sections:
        for header_footer in (sec.header, sec.footer):
            try:
                for p in header_footer.paragraphs:
                    if (p.text or "").strip():
                        parts.append(p.text.strip())
            except Exception:
                continue
    return "\n".join(parts)


def _from_doc_legacy(data: bytes) -> str:
    """
    .doc (OLE Word 97-2003): extracción best-effort de strings UTF-16/ASCII.
    No es un parser Word completo; alcanza para briefs de texto.
    """
    if data[:8] != b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        raise DocumentExtractError(
            "El .doc no parece un Word antiguo válido. Probá .docx o PDF."
        )
    chunks: list[str] = []
    # UTF-16LE runs (típico en WordDocument stream).
    try:
        decoded = data.decode("utf-16-le", errors="ignore")
    except Exception:
        decoded = ""
    if decoded:
        # Filtrar ruido binario: quedate con líneas con letras.
        for piece in re.split(r"[\x00-\x08\x0b\x0c\x0e-\x1f]+", decoded):
            s = piece.strip()
            if len(s) < 4:
                continue
            letters = sum(1 for ch in s if ch.isalpha())
            if letters / max(len(s), 1) < 0.35:
                continue
            chunks.append(s)
    if not chunks:
        # ASCII printable runs
        ascii_runs = re.findall(rb"[\x20-\x7e]{6,}", data)
        for raw in ascii_runs:
            try:
                s = raw.decode("ascii")
            except Exception:
                continue
            if sum(1 for ch in s if ch.isalpha()) >= 4:
                chunks.append(s)
    text = "\n".join(chunks)
    if len(_clean_text(text)) < 40:
        raise DocumentExtractError(
            "No se pudo leer este .doc con claridad. Guardalo como .docx o PDF e intentá de nuevo."
        )
    return text


def _from_text_bytes(data: bytes) -> str:
    for enc in ("utf-8", "utf-8-sig", "latin-1", "cp1252"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


_IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
_IMAGE_CTYPE = {
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/webp",
    "image/gif",
}


def _from_image(data: bytes, *, content_type: str | None, filename: str) -> str:
    from app.services.openai_service import extract_text_from_image_bytes

    return extract_text_from_image_bytes(
        data, content_type=content_type, filename=filename
    )


def extract_document_text(*, filename: str, data: bytes, content_type: str | None = None) -> ExtractedDocument:
    if not data:
        raise DocumentExtractError("El archivo está vacío.")
    # Tope solo de peso del archivo (memoria), no de letras del texto extraído.
    if len(data) > 50 * 1024 * 1024:
        raise DocumentExtractError("El archivo supera 50 MB.")

    ext = _ext(filename)
    ctype = (content_type or "").split(";")[0].strip().lower()

    if ext in _IMAGE_EXT or ctype in _IMAGE_CTYPE:
        text = _clean_text(_from_image(data, content_type=ctype, filename=filename))
        fmt = "image"
    elif ext == ".pdf" or ctype == "application/pdf":
        text = _clean_text(_from_pdf(data))
        fmt = "pdf"
    elif ext in {".docx"} or ctype in {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    }:
        text = _clean_text(_from_docx(data))
        fmt = "docx"
    elif ext == ".doc" or ctype == "application/msword":
        text = _clean_text(_from_doc_legacy(data))
        fmt = "doc"
    elif ext in _TEXT_EXT or ctype.startswith("text/") or ctype in {
        "application/json",
        "application/xml",
    }:
        text = _clean_text(_from_text_bytes(data))
        fmt = ext.lstrip(".") or "text"
    else:
        # Intento genérico: si es texto legible, úsalo; si no, rechazar con hint.
        probe = _from_text_bytes(data[:4000])
        printable = sum(1 for ch in probe if ch.isprintable() or ch in "\n\r\t")
        if probe and printable / max(len(probe), 1) > 0.85:
            text = _clean_text(_from_text_bytes(data))
            fmt = ext.lstrip(".") or "bin-text"
        else:
            raise DocumentExtractError(
                "Formato no soportado. Usá PDF, DOCX, DOC, TXT, MD, CSV, HTML, JSON o imagen (JPG/PNG/WebP)."
            )

    if len(text) < 40:
        raise DocumentExtractError(
            "No se pudo extraer texto suficiente del archivo (mínimo ~40 caracteres). "
            "Si es un PDF escaneado (imagen), convertí a texto o pegá el contenido."
        )

    return ExtractedDocument(
        text=text,
        filename=(filename or "documento")[:255],
        format=fmt,
        chars=len(text),
    )
