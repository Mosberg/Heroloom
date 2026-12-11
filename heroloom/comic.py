# Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
"""Comic pages: lays renders out on a manga / comic page with speech bubbles, thought clouds, shouts, whispers,
narration boxes and sound effects from a comic-page script, then exports PNG or CBZ. Python (Pillow) port of
app/comic.js, with the same layouts, reading direction, lettering fonts per style and true-greyscale B&W."""
from __future__ import annotations

import io
import math
import re
import zipfile
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps

from . import vocab as V

FONTS_DIR = Path(__file__).resolve().parent.parent / "app" / "fonts"

PAGES = {"B5 manga (1600×2263)": (1600, 2263), "A4 (1654×2339)": (1654, 2339), "US comic (1650×2550)": (1650, 2550),
         "Square (2000×2000)": (2000, 2000), "Webtoon strip (1200×3000)": (1200, 3000)}
# panel rectangles in page fractions, laid out left → right; right-to-left pages are mirrored
LAYOUTS = {
    "1": [(0, 0, 1, 1)],
    "2": [(0, 0, 1, 0.5), (0, 0.5, 1, 0.5)],
    "3": [(0, 0, 1, 0.45), (0, 0.45, 0.5, 0.55), (0.5, 0.45, 0.5, 0.55)],
    "3-tier": [(0, 0, 1, 0.34), (0, 0.34, 1, 0.33), (0, 0.67, 1, 0.33)],
    "4": [(0, 0, 0.5, 0.5), (0.5, 0, 0.5, 0.5), (0, 0.5, 0.5, 0.5), (0.5, 0.5, 0.5, 0.5)],
    "4-manga": [(0, 0, 1, 0.3), (0, 0.3, 0.58, 0.36), (0.58, 0.3, 0.42, 0.36), (0, 0.66, 1, 0.34)],
    "5": [(0, 0, 1, 0.3), (0, 0.3, 0.5, 0.35), (0.5, 0.3, 0.5, 0.35), (0, 0.65, 0.42, 0.35), (0.42, 0.65, 0.58, 0.35)],
    "6": [(0, 0, 0.5, 0.333), (0.5, 0, 0.5, 0.333), (0, 0.333, 0.5, 0.334), (0.5, 0.333, 0.5, 0.334), (0, 0.667, 0.5, 0.333), (0.5, 0.667, 0.5, 0.333)],
}
LAYOUT_LABELS = {"1": "1 · splash", "2": "2 · rows", "3": "3 · wide + two", "3-tier": "3 · tiers", "4": "4 · grid", "4-manga": "4 · manga", "5": "5 · manga", "6": "6 · grid"}
FONTS = {
    "comic": {"label": "Comic Neue (manga, comics)", "file": "ComicNeue-Regular.ttf", "bold": "ComicNeue-Bold.ttf", "upper": True},
    "hand": {"label": "Patrick Hand (cartoons, storybook)", "file": "PatrickHand-Regular.ttf", "bold": "PatrickHand-Regular.ttf", "upper": False},
    "type": {"label": "Special Elite (noir typewriter)", "file": "SpecialElite-Regular.ttf", "bold": "SpecialElite-Regular.ttf", "upper": True},
}
SFX_FONTS = {"bangers": {"label": "Bangers", "file": "Bangers-Regular.ttf"}, "marker": {"label": "Permanent Marker", "file": "PermanentMarker-Regular.ttf"}}
INK, PAPER = (17, 17, 17, 255), (255, 255, 255, 255)


@lru_cache(maxsize=64)
def _font(file: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS_DIR / file), size)


def style_defaults(style: str) -> dict:
    """defaults that follow the art style (Manga Studio sets lettering and reading direction per style)"""
    manga = re.search(r"manga|shonen|shoujo|seinen|chibi|anime|jrpg", style)
    cartoon = re.search(r"cartoon|storybook|watercolor|indie|chibi", style)
    return {
        "dir": "rtl" if manga else "ltr",
        "font": "type" if "noir" in style else "hand" if cartoon else "comic",
        "sfxFont": "marker" if re.search(r"ligne|indie|storybook|watercolor", style) else "bangers",
        "bw": bool(style.endswith("-bw") or re.search(r"monochrome|greyscale", (V.ART_STYLES.get(style) or {}).get("tags") or "")),
    }


def effective(opts: dict, style: str) -> dict:
    d = style_defaults(style)
    pick = lambda k: d[k] if opts.get(k, "auto") == "auto" else opts[k]  # noqa: E731
    bw = d["bw"] if opts.get("bw", "auto") == "auto" else opts["bw"] == "on"
    return {"dir": pick("dir"), "font": FONTS[pick("font")], "sfxFont": SFX_FONTS[pick("sfxFont")], "bw": bw}


def layout_for(n: int, layout: str = "auto") -> list:
    return LAYOUTS[layout] if layout != "auto" and layout in LAYOUTS else LAYOUTS[str(max(1, min(6, n)))]


