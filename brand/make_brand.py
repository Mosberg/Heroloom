# Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
"""Heroloom brand assets.

Regenerates every logo, icon and banner in brand/ (and the root favicon.ico) from the pixel grid below and
brand/banner-art.jpg (a Z-Image Turbo render made with workflows/z_image_turbo_hires.json, seed 22).
The homepage screenshots in brand/screens/ are captures of the app, not generated here.

    npm run brand   (or: python brand/make_brand.py; needs Pillow, uses Georgia / Segoe UI on Windows, else DejaVu)
"""
import os
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

# 20x20 pixel helm woven from amber & teal threads. K outline, S/s steel, W highlight, A/a amber, T/t teal.
GRID = """
.........aa.........
........aAAa........
.......aAWAa........
......KKaAaKK.......
....KKSSSaSSSKK.....
...KSSWWSSSSSssK....
..KSSWSSSSSSSSssK...
..KSWSSSSSSSSSSsK...
..KSSSSSSSSSSSSsK...
..KKKKKKKKKKKKKKK...
..KTTTTWTTTTTTTtK...
..KKKKKKKKKKKKKKK...
..KSSSKSSSKSSSssK...
..KSSSKSSSKSSSssK...
...KSSSSSSSSSSsK....
....KKSSSSSSsKK.....
AAa...KKKKKKK...aAAA
aTTAAaTTAAaTTAAaTTAa
TAAaTTAAaTTAAaTTAAaT
....................
"""
PAL = {"K": "#16120e", "S": "#c9ced8", "s": "#7e8698", "W": "#fff6e2", "A": "#f0b35a", "a": "#c48434", "T": "#5cc8b8", "t": "#348c80"}
BG, ACCENT, TEAL, TEXT, MUTED = "#121419", "#f0b35a", "#5cc8b8", "#e8e6e1", "#9aa0ab"
ROWS = GRID.strip("\n").split("\n")
N = len(ROWS)


def rgba(hexc, a=255):
    h = hexc.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) + (a,)


def sprite(scale=1):
    im = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    for y, r in enumerate(ROWS):
        for x, c in enumerate(r.ljust(N, ".")):
            if c in PAL:
                im.putpixel((x, y), rgba(PAL[c]))
    return im.resize((N * scale, N * scale), Image.NEAREST) if scale != 1 else im


