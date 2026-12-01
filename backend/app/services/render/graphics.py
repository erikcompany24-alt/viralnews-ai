"""Gráficos originales generados localmente (sin derechos de terceros):
tarjetas de datos, tarjetas de titular y composición vertical de fotos horizontales."""
import random
import textwrap

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from app.services.render.styles import font

W, H = 1080, 1920
WORK_SCALE = 1.25  # se renderiza más grande para que el zoom no pixele


def _hex(c: str) -> tuple:
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _gradient(size, c1, c2) -> Image.Image:
    w, h = size
    top, bot = _hex(c1), _hex(c2)
    base = Image.new("RGB", (1, 256))
    for y in range(256):
        t = y / 255
        base.putpixel((0, y), tuple(int(top[i] * (1 - t) + bot[i] * t) for i in range(3)))
    return base.resize((w, h), Image.BICUBIC)


def _decor(img: Image.Image, style: dict, rng: random.Random):
    d = ImageDraw.Draw(img, "RGBA")
    w, h = img.size
    acc = _hex(style["accent"])
    for _ in range(rng.randint(3, 6)):
        r = rng.randint(int(w * 0.15), int(w * 0.6))
        x, y = rng.randint(-r // 2, w), rng.randint(-r // 2, h)
        d.ellipse([x - r, y - r, x + r, y + r], fill=acc + (rng.randint(18, 40),))
    step = int(w / 12)
    for x in range(0, w, step):
        d.line([(x, 0), (x, h)], fill=(255, 255, 255, 10), width=1)
    for y in range(0, h, step):
        d.line([(0, y), (w, y)], fill=(255, 255, 255, 10), width=1)
    return img.filter(ImageFilter.GaussianBlur(1))


def _fit_text(draw, text, font_path, max_w, start_size, min_size=40, max_lines=4):
    size = start_size
    while size >= min_size:
        f = ImageFont.truetype(font_path, size)
        avg = max(1, f.getlength("ABCDEFGHIJ") / 10)
        lines = textwrap.wrap(text, width=max(4, int(max_w / avg)), break_long_words=False)
        if len(lines) <= max_lines and all(draw.textlength(l, font=f) <= max_w for l in lines):
            return f, lines
        size -= 6
    f = ImageFont.truetype(font_path, min_size)
    return f, textwrap.wrap(text, width=18, break_long_words=False)[:max_lines]


def stat_card(value: str, label: str, style: dict, dest: str, seed: int = 0) -> str:
    rng = random.Random(seed)
    sw, sh = int(W * WORK_SCALE), int(H * WORK_SCALE)
    img = _decor(_gradient((sw, sh), *style["grad"]), style, rng)
    d = ImageDraw.Draw(img)
    _, tpath = font(style["title_font"])
    _, spath = font(style["sub_font"])
    fv, lv = _fit_text(d, value, tpath, sw * 0.84, int(300 * WORK_SCALE), min_size=90, max_lines=1)
    fl, ll = _fit_text(d, label.upper(), spath, sw * 0.8, int(78 * WORK_SCALE), max_lines=3)
    y = sh * 0.17  # zona superior: los subtítulos ocupan el tercio inferior
    for line in lv:
        tw = d.textlength(line, font=fv)
        d.text(((sw - tw) / 2, y), line, font=fv, fill=_hex(style["highlight"]), stroke_width=4, stroke_fill=(0, 0, 0))
        y += fv.size * 1.05
    y += 40
    bar_w = sw * 0.25
    d.rectangle([(sw - bar_w) / 2, y, (sw + bar_w) / 2, y + 14], fill=_hex(style["accent"]))
    y += 60
    for line in ll:
        tw = d.textlength(line, font=fl)
        d.text(((sw - tw) / 2, y), line, font=fl, fill=_hex(style["text"]))
        y += fl.size * 1.2
    img.save(dest, quality=95)
    return dest


def title_card(text: str, style: dict, dest: str, seed: int = 0) -> str:
    rng = random.Random(seed + 1)
    sw, sh = int(W * WORK_SCALE), int(H * WORK_SCALE)
    img = _decor(_gradient((sw, sh), *style["grad"]), style, rng)
    d = ImageDraw.Draw(img)
    _, tpath = font(style["title_font"])
    f, lines = _fit_text(d, text.upper(), tpath, sw * 0.84, int(170 * WORK_SCALE), max_lines=5)
    total_h = len(lines) * f.size * 1.1
    y = max(sh * 0.14, sh * 0.36 - total_h / 2)
    for i, line in enumerate(lines):
        tw = d.textlength(line, font=f)
        col = _hex(style["highlight"]) if i == 0 else _hex(style["text"])
        d.text(((sw - tw) / 2, y), line, font=f, fill=col, stroke_width=5, stroke_fill=(0, 0, 0))
        y += f.size * 1.1
    img.save(dest, quality=95)
    return dest


def compose_vertical(src: str, dest: str, mode: str, grade: str = "none") -> str:
    """Convierte cualquier foto a lienzo 9:16 (con margen para el zoom).
    mode=cover recorta; mode=blur coloca la foto entera sobre un fondo desenfocado."""
    sw, sh = int(W * WORK_SCALE), int(H * WORK_SCALE)
    im = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
    ratio = im.width / im.height
    if mode == "cover" or ratio < 0.75:
        out = ImageOps.fit(im, (sw, sh), Image.LANCZOS)
    else:
        bg = ImageOps.fit(im, (sw, sh), Image.LANCZOS).filter(ImageFilter.GaussianBlur(40))
        bg = Image.blend(bg, Image.new("RGB", bg.size, (0, 0, 0)), 0.45)
        fg_w = sw
        fg = im.resize((fg_w, int(fg_w / ratio)), Image.LANCZOS)
        bg.paste(fg, (0, (sh - fg.height) // 2))
        out = bg
    if grade == "contrast":
        out = ImageOps.autocontrast(out, cutoff=1)
    elif grade in ("warm", "cool"):
        r, g, b = out.split()
        if grade == "warm":
            r = r.point(lambda v: min(255, int(v * 1.06)))
            b = b.point(lambda v: int(v * 0.94))
        else:
            b = b.point(lambda v: min(255, int(v * 1.06)))
            r = r.point(lambda v: int(v * 0.95))
        out = Image.merge("RGB", (r, g, b))
    out.save(dest, quality=95)
    return dest
