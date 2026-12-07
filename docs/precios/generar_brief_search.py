"""Suma Search al brief comercial. 1 crédito ≈ 250 perfiles (10 páginas × 25).

Fuente congelada: docs/precios/_brief_src_original.pdf (5 páginas).
No clonar páginas ni reutilizar el nombre interno de DejaVu: eso rompe las fuentes.
"""
from __future__ import annotations

import shutil
from pathlib import Path

import fitz
import matplotlib

ROOT = Path(r"C:\Users\mjray\OneDrive\Escritorio\Proyecto-J")
HERE = ROOT / "docs" / "precios"
SRC = HERE / "_brief_src_original.pdf"
RECYCLE_SRC = Path(
    r"C:\$Recycle.Bin\S-1-5-21-4022929630-3028584999-2842598872-1001\$RDCXJAZ.pdf"
)
OUT_DOCS = HERE / "Brief Nexus Sales.pdf"
OUT_DL = Path.home() / "Downloads" / "Brief Nexus Sales.pdf"
PREVIEW = HERE / "_brief_pages"
MPL_FONTS = Path(matplotlib.__file__).parent / "mpl-data" / "fonts" / "ttf"
BOLD_FILE = str(MPL_FONTS / "DejaVuSans-Bold.ttf")
REG_FILE = str(MPL_FONTS / "DejaVuSans.ttf")

BRAND = (0.596, 0.122, 0.184)
BRAND_SOFT = (0.694, 0.149, 0.220)
INK = (0.090, 0.090, 0.090)
MUTED = (0.400, 0.439, 0.522)
CARD = (0.961, 0.969, 0.980)
BAR = (0.933, 0.945, 0.961)
LINE = (0.851, 0.871, 0.906)
WHITE = (1.0, 1.0, 1.0)
PINK_PILL = (0.910, 0.780, 0.800)

PROFILES = 250
PAGES_PER_CREDIT = 10
PAGE_SIZE = 25
W, H = 841.8897705078125, 595.2755737304688


def freeze_source() -> None:
    if SRC.exists() and SRC.stat().st_size > 50_000:
        return
    if not RECYCLE_SRC.exists():
        raise SystemExit(f"No está el brief original: {RECYCLE_SRC}")
    shutil.copy2(RECYCLE_SRC, SRC)


def txt(
    page: fitz.Page,
    xy: tuple[float, float],
    text: str,
    *,
    bold: bool = False,
    size: float,
    color=INK,
) -> None:
    page.insert_text(
        xy,
        text,
        fontname="nxb" if bold else "nxr",
        fontfile=BOLD_FILE if bold else REG_FILE,
        fontsize=size,
        color=color,
    )


def draw_chrome(page: fitz.Page, n: int, total: int) -> None:
    page.draw_rect(page.rect, color=None, fill=WHITE, width=0)
    page.draw_rect(fitz.Rect(0, 0, 7, H), color=None, fill=BRAND, width=0)
    # Circuit traces, top-right
    traces = [
        (747.5, 45.0, 62.0, 9.0),
        (753.5, 63.0, 61.5, 9.0),
        (740.0, 80.25, 54.7, 8.25),
    ]
    for x, y, w, h in traces:
        page.draw_circle(fitz.Point(x + 1.9, y + 1.9), 1.9, color=None, fill=BRAND_SOFT)
        page.draw_polyline(
            [
                fitz.Point(x + 6, y + 1.8),
                fitz.Point(x + 16, y + 1.8),
                fitz.Point(x + 16, y + h - 1.5),
                fitz.Point(x + w, y + h - 1.5),
            ],
            color=BRAND,
            width=0.8,
        )
    page.draw_line(fitz.Point(45, 566), fitz.Point(796, 566), color=LINE, width=0.6)
    txt(page, (45, 583.2), "NEXUS SALES  ·  COSTGUARD", bold=True, size=7.5, color=MUTED)
    label = f"{n:02d} / {total:02d}"
    txt(page, (758.9, 583.2), label, bold=True, size=7.5, color=MUTED)


