# Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
"""End-to-end test of the Python studio over HTTP (python tests/web_test.py [--live]).

Starts the server in-process on a free port with a throwaway state folder, then drives it like the page does:
every editor tab × output tab, field edits through /set, actions through /act, undo / redo, presets, batch,
downloads, the sprite GIF / PNG and the comic page. --live also talks to LM Studio, ComfyUI and Voicebox:
a description task, a real render (the first Z-Image or checkpoint preset that is installed) and one spoken line."""
from __future__ import annotations

import io
import json
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import zipfile
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from heroloom import web  # noqa: E402
from heroloom.studio import Studio  # noqa: E402

LIVE = "--live" in sys.argv
fails = 0


def ok(cond, msg):
    global fails
    print(("  ✓ " if cond else "  ✕ ") + msg)
    if not cond:
        fails += 1


def get(path, raw=False):
    with urllib.request.urlopen(BASE + path, timeout=120) as r:
        data = r.read()
        return (data, r.headers.get("Content-Type"), r.headers.get("Content-Disposition")) if raw else data.decode("utf-8")


def post(path, **fields):
    body = urllib.parse.urlencode(fields).encode()
    req = urllib.request.Request(BASE + path, data=body, method="POST", headers={"X-Heroloom": "fetch"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.status


def wait(cond, secs=600, step=1.0):
    t = time.time()
    while time.time() - t < secs:
        if cond():
            return True
        time.sleep(step)
    return False


try:
    sys.stdout.reconfigure(encoding="utf-8")
except (AttributeError, ValueError):
    pass
home = Path(tempfile.mkdtemp(prefix="heroloom-web-"))
web.STUDIO = st = Studio(home=home)
httpd = ThreadingHTTPServer(("127.0.0.1", 0), web.Handler)
BASE = f"http://127.0.0.1:{httpd.server_address[1]}"
threading.Thread(target=httpd.serve_forever, daemon=True).start()

print("pages")
for e, _ in web.EDITOR_TABS:
    h = get(f"/?e={e}")
    ok(f'id="pane-{e}"' in h and "Hero<span" in h, f"editor tab {e}")
for o, _ in web.OUT_TABS:
    h = get(f"/?o={o}")
    ok('id="out-body"' in h, f"output tab {o}")
for f in ("/app/styles.css", "/brand/logo.svg", "/app/fonts/Bangers-Regular.ttf"):
    ok(len(get(f, raw=True)[0]) > 100, f"static {f}")

print("editing")
post("/set", **{"identity.name": "Seraldous"})
ok(st.state["identity"]["name"] == "Seraldous" and "Seraldous" in get("/?o=card"), "name → state and card")
post("/set", **{"@bodyType": "female"})
ok(st.state["bodyType"] == "female", "body type")
post("/set", **{"scene.style": "cinematic-still"})
ok('name="@stylemod:cinematic-genre"' in get("/?e=scene"), "style with modifiers shows its selects")
post("/set", **{"@stylemod:cinematic-genre": "film-noir"})
ok(st.state["scene"]["styleMods"].get("cinematic-genre") == "film-noir" and "film noir" in st.out["prompts"]["positive"], "style modifier → state and prompt")
post("/set", **{"@stylemod:cinematic-genre": ""})
ok("cinematic-genre" not in st.state["scene"]["styleMods"], "style modifier cleared")
post("/set", **{"scene.style": next(iter(web.V.ART_STYLES))})
ok("@stylemod:" not in get("/?e=scene"), "style without modifiers shows none")
h = get("/?e=scene")
ok(h.count("<optgroup") >= 8, "art styles sorted into sections")
with_img = [s for s in web.V.ART_STYLES.values() if s.get("image")]
if with_img:
    ok(h.count('class="style-card') == len(with_img) and 'class="style-preview"' in h, f"style gallery ({len(with_img)} previews)")
    ok(len(get("/" + with_img[0]["image"], raw=True)[0]) > 1000, "style preview served")
post("/set", **{"scene.style": next(iter(web.V.ART_STYLES))})
post("/set", **{"prompt.cfg": "6.5"})
ok(st.state["prompt"]["cfg"] == 6.5, "float field keeps its decimals")
post("/set", **{"prompt.steps": "28"})
ok(st.state["prompt"]["steps"] == 28 and isinstance(st.state["prompt"]["steps"], int), "int field")
post("/set", **{"prompt.quality": "0"})
ok(st.state["prompt"]["quality"] is False, "checkbox off")
post("/set", **{"@toggle:prompt.negPresets:sfw": "0"})
ok("sfw" not in st.state["prompt"]["negPresets"], "toggle list item off")
post("/set", **{"@toggle:prompt.negPresets:sfw": "1"})
ok("sfw" in st.state["prompt"]["negPresets"], "toggle list item on")
post("/set", **{"@model": "zimage"})
ok(st.state["prompt"]["model"] == "zimage" and st.out["prompts"].get("natural"), "model family → natural-language prompt")
post("/set", **{"@size": "1024x1024"})
ok((st.state["prompt"]["width"], st.state["prompt"]["height"]) == (1024, 1024), "size preset")
hat = next(i for i in st.ix.by_slot.get("hat", []) if web.M.availability(st.ix, st.state, i)["ok"])
post("/set", **{"@slot:hat": hat["id"]})
ok(st.state["slots"]["hat"]["id"] == hat["id"], f"equip {hat['name']} from the slot select")
if hat["variants"]:
    post("/set", **{"@variant:hat": hat["variants"][-1]})
    ok(st.state["slots"]["hat"]["variant"] == hat["variants"][-1], "variant")
post("/set", **{"@weight:hat": "1.3"})
ok(st.state["slots"]["hat"]["weight"] == 1.3, "item weight")
post("/set", **{"@color:hair": "hair.ulpc.blonde"})
ok(st.state["colors"]["hair"] == "hair.ulpc.blonde" and "blonde" in st.out["desc"]["prose"].lower(), "hair colour")
trait = next(iter(web.V.TRAITS), None)
if trait:
    o = next(iter(web.V.TRAITS[trait]["options"]))
    post("/set", **{f"@trait:{trait}": o})
    ok(st.state["traits"].get(trait) == o, "trait")
n = len(st.undo_stack)
post("/set", **{"identity.name": "Seraldous"})
ok(len(st.undo_stack) == n, "no-op edit adds no undo step")

print("actions")
before = json.dumps(st.state["slots"])
post("/act", act="random")
ok(json.dumps(st.state["slots"]) != before, "randomize")
post("/act", act="undo")
ok(json.dumps(st.state["slots"]) == before, "undo")
post("/act", act="redo")
ok(json.dumps(st.state["slots"]) != before, "redo")
post("/act", act="colors")
post("/act", act=f"lock:hair")
ok(st.state["locks"].get("hair") is True, "lock a slot")
post("/act", act="strip")
ok("hair" in st.state["slots"] and "hat" not in st.state["slots"], "strip keeps locked slots")
post("/act", act="preset-save", name="Test one")
ok("Test one" in st.presets() and "Test one" in get("/"), "save preset")
post("/act", act="reset")
post("/act", act="preset-load", name="Test one")
ok(st.state["locks"].get("hair") is True, "load preset")
ex = next(iter(web.V.CHARACTER_PRESETS), None)
if ex:
    post("/act", act="example", id=ex)
    want = ((web.V.CHARACTER_PRESETS[ex].get("state") or {}).get("identity") or {}).get("name")
    ok(not want or st.state["identity"]["name"] == want, f"example {ex}")
post("/set", **{"prompt.batch": "5"})
post("/act", act="batch")
ok(st.ui["batch"].count("Negative prompt:") == 5, "batch of 5")
item = next(i for i in st.cat["items"] if i["type_name"] == "cape")
post("/act", act="equip", id=item["id"])
ok(st.state["slots"].get("cape", {}).get("id") == item["id"], "equip from the asset browser")
post("/act", act="search", search="katana")
h = get("/?e=appearance")
ok("Katana" in h or "katana" in h.lower(), "appearance search")
post("/act", act="search", search="")

print("downloads")
for tab in ("desc", "pos", "neg", "params", "tags", "card", "json", "credits"):
    data, ctype, disp = get(f"/dl/out?tab={tab}", raw=True)
    ok(len(data) > 20 and "attachment" in (disp or ""), f"download {tab} ({len(data)} bytes)")
data, ctype, _ = get("/dl/state", raw=True)
ok(json.loads(data)["state"]["bodyType"], "character JSON")
data, ctype, _ = get("/sprite.gif?k=x", raw=True)
ok(ctype == "image/gif" and data[:3] == b"GIF", f"sprite GIF ({len(data)} bytes)")
data, ctype, _ = get("/sprite.png?size=512", raw=True)
ok(data[:4] == b"\x89PNG", "sprite PNG")
post("/set", **{"comfy.ckpt": "test.safetensors"})
wf, _, _ = get("/dl/workflow", raw=True)
ok(json.loads(wf)["1"]["inputs"].get("ckpt_name") == "test.safetensors", "built-in workflow export")
post("/set", **{"comfy.ckpt": ""})

print("comic")
st.script = {"id": "t1", "title": "Test Page", "summary": "", "panels": [
    {"shot": "wide", "angle": "eye", "desc": "A gate.", "action": "", "expression": "", "location": "", "sfx": ["THUD"],
     "bubbles": [{"type": "narration", "text": "Night fell.", "speaker": ""}, {"type": "speech", "text": "Open it!", "speaker": "Seraldous"}]},
    {"shot": "close", "angle": "low", "desc": "", "action": "", "expression": "", "location": "", "sfx": [],
     "bubbles": [{"type": "thought", "text": "Too quiet.", "speaker": "Seraldous"}]}]}
h = get("/?o=comic")
ok("/comic.png?k=" in h and "2 panels" in h, "comic tab")
data, ctype, _ = get("/comic.png?k=1", raw=True)
ok(data[:4] == b"\x89PNG", f"comic page PNG ({len(data) // 1024} KB)")
post("/set", **{"@comic:layout": "2", "@comic:dir": "ltr"})
ok(st.comic_opts["layout"] == "2", "comic layout")
data, _, _ = get("/dl/comic.cbz", raw=True)
ok("ComicInfo.xml" in zipfile.ZipFile(io.BytesIO(data)).namelist(), "comic CBZ")
h = get("/?o=ai")
ok("Use the LM Studio tab" in h, "AI tab")

if LIVE:
    print("live: LM Studio")
    post("/act", act="lm-connect")
    ok(st.lm["status"].startswith("✓"), st.lm["status"])
    post("/set", **{"lm.maxTokens": "700"})
    post("/act", act="task", task="describe")
    ok(wait(lambda: not st.lm["busy"], 300), "describe task finished")
    ok(not st.lm["ai"]["error"] and st.state["ai"]["description"], f"AI description: {st.state['ai']['description'][:80]}…")
    print("live: Voicebox")
    post("/act", act="vb-connect")
    ok(st.vb["status"].startswith("✓"), st.vb["status"])
    if st.state["voice"]["profile"]:
        post("/act", act="speak", text="The gates are open.")
        ok(wait(lambda: st.vb["status"].startswith(("✓", "✕")) and not st.vb["busy"], 300), st.vb["status"])
        ok(any(r["audio"] for r in st.comfy["renders"]), "spoken clip in the gallery")
    print("live: ComfyUI")
    post("/act", act="comfy-connect")
    ok(st.comfy["status"].startswith("✓"), st.comfy["status"][:90])
    key = next((p["key"] for p in st.preset_list() if p["key"].startswith("c:zimage")), None)
    if key:
        post("/act", act="comfy-preset", key=key)
    post("/set", **{"@size": "832x1216"})
    n = len(st.images())
    post("/act", act="generate")
    ok(wait(lambda: len(st.images()) > n or (st.comfy["progress"] or {}).get("label", "").startswith("✕"), 600), (st.comfy["progress"] or {}).get("label", ""))
    ok(len(st.images()) > n, "render collected")
    h = get("/?o=renders")
    ok("/media/" in h, "renders gallery")
    post("/act", act="panel-render", i="0")
    ok(wait(lambda: any(r.get("panel") == 0 for r in st.images()), 600), "comic panel 1 rendered")
    data, _, _ = get("/comic.png?k=2", raw=True)
    ok(data[:4] == b"\x89PNG", "comic page with a rendered panel")

httpd.shutdown()
print("web test " + ("passed" if not fails else f"FAILED ({fails})"))
sys.exit(1 if fails else 0)