def _wrap(font, text: str, max_w: float) -> list:
    lines, cur = [], ""
    for w in text.split():
        t = f"{cur} {w}" if cur else w
        if font.getlength(t) > max_w and cur:
            lines.append(cur)
            cur = w
        else:
            cur = t
    if cur:
        lines.append(cur)
    return lines


def _ellipse_pts(cx, cy, rx, ry, n=96, k=1.0):
    return [(cx + math.cos(2 * math.pi * i / n) * rx * k, cy + math.sin(2 * math.pi * i / n) * ry * k) for i in range(n)]


def _draw_bubble(d: ImageDraw.ImageDraw, b: dict, box, side: str, top: float, L: dict, scale: float) -> float:
    fs = round(30 * scale)
    lh, pad = fs * 1.18, fs * 0.9
    font = _font(L["font"]["bold"] if b["type"] == "shout" else L["font"]["file"], fs)
    text = b["text"].upper() if L["font"]["upper"] else b["text"]
    lines = _wrap(font, text, box[2] * (0.6 if b["type"] == "narration" else 0.42)) or [""]
    tw = max(font.getlength(l) for l in lines)
    th = len(lines) * lh
    lw = max(2, round(3 * scale))
    x0, y0, bw_, bh_ = box
    if b["type"] == "narration":
        w, hh = tw + pad * 1.6, th + pad * 1.1
        x = x0 + 14 * scale if side == "left" else x0 + bw_ - w - 14 * scale
        d.rectangle((x, top, x + w, top + hh), fill=(255, 251, 232, 255), outline=INK, width=lw)
        cx, cy = x + w / 2, top + hh / 2
    else:
        rx, ry = tw / 2 + pad * 1.1, th / 2 + pad * 0.85
        hh = ry * 2
        cx = x0 + rx + 18 * scale if side == "left" else x0 + bw_ - rx - 18 * scale
        cy = top + ry
        # tail toward the panel centre (thought: trailing circles)
        tx = x0 + bw_ / 2 + (-bw_ * 0.08 if side == "left" else bw_ * 0.08)
        ty = min(y0 + bh_ * 0.62, cy + ry + 90 * scale)
        if b["type"] == "thought":
            for k, r in ((0.45, 12), (0.75, 8)):
                ex, ey = cx + (tx - cx) * k, cy + ry + (ty - cy - ry) * k
                d.ellipse((ex - r * scale, ey - r * scale * 0.8, ex + r * scale, ey + r * scale * 0.8), fill=PAPER, outline=INK, width=lw)
        else:
            tb = rx * 0.22
            d.polygon([(cx - tb, cy + ry * 0.7), (tx, ty), (cx + tb, cy + ry * 0.7)], fill=PAPER, outline=INK, width=lw)
        if b["type"] == "shout":  # spiky burst
            n = 18
            pts = [(cx + math.cos(i / (n * 2) * 2 * math.pi) * rx * (1.18 if i % 2 else 0.94),
                    cy + math.sin(i / (n * 2) * 2 * math.pi) * ry * (1.18 if i % 2 else 0.94)) for i in range(n * 2)]
            d.polygon(pts, fill=PAPER, outline=INK, width=lw)
        elif b["type"] == "thought":  # cloud: scalloped edge
            for i in range(12):
                a = i / 12 * 2 * math.pi
                ex, ey = cx + math.cos(a) * rx * 0.92, cy + math.sin(a) * ry * 0.92
                d.ellipse((ex - rx * 0.26, ey - ry * 0.3, ex + rx * 0.26, ey + ry * 0.3), fill=PAPER, outline=INK, width=lw)
            d.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=PAPER)
            for i in range(12):  # inner fill hides the inner halves of the scallops
                a = i / 12 * 2 * math.pi
                ex, ey = cx + math.cos(a) * rx * 0.92, cy + math.sin(a) * ry * 0.92
                d.ellipse((ex - rx * 0.26 + lw, ey - ry * 0.3 + lw, ex + rx * 0.26 - lw, ey + ry * 0.3 - lw), fill=PAPER)
        else:
            d.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=PAPER, outline=None if b["type"] == "whisper" else INK, width=lw)
            if b["type"] == "whisper":  # dashed outline
                pts = _ellipse_pts(cx, cy, rx, ry, 72)
                for i in range(0, 72, 2):
                    d.line([pts[i], pts[(i + 1) % 72]], fill=INK, width=lw)
            # cover the tail's base so the outline reads as one shape
            d.ellipse((cx - rx + lw, cy - ry + lw, cx + rx - lw, cy + ry - lw), fill=PAPER)
    for i, l in enumerate(lines):
        d.text((cx, cy - th / 2 + lh * (i + 0.5)), l, font=font, fill=INK, anchor="mm")
    return hh