def tile(size, scale=None, radius=0.22, border=True):
    """dark rounded tile with the sprite centred (crisp integer scaling)"""
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    r = int(size * radius)
    d.rounded_rectangle([0, 0, size - 1, size - 1], r, fill=rgba(BG))
    if border and size >= 48:
        w = max(1, size // 64)
        d.rounded_rectangle([w // 2, w // 2, size - 1 - w // 2, size - 1 - w // 2], r, outline=rgba(ACCENT, 110), width=w)
    if scale is None:
        scale = max(1, int(size * 0.86) // N)
    if scale >= 1 and N * scale <= size:
        sp = sprite(scale)
    else:  # tiny sizes: smooth downscale
        sp = sprite(4).resize((int(size * 0.9), int(size * 0.9)), Image.LANCZOS)
    im.alpha_composite(sp, ((size - sp.width) // 2, (size - sp.height) // 2))
    return im


def svg(with_tile):
    rects = []
    for y, r in enumerate(ROWS):
        x = 0
        r = r.ljust(N, ".")
        while x < N:
            c = r[x]
            if c not in PAL:
                x += 1
                continue
            run = 1
            while x + run < N and r[x + run] == c:
                run += 1
            rects.append(f'<rect x="{x}" y="{y}" width="{run}" height="1" fill="{PAL[c]}"/>')
            x += run
    pad = 2 if with_tile else 0
    size = N + pad * 2
    bg = f'<rect width="{size}" height="{size}" rx="{size * 0.22:.1f}" fill="{BG}"/><rect x="0.15" y="0.15" width="{size - 0.3:.2f}" height="{size - 0.3:.2f}" rx="{size * 0.22:.1f}" fill="none" stroke="{ACCENT}" stroke-opacity=".45" stroke-width=".3"/>' if with_tile else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" shape-rendering="crispEdges">'
            f'<title>Heroloom</title>{bg}<g transform="translate({pad} {pad})">{"".join(rects)}</g></svg>\n')


def font(names, size):
    for n in names:
        for p in (n, os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts", n)):
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                pass
    return ImageFont.load_default(size)


def banner(w, h, title_size, out, art_focus_x=0.62, anchor="middle", extra=None):
    art = Image.open(os.path.join(HERE, "banner-art.jpg")).convert("RGBA")
    s = max(w / art.width, h / art.height)
    art = art.resize((int(art.width * s + 0.5), int(art.height * s + 0.5)), Image.LANCZOS)
    x0 = int(min(max(0, art.width * art_focus_x - w * 0.62), art.width - w))
    y0 = int(min(max(0, art.height - h - art.height * 0.02), art.height - h))
    im = art.crop((x0, y0, x0 + w, y0 + h))
    # darken the left for legibility
    grad = Image.new("L", (w, 1))
    for x in range(w):
        grad.putpixel((x, 0), int(max(0, 210 * (1 - x / (w * 0.62)))))
    shade = Image.new("RGBA", (w, h), rgba(BG))
    shade.putalpha(grad.resize((w, h)))
    im.alpha_composite(shade)
    d = ImageDraw.Draw(im)
    logo_px = max(3, round(title_size * 1.25 / N))
    lg = sprite(logo_px)
    m = int(h * 0.12)
    ty = (h - (lg.height)) // 2 if anchor == "middle" else int(h * 0.11)
    glow = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([m - 20, ty - 20, m + lg.width + 20, ty + lg.height + 20], fill=rgba(ACCENT, 70))
    im.alpha_composite(glow.filter(ImageFilter.GaussianBlur(28)))
    im.alpha_composite(lg, (m, ty))
    tx = m + lg.width + int(title_size * 0.45)
    ft = font(["georgiab.ttf", "DejaVuSerif-Bold.ttf"], title_size)
    fs = font(["segoeui.ttf", "DejaVuSans.ttf"], int(title_size * 0.30))
    fb = font(["segoeuib.ttf", "seguisb.ttf", "DejaVuSans-Bold.ttf"], int(title_size * 0.24))
    top = ty + int(lg.height * 0.02)
    d.text((tx + 3, top + 3), "Heroloom", font=ft, fill=rgba("#000000", 150))
    d.text((tx, top), "Hero", font=ft, fill=rgba(TEXT))
    d.text((tx + d.textlength("Hero", font=ft), top), "loom", font=ft, fill=rgba(ACCENT))
    y = top + int(title_size * 1.12)
    d.text((tx, y), "Weave sprite heroes into words, prompts & art.", font=fs, fill=rgba(TEXT, 235))
    y += int(title_size * 0.46)
    d.text((tx, y), "LPC sprites  ·  SD prompts  ·  LM Studio  ·  ComfyUI  ·  Comics", font=fb, fill=rgba(TEAL),
           stroke_width=3, stroke_fill=rgba(BG, 220))
    if extra:
        y += int(title_size * 0.40)
        d.text((tx, y), extra, font=fb, fill=rgba(TEXT, 210), stroke_width=3, stroke_fill=rgba(BG, 220))
    by = h - int(h * 0.08) - fb.size
    d.text((m, by), "by Mosberg  ·  github.com/Mosberg", font=fb, fill=rgba(MUTED))
    im.convert("RGB").save(os.path.join(HERE, out), optimize=True)


def main():
    with open(os.path.join(HERE, "logo.svg"), "w", encoding="utf-8") as f:
        f.write(svg(False))
    with open(os.path.join(HERE, "favicon.svg"), "w", encoding="utf-8") as f:
        f.write(svg(True))
    sprite(24).save(os.path.join(HERE, "logo-480.png"), optimize=True)
    for size in (192, 512):
        tile(size).save(os.path.join(HERE, f"icon-{size}.png"), optimize=True)
    tile(180, radius=0).save(os.path.join(HERE, "apple-touch-icon.png"), optimize=True)
    tile(32, scale=1).save(os.path.join(HERE, "favicon-32.png"), optimize=True)
    icons = [tile(16), tile(32, scale=1), tile(48, scale=2)]
    icons[2].save(os.path.join(ROOT, "favicon.ico"), sizes=[(16, 16), (32, 32), (48, 48)], append_images=icons[:2])
    banner(1280, 400, 92, "banner.png")
    banner(1280, 640, 104, "social-preview.png", art_focus_x=0.7, anchor="top",
           extra="Speech  ·  character LoRAs  ·  JS & Python studios")
    print("brand assets written to", HERE)


if __name__ == "__main__":
    main()
