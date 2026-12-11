# Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
"""The Python studio: one character's state with undo / redo, its generated outputs, presets, and the LM Studio,
ComfyUI and Voicebox jobs behind the web UI (heroloom/web.py). Port of the orchestration in app/app.js and
app/integrations-ui.js. Long jobs run on worker threads and report into `self.lm`, `self.comfy` and `self.vb`;
the UI polls."""
from __future__ import annotations

import base64
import copy
import datetime
import io
import json
import os
import random
import re
import threading
import time
import uuid
import zipfile
from pathlib import Path

from PIL import Image

from . import comic, sprite
from . import generator as G
from . import integrations as I
from . import model as M
from . import story as S
from . import vocab as V
from .data import ROOT, load_all
from .llm_design import apply_design, design_gaps, design_repair_messages
from .llm_tasks import DEFAULT_SYSTEM, build_task_request, join_result, task_list, task_vars
from .wav import join_wavs

HOME = Path(os.environ.get("HEROLOOM_HOME") or Path.home() / ".heroloom")
IDENTITY_KEYS = ["name", "role", "personality", "marks", "backstory"]
FOLDER_LIST = {"checkpoints": "checkpoints", "unet": "unets", "diffusion_models": "unets", "clip": "singleClips", "text_encoders": "singleClips",
               "vae": "vaes", "loras": "loras", "upscale_models": "upscalers", "latent_upscale_models": "latentUpscalers",
               "background_removal": "bgRemoval", "controlnet": "controlnets", "model_patches": "modelPatches", "clip_vision": "clipVisions",
               "ipadapter": "ipadapters"}
CANON_IMAGES = {"POSE": "POSE_IMAGE", "CONTROL_IMAGE": "POSE_IMAGE", "FACE_IMAGE": "REF_IMAGE", "REFERENCE_IMAGE": "REF_IMAGE",
                "START_IMAGE": "REF_IMAGE", "LAST_IMAGE": "END_IMAGE", "END_FRAME": "END_IMAGE"}


def slug(s) -> str:
    return re.sub(r"^-|-$", "", re.sub(r"[^a-z0-9]+", "-", (s or "character").lower())) or "character"


def friendly(e) -> str:
    m = str(e)
    if re.search(r"cannot reach|refused|timed out|ECONNREFUSED", m):
        return f"{m}: is the server running at that URL?"
    return m


def tidy_strings(d):
    """Small models sometimes wrap a JSON string value in its own quotes: trim them off top-level strings."""
    if not isinstance(d, dict):
        return d
    for k, v in list(d.items()):
        if isinstance(v, str):
            t = v.strip()
            m = re.fullmatch(r'"([^"“”]*)"|“([^"“”]*)”', t)
            d[k] = (m.group(1) if m.group(1) is not None else m.group(2)).strip() if m else t
    return d


def data_url(data: bytes, max_side: int = 1024) -> str:
    """image bytes → JPEG data URL, longest side ≤ max_side (keeps vision requests small)"""
    im = Image.open(io.BytesIO(data))
    im.load()
    k = min(1, max_side / max(im.size))
    if k < 1:
        im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    base = Image.new("RGB", im.size, "white")
    base.paste(im.convert("RGBA"), mask=im.convert("RGBA").split()[3])
    buf = io.BytesIO()
    base.save(buf, "JPEG", quality=90)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def _merge(base, over):
    if not isinstance(base, dict):
        return base if over is None else over
    out = dict(base)
    for k, v in (over or {}).items():
        out[k] = _merge(base[k], v) if k in base and isinstance(base[k], dict) and k not in ("slots", "colors", "locks") else v
    return out


