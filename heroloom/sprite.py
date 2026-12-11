# Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
"""Composites the selected LPC layers into a recoloured sprite frame with Pillow. Python port of app/preview.js.

Only the one 64×64 frame each layer needs is cut out and recoloured, so a frame renders in a few milliseconds.
"""
from __future__ import annotations

import io
import json
import re
from functools import lru_cache
from pathlib import Path

from PIL import Image

from .model import availability, channel_default_key, channel_source_colors, item_channel_keys, key_colors, provided_tags, selected_items

ROOT = Path(__file__).resolve().parent.parent


@lru_cache(maxsize=512)
def _sheet(url: str):
    """assets/ first; sheets the LPC art lacks may exist in generated/ (scripts/derive_sprites.py). → (Image, derived)"""
    for p, derived in ((ROOT / url, False), (ROOT / re.sub(r"^assets/", "generated/", url), True)):
        if p.exists():
            try:
                im = Image.open(p)
                im.load()
                return im.convert("RGBA"), derived
            except OSError:
                return None
        if not url.startswith("assets/spritesheets/"):
            break
    return None


def _hex_rgb(h: str):
    n = int(str(h).replace("#", ""), 16)
    return (n >> 16) & 255, (n >> 8) & 255, n & 255


def _recolor(frame: Image.Image, mappings: list) -> Image.Image:
    pairs = []
    for m in mappings:
        for s, t in zip(m["source"], m["target"]):
            pairs.append((_hex_rgb(s), _hex_rgb(t)))
    if not pairs:
        return frame
    px = list(frame.getdata())
    cache: dict = {}
    out = []
    for p in px:
        if not p[3]:
            out.append(p)
            continue
        rgb = p[:3]
        hit = cache.get(rgb)
        if hit is None:
            hit = rgb
            for s, t in pairs:
                if abs(rgb[0] - s[0]) <= 1 and abs(rgb[1] - s[1]) <= 1 and abs(rgb[2] - s[2]) <= 1:
                    hit = t
                    break
            cache[rgb] = hit
        out.append((*hit, p[3]))
    im = Image.new("RGBA", frame.size)
    im.putdata(out)
    return im


def _resolve_path(ix, state: dict, item: dict, path: str) -> str:
    if "${" not in path:
        return path

    def rep(m):
        sel = state["slots"].get(m.group(1)) or {}
        it = sel.get("id") and ix.by_id.get(sel["id"])
        key = it["name"].replace(" ", "_") if it else ""
        v = ((item.get("replaceInPath") or {}).get(m.group(1)) or {}).get(key)
        return v if v is not None else "__missing__"
    return re.sub(r"\$\{(.*?)\}", rep, path)


def layer_plan(ix, state: dict, anim: str) -> list:
    """the drawable layer list for the current state + animation"""
    cat = ix.cat
    A = cat["animations"].get(anim) or {}
    folder = A.get("folder") or anim
    tags = provided_tags(ix, state)
    plan = []
    for s in selected_items(ix, state):
        slot, sel, item = s["slot"], s["sel"], s["item"]
        if not availability(ix, state, item, tags)["ok"] or anim not in item["animations"]:
            continue
        mappings = []
        for k in item_channel_keys(ix, state, item) if item["recolors"] else []:
            ch, key = k["ch"], k["key"]
            if not key or key == channel_default_key(cat, ch):
                continue
            target, source = key_colors(cat, key), channel_source_colors(cat, ch)
            if target and source:
                mappings.append({"source": source, "target": target})
        for L in item["layers"]:
            if L.get("custom_animation") or L.get("is_mask"):
                continue
            raw = L["paths"].get(state["bodyType"])
            if not raw:
                continue
            path = _resolve_path(ix, state, item, raw)
            if "__missing__" in path:
                continue
            if item["recolors"] or not item["variants"]:
                file = f"{folder}.png"
            else:
                file = f"{folder}/{(sel.get('variant') or item['variants'][0]).replace(' ', '_')}.png"
            plan.append({"z": L["zPos"], "url": f"assets/spritesheets/{path}{file}", "mappings": mappings, "slot": slot, "name": item["name"]})
    plan.sort(key=lambda p: p["z"])  # stable, like Array.prototype.sort
    return plan


