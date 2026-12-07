"""PDF demo: capacidad de Nexus Sales (sourcing + canales).

Uso: python docs/precios/generar_numeros_demo.py
Salida: docs/precios/Nexus-numeros-demo.pdf (+ copia en Escritorio si existe).
"""

from __future__ import annotations

import shutil
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.fonts import addMapping
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph
from reportlab.lib.styles import ParagraphStyle

HERE = Path(__file__).resolve().parent
OUT = HERE / "Nexus-numeros-demo.pdf"
DESKTOP = Path.home() / "OneDrive" / "Escritorio" / "Nexus-numeros-demo.pdf"
FONTS = HERE / "fonts"

W, H = 960, 540
MARGIN = 48

BRAND = colors.HexColor("#dc2626")
CHROME = colors.HexColor("#0c0606")
CHROME_LINE = colors.HexColor("#2a1414")
INK = colors.HexColor("#0f172a")
MUTED = colors.HexColor("#64748b")
BORDER = colors.HexColor("#e2e8f0")
CARD = colors.HexColor("#fafafa")
WHITE = colors.white
ON_DARK = colors.HexColor("#d4d4d8")


def register_fonts() -> None:
    mapping = [
        ("Inter", "Inter-Regular.ttf"),
        ("Inter-Medium", "Inter-Medium.ttf"),
        ("Inter-SemiBold", "Inter-SemiBold.ttf"),
        ("Inter-Bold", "Inter-Bold.ttf"),
        ("Inter-ExtraBold", "Inter-ExtraBold.ttf"),
        ("Orbitron-ExtraBold", "Orbitron-ExtraBold.ttf"),
    ]
    for name, file in mapping:
        path = FONTS / file
        if path.exists():
            pdfmetrics.registerFont(TTFont(name, str(path)))
    if (FONTS / "Inter-Regular.ttf").exists():
        addMapping("Inter", 0, 0, "Inter")
        addMapping("Inter", 1, 0, "Inter-Bold")


def font(name: str, fallback: str = "Helvetica") -> str:
    try:
        pdfmetrics.getFont(name)
        return name
    except Exception:
        return fallback


def draw_header(c: canvas.Canvas) -> None:
    c.setFillColor(CHROME)
    c.rect(0, H - 72, W, 72, fill=1, stroke=0)
    c.setFillColor(BRAND)
    c.rect(0, H - 76, W, 4, fill=1, stroke=0)

    brand_font = font("Orbitron-ExtraBold", "Helvetica-Bold")
    c.setFillColor(WHITE)
    c.setFont(brand_font, 22)
    c.drawString(MARGIN, H - 44, "NEXUS")
    c.setFillColor(BRAND)
    c.drawString(MARGIN + c.stringWidth("NEXUS", brand_font, 22) + 6, H - 44, "SALES")

    c.setFillColor(ON_DARK)
    c.setFont(font("Inter-Medium", "Helvetica"), 11)
    c.drawRightString(W - MARGIN, H - 42, "Capacidad operativa")


def draw_card(
    c: canvas.Canvas,
    *,
    x: float,
    y: float,
    w: float,
    h: float,
) -> None:
    c.setFillColor(CARD)
    c.setStrokeColor(BORDER)
    c.setLineWidth(1)
    c.roundRect(x, y, w, h, 14, fill=1, stroke=1)


def build() -> Path:
    register_fonts()
    c = canvas.Canvas(str(OUT), pagesize=(W, H))
    draw_header(c)

    title_font = font("Inter-ExtraBold", "Helvetica-Bold")
    body_font = font("Inter", "Helvetica")
    medium = font("Inter-Medium", "Helvetica")
    bold = font("Inter-Bold", "Helvetica-Bold")

    # —— Bloque 1: sourcing ——
    card_w = (W - 2 * MARGIN - 20) / 2
    card_h = 320
    card_y = 70
    left_x = MARGIN

    draw_card(c, x=left_x, y=card_y, w=card_w, h=card_h)

    c.setFillColor(BRAND)
    c.setFont(medium, 11)
    c.drawString(left_x + 28, card_y + card_h - 36, "1 · BÚSQUEDA DE CUENTAS")

    c.setFillColor(INK)
    c.setFont(title_font, 15)
    c.drawString(left_x + 28, card_y + card_h - 62, "Cuentas con +70% de fit al ICP")

    # Big number
    c.setFillColor(BRAND)
    c.setFont(title_font, 56)
    c.drawString(left_x + 28, card_y + 155, "8–9")
    c.setFillColor(INK)
    c.setFont(bold, 18)
    c.drawString(left_x + 28 + c.stringWidth("8–9", title_font, 56) + 12, card_y + 168, "por minuto")

    c.setFillColor(MUTED)
    c.setFont(body_font, 12)
    c.drawString(left_x + 28, card_y + 120, "Promedio operativo")

    c.setFillColor(INK)
    c.setFont(title_font, 28)
    c.drawString(left_x + 28, card_y + 72, "500")
    c.setFont(bold, 16)
    c.drawString(left_x + 28 + c.stringWidth("500", title_font, 28) + 10, card_y + 78, "cuentas buenas / hora")

    c.setFillColor(MUTED)
    c.setFont(body_font, 10)
    c.drawString(left_x + 28, card_y + 36, "Mucho más rápido que un SDR manual.")

    # —— Bloque 2: canales ——
    right_x = MARGIN + card_w + 20
    draw_card(c, x=right_x, y=card_y, w=card_w, h=card_h)

    c.setFillColor(BRAND)
    c.setFont(medium, 11)
    c.drawString(right_x + 28, card_y + card_h - 36, "2 · PROSPECCIÓN POR CANAL")

    c.setFillColor(INK)
    c.setFont(title_font, 15)
    c.drawString(right_x + 28, card_y + card_h - 62, "Personas por mes (por vendedor)")

    rows = [
        ("Mail", "~8.000"),
        ("WhatsApp", "150"),
        ("LinkedIn", "~400"),
    ]
    row_y = card_y + card_h - 120
    for label, value in rows:
        c.setStrokeColor(BORDER)
        c.setLineWidth(0.8)
        c.line(right_x + 28, row_y + 28, right_x + card_w - 28, row_y + 28)

        c.setFillColor(INK)
        c.setFont(medium, 14)
        c.drawString(right_x + 28, row_y + 8, label)
        c.setFont(title_font, 22)
        c.setFillColor(BRAND)
        c.drawRightString(right_x + card_w - 28, row_y + 6, value)
        row_y -= 58

    c.setFillColor(MUTED)
    c.setFont(body_font, 9)
    note = Paragraph(
        "WhatsApp: contactos nuevos sin respuesta. LinkedIn: invitaciones (LI-SAFE). "
        "Mail: casilla sana, tope diario Nexus.",
        ParagraphStyle(
            "note",
            fontName=body_font,
            fontSize=8.5,
            leading=11,
            textColor=MUTED,
            alignment=TA_LEFT,
        ),
    )
    tw, th = note.wrap(card_w - 56, 40)
    note.drawOn(c, right_x + 28, card_y + 28)

    # Footer
    c.setFillColor(MUTED)
    c.setFont(body_font, 9)
    c.drawCentredString(W / 2, 28, "Nexus Sales · números de capacidad para demos")

    c.showPage()
    c.save()

    if DESKTOP.parent.exists():
        try:
            shutil.copy2(OUT, DESKTOP)
        except OSError:
            pass
    return OUT


if __name__ == "__main__":
    path = build()
    print(path)
    if DESKTOP.exists():
        print(DESKTOP)