class Studio:
    def __init__(self, home: Path | None = None):
        self.cat, self.content, self.ix = load_all()
        self.home = Path(home or HOME)
        self.lock = threading.RLock()
        self.undo_stack: list[str] = []
        self.redo_stack: list[str] = []
        self.ui = {"editor": "character", "out": "desc", "bg": "checker", "search": "", "only": False,
                   "open": ["body", "head", "hair", "torso"], "batch": "", "batchFmt": "txt", "batchLocks": False, "batchSeeds": True,
                   "assetQuery": "", "assetSlot": "", "nodeFilter": "", "toast": ""}
        self.state = self.sanitize(self._read("state.json"))
        self.ui.update({k: v for k, v in (self._read("ui.json") or {}).items() if k in ("editor", "out", "bg", "open")})
        self.lm = {"models": None, "status": "", "busy": False, "cancel": False, "ai": {"task": "", "text": "", "data": None, "error": ""}, "inputs": {}}
        self.comfy = {"info": None, "status": "", "progress": None, "renders": [], "lastWorkflow": None, "client": uuid.uuid4().hex}
        self.vb = {"profiles": None, "status": "", "busy": set(), "clips": {}, "text": "", "direction": ""}
        self.script = self._read("comic-script.json")
        self.train = {"items": [], "n": 20, "trigger": "", "busy": False, "status": ""}
        self.comic_opts = {"layout": "auto", "page": "B5 manga (1600×2263)", "dir": "auto", "font": "auto", "sfxFont": "auto", "bw": "auto",
                           "gutter": 24, "lettering": True, "slots": {}}
        self._rid = 0
        self.out: dict = {}
        self.render_outputs()

    # ------------------------------------------------------------------ persistence
    def _read(self, name: str):
        try:
            return json.loads((self.home / name).read_text("utf-8"))
        except (OSError, ValueError):
            return None

    def _write(self, name: str, data) -> None:
        try:
            self.home.mkdir(parents=True, exist_ok=True)
            (self.home / name).write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")
        except OSError:
            pass

    def save(self) -> None:
        self._write("state.json", self.state)
        self._write("ui.json", {k: self.ui[k] for k in ("editor", "out", "bg", "open")})

    def sanitize(self, s) -> dict:
        m = _merge(M.default_state(self.ix), s or {})
        for slot, sel in list(m["slots"].items()):
            if not sel or sel.get("id") not in self.ix.by_id:
                del m["slots"][slot]
        if m["bodyType"] not in self.cat["bodyTypes"]:
            m["bodyType"] = "male"
        for t, o in list((m.get("traits") or {}).items()):
            if o not in ((V.TRAITS.get(t) or {}).get("options") or {}):
                del m["traits"][t]
        return m

    # ------------------------------------------------------------------ state changes
    def update(self, fn, history: bool = True) -> None:
        with self.lock:
            if history:
                self.undo_stack.append(json.dumps(self.state))
                del self.undo_stack[:-80]
                self.redo_stack.clear()
            fn(self.state)
            self.save()
            self.render_outputs()

    def undo(self) -> None:
        with self.lock:
            if self.undo_stack:
                self.redo_stack.append(json.dumps(self.state))
                self.state = json.loads(self.undo_stack.pop())
                self.save()
                self.render_outputs()

    def redo(self) -> None:
        with self.lock:
            if self.redo_stack:
                self.undo_stack.append(json.dumps(self.state))
                self.state = json.loads(self.redo_stack.pop())
                self.save()
                self.render_outputs()

    def toast(self, msg: str) -> None:
        self.ui["toast"] = msg

    def keep_services(self, fn):
        """replace the character but keep the LM Studio / ComfyUI / Voicebox settings"""
        def go(s):
            keep = {"lm": s["lm"], "comfy": s["comfy"], "voice": s["voice"]}
            s.clear()
            s.update(fn(s))
            s.update(keep)
        return go

    def randomize(self) -> None:
        self.update(lambda s: M.randomize(self.ix, s))

    def reroll_colors(self) -> None:
        def go(s):
            saved = s["locks"]
            locks = {**saved, "__bodyType": True, "__scene": True}
            for k in s["slots"]:
                locks[k] = True
            for t in self.ix.slots:
                locks[t["type_name"]] = True
            s["locks"] = locks
            M.randomize(self.ix, s)
            s["locks"] = saved
        self.update(go)

    def reset(self) -> None:
        self.update(self.keep_services(lambda s: M.default_state(self.ix)))

    def load_example(self, pid: str) -> None:
        p = V.CHARACTER_PRESETS.get(pid)
        if not p:
            return
        d, ps = M.default_state(self.ix), copy.deepcopy(p["state"])
        if ps.get("bodyType") and ps["bodyType"] != d["bodyType"]:
            M.apply_body_type(self.ix, d, ps["bodyType"])
        merged = {**ps, "slots": {**d["slots"], **(ps.get("slots") or {})}, "colors": {**d["colors"], **(ps.get("colors") or {})}}
        self.update(self.keep_services(lambda s: self.sanitize(merged)))
        self.toast(f"Loaded {p['name']}")

    def presets(self) -> dict:
        return self._read("presets.json") or {}

    def save_preset(self, name: str) -> None:
        p = self.presets()
        name = name.strip() or f"Character {len(p) + 1}"
        p[name] = copy.deepcopy(self.state)
        self._write("presets.json", p)
        self.toast(f"Saved {name}")

    def load_preset(self, name: str) -> None:
        v = self.presets().get(name)
        if v:
            self.update(self.keep_services(lambda s: self.sanitize(v)))
            self.toast(f"Loaded {name}")

    def delete_preset(self, name: str) -> None:
        p = self.presets()
        p.pop(name, None)
        self._write("presets.json", p)

    def import_json(self, j) -> None:
        if isinstance(j, dict) and isinstance(j.get("state"), dict):
            self.update(lambda s: s.update(self.sanitize(j["state"])))
        elif isinstance(j, dict) and (j.get("slots") or j.get("bodyType")):
            self.update(lambda s: s.update(self.sanitize(j)))
        elif isinstance(j, dict):
            self._write("presets.json", {**self.presets(), **j})
            self.toast(f"Imported {len(j)} presets")
            return
        self.toast("Character imported")

    # ------------------------------------------------------------------ outputs
    def render_outputs(self) -> dict:
        st = self.state
        base = G.describe(self.ix, st)
        desc = {**base, "prose": st["ai"]["description"]} if st["ai"]["useDescription"] and st["ai"]["description"] else base
        baseprompts = G.build_prompts(self.ix, st, desc)
        prompts = baseprompts
        if st["ai"]["usePrompts"] and st["ai"]["positive"]:
            P, pos, neg = st["prompt"], st["ai"]["positive"], st["ai"]["negative"]
            prompts = {**baseprompts, "positive": pos, "negative": neg, "tokens": {"pos": G.approx_tokens(pos), "neg": G.approx_tokens(neg)},
                       "params": f"{pos}\nNegative prompt: {neg}\nSteps: {P['steps']}, Sampler: {P['sampler']}, CFG scale: {P['cfg']}, Seed: {P['seed']}, Size: {P['width']}x{P['height']}"}
        self.out = {"baseDesc": base, "desc": desc, "baseprompts": baseprompts, "prompts": prompts}
        return self.out

    def output(self, tab: str) -> dict:
        """the text behind an output tab → {label, text, file, type}"""
        st, desc, prompts = self.state, self.out["desc"], self.out["prompts"]
        name = slug(st["identity"]["name"] or " ".join(desc["summary"].split(" ")[:5]))
        if tab == "pos":
            return {"label": "positive prompt", "text": prompts["positive"], "file": f"{name}-positive.txt"}
        if tab == "neg":
            return {"label": "negative prompt", "text": prompts["negative"], "file": f"{name}-negative.txt"}
        if tab == "params":
            return {"label": "A1111 parameters", "text": prompts["params"], "file": f"{name}-parameters.txt"}
        if tab == "tags":
            return {"label": "tags", "text": ", ".join(t["tag"] for t in prompts["tags"]), "file": f"{name}-tags.txt"}
        if tab == "card":
            return {"label": "character card", "text": G.character_card(self.ix, st, desc, prompts), "file": f"{name}.md", "type": "text/markdown"}
        if tab == "json":
            return {"label": "JSON", "text": json.dumps(G.character_json(self.ix, st, desc, prompts), indent=2, ensure_ascii=False), "file": f"{name}.json",
                    "type": "application/json"}
        if tab == "credits":
            return {"label": "credits", "text": G.credits_text(G.credits(self.ix, st)), "file": f"{name}-CREDITS.txt"}
        if tab == "ai":
            return {"label": "AI result", "text": self.ai_text(), "file": f"{name}-ai.txt"}
        if tab == "renders":
            wf = self.comfy["lastWorkflow"]
            return {"label": "last workflow", "text": json.dumps(wf, indent=2) if wf else "", "file": f"{name}-comfy-api-workflow.json", "type": "application/json"}
        if tab == "comic":
            sc = self.script
            return {"label": "comic script", "text": json.dumps(sc, indent=2, ensure_ascii=False) if sc else "", "file": f"{name}-comic-script.json",
                    "type": "application/json"}
        return {"label": "description", "text": f"{desc['summary']}\n\n{desc['prose']}", "file": f"{name}-description.txt"}

    def batch(self, n: int) -> str:
        rows = []
        for _ in range(max(1, min(500, n))):
            s = copy.deepcopy(self.state)
            if not self.ui["batchLocks"]:
                s["locks"] = {}
            M.randomize(self.ix, s)
            if s["prompt"]["seed"] == -1 or self.ui["batchSeeds"]:
                s["prompt"]["seed"] = random.randrange(2 ** 32)
            d = G.describe(self.ix, s)
            rows.append((s, d, G.build_prompts(self.ix, s, d)))
        f = self.ui["batchFmt"]
        if f == "jsonl":
            text = "\n".join(json.dumps({"summary": d["summary"], "description": d["prose"], "positive": p["positive"], "negative": p["negative"],
                                         "seed": s["prompt"]["seed"], "width": s["prompt"]["width"], "height": s["prompt"]["height"]}, ensure_ascii=False)
                             for s, d, p in rows)
        elif f == "csv":
            def q(x):
                return '"' + str(x).replace('"', '""') + '"'
            text = "\n".join(["summary,positive,negative,seed", *(",".join(q(x) for x in (d["summary"], p["positive"], p["negative"], s["prompt"]["seed"]))
                                                                   for s, d, p in rows)])
        elif f == "md":
            text = "\n\n---\n\n".join(G.character_card(self.ix, s, d, p) for s, d, p in rows)
        else:
            text = "\n\n".join(f"# {i + 1}: {d['summary']}\n{p['positive']}\nNegative prompt: {p['negative']}" for i, (s, d, p) in enumerate(rows))
        self.ui["batch"] = text
        return text

    # ------------------------------------------------------------------ renders (images, video, audio kept in memory)
    def add_render(self, data: bytes, **meta) -> dict:
        with self.lock:
            self._rid += 1
            r = {"id": str(self._rid), "data": data, "time": datetime.datetime.now(), "seed": "", "prompt": "", "video": False, "audio": False, **meta}
            self.comfy["renders"].insert(0, r)
            keep = {x["id"] for x in self.train["items"]}
            while len(self.comfy["renders"]) > 60:
                old = self.comfy["renders"][-1]
                if old["id"] in keep:
                    break
                self.comfy["renders"].pop()
            return r

    def render_by_id(self, rid: str):
        return next((r for r in self.comfy["renders"] if r["id"] == rid), None) or next((x for x in self.train["items"] if x["id"] == rid), None)

    def images(self) -> list:
        return [r for r in self.comfy["renders"] if not r["video"] and not r["audio"]]

    # ================================================================== LM Studio
    def lm_connect(self) -> None:
        self.lm["status"] = "connecting…"
        try:
            self.lm["models"] = I.lm_models(self.state["lm"])
            loaded = sum(1 for m in self.lm["models"] if m.get("loaded"))
            self.lm["status"] = f"✓ {len(self.lm['models'])} models" + (f", {loaded} loaded" if loaded else "")
        except Exception as e:  # noqa: BLE001 (shown to the user)
            self.lm["models"], self.lm["status"] = None, f"✕ {friendly(e)}"

    def task_images(self, t: dict) -> list:
        urls = []
        for k in t.get("images") or []:
            data = None
            if k == "render":
                im = self.images()
                data = im[0]["data"] if im else None
                label = "a render (generate one in the ComfyUI tab)"
            elif k == "sprite":
                data = self.sprite_png(512, "#ffffff")
                label = "the sprite preview"
            else:
                label = "a reference image (ComfyUI tab → load a workflow with %REF_IMAGE%, or 👤 on a render)"
                f = (self.state["comfy"].get("images") or {}).get("REF_IMAGE")
                if f:
                    sub, _, fn = f.rpartition("/")
                    try:
                        data = I.comfy_image(self.state["comfy"], fn, sub, "input")
                    except Exception:  # noqa: BLE001
                        data = None
            if not data:
                raise ValueError(f"“{t['label']}” needs {label}.")
            urls.append(data_url(data))
        return urls

    def run_task(self, tid: str, input_: str = "") -> None:
        """start an LM Studio task on a worker thread"""
        t = V.LLM_TASKS.get(tid)
        if not t:
            self.toast(f"Unknown task {tid}")
            return
        if self.lm["busy"]:
            self.toast("A task is already running")
            return
        input_ = (input_ or "").strip()
        self.lm["inputs"][tid] = input_
        if t.get("input") and not input_:
            self.toast(f"{t['input'].get('label') or 'Input'} is empty")
            return
        try:
            images = self.task_images(t)
        except ValueError as e:
            self.toast(str(e))
            return
        self.lm["busy"], self.lm["cancel"] = True, False
        self.lm["ai"] = {"task": tid, "text": "", "data": None, "error": "", "input": input_, "thinking": 0}
        self.ui["out"] = "ai"
        threading.Thread(target=self._task_worker, args=(t, tid, input_, images), daemon=True).start()

    def _task_worker(self, t: dict, tid: str, input_: str, images: list) -> None:
        st, a = self.state, self.lm["ai"]
        try:
            vars_ = task_vars(self.ix, st, self.out, input_, st["lm"]["structured"])
            req = build_task_request(self.ix, t, vars_, st["lm"]["system"], images)
            cfg = {**st["lm"], **({"structured": True} if req["forceStructured"] else {}),
                   **({"temperature": req["temperature"]} if req["temperature"] is not None else {}),
                   **({"maxTokens": req["maxTokens"]} if req["maxTokens"] else {})}
            if I.gpu_share_on(st["comfy"], self.comfy["info"]):
                try:
                    I.comfy_free(st["comfy"])  # shared GPU: give LM Studio the VRAM
                except Exception:  # noqa: BLE001
                    pass

            def on_token(full, *_):
                a["text"], a["thinking"] = full, 0

            def on_reasoning(n, *_):
                a["thinking"] = n

            cancel = lambda: self.lm["cancel"]  # noqa: E731
            text = I.lm_chat(cfg, req["messages"], req["schema"], on_token, on_reasoning, cancel)
            a["text"] = I.strip_think(text)
            if req["schema"]:
                a["data"] = tidy_strings(I.extract_json(text))
                if not a["data"]:
                    a["error"] = "The model did not return valid JSON. Raw output shown."
            gaps = design_gaps(input_, a["data"]) if t.get("apply") == "design" and a["data"] else []
            if gaps:  # one repair round when the concept asks for something the answer left out
                a["repair"] = [g["label"] for g in gaps]
                fixed = I.lm_chat(cfg, design_repair_messages(req["messages"], text, gaps), req["schema"], on_token, None, cancel)
                d2 = tidy_strings(I.extract_json(fixed))
                if d2:
                    a["data"], a["text"] = d2, I.strip_think(fixed)
            vd = (a["data"] or {}).get("voice_direction") if isinstance(a["data"], dict) else None
            if isinstance(vd, str) and vd.strip():
                self.vb["direction"] = vd.strip()
            if self.lm["cancel"]:
                a["error"] = "Stopped."
            self.apply_task_result(t, a, vars_)
        except Exception as e:  # noqa: BLE001
            a["error"] = "Stopped." if self.lm["cancel"] else friendly(e)
        finally:
            self.lm["busy"] = False

    def apply_task_result(self, t: dict, a: dict, vars_: dict) -> None:
        d, kind = a["data"], t.get("apply")
        if kind == "description":
            text = join_result(t, d) if d else a["text"]
            a["text"], a["data"] = text, None
            if text:
                self.update(lambda s: s["ai"].update(description=text, useDescription=True))
        elif kind == "prompts" and isinstance(d, dict) and d.get("positive"):
            neg = d.get("negative") or ""
            if vars_.get("minor") and not re.search("nsfw", neg, re.I):
                neg = f"nsfw, nudity, suggestive, {neg}"
            self.update(lambda s: s["ai"].update(positive=d["positive"], negative=neg, usePrompts=True))
        elif kind == "identity" and isinstance(d, dict):
            self.update(lambda s: s["identity"].update({k: d[k] for k in IDENTITY_KEYS if isinstance(d.get(k), str)}))
        elif kind == "design" and d:
            res = {}
            self.update(lambda s: res.update(apply_design(self.ix, s, d)))
            a["result"] = res
            self.toast(f"Applied {len(res.get('applied') or [])} pieces (↶ to undo)")
        elif kind == "script":
            sc = S.clean_script(d)
            if sc:
                self.script = {**sc, "id": uuid.uuid4().hex[:8]}
                self._write("comic-script.json", self.script)
                self.comic_opts["slots"] = {}
            else:
                a["error"] = "The model returned no usable panels."

    def apply_persona(self, name_only: bool = False) -> None:
        d = self.lm["ai"].get("data") or {}
        if name_only:
            if d.get("name"):
                self.update(lambda s: s["identity"].update(name=str(d["name"])))
        else:
            self.update(lambda s: s["identity"].update({k: str(d[k]) for k in IDENTITY_KEYS if d.get(k) is not None}))

    def ai_text(self) -> str:
        a, st = self.lm["ai"], self.state
        t = V.LLM_TASKS.get(a["task"]) or {}
        if a.get("data"):
            d = a["data"]
            return f"{d.get('positive')}\nNegative prompt: {d.get('negative')}" if t.get("apply") == "prompts" else json.dumps(d, indent=2, ensure_ascii=False)
        return I.strip_think(a.get("text") or "") or st["ai"]["description"]

    # ================================================================== Voicebox
    def vb_connect(self) -> None:
        self.vb["status"] = "connecting…"
        try:
            self.vb["profiles"] = I.vb_profiles(self.state["voice"])
            n = len(self.vb["profiles"])
            self.vb["status"] = f"✓ {n} voice{'' if n == 1 else 's'}"
            if not self.state["voice"]["profile"] and self.vb["profiles"]:
                self.update(lambda s: s["voice"].update(profile=self.vb["profiles"][0]["id"]), history=False)
        except Exception as e:  # noqa: BLE001
            self.vb["profiles"], self.vb["status"] = None, f"✕ {friendly(e)}"

    def voice_direction(self) -> str:
        if self.vb["direction"]:
            return self.vb["direction"]
        idn = self.state["identity"]
        return " ".join(x for x in (f"The voice of a fantasy RPG character: {self.out['desc']['summary'] or 'an adventurer'}",
                                     idn["role"] and f"Role: {idn['role']}.", idn["personality"] and f"Personality: {idn['personality']}.") if x)

    def design_voice(self) -> None:
        name = (self.state["identity"]["name"] or "Heroloom character").strip()
        self.vb["status"] = "designing voice…"
        try:
            p = I.vb_design_voice(self.state["voice"], f"{name} (Heroloom)", self.voice_direction())
            self.update(lambda s: s["voice"].update(profile=p["id"]), history=False)
            self.vb_connect()
            self.toast(f"Created the voice “{p.get('name')}” in Voicebox")
        except Exception as e:  # noqa: BLE001
            self.vb["status"] = f"✕ {friendly(e)}"

    def speak(self, text: str, type_: str = "speech") -> None:
        text = str(text or "").strip()
        if not text:
            self.toast("Type something to say first")
            return
        threading.Thread(target=self._speak_worker, args=(text, type_), daemon=True).start()

    def _speak_worker(self, text: str, type_: str) -> None:
        VB = self.state["voice"]
        narrated = type_ == "narration" and VB.get("narrator")
        instruct = S.delivery_for(type_, self.vb["direction"] if VB.get("useDirection") is not False and not narrated else "")
        self.vb["busy"].add(text)
        self.vb["status"] = "speaking…"
        try:
            def on_status(stt, secs):
                self.vb["status"] = f"{str(stt).replace('_', ' ')}… {round(secs)}s"
            r = I.vb_speak(VB, text, instruct, None, VB["narrator"] if narrated else None, on_status)
            voice = next((p["name"] for p in self.vb["profiles"] or [] if p["id"] == VB["profile"]), "Voicebox")
            ren = self.add_render(r["wav"], filename=f"{slug(self.state['identity']['name'])}-{slug(text)[:40] or 'line'}.wav", audio=True, voice=voice,
                                  prompt=text, mime="audio/wav")
            self.vb["clips"][text] = ren["id"]
            dur = r.get("duration")
            self.vb["status"] = f"✓ {f'{dur:.1f} s of speech' if dur else 'spoken'} ({r.get('engine') or voice})"
        except Exception as e:  # noqa: BLE001
            self.vb["status"] = f"✕ {friendly(e)}"
        finally:
            self.vb["busy"].discard(text)

    def voice_page(self) -> None:
        lines = S.script_lines(self.script, self.state["identity"]["name"])
        if not lines:
            self.toast("This script has no dialogue")
            return
        if not self.state["voice"]["profile"]:
            self.toast("Choose a Voicebox voice first (LM Studio tab → Voicebox)")
            return
        threading.Thread(target=self._voice_page_worker, args=(lines,), daemon=True).start()

    def _voice_page_worker(self, lines: list) -> None:
        VB = self.state["voice"]
        d = self.vb["direction"] if VB.get("useDirection") is not False else ""
        clips = []
        try:
            for k, ln in enumerate(lines):
                self.vb["status"] = f"voicing {k + 1}/{len(lines)}: “{ln['text'][:40]}”"
                prof = VB["narrator"] if ln["narrator"] and VB.get("narrator") else VB["profile"]
                clips.append(I.vb_speak(VB, ln["text"], S.delivery_for(ln["type"], "" if ln["narrator"] else d), None, prof)["wav"])
            j = join_wavs(clips, gap_ms=450)
            title = (self.script or {}).get("title") or "page"
            self.add_render(j["wav"], filename=f"{slug(self.state['identity']['name'])}-{slug(title)}.wav", audio=True, voice="page",
                            prompt=f"{title}: {len(lines)} lines", mime="audio/wav")
            self.vb["status"] = f"✓ voiced the page: {len(lines)} lines, {j['seconds']:.1f} s"
            self.ui["out"] = "renders"
        except Exception as e:  # noqa: BLE001
            self.vb["status"] = f"✕ {friendly(e)}"

    # ================================================================== sprite
    def sprite_png(self, size: int = 320, bg: str | None = None, frame: int = 0) -> bytes:
        return sprite.sprite_png(self.ix, self.state, size, bg, frame)

    def sprite_gif(self, size: int = 320) -> bytes:
        return sprite.sprite_gif(self.ix, self.state, size)

    # ================================================================== ComfyUI
    def comfy_connect(self) -> None:
        self.comfy["status"] = "connecting…"
        try:
            info = self.comfy["info"] = I.comfy_discover(self.state["comfy"])
            dev = (info.get("devices") or [None])[0]
            dev_txt = ""
            if dev:
                name = re.sub(r"^cuda:\d+ ", "", dev.get("name") or "").split(":")[0]
                dev_txt = f" · {name}" + (f" ({dev['vram_free'] / 2 ** 30:.1f} GB free)" if dev.get("vram_free") else "")
            self.comfy["status"] = f"✓ {len(info['checkpoints'])} checkpoints · {len(info['loras'])} LoRAs · {info['nodeCount']} nodes{dev_txt}"

            def picks(s):
                K = s["comfy"]
                if not K["ckpt"] and info["checkpoints"]:
                    K["ckpt"] = info["checkpoints"][0]
                if not K["unet"] and info["unets"]:
                    K["unet"] = next((u for u in info["unets"] if re.search(r"z.?image", u, re.I)), info["unets"][0])
                if not K["clip"] and info["singleClips"]:
                    K["clip"] = next((c for c in info["singleClips"] if re.search(r"qwen_3_4b|qwen3.?4b", c, re.I)), info["singleClips"][0])
                if not K["vae"] and "ae.safetensors" in info["vaes"] and K["loader"] != "checkpoint":
                    K["vae"] = "ae.safetensors"
                if info["auraSampling"] and not K.get("auraSampling"):
                    K["auraSampling"] = info["auraSampling"][0]
                if not K["clip1"] and info["clips"]:
                    K["clip1"] = next((c for c in info["clips"] if re.search("clip_l", c, re.I)), info["clips"][0])
                    K["clip2"] = next((c for c in info["clips"] if re.search("t5", c, re.I)), info["clips"][1] if len(info["clips"]) > 1 else info["clips"][0])
            self.update(picks, history=False)
        except Exception as e:  # noqa: BLE001
            self.comfy["info"], self.comfy["status"] = None, f"✕ {friendly(e)}"

    def missing_for(self, meta) -> list:
        info = self.comfy["info"]
        if not meta or not info:
            return []
        miss = [f"node {c}" for c in meta.get("classes") or [] if info.get("raw") and c not in info["raw"]]
        for folder, files in (meta.get("requires") or {}).items():
            lst = info.get(FOLDER_LIST.get(folder, ""))
            if lst is None:
                continue
            for f in files:
                if not any(x == f or re.split(r"[\\/]", x)[-1] == f for x in lst):
                    miss.append(f)
        return miss

    def preset_list(self) -> list:
        out = [{**p, "key": f"c:{k}"} for k, p in V.COMFY_PRESETS.items()]
        out += [{"name": f"⚙ {w['name']}", "desc": w.get("description"), "file": w["file"], "key": f"w:{w['file']}"} for w in V.WORKFLOWS if w.get("description")]
        return out

    def user_comfy_presets(self) -> dict:
        return self._read("comfy-presets.json") or {}

    def apply_comfy_preset(self, key: str) -> None:
        if key.startswith("u:"):
            p = {**(self.user_comfy_presets().get(key[2:]) or {}), "name": key[2:]}
        else:
            p = next((x for x in self.preset_list() if x["key"] == key), None)
        if not p:
            return
        info, missing = self.comfy["info"], []

        def go(s):
            s["comfy"].update(copy.deepcopy(p.get("comfy") or {}))
            s["prompt"].update(p.get("prompt") or {})
            for k, rx in (p.get("match") or {}).items():
                lst = {"ckpt": "checkpoints", "unet": "unets", "clip": "singleClips", "vae": "vaes"}.get(k)
                lst = (info or {}).get(lst) if lst else None
                hit = next((x for x in lst or [] if rx.search(x)), None)
                if hit:
                    s["comfy"][k] = hit
                elif lst is not None:
                    missing.append(k)
            if p.get("loras"):
                s["comfy"]["loras"] = [{"name": next((x for x in (info or {}).get("loras") or [] if lo["re"].search(x)), ""), "model": lo["model"],
                                        "clip": lo["clip"], "enabled": True} for lo in p["loras"]]
                s["comfy"]["loras"] = [lo for lo in s["comfy"]["loras"] if lo["name"] or not info]
        self.update(go)
        if p.get("file"):
            self.load_library_workflow(p["file"])
        self.toast(f"Applied “{p['name']}”" + (f" (no matching {', '.join(missing)} found)" if missing else ""))

    def save_comfy_preset(self, name: str) -> None:
        st = self.state
        m = self.user_comfy_presets()
        name = name.strip() or f"Preset {len(m) + 1}"
        comfy_cfg = {k: v for k, v in copy.deepcopy(st["comfy"]).items() if k not in ("url", "proxy")}
        m[name] = {"comfy": comfy_cfg, "prompt": {k: st["prompt"][k] for k in ("model", "steps", "cfg", "sampler", "width", "height", "seed")}}
        self._write("comfy-presets.json", m)
        self.toast(f"Saved “{name}” (incl. node settings)")

    def delete_comfy_preset(self, name: str) -> None:
        m = self.user_comfy_presets()
        m.pop(name, None)
        self._write("comfy-presets.json", m)

    def load_library_workflow(self, file: str) -> None:
        if not file:
            return
        try:
            t = (ROOT / file).read_text("utf-8")
            json.loads(t)
        except (OSError, ValueError) as e:
            self.toast(f"Could not load {file}: {e}")
            return
        meta = next((w for w in V.WORKFLOWS if w["file"] == file), None)

        def go(s):
            s["comfy"].update(workflowFile=file, customWorkflow=t, workflow="custom")
            if meta and meta.get("family") in V.MODELS:
                s["prompt"]["model"] = meta["family"]
            elif re.search("lumina2|z_image", t, re.I):
                s["prompt"].update(model="zimage", cfg=1, steps=8)
            elif re.search("FluxGuidance|DualCLIPLoader", t):
                s["prompt"]["model"] = "flux"
            if meta:
                R = meta.get("recommended") or {}
                for k in ("width", "height", "steps", "cfg"):
                    if R.get(k) is not None:
                        s["prompt"][k] = R[k]
                if R.get("denoise") is not None:
                    s["comfy"]["denoise"] = R["denoise"]
                s["comfy"]["mode"] = meta.get("mode") or "txt2img"
                if meta.get("overrideSampling") is not None:
                    s["comfy"]["overrideSampling"] = meta["overrideSampling"]
        self.update(go)
        miss = self.missing_for(meta)
        self.toast(f"Loaded {file}. Not installed in ComfyUI: {', '.join(miss)}" if miss else f"Loaded {file}")

    def needed_images(self) -> list:
        K = self.state["comfy"]
        if K["workflow"] != "custom":
            return []
        meta = next((w for w in V.WORKFLOWS if w["file"] == K["workflowFile"]), None)
        ph = (meta or {}).get("placeholders") or list(dict.fromkeys(m.upper() for m in re.findall(r"%([A-Za-z_]+)%", K["customWorkflow"] or "")))
        names = list(dict.fromkeys(CANON_IMAGES.get(p, p) for p in ph))
        return [{"name": p, **I.IMAGE_SLOTS[p], **(((meta or {}).get("images") or {}).get(p) or {})} for p in names if p in I.IMAGE_SLOTS]

    def set_ref_image(self, name: str, data: bytes, label: str) -> None:
        try:
            up = I.comfy_upload(self.state["comfy"], data, f"heroloom_{name.lower()}.png")
            f = f"{up['subfolder']}/{up['name']}" if up.get("subfolder") else up["name"]
            self.update(lambda s: s["comfy"].setdefault("images", {}).__setitem__(name, f), history=False)
            self.ref_thumbs = {**getattr(self, "ref_thumbs", {}), name: data}
            self.toast(f"{I.IMAGE_SLOTS[name]['label']}: {label}")
        except Exception as e:  # noqa: BLE001
            self.toast(f"Upload failed: {friendly(e)}")

    def wf_mode(self) -> str:
        return "custom" if self.state["comfy"]["workflow"] == "custom" else "builtin"

    def wf_key(self) -> str:
        K = self.state["comfy"]
        return f"custom:{K['workflowFile'] or 'pasted'}" if K["workflow"] == "custom" else f"builtin:{K['loader']}"

    def params(self, seed=None) -> dict:
        st, P, K = self.state, self.state["prompt"], self.state["comfy"]
        sm, sc = (V.MODELS.get(P["model"]) or {}).get("comfySampler") or I.SAMPLER_MAP.get(P["sampler"]) or ["euler", "normal"]
        if seed is None:
            seed = random.randrange(2 ** 32) if P["seed"] == -1 else P["seed"]
        fam = P["model"] if P["model"] in ("flux", "sd3", "zimage") else "sd"
        return {"positive": self.out["prompts"]["positive"], "negative": self.out["prompts"]["negative"], "seed": seed, "steps": P["steps"], "cfg": P["cfg"],
                "width": P["width"], "height": P["height"], "sampler": K["sampler"] or sm, "scheduler": K["scheduler"] or sc, "family": fam,
                "description": self.out["desc"]["prose"]}

    def builtin_workflow(self, with_placeholders: bool = False, p: dict | None = None, init_image: str | None = None) -> dict:
        K = self.state["comfy"]
        p = p or self.params()
        if with_placeholders:
            p = {**p, "positive": "%POSITIVE%", "negative": "%NEGATIVE%", "seed": "%SEED%", "steps": "%STEPS%", "cfg": "%CFG%", "width": "%WIDTH%",
                 "height": "%HEIGHT%", "sampler": "%SAMPLER%", "scheduler": "%SCHEDULER%"}
        wf = I.build_workflow({**K, "mode": K["mode"] if init_image or with_placeholders else "txt2img"},
                              {**p, "initImage": "%INIT_IMAGE%" if with_placeholders else init_image})
        if with_placeholders:
            for nd in wf.values():
                for k in ("seed", "steps", "cfg", "width", "height"):
                    v = nd["inputs"].get(k)
                    if k in nd["inputs"] and isinstance(v, float) and v != v:
                        nd["inputs"][k] = f"%{k.upper()}%"
        return wf

    def assemble(self, p: dict, init_image: str | None = None, skip_overrides: bool = False) -> dict:
        K = self.state["comfy"]
        if K["workflow"] == "custom":
            imgs = K.get("images") or {}
            values = {"POSITIVE": p["positive"], "NEGATIVE": p["negative"], "SEED": p["seed"], "STEPS": p["steps"], "CFG": p["cfg"], "WIDTH": p["width"],
                      "HEIGHT": p["height"], "SAMPLER": p["sampler"], "SCHEDULER": p["scheduler"], "DENOISE": K["denoise"], "CHECKPOINT": K["ckpt"],
                      "BATCH": K["batch"], "PREFIX": K["prefix"], "INIT_IMAGE": init_image or "", "DESCRIPTION": p["description"],
                      "POSE_IMAGE": imgs.get("POSE_IMAGE", ""), "REF_IMAGE": imgs.get("REF_IMAGE", ""), "END_IMAGE": imgs.get("END_IMAGE", "")}
            missing = [r for r in self.needed_images() if not imgs.get(r["name"])]
            if missing:
                raise ValueError(f"Set the {' and '.join(r['label'].lower() for r in missing)} first (ComfyUI tab → workflow source).")
            if not (K["customWorkflow"] or "").strip():
                raise ValueError("Paste or load an API-format workflow first.")
            r = I.fill_workflow(K["customWorkflow"], values, K["overrideSampling"])
            res = {"workflow": r["workflow"], "note": f"{r['mode']}: {r['patched']} values"}
        else:
            if K["loader"] == "checkpoint" and not K["ckpt"]:
                raise ValueError("Choose a checkpoint first (Connect to list them).")
            if K["loader"] == "unet" and not (K["unet"] and K["clip1"] and K["clip2"] and K["vae"]):
                raise ValueError("Flux loader needs a diffusion model, two CLIPs and a VAE.")
            if K["loader"] == "zimage" and not (K["unet"] and K["clip"] and K["vae"]):
                raise ValueError("Z-Image loader needs a diffusion model, a text encoder and a VAE.")
            res = {"workflow": self.builtin_workflow(False, p, init_image), "note": "built-in"}
        if not skip_overrides:
            n = I.apply_overrides(res["workflow"], (K.get("nodeOverrides") or {}).get(self.wf_key()), self.wf_mode())
            if n:
                res["note"] += f" + {n} node overrides"
        return res

    def export_workflow(self) -> dict:
        return self.assemble(self.params(), "heroloom_init.png" if self.state["comfy"]["mode"] == "img2img" else None)["workflow"]

    def set_override(self, nk: str, inp: str, value) -> None:
        key = self.wf_key()

        def go(s):
            w = s["comfy"].setdefault("nodeOverrides", {}).setdefault(key, {})
            if value is None:
                if nk in w:
                    w[nk].pop(inp, None)
                    if not w[nk]:
                        del w[nk]
            else:
                w.setdefault(nk, {})[inp] = value
        self.update(go, history=False)

    def generate(self, positive=None, negative=None, description=None, width=None, height=None, tag=None, wait: bool = False):
        """queue one render; it is polled on a worker thread (wait=True: on this thread)"""
        st = self.state
        try:
            self.comfy["progress"] = {"value": 0, "max": 1, "label": "Preparing…"}
            init_name = None
            if st["comfy"]["mode"] == "img2img":
                up = I.comfy_upload(st["comfy"], sprite.init_image(self.ix, st), f"heroloom_{slug(st['identity']['name'])}.png")
                init_name = f"{up['subfolder']}/{up['name']}" if up.get("subfolder") else up["name"]
            p = self.params()
            for k, v in (("positive", positive), ("negative", negative), ("description", description), ("width", width), ("height", height)):
                if v is not None:
                    p[k] = v
            a = self.assemble(p, init_name)
            self.comfy["lastWorkflow"] = a["workflow"]
            if I.gpu_share_on(st["comfy"], self.comfy["info"]):
                try:
                    if I.lm_unload(st["lm"]):
                        self.toast("Unloaded LM Studio to free VRAM for the render (it reloads on the next task)")
                except Exception:  # noqa: BLE001
                    pass
            r = I.comfy_queue(st["comfy"], a["workflow"], self.comfy["client"])
            if r.get("node_errors"):
                raise ValueError(node_errors(r["node_errors"]))
            job = {"id": r["prompt_id"], "seed": p["seed"], "positive": p["positive"], "workflow": a["workflow"], "started": time.time(),
                   "seen": set(), "done": False, "tag": tag or {}}
            self.comfy["progress"] = {"value": 0, "max": 1, "label": f"Queued #{r.get('number')} ({a['note']})"}
            self.ui["out"] = "renders"
            if wait:
                self._poll(job)
            else:
                threading.Thread(target=self._poll, args=(job,), daemon=True).start()
            return job
        except Exception as e:  # noqa: BLE001
            detail = node_errors(e.data["node_errors"]) if isinstance(getattr(e, "data", None), dict) and e.data.get("node_errors") else ""
            self.comfy["progress"] = {"value": 0, "max": 1, "label": f"✕ {friendly(e)}" + (f" · {detail}" if detail else "")}
            return None

    def _poll(self, job: dict) -> None:
        K = self.state["comfy"]
        for i in range(3600):
            time.sleep(1)
            try:
                h = I.comfy_history(K, job["id"]) or {}
                entry = h.get(job["id"])
                if entry:
                    for o in (entry.get("outputs") or {}).values():
                        self._collect(job, I.media_of(o))
                    if (entry.get("status") or {}).get("status_str") == "error":
                        msgs = [m[1].get("exception_message") for m in (entry.get("status") or {}).get("messages") or []
                                if m and m[0] == "execution_error" and isinstance(m[1], dict)]
                        self.comfy["progress"] = {"value": 0, "max": 1, "label": "✕ ComfyUI error: " + ("; ".join(filter(None, msgs)) or "see its console")}
                    else:
                        self.comfy["progress"] = {"value": 1, "max": 1, "label": f"✓ Done in {time.time() - job['started']:.1f}s · seed {job['seed']}"}
                    job["done"] = True
                    return
                q = I.comfy_queue_state(K) or {}
                running = any(x[1] == job["id"] for x in q.get("queue_running") or [])
                ahead = sum(1 for x in q.get("queue_pending") or [] if x[0] < next((y[0] for y in q.get("queue_pending") or [] if y[1] == job["id"]), 0))
                self.comfy["progress"] = {"value": 0, "max": 1, "label": f"Running… {i + 1}s" if running else f"Queued… ({ahead} ahead, {i + 1}s)"}
            except Exception:  # noqa: BLE001
                pass
        self.comfy["progress"] = {"value": 0, "max": 1, "label": "✕ No result after an hour"}

    def _collect(self, job: dict, media: list) -> None:
        saves = any(str(n.get("class_type", "")).startswith("Save") for n in job["workflow"].values())
        for im in media:
            key = f"{im.get('subfolder')}/{im['filename']}"
            if key in job["seen"]:
                continue
            job["seen"].add(key)
            try:
                data = I.comfy_image(self.state["comfy"], im["filename"], im.get("subfolder") or "", im.get("type") or "output")
            except Exception:  # noqa: BLE001
                continue
            fn = im["filename"]
            video, audio = im.get("video") or bool(I.VIDEO_EXT.search(fn)), im.get("audio") or bool(I.AUDIO_EXT.search(fn))
            tag = job["tag"]
            r = self.add_render(data, filename=fn, subfolder=im.get("subfolder") or "", type=im.get("type") or "output", video=video, audio=audio,
                                seed=job["seed"], prompt=job["positive"], **{k: v for k, v in tag.items() if k in ("panel", "script", "train", "caption")})
            if tag.get("train") and not video and not audio and (im.get("type") != "temp" or not saves):
                self.train["items"].append({"id": r["id"], "data": data, "caption": tag.get("caption") or "", "use": True, "filename": fn})

    def interrupt(self) -> None:
        I.comfy_interrupt(self.state["comfy"])

    def free_vram(self) -> None:
        I.comfy_free(self.state["comfy"])

    # ------------------------------------------------------------------ comic script panels and LoRA training set
    def render_panel(self, i: int) -> None:
        panels = (self.script or {}).get("panels") or []
        p = panels[i] if 0 <= i < len(panels) else None
        if not p:
            return
        r = S.panel_prompts(self.ix, self.state, p)
        self.generate(r["prompts"]["positive"], r["prompts"]["negative"], r["desc"]["prose"], tag={"panel": i, "script": self.script.get("id")}, wait=True)

    def render_all_panels(self) -> None:
        def go():
            for i in range(len((self.script or {}).get("panels") or [])):
                self.render_panel(i)  # one after another, like the JS queue
        threading.Thread(target=go, daemon=True).start()

    def trigger(self) -> str:
        return S.clean_trigger(self.train["trigger"]) or S.auto_trigger(self.state["identity"]["name"])

    def gen_train_set(self) -> None:
        if self.train["busy"]:
            return
        self.train["busy"], self.train["status"] = True, ""
        threading.Thread(target=self._train_worker, daemon=True).start()

    def _train_worker(self) -> None:
        T = self.train
        try:
            vars_ = S.train_variants(self.ix, self.state, T["n"], self.trigger())
            jobs = []
            for i, v in enumerate(vars_):
                d = G.describe(self.ix, v["state"])
                pr = G.build_prompts(self.ix, v["state"], d)
                T["status"] = f"Queueing {i + 1}/{len(vars_)}: {v['vary']}"
                job = self.generate(pr["positive"], f"{pr['negative']}, multiple views, 2girls, 2boys, multiple people", d["prose"], v["width"], v["height"],
                                    tag={"train": True, "caption": v["caption"]})
                if job is None:
                    raise ValueError(self.comfy["progress"]["label"].lstrip("✕ "))
                jobs.append(job)
            T["status"] = f"Queued {len(vars_)} images. They appear below as they finish; untick any that drifted."
        except Exception as e:  # noqa: BLE001
            T["status"] = f"✕ {friendly(e)}"
        T["busy"] = False

    def dataset_zip(self) -> tuple[str, bytes]:
        st, trig = self.state, self.trigger()
        use = [x for x in self.train["items"] if x["use"]]
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for i, x in enumerate(use):
                n = f"{i + 1:03d}"
                z.writestr(f"img/{n}.png", x["data"])
                cap = (x["caption"] or "").strip()
                z.writestr(f"img/{n}.txt", cap if cap.lower().startswith(trig) else ", ".join(c for c in (trig, cap) if c))
            z.writestr("dataset.toml", S.dataset_toml(1024, 10))
            z.writestr("train.json", json.dumps({"trigger": trig, "name": st["identity"]["name"] or "", "images": len(use), "steps": S.train_steps(len(use)),
                                                 "rank": 16, "resolution": 1024, "lr": 1e-4, "checkpoint": st["comfy"]["ckpt"] or "animagine-xl-4.0-opt.safetensors",
                                                 "made": datetime.datetime.now(datetime.timezone.utc).isoformat(), "by": "Heroloom"}, indent=2))
        return f"{slug(st['identity']['name'] or trig)}-lora-dataset.zip", buf.getvalue()

    # ------------------------------------------------------------------ comic page
    def comic_slots(self, n: int) -> list:
        """which render goes into panel slot i: a manual pick, else the newest render of that script panel, else the newest renders in order"""
        renders, sc = self.images(), self.script
        sid = (sc or {}).get("id")
        used, out = set(), []
        for i in range(n):
            r = next((x for x in renders if x["id"] == self.comic_opts["slots"].get(str(i))), None)
            if not r and sc:
                r = next((x for x in renders if x.get("script") == sid and x.get("panel") == i and x.get("type") != "temp"), None) or \
                    next((x for x in renders if x.get("script") == sid and x.get("panel") == i), None)
            if r:
                used.add(r["id"])
            out.append(r)
        free = [x for x in renders if x["id"] not in used and not (x.get("script") and x.get("type") == "temp")]
        return [r or (free.pop(0) if free else None) for r in out]

    def comic_panel_count(self) -> int:
        return len(self.script["panels"]) if self.script else min(4, max(1, len(self.images())))

    def comic_page(self):
        n = self.comic_panel_count()
        rects = comic.layout_for(n, self.comic_opts["layout"])
        imgs = []
        for r in self.comic_slots(len(rects)):
            try:
                imgs.append(Image.open(io.BytesIO(r["data"])) if r else None)
            except OSError:
                imgs.append(None)
        return comic.draw_page(imgs, self.script, self.state["scene"]["style"], self.comic_opts)

    def comic_effective(self) -> dict:
        return comic.effective(self.comic_opts, self.state["scene"]["style"])


def node_errors(ne: dict) -> str:
    return " | ".join(f"{v.get('class_type') or k}: " + "; ".join(f"{x.get('message')}" + (f" ({x['details']})" if x.get("details") else "")
                                                                  for x in v.get("errors") or []) for k, v in ne.items())


def task_groups() -> tuple[list, list]:
    tasks = task_list()
    return [t for t in tasks if t.get("input")], [t for t in tasks if not t.get("input")]


__all__ = ["Studio", "slug", "friendly", "task_groups", "DEFAULT_SYSTEM"]