def render_frame(ix, state: dict, anim: str | None = None, dir_: str | None = None, frame: int = 0) -> tuple[Image.Image, dict]:
    """one 64×64 RGBA frame → (image, {layers, missing, derived, frames})"""
    cat = ix.cat
    anim = anim or state["scene"]["animation"]
    dir_ = dir_ or state["scene"]["direction"]
    A = cat["animations"].get(anim) or cat["animations"]["idle"]
    F = cat["frameSize"]
    plan = layer_plan(ix, state, anim)
    row = cat["directions"].index(dir_) if A["num"] == 4 and dir_ in cat["directions"] else 0
    col = A["cycle"][frame % len(A["cycle"])]
    out = Image.new("RGBA", (F, F))
    missing = derived = 0
    for p in plan:
        got = _sheet(p["url"])
        if not got:
            missing += 1
            continue
        sheet, was_derived = got
        derived += was_derived
        fr = sheet.crop((col * F, row * F, col * F + F, row * F + F))
        if p["mappings"]:
            fr = _recolor(fr, p["mappings"])
        out.alpha_composite(fr)
    return out, {"layers": len(plan), "missing": missing, "derived": derived, "frames": len(A["cycle"])}


def sprite_png(ix, state: dict, size: int = 256, bg: str | None = None, frame: int = 0, anim: str | None = None, dir_: str | None = None) -> bytes:
    """the frame scaled up with nearest-neighbour (pixel art), optionally on a solid background"""
    im, _ = render_frame(ix, state, anim, dir_, frame)
    im = im.resize((size, size), Image.NEAREST)
    if bg:
        base = Image.new("RGBA", im.size, bg)
        base.alpha_composite(im)
        im = base
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def sprite_gif(ix, state: dict, size: int = 256, anim: str | None = None, dir_: str | None = None, ms: int = 140) -> bytes:
    """the whole animation cycle as a looping GIF (transparent background)"""
    cat = ix.cat
    anim = anim or state["scene"]["animation"]
    n = len((cat["animations"].get(anim) or cat["animations"]["idle"])["cycle"])
    frames = []
    for i in range(n):
        im, _ = render_frame(ix, state, anim, dir_, i)
        frames.append(im.resize((size, size), Image.NEAREST))
    buf = io.BytesIO()
    pal = [f.convert("RGBA") for f in frames]
    pal[0].save(buf, "GIF", save_all=True, append_images=pal[1:], duration=ms, loop=0, disposal=2, transparency=0)
    return buf.getvalue()


def init_image(ix, state: dict) -> bytes:
    """img2img init picture: the sprite centred on the init background at the prompt size (like the JS initImageBlob)"""
    K, W, H = state["comfy"], int(state["prompt"]["width"]), int(state["prompt"]["height"])
    big = Image.new("RGBA", (W, H), K.get("initBg") or "#808080")
    sz = max(64, int(min(W, H) * float(K.get("initScale") or 0.85) // 64) * 64)
    im, _ = render_frame(ix, state)
    im = im.resize((sz, sz), Image.NEAREST)
    big.alpha_composite(im, (round((W - sz) / 2), round((H - sz) / 2)))
    buf = io.BytesIO()
    big.convert("RGB").save(buf, "PNG")
    return buf.getvalue()


def plan_key(ix, state: dict) -> str:
    """a cache key for the current look (changes when any drawn layer or colour changes)"""
    return json.dumps([layer_plan(ix, state, state["scene"]["animation"]), state["bodyType"], state["scene"]["direction"]], sort_keys=True)