def _draw_sfx(page: Image.Image, text: str, box, i: int, L: dict) -> None:
    x0, y0, bw_, bh_ = box
    fs = round(min(bw_, bh_) * 0.13)
    font = _font(L["sfxFont"]["file"], fs)
    t = text.upper()
    sw = max(4, round(fs * 0.16))
    w, h = int(font.getlength(t) + sw * 4 + 20), int(fs * 1.6 + sw * 4)
    layer = Image.new("RGBA", (w, h))
    d = ImageDraw.Draw(layer)
    d.text((w / 2, h / 2), t, font=font, fill=PAPER, anchor="mm", stroke_width=sw, stroke_fill=PAPER)
    d.text((w / 2, h / 2), t, font=font, fill=INK if L["bw"] else (221, 34, 34, 255), anchor="mm",
           stroke_width=max(1, round(fs * 0.03)), stroke_fill=INK)
    layer = layer.rotate(-math.degrees((-1 if i % 2 else 1) * 0.16), resample=Image.BICUBIC, expand=True)
    cx, cy = x0 + bw_ * (0.28 if i % 2 else 0.7), y0 + bh_ * (0.78 - (i % 3) * 0.1)
    page.alpha_composite(layer, (round(cx - layer.width / 2), round(cy - layer.height / 2)))


def draw_page(images: list, script: dict | None, style: str = "", opts: dict | None = None) -> Image.Image:
    """images: one PIL image (or None) per panel slot, in reading order. opts: layout, page, dir, font, sfxFont, bw, gutter, lettering"""
    o = {"layout": "auto", "page": "B5 manga (1600×2263)", "dir": "auto", "font": "auto", "sfxFont": "auto", "bw": "auto", "gutter": 24, "lettering": True, **(opts or {})}
    n = len(script["panels"]) if script else min(4, max(1, len([x for x in images if x is not None])))
    rects = layout_for(n, o["layout"])
    W, H = PAGES.get(o["page"]) or PAGES["B5 manga (1600×2263)"]
    L = effective(o, style)
    margin, gut, scale = round(W * 0.05), int(o["gutter"]), W / 1600
    page = Image.new("RGBA", (W, H), PAPER)
    iw, ih = W - margin * 2, H - margin * 2
    for i, (fx, fy, fw, fh) in enumerate(rects):
        x0 = 1 - fx - fw if L["dir"] == "rtl" else fx
        box = (margin + x0 * iw + gut / 2, margin + fy * ih + gut / 2, fw * iw - gut, fh * ih - gut)
        bx, by, bw_, bh_ = box
        panel = Image.new("RGBA", (max(1, round(bw_)), max(1, round(bh_))), (238, 238, 238, 255))
        im = images[i] if i < len(images) else None
        if im is not None:
            im = im.convert("RGB")
            k = max(bw_ / im.width, bh_ / im.height)
            dw, dh = max(1, round(im.width * k)), max(1, round(im.height * k))
            im = im.resize((dw, dh), Image.LANCZOS)
            if L["bw"]:
                im = ImageEnhance.Contrast(ImageOps.grayscale(im)).enhance(1.08).convert("RGB")
            # cover-fit, biased to the top so faces stay in frame
            panel.paste(im, (round((bw_ - dw) / 2), round(min(0, (bh_ - dh) * 0.25))))
        else:
            d = ImageDraw.Draw(panel)
            d.text((panel.width / 2, panel.height / 2), f"Panel {i + 1}: render it" if script else f"Panel {i + 1}",
                   font=_font(L["font"]["file"], round(40 * scale)), fill=(153, 153, 153, 255), anchor="mm")
        p = script["panels"][i] if script and i < len(script["panels"]) else None
        if p and o["lettering"]:
            d = ImageDraw.Draw(panel)
            local = (0, 0, bw_, bh_)
            top = 16 * scale
            first = "right" if L["dir"] == "rtl" else "left"
            second = "right" if first == "left" else "left"
            for k, b in enumerate(p.get("bubbles") or []):
                top += _draw_bubble(d, b, local, second if k % 2 else first, top, L, scale) + 14 * scale
            for k, s in enumerate((p.get("sfx") or [])[:2]):
                _draw_sfx(panel, s, local, k, L)
        page.alpha_composite(panel, (round(bx), round(by)))
        ImageDraw.Draw(page).rectangle((bx, by, bx + bw_, by + bh_), outline=INK, width=max(3, round(5 * scale)))
    if script and script.get("title"):
        d = ImageDraw.Draw(page)
        x = margin if L["dir"] == "rtl" else W - margin
        d.text((x, H - margin * 0.35), script["title"], font=_font(L["font"]["file"], round(22 * scale)), fill=(85, 85, 85, 255),
               anchor="ls" if L["dir"] == "rtl" else "rs")
    return page.convert("RGB")


def page_png(page: Image.Image) -> bytes:
    buf = io.BytesIO()
    page.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def page_cbz(png: bytes, title: str = "Heroloom page", rtl: bool = False) -> bytes:
    """a one-page comic book archive (stored, with ComicInfo.xml) for comic readers"""
    info = (f'<?xml version="1.0"?>\n<ComicInfo><Title>{re.sub(r"[<&]", "", title or "Heroloom page")}</Title>'
            f'<Manga>{"YesAndRightToLeft" if rtl else "No"}</Manga><PageCount>1</PageCount></ComicInfo>\n')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        z.writestr("001.png", png)
        z.writestr("ComicInfo.xml", info)
    return buf.getvalue()
