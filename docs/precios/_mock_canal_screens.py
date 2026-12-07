"""Recortes tipo captura: WhatsApp / Gmail / LinkedIn con nombre y empresa blureados."""
from __future__ import annotations

import shutil
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
FONTS = HERE / "fonts"
OUT = HERE / "_canal_screens"
OUT.mkdir(parents=True, exist_ok=True)
DOWNLOADS = Path.home() / "Downloads"

def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / name), size)


def frost_pill(
    im: Image.Image,
    box: tuple[int, int, int, int],
    *,
    tint: tuple[int, int, int] = (40, 48, 54),
) -> None:
    """Barra tipo blur: solo adentro del tapón, no toca las letras de al lado."""
    x0, y0, x1, y1 = [int(v) for v in box]
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(im.width, x1), min(im.height, y1)
    bw, bh = x1 - x0, y1 - y0
    if bw < 8 or bh < 8:
        return
    pill = Image.new("RGB", (bw, bh), tint)
    noise = Image.effect_noise((max(6, bw // 5), max(4, bh // 3)), 48).convert("RGB")
    noise = noise.resize((bw, bh), Image.Resampling.NEAREST).filter(ImageFilter.GaussianBlur(1.2))
    pill = Image.blend(pill, noise, 0.35)
    mask = Image.new("L", (bw, bh), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, bw - 1, bh - 1), radius=7, fill=255)
    im.paste(pill, (x0, y0), mask)


def draw_round(draw: ImageDraw.ImageDraw, box, fill, radius: int = 18) -> None:
    draw.rounded_rectangle(box, radius=radius, fill=fill)


N = "«N»"
E = "«E»"
R = "«R»"
MARKS = (N, E, R)


def _tokens(text: str) -> list[str]:
    out: list[str] = []
    buf = ""
    i = 0
    while i < len(text):
        hit = next((m for m in MARKS if text.startswith(m, i)), None)
        if hit:
            if buf:
                out.append(buf)
                buf = ""
            out.append(hit)
            i += len(hit)
            continue
        buf += text[i]
        i += 1
    if buf:
        out.append(buf)
    return out


def layout_blocks(
    im: Image.Image,
    blocks: list[str],
    fnt: ImageFont.FreeTypeFont,
    max_w: int,
    x: int,
    y: int,
    fill: str,
    line_gap: int,
    para_gap: int,
    *,
    pill_tint: tuple[int, int, int],
    pill_w_name: int,
    pill_w_co: int,
    pill_w_role: int = 108,
) -> int:
    draw = ImageDraw.Draw(im)
    yy = y
    pills: list[tuple[int, int, int, int]] = []
    widths = {N: pill_w_name, E: pill_w_co, R: pill_w_role}
    for i, para in enumerate(blocks):
        xx = x
        for raw in _tokens(para):
            if raw in MARKS:
                pw = widths[raw]
                ph = line_gap - 8
                if xx + pw > x + max_w and xx > x:
                    xx = x
                    yy += line_gap
                pills.append((xx, yy + 3, xx + pw, yy + 3 + ph))
                xx += pw + 6
                continue
            words = raw.split(" ")
            for wi, word in enumerate(words):
                if word == "" and wi < len(words) - 1:
                    continue
                piece = word if wi == len(words) - 1 else word + " "
                if piece == "":
                    continue
                tw = int(draw.textlength(piece, font=fnt))
                if xx + tw > x + max_w and xx > x:
                    xx = x
                    yy += line_gap
                draw.text((xx, yy), piece, font=fnt, fill=fill)
                xx += tw
        yy += line_gap
        if i < len(blocks) - 1:
            yy += para_gap
            xx = x
    for box in pills:
        frost_pill(im, box, tint=pill_tint)
    return yy


def save(im: Image.Image, name: str) -> Path:
    path = OUT / name
    im.save(path, "PNG")
    dest = DOWNLOADS / name
    try:
        shutil.copy2(path, dest)
    except OSError:
        dest = path
    return dest


def measure_blocks(blocks: list[str], fnt, max_w: int, line_gap: int, para_gap: int) -> int:
    dummy = Image.new("RGB", (max_w + 40, 1400), "white")
    return layout_blocks(
        dummy,
        blocks,
        fnt,
        max_w,
        8,
        8,
        "#000",
        line_gap,
        para_gap,
        pill_tint=(0, 0, 0),
        pill_w_name=92,
        pill_w_co=118,
    )


def whatsapp() -> Path:
    w, h = 720, 820
    im = Image.new("RGB", (w, h), "#0b141a")
    draw = ImageDraw.Draw(im)
    for i in range(h):
        c = 11 + i // 90
        draw.line([(0, i), (w, i)], fill=(c, 20 + i // 120, 26))

    draw.rectangle((0, 0, w, 78), fill="#1f2c34")
    f_sub = font("Inter-Regular.ttf", 14)
    f_body = font("Inter-Regular.ttf", 21)
    draw.ellipse((22, 18, 68, 64), fill="#6b7c86")
    frost_pill(im, (80, 20, 80 + 128, 44), tint=(180, 190, 196))
    draw = ImageDraw.Draw(im)
    draw.text((80, 50), "en línea", font=f_sub, fill="#8696a0")

    blocks = [
        f"Hola {N}, ¿cómo va?",
        "Soy Joaquín, de CostGuard.",
        f"Vi que sos {R} en {E}. Ayudamos a automatizar el outbound con una IA all in 1: busca, escribe, sigue y agenda.",
        "¿Agendamos unos minutos?",
    ]
    pad, max_w = 22, 440
    y_tmp = measure_blocks(blocks, f_body, max_w, 29, 12)
    bw, bh = max_w + pad * 2, y_tmp + pad + 22
    bx1, by1 = w - 28, 118
    bx0 = bx1 - bw
    draw_round(draw, (bx0, by1, bx1, by1 + bh), "#005c4b", 20)
    draw.polygon([(bx1 - 8, by1 + 12), (bx1 + 10, by1 + 4), (bx1 - 2, by1 + 28)], fill="#005c4b")
    y2 = layout_blocks(
        im, blocks, f_body, max_w, bx0 + pad, by1 + pad, "#e9edef", 29, 12,
        pill_tint=(200, 220, 214), pill_w_name=88, pill_w_co=110, pill_w_role=100,
    )
    draw = ImageDraw.Draw(im)
    stamp = "12:51 p. m."
    sw = int(draw.textlength(stamp, font=font("Inter-Regular.ttf", 13)))
    draw.text((bx1 - pad - sw, y2 + 4), stamp, font=font("Inter-Regular.ttf", 13), fill="#8eb8ae")
    draw.rounded_rectangle((16, h - 62, w - 16, h - 16), radius=22, fill="#1f2c34")
    draw.text((36, h - 50), "Mensaje", font=f_sub, fill="#8696a0")
    return save(im, "nexus-default-whatsapp.png")


def gmail() -> Path:
    w, h = 920, 880
    im = Image.new("RGB", (w, h), "#f6f8fc")
    draw = ImageDraw.Draw(im)
    draw.rectangle((0, 0, w, 8), fill="#c5221f")

    f_subj = font("Inter-Regular.ttf", 28)
    f_meta = font("Inter-Regular.ttf", 15)
    f_from = font("Inter-SemiBold.ttf", 17)
    f_body = font("Inter-Regular.ttf", 20)
    f_small = font("Inter-Regular.ttf", 13)

    draw.text((36, 28), "Prospección para ", font=f_subj, fill="#1f1f1f")
    subj_x = 36 + int(draw.textlength("Prospección para ", font=f_subj))
    frost_pill(im, (subj_x, 30, subj_x + 168, 60), tint=(90, 96, 102))

    draw = ImageDraw.Draw(im)
    draw.ellipse((36, 88, 84, 136), fill="#dc2626")
    draw.text((48, 100), "J", font=font("Inter-Bold.ttf", 22), fill="white")
    draw.text((100, 90), "Joaquín (CostGuard)", font=f_from, fill="#1f1f1f")
    draw.text((100, 114), "para ", font=f_meta, fill="#5f6368")
    to_x = 100 + int(draw.textlength("para ", font=f_meta))
    frost_pill(im, (to_x, 112, to_x + 248, 134), tint=(90, 96, 102))
    draw = ImageDraw.Draw(im)
    draw.text((w - 148, 96), "hoy 12:51 p. m.", font=f_small, fill="#5f6368")
    draw.line((36, 156, w - 36, 156), fill="#e0e3e7", width=1)

    blocks = [
        f"Hola {N},",
        "Soy Joaquín, de CostGuard.",
        f"Vi que sos {R} en {E} y pensé en escribirte.",
        "Estamos ayudando a empresas del sector a automatizar todo el outbound de ventas mediante una IA all in 1.",
        "Busca prospectos, genera mensajes, sigue secuencias por distintos canales, mantiene conversaciones, agenda reuniones y más. Todo hecho por una sola IA.",
        "Creo que los podemos ayudar. ¿Te parece agendar unos minutos?",
        "Saludos,",
        "Joaquín",
    ]
    layout_blocks(
        im, blocks, f_body, w - 80, 36, 180, "#202124", 28, 14,
        pill_tint=(70, 76, 82), pill_w_name=88, pill_w_co=120, pill_w_role=102,
    )
    return save(im, "nexus-default-email.png")


def linkedin() -> Path:
    """Hilo de LinkedIn Messaging (columna derecha), como la captura real."""
    w, h = 860, 780
    im = Image.new("RGB", (w, h), "white")
    draw = ImageDraw.Draw(im)
    f_sub = font("Inter-Regular.ttf", 14)
    f_name = font("Inter-SemiBold.ttf", 15)
    f_time = font("Inter-Regular.ttf", 13)
    f_body = font("Inter-Regular.ttf", 16)

    # header del chat
    frost_pill(im, (28, 22, 28 + 220, 46), tint=(80, 82, 86))
    frost_pill(im, (28, 54, 28 + 168, 74), tint=(80, 82, 86))
    frost_pill(im, (206, 54, 206 + 130, 74), tint=(80, 82, 86))
    draw = ImageDraw.Draw(im)
    draw.ellipse((w - 78, 22, w - 50, 50), outline="#cfcfcf", width=2)
    draw.line((0, 88, w, 88), fill="#e0dfdc", width=1)

    # mensaje: avatar + Joaquín Fernandez • hora  (sin burbuja)
    draw.ellipse((28, 112, 68, 152), fill="#2f2f2f")
    draw.text((80, 114), "Joaquín Fernandez", font=f_name, fill="#191919")
    nx = 80 + int(draw.textlength("Joaquín Fernandez", font=f_name))
    draw.text((nx + 8, 116), "•  12:51 p. m.", font=f_time, fill="#666")

    blocks = [
        f"Te escribía porque vi que sos {R} en {E}, y estamos ayudando a empresas del sector a automatizar todo el outbound de ventas mediante una IA all in 1.",
        "Busca prospectos, genera mensajes, sigue secuencias por distintos canales, mantiene conversaciones, agenda reuniones y más. Todo hecho por una sola IA.",
        "Creo que los podemos ayudar. ¿Te parece agendar unos minutos?",
    ]
    layout_blocks(
        im, blocks, f_body, w - 130, 80, 146, "#191919", 24, 14,
        pill_tint=(90, 94, 98), pill_w_name=80, pill_w_co=108, pill_w_role=96,
    )

    # composer
    draw.rounded_rectangle((24, h - 148, w - 24, h - 58), radius=8, fill="#f3f2ef")
    draw.text((40, h - 122), "Escribe un mensaje…", font=f_sub, fill="#9b9b9b")
    draw.line((0, h - 50, w, h - 50), fill="#e8e8e8", width=1)
    draw.text((28, h - 34), "  GIF", font=f_sub, fill="#666")
    send = font("Inter-SemiBold.ttf", 15)
    draw.text((w - 118, h - 36), "Enviar", font=send, fill="#0a66c2")
    return save(im, "nexus-default-linkedin.png")


if __name__ == "__main__":
    paths = [whatsapp(), gmail(), linkedin()]
    for p in paths:
        print(p)
