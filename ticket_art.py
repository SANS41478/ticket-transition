"""Boarding-pass artwork for the ticket transition.

The pass is designed horizontally (as a real boarding pass) and then rotated
90 degrees clockwise so it stands vertically in the 9:16 frame, matching the reference.
Layers: base = paper + banner + big faint city names; overlay = small boarding info (above the person).
"""
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

# Font lookup: bundled fonts/ next to this file first, then common system locations.
_HERE = Path(__file__).resolve().parent
_FONT_DIRS = [
    _HERE / "fonts",
    _HERE,
    Path("/usr/share/fonts/opentype/noto"),
    Path("/usr/share/fonts/truetype/noto"),
    Path("/usr/share/fonts/noto-cjk"),
    Path("/usr/share/fonts/opentype/noto-cjk"),
    Path("/usr/share/fonts/truetype/sand-box/google/Barlow Condensed"),
    Path("/usr/share/fonts/truetype/barlow-condensed"),
    Path("/usr/local/share/fonts"),
    Path.home() / ".fonts",
    Path.home() / ".local/share/fonts",
    Path.home() / "Library/Fonts",
    Path("/Library/Fonts"),
    Path("/System/Library/Fonts"),
    Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts",
]


def _find_font(filename, env_var):
    override = os.environ.get(env_var)
    if override:
        return override
    for d in _FONT_DIRS:
        cand = d / filename
        if cand.is_file():
            return str(cand)
    # recursive search under system font roots (e.g. Barlow Condensed in a subfolder)
    for root in (Path("/usr/share/fonts"), Path("/usr/local/share/fonts"), Path.home() / ".local/share/fonts"):
        if root.is_dir():
            for cand in sorted(root.rglob(filename)):
                return str(cand)
    return str(_HERE / "fonts" / filename)  # reported clearly when loading fails


CJK_BOLD = _find_font("NotoSansCJK-Bold.ttc", "TICKET_FONT_CJK")
COND = _find_font("BarlowCondensed-Bold.ttf", "TICKET_FONT_COND_BOLD")
COND_MED = _find_font("BarlowCondensed-Medium.ttf", "TICKET_FONT_COND_MEDIUM")


def check_fonts():
    """Raise a helpful error if a required font cannot be opened."""
    missing = [p for p in (CJK_BOLD, COND) if not Path(p).is_file()]
    if missing:
        raise FileNotFoundError(
            "Missing font(s): " + ", ".join(missing)
            + ". Put NotoSansCJK-Bold.ttc and BarlowCondensed-Bold.ttf in the fonts/ folder "
              "of this repository (see README), or set TICKET_FONT_CJK / TICKET_FONT_COND_BOLD."
        )

def font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.truetype(COND, size)

def cjk(size):
    for idx in (2, 0):
        try:
            return ImageFont.truetype(CJK_BOLD, size, index=idx)
        except Exception:
            continue
    return ImageFont.load_default()

def paper(w, h, base, seed=0):
    rng = np.random.default_rng(seed)
    arr = np.zeros((h, w, 3), np.float32)
    arr[:] = base
    arr += rng.normal(0, 2.6, (h, w, 1)).astype(np.float32)
    arr += rng.normal(0, 1.4, (1, w, 1)).astype(np.float32)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")

def barcode_v(draw, x, y, w, h, seed=1, color=(35, 35, 38)):
    """Barcode whose bars run horizontally, stacked vertically (as seen on the right edge)."""
    rng = np.random.default_rng(seed)
    cy = y
    while cy < y + h:
        bh = int(rng.integers(3, 12))
        if rng.random() < 0.55:
            draw.rectangle([x, cy, x + w, min(cy + bh, y + h)], fill=color)
        cy += bh + int(rng.integers(3, 8))

def barcode_h(draw, x, y, w, h, seed=1, color=(35, 35, 38)):
    rng = np.random.default_rng(seed)
    cx = x
    while cx < x + w:
        bw = int(rng.integers(3, 11))
        if rng.random() < 0.55:
            draw.rectangle([cx, y, min(cx + bw, x + w), y + h], fill=color)
        cx += bw + int(rng.integers(3, 7))