def draw_search_page(page: fitz.Page, n: int, total: int) -> None:
    draw_chrome(page, n, total)
    page.draw_rect(fitz.Rect(48, 63, 76, 66), color=None, fill=BRAND, width=0)
    txt(page, (86, 70.5), "SEARCH", bold=True, size=8, color=BRAND)
    txt(page, (48, 116), "ENCONTRÁ A TU ICP.", bold=True, size=29, color=INK)
    txt(page, (48, 148.5), "~250 PERFILES POR CRÉDITO.", bold=True, size=29, color=BRAND_SOFT)
    txt(
        page,
        (49, 191.5),
        "El buscador filtra por cargo, región, industria y empresa. Ves LinkedIn y si hay mail o celular antes de gastar.",
        size=13,
        color=MUTED,
    )

    cards = [
        {
            "x": 48,
            "badge": "1 crédito",
            "badge_w": 118,
            "title": "10 páginas llenas de perfiles",
            "items": [
                f"~{PROFILES} perfiles filtrados y con todos sus datos",
                f"{PAGES_PER_CREDIT} páginas × {PAGE_SIZE} perfiles por página",
                "Sin repetir gente que ya está en tus campañas",
                "Volver a una página ya vista es gratis",
            ],
            "accent": True,
        },
        {
            "x": 430,
            "badge": "el mismo crédito",
            "badge_w": 132,
            "title": "1 persona en secuencia",
            "items": [
                "7 toques en mail, WhatsApp y LinkedIn",
                "Datos del prospecto incluidos",
                "Respuestas y reunión en Calendar",
                "Lo usás donde más lo necesites",
            ],
            "accent": False,
        },
    ]
    y0, w, h = 214, 364, 200
    for card in cards:
        x = card["x"]
        r = fitz.Rect(x, y0, x + w, y0 + h)
        stroke = BRAND if card["accent"] else LINE
        page.draw_rect(r, color=stroke, fill=CARD, width=1.4 if card["accent"] else 0.8, radius=0.04)
        bx = x + 22
        bw = card["badge_w"]
        page.draw_rect(
            fitz.Rect(bx, y0 + 18, bx + bw, y0 + 40),
            color=None,
            fill=BRAND if card["accent"] else PINK_PILL,
            width=0,
            radius=0.5,
        )
        font = fitz.Font(fontfile=BOLD_FILE)
        btxt = card["badge"]
        tw = font.text_length(btxt, fontsize=9)
        txt(
            page,
            (bx + (bw - tw) / 2, y0 + 34),
            btxt,
            bold=True,
            size=9,
            color=WHITE if card["accent"] else BRAND,
        )
        txt(page, (bx, y0 + 68), card["title"], bold=True, size=16, color=INK)
        yy = y0 + 94
        for item in card["items"]:
            page.draw_circle(fitz.Point(bx + 4, yy - 3), 2.2, color=None, fill=BRAND)
            txt(page, (bx + 16, yy), item, size=11, color=INK)
            yy += 22

    bar = fitz.Rect(48, 428, 793, 538)
    page.draw_rect(bar, color=None, fill=BAR, width=0, radius=0.06)
    txt(page, (70, 458), "1 CRÉDITO = ~250 RESULTADOS", bold=True, size=17, color=BRAND)
    txt(
        page,
        (70, 478),
        "10 páginas × 25 perfiles · filtrados · con datos · sin duplicar campañas",
        size=9,
        color=MUTED,
    )
    txt(page, (70, 510), "1 CRÉDITO = 1 PERSONA EN PROSPECCIÓN", bold=True, size=17, color=INK)
    txt(
        page,
        (70, 530),
        "secuencia completa · mail, WhatsApp y LinkedIn",
        size=9,
        color=MUTED,
    )


def patch_encuentra(page: fitz.Page) -> None:
    page.draw_rect(fitz.Rect(222, 390, 368, 408), color=None, fill=WHITE, width=0)
    txt(page, (225, 400.5), "Search · datos verificados", size=8.8, color=MUTED)


def patch_cierre(page: fitz.Page) -> None:
    """Saca 14-30 días y el bloque de créditos (eso vive en Search). Deja el CTA."""
    page.draw_rect(fitz.Rect(48, 420, 760, 494), color=None, fill=WHITE, width=0)
    btn = fitz.Rect(48, 434, 208, 474)
    page.draw_rect(btn, color=None, fill=BRAND, width=0, radius=0.12)
    label = "DISEÑEMOS EL PILOTO"
    tw = fitz.Font(fontfile=BOLD_FILE).text_length(label, fontsize=8.5)
    txt(page, (48 + (160 - tw) / 2, 459), label, bold=True, size=8.5, color=WHITE)


def patch_footers(doc: fitz.Document) -> None:
    total = doc.page_count
    for i, page in enumerate(doc, start=1):
        page.draw_rect(fitz.Rect(748, 570, 835, 590), color=None, fill=WHITE, width=0)
        txt(page, (758.9, 583.2), f"{i:02d} / {total:02d}", bold=True, size=7.5, color=MUTED)


def main() -> None:
    freeze_source()
    doc = fitz.open(SRC)
    if doc.page_count != 5:
        raise SystemExit(f"El original debería tener 5 páginas, tiene {doc.page_count}")
    page = doc.new_page(pno=3, width=W, height=H)
    draw_search_page(page, 4, 6)
    patch_encuentra(doc[2])
    patch_cierre(doc[-1])
    patch_footers(doc)
    PREVIEW.mkdir(parents=True, exist_ok=True)
    tmp = HERE / "_brief_out_tmp.pdf"
    doc.save(tmp, garbage=3, deflate=True)
    doc.close()
    shutil.copy2(tmp, OUT_DOCS)
    shutil.copy2(tmp, OUT_DL)
    tmp.unlink(missing_ok=True)
    preview = fitz.open(OUT_DOCS)
    for i, page in enumerate(preview, start=1):
        page.get_pixmap(dpi=130).save(PREVIEW / f"p{i}.png")
    print(f"pages={preview.page_count}")
    print(OUT_DOCS)
    print(OUT_DL)
    preview.close()


if __name__ == "__main__":
    main()
