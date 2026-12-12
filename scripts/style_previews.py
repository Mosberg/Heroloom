# Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
"""Renders a preview image for every art style with ComfyUI (Z-Image Turbo) into content/styles/previews/<id>.webp.

    python scripts/style_previews.py                 render the styles that have no preview yet
    python scripts/style_previews.py --force         render all of them again
    python scripts/style_previews.py --only a,b      just these style ids
    python scripts/style_previews.py --character court-mage --seed 7

Every preview shows the same character (an example from content/character-presets), the same seed and no
background, so the styles can be compared. The build (npm run build:content) picks the files up as each style's
`image`. Needs ComfyUI with the Z-Image Turbo models (the zimage-fast preset) and Pillow.
"""
from __future__ import annotations

import argparse
import io
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from PIL import Image  # noqa: E402

from heroloom import vocab as V  # noqa: E402
from heroloom.studio import Studio  # noqa: E402

OUT = ROOT / "content" / "styles" / "previews"
THUMB = (300, 400)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--force", action="store_true", help="re-render styles that already have a preview")
    ap.add_argument("--only", default="", help="comma-separated style ids")
    ap.add_argument("--character", default="hedge-knight", help="character preset id (content/character-presets)")
    ap.add_argument("--seed", type=int, default=1234)
    ap.add_argument("--size", default="576x768", help="render size (3:4 keeps the thumbnail uncropped)")
    a = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    except (AttributeError, ValueError):
        pass

    st = Studio(home=Path(tempfile.mkdtemp(prefix="heroloom-previews-")))
    st.comfy_connect()
    print("ComfyUI:", st.comfy["status"])
    if not st.comfy["status"].startswith("✓"):
        return 1
    st.apply_comfy_preset("c:zimage-fast")
    if a.character not in V.CHARACTER_PRESETS:
        print(f"unknown character preset {a.character!r}: {', '.join(V.CHARACTER_PRESETS)}")
        return 1
    st.load_example(a.character)
    w, h = map(int, a.size.split("x"))

    def base(s):
        s["scene"].update(background="custom", bgCustom="", styleMods={}, framing="cowboy")
        s["prompt"].update(seed=a.seed, width=w, height=h, model="zimage")
    st.update(base, history=False)

    ids = [x for x in a.only.split(",") if x] or list(V.ART_STYLES)
    OUT.mkdir(parents=True, exist_ok=True)
    todo = [i for i in ids if i in V.ART_STYLES and (a.force or not (OUT / f"{i}.webp").exists())]
    print(f"{len(todo)} of {len(ids)} styles to render at {w}×{h}, seed {a.seed}")
    t0, failed = time.time(), []
    for n, sid in enumerate(todo, 1):
        st.update(lambda s, sid=sid: s["scene"].update(style=sid), history=False)
        before = len(st.images())
        t = time.time()
        st.generate(wait=True)
        if len(st.images()) <= before:
            failed.append(sid)
            print(f"  ✗ {sid}: {(st.comfy['progress'] or {}).get('label', 'no image')}")
            continue
        im = Image.open(io.BytesIO(st.images()[0]["data"])).convert("RGB")
        im.thumbnail((THUMB[0] * 2, THUMB[1] * 2))
        im = im.resize(THUMB, Image.LANCZOS) if im.size != THUMB else im
        im.save(OUT / f"{sid}.webp", "WEBP", quality=80, method=6)
        st.comfy["renders"].clear()
        print(f"  ✓ {n}/{len(todo)} {sid} ({time.time() - t:.1f}s)")
    print(f"done in {(time.time() - t0) / 60:.1f} min" + (f"; failed: {', '.join(failed)}" if failed else ""))
    print("now run npm run build:content so the styles pick up their previews")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
