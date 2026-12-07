"""Genera Nexus-precios.pdf (slides 16:9 para mostrar los planes de Nexus Sales).

Estética Nexus: rojo marca #dc2626, chrome oscuro #0c0606, Inter + Orbitron (N y S del wordmark).
Para editar: cambiá PLANES / textos acá y volvé a correr.
Uso: python docs/precios/generar_presentacion_precios.py
"""

from __future__ import annotations

import shutil
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.fonts import addMapping
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

HERE = Path(__file__).resolve().parent
OUT = HERE / "Nexus-precios.pdf"
DESKTOP_COPY = HERE.parents[2] / "Nexus-precios.pdf"
FONTS = HERE / "fonts"

W, H = 960, 540
MARGIN = 56

BRAND = colors.HexColor("#dc2626")
BRAND_SOFT = colors.HexColor("#fef2f2")
BRAND_LIGHT = colors.HexColor("#f87171")
CHROME = colors.HexColor("#0c0606")
CHROME_TOP = colors.HexColor("#140909")
CHROME_BOTTOM = colors.HexColor("#080404")
CHROME_GLOW = colors.HexColor("#3a0e0e")
CHROME_LINE = colors.HexColor("#2a1414")
INK = colors.HexColor("#0f172a")
MUTED = colors.HexColor("#64748b")
SUBTLE = colors.HexColor("#94a3b8")
BORDER = colors.HexColor("#e2e8f0")
ON_DARK_MUTED = colors.HexColor("#a1a1aa")
ON_DARK_TEXT = colors.HexColor("#d4d4d8")
WHITE = colors.white

MESSAGES_PER_CREDIT = 7
PROFILES_PER_SEARCH_CREDIT = 250  # 10 páginas x 25 perfiles

PLANES = [
    {"nombre": "Starter", "precio": 300, "creditos": 600, "para": "Para empezar a sumar clientes nuevos."},
    {"nombre": "Growth", "precio": 500, "creditos": 1_000, "para": "Para acelerar la llegada de clientes."},
    {"nombre": "Scaler", "precio": 700, "creditos": 2_000, "para": "Para multiplicar clientes a escala.", "destacado": True},
    {"nombre": "Elite", "precio": 900, "creditos": 3_000, "para": "Para el máximo volumen de clientes nuevos."},
]


def register_fonts() -> None:
    for name, file in [
        ("Inter", "Inter-Regular.ttf"),
        ("Inter-Medium", "Inter-Medium.ttf"),
        ("Inter-SemiBold", "Inter-SemiBold.ttf"),
        ("Inter-Bold", "Inter-Bold.ttf"),
        ("Inter-ExtraBold", "Inter-ExtraBold.ttf"),
        ("Orbitron-ExtraBold", "Orbitron-ExtraBold.ttf"),
    ]:
        pdfmetrics.registerFont(TTFont(name, str(FONTS / file)))
    addMapping("Inter", 0, 0, "Inter")
    addMapping("Inter", 1, 0, "Inter-Bold")
    addMapping("Inter", 0, 1, "Inter")
    addMapping("Inter", 1, 1, "Inter-Bold")
    for heavy in ("Inter-Medium", "Inter-SemiBold", "Inter-Bold", "Inter-ExtraBold"):
        addMapping(heavy, 0, 0, heavy)
        addMapping(heavy, 1, 0, "Inter-ExtraBold")
        addMapping(heavy, 0, 1, heavy)
        addMapping(heavy, 1, 1, "Inter-ExtraBold")


