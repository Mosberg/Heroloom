# Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
"""Command line: python -m heroloom <command>

  serve [--host H] [--port P] [--open]     the Python studio at http://127.0.0.1:5174
  build                                    data/catalog.json + data/content.json (+ schemas) from assets/, content/, workflows/
  random [--theme T] [--seed N] [--json]   roll a random character → summary, description and prompts
  describe <character.json> [--json]       the same for a saved character (Heroloom JSON export or state)
  sprite <out.png|out.gif> [<character.json>] [--size N]   the sprite preview as a PNG frame or an animated GIF
  tasks                                    list the LM Studio tasks
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path


def _state(args, ix):
    from . import model as M
    st = M.default_state(ix)
    if getattr(args, "file", None):
        from .studio import _merge
        j = json.loads(Path(args.file).read_text("utf-8-sig"))
        st = _merge(st, j.get("state") if isinstance(j.get("state"), dict) else j)
    return st


def _print(ix, st, as_json: bool) -> None:
    from . import generator as G
    d = G.describe(ix, st)
    p = G.build_prompts(ix, st, d)
    if as_json:
        print(json.dumps(G.character_json(ix, st, d, p), indent=2, ensure_ascii=False))
        return
    print(d["summary"], "\n")
    print(d["prose"], "\n")
    print("Positive:", p["positive"], "\n")
    print("Negative:", p["negative"])


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    ap = argparse.ArgumentParser(prog="python -m heroloom", description="Heroloom: weave LPC sprite heroes into words, prompts and art (Python studio).")
    sub = ap.add_subparsers(dest="cmd")
    s = sub.add_parser("serve", help="run the Python studio web UI")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=5174)
    s.add_argument("--open", action="store_true", help="open it in the browser")
    sub.add_parser("build", help="rebuild data/catalog.json and data/content.json")
    r = sub.add_parser("random", help="roll a random character")
    r.add_argument("--theme", default="any")
    r.add_argument("--seed", type=int)
    r.add_argument("--json", action="store_true")
    d = sub.add_parser("describe", help="describe a saved character JSON")
    d.add_argument("file")
    d.add_argument("--json", action="store_true")
    sp = sub.add_parser("sprite", help="render the sprite preview")
    sp.add_argument("out")
    sp.add_argument("file", nargs="?")
    sp.add_argument("--size", type=int, default=256)
    sub.add_parser("tasks", help="list the LM Studio tasks")
    args = ap.parse_args(argv)

    if args.cmd in (None, "serve"):
        from .web import serve
        serve(getattr(args, "host", "127.0.0.1"), getattr(args, "port", 5174), getattr(args, "open", False))
        return 0
    if args.cmd == "build":
        from .build import build_catalog, build_content
        build_catalog()
        build_content()
        return 0
    from .data import load_all
    _, _, ix = load_all()
    if args.cmd == "random":
        from . import model as M
        st = M.default_state(ix)
        st["random"]["theme"] = args.theme
        M.randomize(ix, st, rng=random.Random(args.seed) if args.seed is not None else None)
        _print(ix, st, args.json)
    elif args.cmd == "describe":
        _print(ix, _state(args, ix), args.json)
    elif args.cmd == "sprite":
        from . import sprite
        st = _state(args, ix)
        out = Path(args.out)
        out.write_bytes(sprite.sprite_gif(ix, st, args.size) if out.suffix.lower() == ".gif" else sprite.sprite_png(ix, st, args.size))
        print(f"wrote {out}")
    elif args.cmd == "tasks":
        from .llm_tasks import task_list
        for t in task_list():
            print(f"{t['id']:<22} {t['label']}" + (f"  ({t['apply']})" if t.get("apply") else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