def plane_icon(size, color, direction="left"):
    s = size * 3
    ic = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(ic)
    c = s / 2
    d.rounded_rectangle([c - s*0.40, c - s*0.07, c + s*0.40, c + s*0.07], radius=s*0.07, fill=color)
    d.polygon([(c - s*0.05, c), (c + s*0.15, c - s*0.36), (c + s*0.24, c - s*0.36), (c + s*0.12, c),
               (c + s*0.24, c + s*0.36), (c + s*0.15, c + s*0.36)], fill=color)
    d.polygon([(c + s*0.30, c), (c + s*0.40, c - s*0.17), (c + s*0.44, c - s*0.17), (c + s*0.40, c),
               (c + s*0.44, c + s*0.17), (c + s*0.40, c + s*0.17)], fill=color)
    if direction == "right":
        ic = ic.transpose(Image.FLIP_LEFT_RIGHT)
    return ic.resize((size, size), Image.LANCZOS)

def text_wh(d, text, fnt):
    l, t, r, b = d.textbbox((0, 0), text, font=fnt)
    return r - l, b - t, l, t

def draw_landscape(spec, W, H):
    """Horizontal pass. W > H."""
    base = paper(W, H, spec["paper"], seed=spec["seed"])
    d = ImageDraw.Draw(base)
    ink = spec["ink"]

    banner_h = int(H * 0.135)
    stub_w = int(W * 0.175)
    bc_x0 = int(W * 0.905)

    # banner
    d.rectangle([0, 0, W, banner_h], fill=spec["banner"])
    f_bp = font(COND, int(banner_h * 0.42))
    d.text((int(W * 0.035), banner_h * 0.30), "BOARDING PASS", font=f_bp, fill=spec["banner_bp"])
    wbp, _, _, _ = text_wh(d, "BOARDING PASS", f_bp)
    d.text((W - int(W * 0.03) - wbp, banner_h * 0.30), "BOARDING PASS", font=f_bp, fill=spec["banner_bp"])
    f_air = font(COND, int(banner_h * 0.62))
    air = spec["airline"]
    wa, ha, la, ta = text_wh(d, air, f_air)
    ax = (stub_w + bc_x0) / 2 - wa / 2 + banner_h * 0.35
    d.text((ax - la, banner_h / 2 - ha / 2 - ta), air, font=f_air, fill=spec["accent"])
    ic = plane_icon(int(banner_h * 0.72), spec["accent"], "left")
    base.alpha_composite(ic, (int(ax - ic.width - banner_h * 0.18), int(banner_h / 2 - ic.height / 2)))

    # left stub fields (horizontal in the landscape design)
    f_lab = font(COND, int(H * 0.040))
    f_val = font(COND, int(H * 0.052))
    rows = [("NAME", spec["name"]), ("FLT", spec["flt"]), ("GATE", spec["gate"]),
            ("TIME", spec["time"]), ("SEAT", spec["seat"])]
    top = banner_h + int(H * 0.03)
    bot = int(H * 0.76)
    for i, (lab, val) in enumerate(rows):
        cy = top + (bot - top) * (i + 0.5) / len(rows)
        wl, hl, ll, tl = text_wh(d, lab, f_lab)
        d.text((int(stub_w * 0.07) - ll, cy - hl / 2 - tl), lab, font=f_lab, fill=spec["small"])
        wv, hv, lv, tv = text_wh(d, val, f_val)
        d.text((int(stub_w * 0.30) - lv, cy - hv / 2 - tv), val, font=f_val, fill=ink)
    barcode_h(d, int(stub_w * 0.10), int(H * 0.80), int(stub_w * 0.80), int(H * 0.14), seed=spec["seed"] + 3, color=ink)

    def rot_text(img, text, fnt, fill, cx, cy, angle=90):
        l, t, r, b = ImageDraw.Draw(img).textbbox((0, 0), text, font=fnt)
        tw, th = r - l + 6, b - t + 6
        lay = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
        ImageDraw.Draw(lay).text((3 - l, 3 - t), text, font=fnt, fill=fill)
        lay = lay.rotate(angle, expand=True, resample=Image.BICUBIC)
        img.alpha_composite(lay, (int(cx - lay.width / 2), int(cy - lay.height / 2)))
    # big faint city text: glyphs stay upright, stacked top-to-bottom beside the perforation
    def stack_text(img, text, fnt, fill, cx, y0, y1):
        dd = ImageDraw.Draw(img)
        n = len(text)
        for i, ch in enumerate(text):
            wc, hc, lc, tc = text_wh(dd, ch, fnt)
            cy = y0 + (y1 - y0) * (i + 0.5) / n
            dd.text((cx - wc / 2 - lc, cy - hc / 2 - tc), ch, font=fnt, fill=fill)
    body_top = banner_h + int(H * 0.02)
    body_bot = H - int(H * 0.02)
    f_cn = cjk(int(H * 0.30))
    stack_text(base, spec["cn"], f_cn, spec["city"], int(stub_w + W * 0.072), body_top, body_bot)
    f_cen = font(COND, int(H * 0.20))
    stack_text(base, spec["en"].upper(), f_cen, spec["city"], int(stub_w + W * 0.150), body_top, body_bot)

    # perforation
    x = stub_w
    y = banner_h + 6
    while y < H - 6:
        d.line([x, y, x, y + 12], fill=spec["small"], width=3)
        y += 24

    # right barcode block
    barcode_v(d, int(W * 0.925), int(banner_h + H * 0.05), int(W * 0.05), int(H * 0.86), seed=spec["seed"] + 5, color=ink)

    # overlay small info
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    do = ImageDraw.Draw(ov)
    f_l = font(COND, int(H * 0.034))
    f_v = font(COND, int(H * 0.052))
    sm = spec["small"]
    def field(x, y, lab, val):
        do.text((x, y), lab, font=f_l, fill=sm)
        do.text((x, y + int(H * 0.036)), val, font=f_v, fill=ink)
    field(int(W * 0.215), int(banner_h + H * 0.10), "NAME", spec["name"])
    field(int(W * 0.355), int(banner_h + H * 0.10), "GATE", spec["gate"])
    field(int(W * 0.485), int(banner_h + H * 0.10), "TIME", spec["time"])
    field(int(W * 0.615), int(banner_h + H * 0.10), "SEAT", spec["seat"])
    field(int(W * 0.745), int(banner_h + H * 0.10), "CLS", "Y")
    field(int(W * 0.215), int(H * 0.50), "FLT", spec["flt"])
    field(int(W * 0.565), int(H * 0.66), "FROM", "GUANGZHOU")
    field(int(W * 0.715), int(H * 0.66), "TO", spec["en"].upper())
    f_note = font(COND, int(H * 0.036))
    do.text((int(W * 0.215), int(H * 0.90)), "GATE CLOSES 25 MINUTES BEFORE DEPARTURE", font=f_note, fill=sm)
    btxt = "BAGGAGE 1PC"
    wb, _, _, _ = text_wh(do, btxt, f_note)
    do.text((int(W * 0.885) - wb, int(H * 0.90)), btxt, font=f_note, fill=sm)

    # rounded corners + ticket notches
    mask = Image.new("L", (W, H), 0)
    md = ImageDraw.Draw(mask)
    r = int(H * 0.045)
    md.rounded_rectangle([0, 0, W - 1, H - 1], radius=r, fill=255)
    nr = int(H * 0.035)
    md.ellipse([stub_w - nr, -nr, stub_w + nr, nr], fill=0)
    md.ellipse([stub_w - nr, H - nr, stub_w + nr, H + nr], fill=0)
    base.putalpha(mask)
    ov.putalpha(Image.fromarray(np.minimum(np.asarray(ov.getchannel("A")), np.asarray(mask))))
    return base, ov

def draw_layers(spec, w, h):
    """Portrait layers (w x h) for the vertical frame."""
    base, ov = draw_landscape(spec, h, w)
    # rotate clockwise: landscape top banner becomes the right strip
    return base.rotate(-90, expand=True), ov.rotate(-90, expand=True)
