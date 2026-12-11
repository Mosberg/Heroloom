# Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
"""Parity test: the Python port must produce exactly what the JavaScript app produces.

    python tests/parity.py            (runs node scripts/parity-dump.mjs first; needs Node 18+)
"""
from __future__ import annotations

import difflib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from heroloom.data import load_all  # noqa: E402
from heroloom.generator import build_prompts, character_card, character_json, credits, credits_text, describe  # noqa: E402
from heroloom.llm_design import design_catalog_text, design_gaps, design_schema  # noqa: E402
from heroloom.llm_tasks import build_task_request, task_list, task_vars  # noqa: E402
from heroloom.story import panel_prompts, script_lines, train_variants  # noqa: E402
from heroloom.integrations import apply_overrides, build_workflow, fill_workflow  # noqa: E402
from heroloom.model import COMFY_DEFAULTS  # noqa: E402
from heroloom.build import js_dumps  # noqa: E402


def js_json(o) -> str:
    """JSON.stringify(o) with no spacing"""
    return json.dumps(o, ensure_ascii=False, separators=(",", ":"))


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    n = sys.argv[1] if len(sys.argv) > 1 else "300"
    dump = Path(tempfile.gettempdir()) / "heroloom-parity.json"
    subprocess.run(["node", str(ROOT / "scripts" / "parity-dump.mjs"), str(dump), n], check=True, cwd=ROOT)
    data = json.loads(dump.read_text(encoding="utf-8"))
    _, _, ix = load_all(build=False)
    fails: dict = {}

    def check(field, case_i, js, py):
        if js != py:
            fails.setdefault(field, []).append((case_i, js, py))

    tasks = [t for t in task_list() if t.get("schema") != "$design"]
    panel = {"shot": "close-up", "angle": "low angle", "expression": "furious", "action": "draws a sword", "desc": "rain, torchlight", "location": "a burning village"}
    for i, c in enumerate(data["cases"]):
        s = c["state"]
        try:
            d = describe(ix, s)
            p = build_prompts(ix, s, d)
        except Exception as e:  # noqa: BLE001
            check("exception", i, "", f"{type(e).__name__}: {e}")
            continue
        check("prose", i, c["prose"], d["prose"])
        check("summary", i, c["summary"], d["summary"])
        check("positive", i, c["positive"], p["positive"])
        check("negative", i, c["negative"], p["negative"])
        check("params", i, c["params"], p["params"])
        check("tokens", i, c["tokens"], p["tokens"])
        check("card", i, c["card"], character_card(ix, s, d, p))
        check("json", i, c["json"], js_json(character_json(ix, s, d, p)))
        check("credits", i, c["credits"], credits_text(credits(ix, s)))
        if "tasks" in c:
            vars_ = task_vars(ix, s, {"desc": d, "prompts": p}, "a test input", i % 2 == 0)
            for t in tasks:
                r = build_task_request(ix, t, vars_)
                j = c["tasks"][t["id"]]
                check(f"task:{t['id']}:user", i, j["user"], r["messages"][1]["content"])
                check(f"task:{t['id']}:system", i, j["system"], r["messages"][0]["content"])
                check(f"task:{t['id']}:schema", i, j["schema"], js_json(r["schema"]))
            pp = panel_prompts(ix, s, panel)
            check("panel", i, c["panel"], {"prose": pp["desc"]["prose"], "positive": pp["prompts"]["positive"], "negative": pp["prompts"]["negative"]})
            check("train", i, c["train"], [v["caption"] for v in train_variants(ix, s, 8, "hero_hl")])
            check("lines", i, c["lines"], script_lines(data["script"], s["identity"]["name"]))
    dz = data["design"]
    check("design:schema", -1, dz["schema"], js_json(design_schema(ix)))
    check("design:catalog", -1, dz["catalog"], design_catalog_text(ix))
    check("design:gaps", -1, dz["gaps"], design_gaps("a bearded dwarf with no shield and a horned helm, a cloak and an axe", {"core": {}, "extras": [], "features": ["wings"]}))

    # ComfyUI workflow building and filling
    P = {"positive": "a knight", "negative": "blurry", "seed": 42, "steps": 25, "cfg": 6.5, "width": 832, "height": 1216, "sampler": "euler", "scheduler": "normal"}
    configs = [
        ({}, {"family": "sd"}),
        ({"loader": "zimage", "unet": "z.safetensors", "clip": "q.safetensors", "vae": "ae.safetensors", "auraSampling": "x"}, {"family": "zimage"}),
        ({"loader": "unet", "unet": "f.gguf", "clip1": "l", "clip2": "t5", "vae": "ae"}, {"family": "flux"}),
        ({"ckpt": "a.safetensors", "vae": "v", "loras": [{"name": "x.safetensors", "model": 0.8, "clip": "1"}, {"name": "off", "enabled": False}], "clipSkip": 2,
          "hires": True, "faceDetail": True, "greyscale": True, "save": False}, {"family": "sd"}),
        ({"ckpt": "a", "mode": "img2img", "batch": 3, "denoise": 0.55}, {"family": "sd3", "initImage": "in.png"}),
    ]
    built = [build_workflow({**COMFY_DEFAULTS, **c}, {**P, **p}) for c, p in configs]
    apply_overrides(built[0], {"KSampler": {"steps": 9, "model": ["9", 0]}, "Positive": {"text": "over"}}, "builtin")
    for i, (js, py) in enumerate(zip(data["comfy"]["configs"], built)):
        check(f"comfy:build:{i}", -1, js, js_dumps(py))
    values = {"POSITIVE": "pos text", "NEGATIVE": "neg text", "SEED": 7, "STEPS": 9, "CFG": 1.5, "WIDTH": 512, "HEIGHT": 768, "SAMPLER": "euler",
              "SCHEDULER": "simple", "DENOISE": 0.6, "CHECKPOINT": "c.safetensors", "BATCH": 1, "PREFIX": "HL", "INIT_IMAGE": "init.png",
              "DESCRIPTION": "desc", "POSE_IMAGE": "pose.png", "REF_IMAGE": "ref.png", "END_IMAGE": "end.png"}
    for f, js in data["comfy"]["fills"].items():
        try:
            py = js_dumps(fill_workflow((ROOT / "workflows" / f).read_text(encoding="utf-8"), values, True))
        except ValueError as e:
            py = js_dumps({"error": str(e)})
        check(f"comfy:fill:{f}", -1, js, py)

    total = len(data["cases"])
    if not fails:
        print(f"parity: all {total} characters match the JS generator (prose, prompts, card, JSON, credits, tasks, panels, training captions)")
        return 0
    for field, lst in fails.items():
        print(f"✕ {field}: {len(lst)} mismatches (first: case {lst[0][0]})")
    for field, lst in list(fails.items())[:6]:
        i, js, py = lst[0]
        js_s, py_s = (x if isinstance(x, str) else json.dumps(x, ensure_ascii=False, indent=1) for x in (js, py))
        print(f"\n--- {field} · case {i}")
        for line in list(difflib.unified_diff(js_s.splitlines(), py_s.splitlines(), "js", "py", lineterm="", n=0))[:14]:
            print("   ", line[:300])
    return 1


if __name__ == "__main__":
    sys.exit(main())