def fmt_int(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def style(size: float, color=INK, *, font: str = "Inter", align=TA_LEFT, leading: float | None = None) -> ParagraphStyle:
    return ParagraphStyle(
        "s",
        fontName=font,
        fontSize=size,
        leading=leading or size * 1.32,
        textColor=color,
        alignment=align,
    )


def para(c: canvas.Canvas, text: str, x: float, y_top: float, width: float, st: ParagraphStyle) -> float:
    """Dibuja un párrafo con borde superior en y_top. Devuelve la altura usada."""
    p = Paragraph(text, st)
    _, h = p.wrapOn(c, width, H)
    p.drawOn(c, x, y_top - h)
    return h


def card(c: canvas.Canvas, x, y, w, h, *, fill=WHITE, stroke=BORDER, radius=10, stroke_width=1):
    c.setFillColor(fill)
    if stroke:
        c.setStrokeColor(stroke)
        c.setLineWidth(stroke_width)
    c.roundRect(x, y, w, h, radius, fill=1, stroke=1 if stroke else 0)


# --------------------------------------------------------------------------- marca


def logo_mark(c: canvas.Canvas, x: float, y: float, size: float) -> None:
    """Isotipo Nexus (núcleo + anillos + órbita), dibujado desde el SVG de 64x64."""
    s = size / 64
    c.saveState()
    c.translate(x, y + size)
    c.scale(s, -s)

    def ring(rx, ry, angle, color, alpha, width):
        c.saveState()
        c.translate(32, 32)
        c.rotate(angle)
        c.setStrokeColor(color)
        c.setStrokeAlpha(alpha)
        c.setLineWidth(width)
        c.ellipse(-rx, -ry, rx, ry, stroke=1, fill=0)
        c.restoreState()

    c.setStrokeColor(BRAND_LIGHT)
    c.setStrokeAlpha(0.35)
    c.setLineWidth(1)
    c.setDash(3, 5)
    c.circle(32, 32, 27, stroke=1, fill=0)
    c.setDash()
    ring(23, 9.5, -18, colors.HexColor("#fecaca"), 0.75, 1.6)
    ring(23, 9.5, 48, BRAND_LIGHT, 0.55, 1.3)
    ring(17, 7, 108, colors.HexColor("#fff1f2"), 0.5, 1.1)

    c.setStrokeAlpha(1)
    c.setStrokeColor(colors.HexColor("#ef4444"))
    c.setLineWidth(3)
    c.setLineCap(1)
    p = c.beginPath()
    p.moveTo(12, 44)
    p.curveTo(18, 28, 28, 18, 40, 20)
    p.curveTo(50, 22, 54, 30, 48, 40)
    p.curveTo(42, 50, 28, 52, 20, 46)
    c.drawPath(p, stroke=1, fill=0)

    c.setStrokeColor(colors.HexColor("#fecaca"))
    c.setStrokeAlpha(0.75)
    c.setLineWidth(1.8)
    p = c.beginPath()
    p.moveTo(50, 18)
    p.curveTo(42, 26, 36, 38, 28, 44)
    p.curveTo(22, 48, 16, 46, 18, 38)
    c.drawPath(p, stroke=1, fill=0)

    c.setFillAlpha(0.25)
    c.setFillColor(BRAND)
    c.circle(32, 32, 9, stroke=0, fill=1)
    c.setFillAlpha(1)
    c.setFillColor(BRAND)
    c.circle(32, 32, 6, stroke=0, fill=1)
    c.setFillColor(WHITE)
    c.circle(32, 32, 2.5, stroke=0, fill=1)
    for cx, cy, r, col in [
        (14, 22, 2.1, "#fecaca"),
        (50, 20, 2.3, "#f87171"),
        (46, 44, 1.9, "#fff1f2"),
        (18, 46, 1.7, "#ef4444"),
        (32, 8, 1.8, "#fca5a5"),
        (56, 32, 2.0, "#fb7185"),
        (32, 55, 1.5, "#fecdd3"),
        (9, 34, 1.6, "#f87171"),
    ]:
        c.setFillColor(colors.HexColor(col))
        c.circle(cx, cy, r, stroke=0, fill=1)
    c.restoreState()


def wordmark(c: canvas.Canvas, x: float, y: float, size: float, ink=WHITE) -> float:
    """'Nexus Sales' con N y S en Orbitron roja, como en la app. Devuelve el ancho."""
    parts = [("N", "Orbitron-ExtraBold", BRAND), ("exus ", "Inter-SemiBold", ink), ("S", "Orbitron-ExtraBold", BRAND), ("ales", "Inter-SemiBold", ink)]
    cx = x
    for text, font, col in parts:
        c.setFont(font, size)
        c.setFillColor(col)
        c.drawString(cx, y, text)
        cx += pdfmetrics.stringWidth(text, font, size) + (size * 0.04 if font.startswith("Orbitron") else 0)
    return cx - x


def chrome_bg(c: canvas.Canvas) -> None:
    c.linearGradient(0, H, W * 0.35, 0, (CHROME_TOP, CHROME, CHROME_BOTTOM), (0, 0.45, 1), extend=True)
    c.saveState()
    c.scale(1.6, 1)
    c.radialGradient(0, H, 330, (CHROME_GLOW, CHROME), extend=False)
    c.restoreState()
    c.setStrokeColor(CHROME_LINE)
    c.setLineWidth(0.6)
    c.circle(W - 120, 110, 190, stroke=1, fill=0)
    c.circle(W - 120, 110, 260, stroke=1, fill=0)
    logo_mark(c, W - 120 - 70, 110 - 70, 140)
    logo_mark(c, MARGIN - 6, H - 104, 54)
    wordmark(c, MARGIN + 54, H - 84, 22)


def light_slide(c: canvas.Canvas, kicker: str, title: str, n: int) -> None:
    c.setFillColor(WHITE)
    c.rect(0, 0, W, H, fill=1, stroke=0)
    c.setFillColor(CHROME)
    c.rect(0, H - 34, W, 34, fill=1, stroke=0)
    logo_mark(c, MARGIN - 4, H - 30, 26)
    wordmark(c, MARGIN + 28, H - 22, 12)
    c.setFont("Inter-Medium", 9)
    c.setFillColor(ON_DARK_MUTED)
    c.drawRightString(W - MARGIN, H - 21, "Planes")
    c.setFillColor(BRAND)
    c.rect(0, H - 36, W, 2, fill=1, stroke=0)

    para(c, kicker.upper(), MARGIN, H - 62, 600, style(9.5, BRAND, font="Inter-Bold"))
    para(c, title, MARGIN, H - 78, W - 2 * MARGIN, style(26, INK, font="Inter-Bold", leading=31))
    c.setStrokeColor(BORDER)
    c.setLineWidth(0.8)
    c.line(MARGIN, 40, W - MARGIN, 40)
    c.setFont("Inter", 8.5)
    c.setFillColor(SUBTLE)
    c.drawString(MARGIN, 24, "Nexus Sales")
    c.drawRightString(W - MARGIN, 24, f"{n:02d}")


def bullet(c: canvas.Canvas, x: float, y_top: float, text: str, width: float, st: ParagraphStyle, dot=BRAND) -> float:
    c.setFillColor(dot)
    c.circle(x + 3, y_top - st.leading / 2 + 0.5, 2.6, fill=1, stroke=0)
    return para(c, text, x + 14, y_top, width - 14, st)


# --------------------------------------------------------------------------- slides


def slide_portada(c: canvas.Canvas) -> None:
    chrome_bg(c)
    c.setFillColor(BRAND)
    c.rect(MARGIN, H / 2 + 34, 56, 4, fill=1, stroke=0)
    para(c, "Planes", MARGIN, H / 2 + 22, 700, style(60, WHITE, font="Inter-ExtraBold", leading=66))
    para(
        c,
        "Dejá de invertir en tantas herramientas.",
        MARGIN,
        H / 2 - 54,
        620,
        style(20, WHITE, font="Inter-SemiBold", leading=26),
    )
    para(
        c,
        "Nexus Sales es todo en uno: encuentra a tus prospectos y automatiza la conversación "
        "desde el primer mensaje hasta la reunión agendada.",
        MARGIN,
        H / 2 - 88,
        560,
        style(15, ON_DARK_TEXT, leading=22),
    )


def plan_rows(c: canvas.Canvas, x: float, y_top: float, w: float, rows: list[tuple[str, str]], big_color, label_color) -> None:
    yy = y_top
    for big, label in rows:
        para(c, big, x, yy, w, style(18, big_color, font="Inter-Bold"))
        para(c, label, x, yy - 23, w, style(10.5, label_color, leading=13))
        yy -= 46


def slide_a_medida(c: canvas.Canvas, n: int) -> None:
    light_slide(c, "Plan a la medida", "Pagás por lo que usás, no por usuario", n)
    para(
        c,
        "Nos basamos en <b>planes personalizados</b>: ustedes eligen cuántos créditos quieren y cuánto abonar.",
        MARGIN,
        H - 124,
        W - 2 * MARGIN,
        style(16, INK, leading=23),
    )

    gap = 18
    cw = (W - 2 * MARGIN - 2 * gap) / 3
    y, h = 110, 236
    pillars = [
        ("CRÉDITOS", "Los que necesiten", "Definen el volumen de prospectos que quieren trabajar cada mes."),
        ("MONTO", "El que elijan", "Arman el plan según su presupuesto, sin paquetes cerrados."),
        ("ESCALA", "Crece con ustedes", "Suman créditos a medida que aumentan sus clientes."),
    ]
    for i, (kicker, big, desc) in enumerate(pillars):
        x = MARGIN + i * (cw + gap)
        first = i == 0
        card(c, x, y, cw, h, fill=CHROME if first else WHITE, stroke=None if first else BORDER)
        c.setFillColor(BRAND)
        c.rect(x + 26, y + h - 28, 22, 3, fill=1, stroke=0)
        para(c, kicker, x + 26, y + h - 40, cw - 52, style(9.5, BRAND_LIGHT if first else BRAND, font="Inter-Bold"))
        used = para(c, big, x + 26, y + h - 62, cw - 52, style(26, WHITE if first else INK, font="Inter-ExtraBold", leading=30))
        para(c, desc, x + 26, y + h - 62 - used - 16, cw - 52, style(12.5, ON_DARK_MUTED if first else MUTED, leading=17.5))


def slide_planes(c: canvas.Canvas, n: int) -> None:
    light_slide(c, "Planes fijos", "Planes listos para arrancar", n)
    para(
        c,
        "Si prefieren algo armado, también ofrecemos planes fijos que van desde "
        "<b>600 créditos (4.200 mensajes personalizados)</b> hasta <b>3.000 créditos (21.000 mensajes personalizados)</b>, "
        "de <b>USD 300 a USD 900</b> por mes. Si necesitan menos, o más, aplica un plan personalizado.",
        MARGIN,
        H - 118,
        W - 2 * MARGIN,
        style(13.5, MUTED, leading=19),
    )
    gap = 14
    cw = (W - 2 * MARGIN - 3 * gap) / 4
    y, h = 52, 290
    pad = 20
    inner = cw - 2 * pad

    for i, p in enumerate(PLANES):
        x = MARGIN + i * (cw + gap)
        top = p.get("destacado", False)
        card(c, x, y, cw, h, fill=CHROME if top else WHITE, stroke=BRAND if top else BORDER, stroke_width=1.4 if top else 1)
        fg = WHITE if top else INK
        sub = ON_DARK_MUTED if top else MUTED
        accent = BRAND_LIGHT if top else BRAND
        if top:
            c.setFillColor(BRAND)
            c.roundRect(x + cw - pad - 70, y + h - 31, 70, 16, 8, fill=1, stroke=0)
            para(c, "MEJOR VALOR", x + cw - pad - 70, y + h - 19.5, 70, style(7, WHITE, font="Inter-Bold", align=TA_CENTER))
        para(c, p["nombre"], x + pad, y + h - 18, inner, style(16, fg, font="Inter-Bold"))
        para(c, p["para"], x + pad, y + h - 42, inner, style(9.5, sub, leading=12.5))
        para(c, f"USD {p['precio']}", x + pad, y + h - 80, inner, style(27, fg, font="Inter-ExtraBold", leading=30))
        para(c, "por mes", x + pad, y + h - 112, inner, style(9.5, sub))
        c.setStrokeColor(CHROME_LINE if top else BORDER)
        c.setLineWidth(0.8)
        c.line(x + pad, y + h - 132, x + cw - pad, y + h - 132)
        cred = p["creditos"]
        plan_rows(
            c,
            x + pad,
            y + h - 144,
            inner,
            [
                (fmt_int(cred), "secuencias completas"),
                (fmt_int(cred * MESSAGES_PER_CREDIT), "mensajes personalizados"),
                (f"Hasta {fmt_int(cred * PROFILES_PER_SEARCH_CREDIT)}", "personas encontradas"),
            ],
            accent,
            sub,
        )


def slide_credito(c: canvas.Canvas, n: int) -> None:
    light_slide(c, "La unidad de valor", "Qué te da un crédito", n)
    para(
        c,
        "Un mismo crédito sirve para todo el proceso comercial. Lo usás donde más lo necesites.",
        MARGIN,
        H - 118,
        W - 2 * MARGIN,
        style(14, MUTED),
    )
    blocks = [
        (
            "Una secuencia completa",
            [
                f"<b>{MESSAGES_PER_CREDIT} toques automatizados</b> por distintos canales",
                "Mail, WhatsApp, LinkedIn y Calendar",
                "Todos los datos del prospecto incluidos",
                "Respuestas automatizadas manteniendo la conversación",
            ],
        ),
        (
            "10 páginas llenas de perfiles",
            [
                f"<b>~{PROFILES_PER_SEARCH_CREDIT} perfiles</b> filtrados y con todos sus datos",
                "Sin repetir gente que ya está en tus campañas",
                "Volver a una página ya vista es gratis",
            ],
        ),
    ]
    gap = 20
    cw = (W - 2 * MARGIN - gap) / 2
    y, h = 58, 296
    for i, (title, items) in enumerate(blocks):
        x = MARGIN + i * (cw + gap)
        main = i == 0
        card(c, x, y, cw, h, stroke=BRAND if main else BORDER, stroke_width=1.6 if main else 1)
        c.setFillColor(BRAND if main else BRAND_SOFT)
        c.roundRect(x + 28, y + h - 50, 82, 26, 13, fill=1, stroke=0)
        para(c, "1 crédito", x + 28, y + h - 32, 82, style(11, WHITE if main else BRAND, font="Inter-Bold", align=TA_CENTER))
        used = para(c, title, x + 28, y + h - 70, cw - 56, style(23, INK, font="Inter-Bold", leading=28))
        yy = y + h - 70 - used - 22
        for it in items:
            used = bullet(c, x + 28, yy, it, cw - 56, style(14, INK, leading=19))
            yy -= used + 13


def slide_incluye(c: canvas.Canvas, n: int) -> None:
    light_slide(c, "Incluido en todos los planes", "Todo el proceso comercial en un solo lugar", n)
    items = [
        ("Buscador de prospectos", "Miles de perfiles filtrados y con todos sus datos. Sin repetir contactos entre campañas."),
        ("Secuencias multicanal", "Mail, WhatsApp y LinkedIn coordinados en secuencias simultáneas."),
        ("Mensajes con IA", "Cada mensaje se personaliza según la persona, su empresa y tu producto."),
        ("IA que aprende", "Detecta qué mensajes consiguen más respuestas y los prioriza sola."),
        ("Respuestas", "Cuando alguien responde, Nexus Sales contesta."),
        ("Agenda de reuniones", "Coordina horarios y deja la reunión agendada en el calendario."),
        ("Planes por empresa", "El director reparte los créditos entre su equipo, sin cobro por usuario."),
        ("Métricas en vivo", "Respuestas, reuniones y rendimiento por canal y por campaña."),
    ]
    cw = (W - 2 * MARGIN - 18) / 2
    rh = 74
    gap = 10
    for i, (t, d) in enumerate(items):
        col, row = i % 2, i // 2
        x = MARGIN + col * (cw + 18)
        y = H - 134 - (row + 1) * rh - row * gap
        card(c, x, y, cw, rh)
        c.setFillColor(BRAND)
        c.roundRect(x, y, 4, rh, 2, fill=1, stroke=0)
        para(c, t, x + 22, y + rh - 15, cw - 40, style(13.5, INK, font="Inter-Bold"))
        para(c, d, x + 22, y + rh - 38, cw - 40, style(11, MUTED, leading=14.5))


def slide_personalizado(c: canvas.Canvas, n: int) -> None:
    light_slide(c, "Plan personalizado", "Tu volumen, tu presupuesto", n)
    para(
        c,
        "No todos los negocios necesitan lo mismo. Con el plan personalizado ustedes eligen "
        "<b>cuántos créditos quieren</b> y <b>cuánto abonar</b>, y nosotros lo ajustamos a su operación. "
        "Nuestro objetivo es ayudarlos a crecer, para <b>crecer en conjunto</b>.",
        MARGIN,
        H - 120,
        W - 2 * MARGIN,
        style(15, INK, leading=22.5),
    )

    gap = 20
    cw = (W - 2 * MARGIN - gap) / 2
    y, h = 70, 250
    blocks = [
        (
            "MENOS DE 600 CRÉDITOS",
            "Para empezar más chico",
            "Empezá a tu ritmo",
            "Arrancan con el volumen que necesitan hoy y suman créditos a medida que aumentan sus clientes.",
            False,
        ),
        (
            "MÁS DE 3.000 CRÉDITOS",
            "Para alto volumen",
            "Escalá sin techo",
            "Armamos un plan a la medida de su volumen, para que nada frene la llegada de nuevos clientes.",
            True,
        ),
    ]
    for i, (kicker, title, big, desc, dark) in enumerate(blocks):
        x = MARGIN + i * (cw + gap)
        card(c, x, y, cw, h, fill=CHROME if dark else WHITE, stroke=None if dark else BORDER)
        c.setFillColor(BRAND)
        c.rect(x + 28, y + h - 28, 22, 3, fill=1, stroke=0)
        para(c, kicker, x + 28, y + h - 40, cw - 56, style(9.5, BRAND_LIGHT if dark else BRAND, font="Inter-Bold"))
        para(c, title, x + 28, y + h - 62, cw - 56, style(19, WHITE if dark else INK, font="Inter-Bold"))
        para(c, big, x + 28, y + h - 104, cw - 56, style(32, BRAND_LIGHT if dark else BRAND, font="Inter-ExtraBold", leading=36))
        para(c, desc, x + 28, y + h - 160, cw - 56, style(13, ON_DARK_MUTED if dark else MUTED, leading=18.5))


def slide_cierre(c: canvas.Canvas) -> None:
    chrome_bg(c)
    c.setFillColor(BRAND)
    c.rect(MARGIN, H / 2 + 70, 56, 4, fill=1, stroke=0)
    para(
        c,
        "Crezcamos en conjunto.",
        MARGIN,
        H / 2 + 56,
        820,
        style(56, WHITE, font="Inter-ExtraBold", leading=62),
    )
    para(c, "Hablemos de cómo sumar más clientes a su negocio.", MARGIN, 76, 600, style(15, ON_DARK_TEXT))


def main() -> None:
    register_fonts()
    c = canvas.Canvas(str(OUT), pagesize=(W, H))
    c.setTitle("Nexus Sales - Planes")
    c.setAuthor("Nexus Sales")
    slides = [
        lambda: slide_portada(c),
        lambda: slide_credito(c, 2),
        lambda: slide_incluye(c, 3),
        lambda: slide_a_medida(c, 4),
        lambda: slide_planes(c, 5),
        lambda: slide_personalizado(c, 6),
        lambda: slide_cierre(c),
    ]
    for draw in slides:
        draw()
        c.showPage()
    c.save()
    shutil.copyfile(OUT, DESKTOP_COPY)
    print(OUT)
    print(DESKTOP_COPY)


if __name__ == "__main__":
    main()
