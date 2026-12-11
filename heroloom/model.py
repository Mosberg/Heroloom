# Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
"""Catalog index, palette resolution, selection rules and the randomizer. Python port of app/model.js."""
from __future__ import annotations

import copy
import random
import re
from dataclasses import dataclass, field

from . import vocab as V
from .jsutil import natural_key

# Sub-parts (trims, visors, ammo, crystals …) only fit certain parents: same asset folder, plus
# shared model keywords in the name (e.g. "Frock coat buttons" only fits the Frock coat).
GENERIC_DIRS = {"accessories", "accessory", "visors", "cargo", "pattern", "revised_pattern"}
FIT_WORDS = ["frock", "bicorne", "athwart", "foreaft", "admiral", "commodore", "captain", "lieutenant", "tricorne", "bonnie",
             "cavalier", "leather cap", "celestial", "moon", "heater", "revised", "scutum", "engrailed", "jetpack", "wolf", "cat",
             "feather", "kimono", "monocle"]
_FIT_RE = {w: re.compile(r"\b" + w + r"\b", re.A) for w in FIT_WORDS}


def fits_parent(child: dict, parent: dict | None) -> bool:
    if not parent:
        return False
    c, p = child["category"], parent["category"]
    need = len(c) - (1 if c and c[-1] in GENERIC_DIRS else 0)
    common = 0
    while common < len(c) and common < len(p) and c[common] == p[common]:
        common += 1
    if common < min(need, 3):
        return False
    cn, pn = child["name"].lower(), parent["name"].lower()
    return all(not _FIT_RE[w].search(cn) or _FIT_RE[w].search(pn) for w in FIT_WORDS)


@dataclass
class Index:
    cat: dict
    by_id: dict = field(default_factory=dict)
    by_slot: dict = field(default_factory=dict)
    slots: list = field(default_factory=list)
    groups: list = field(default_factory=list)


def _order(t: str) -> int:
    keys = list(V.SLOTS.keys())
    return keys.index(t) if t in V.SLOTS else 999


def build_index(cat: dict) -> Index:
    ix = Index(cat)
    for it in cat["items"]:
        ix.by_id[it["id"]] = it
        ix.by_slot.setdefault(it["type_name"], []).append(it)
    for lst in ix.by_slot.values():
        lst.sort(key=lambda a: natural_key(a["name"]))
    ix.slots = [{**s, "info": V.slot_info(s["type_name"], s.get("top"))} for s in cat["slots"].values()]
    ix.groups = [{**g, "slots": sorted([s for s in ix.slots if s["info"]["group"] == g["id"]], key=lambda s: _order(s["type_name"]))}
                 for g in V.GROUPS]
    return ix


# ------------------------------------------------------------------ palettes
# colour keys are always fully qualified: "<material>.<version>.<name>"; "" = the item's own source colours
def palette_for(cat: dict, material: str, version: str):
    return (((cat["palettes"].get(material) or {}).get("versions") or {}).get(version)) or None


def key_colors(cat: dict, key: str | None):
    if not key:
        return None
    parts = key.split(".")
    pal = palette_for(cat, parts[0], parts[1]) if len(parts) > 1 else None
    return (pal or {}).get(".".join(parts[2:])) or None


def key_name(key: str | None) -> str:
    return ".".join(key.split(".")[2:]) if key else ""


def channel_options(cat: dict, ch: dict) -> list:
    out = []
    for p in ch["palettes"]:
        mat, ver = p.split(".")[:2] if "." in p else (ch["material"], p)
        pal = palette_for(cat, mat, ver)
        if not pal:
            continue
        label = f"{(cat['palettes'].get(mat) or {}).get('label') or mat} · {ver.upper()}"
        out.append({"group": label, "options": [{"key": f"{mat}.{ver}.{name}", "name": name, "colors": colors} for name, colors in pal.items()]})
    return out


def channel_default_key(cat: dict, ch: dict) -> str:
    meta = cat["palettes"].get(ch["material"])
    if not meta:
        return ""
    if ch.get("base"):
        parts = ch["base"].split(".")
        return f"{ch['material']}.{parts[0]}.{'.'.join(parts[1:])}" if len(parts) > 1 else f"{ch['material']}.{meta['default']}.{ch['base']}"
    if ch.get("source"):
        return ""
    return f"{ch['material']}.{meta['default']}.{meta['base']}"


def channel_source_colors(cat: dict, ch: dict) -> list:
    """the palette the PNG is actually painted in (what we recolor *from*)"""
    if ch.get("source"):
        return ch["source"]
    return key_colors(cat, channel_default_key(cat, ch)) or []


def item_channel_keys(ix: Index, state: dict, item: dict) -> list:
    """resolved colour key per channel for an item, honouring "match body colour"."""
    out = []
    for ch in item["recolors"]:
        has = ch["type_name"] in state["colors"]
        key = state["colors"].get(ch["type_name"])
        if item.get("matchBodyColor") and ch["material"] == "body" and state.get("matchBody") and "body" in state["colors"]:
            key, has = state["colors"]["body"], True
        if not has:
            key = channel_default_key(ix.cat, ch)
        out.append({"ch": ch, "key": key})
    return out


# ------------------------------------------------------------------ availability
def provided_tags(ix: Index, state: dict) -> set:
    tags = set()
    for sel in state["slots"].values():
        it = sel and ix.by_id.get(sel.get("id"))
        if it:
            tags.update(it["tags"])
    return tags


def availability(ix: Index, state: dict, item: dict, tags: set | None = None) -> dict:
    if tags is None:
        tags = provided_tags(ix, state)
    parent_slot = V.CHILD_OF.get(item["type_name"])
    if parent_slot:
        ps = state["slots"].get(parent_slot) or {}
        parent = ps.get("id") and ix.by_id.get(ps["id"])
        if not parent:
            return {"ok": False, "kind": "parent", "why": f"needs a {V.slot_info(parent_slot)['label'].lower()} first"}
        if not fits_parent(item, parent):
            return {"ok": False, "kind": "parent", "why": f"does not fit the {parent['name']}"}
    missing = [t for t in item["requiredTags"] if t not in tags]
    if missing:
        return {"ok": False, "kind": "tags", "why": f"requires: {' + '.join(missing)}"}
    if state["bodyType"] not in item["bodyTypes"]:
        return {"ok": False, "kind": "body", "why": f"not drawn for the {state['bodyType']} body type"}
    return {"ok": True}


def selected_items(ix: Index, state: dict) -> list:
    out = []
    for slot, sel in state["slots"].items():
        it = sel and sel.get("id") and ix.by_id.get(sel["id"])
        if it:
            out.append({"slot": slot, "sel": sel, "item": it})
    return out


# ------------------------------------------------------------------ defaults
def _by_name(ix: Index, slot: str, rx: str, bt: str | None = None):
    r = re.compile(rx)
    return next((i for i in ix.by_slot.get(slot, []) if r.search(i["name"]) and (not bt or bt in i["bodyTypes"])), None)


def default_head_for(ix: Index, bt: str):
    rx = {"female": r"^Human Female$", "pregnant": r"^Human Female$", "child": r"^Human Child$"}.get(bt, r"^Human Male$")
    return _by_name(ix, "head", rx, bt) or next((i for i in ix.by_slot.get("head", []) if bt in i["bodyTypes"]), None)


LM_DEFAULTS = {"url": "http://localhost:1234", "proxy": False, "model": "qwen3.5-9b-uncensored-hauhaucs-aggressive", "temperature": 0.7,
               "topP": 0.8, "topK": 20, "maxTokens": 2000, "system": "", "structured": True, "reasoning": "none"}
COMFY_DEFAULTS = {
    "url": "http://127.0.0.1:8188", "proxy": False, "loader": "checkpoint", "ckpt": "", "unet": "", "clip1": "", "clip2": "",
    "clipType": "flux", "vae": "", "clip": "", "clipSingleType": "lumina2", "shift": 3, "overrideSampling": False, "workflowFile": "",
    "nodeOverrides": {}, "images": {}, "weightDtype": "default", "loras": [], "sampler": "", "scheduler": "", "clipSkip": 1, "batch": 1,
    "mode": "txt2img", "denoise": 0.65, "hires": False, "hiresScale": 1.5, "hiresDenoise": 0.45, "faceDetail": False, "faceDenoise": 0.4,
    "greyscale": False, "prefix": "Heroloom", "save": True, "gpuShare": "auto", "workflow": "builtin", "customWorkflow": "",
    "initBg": "#808080", "initScale": 0.85,
}
VOICE_DEFAULTS = {"url": "http://127.0.0.1:17493", "proxy": False, "profile": "", "language": "en", "useDirection": True}


def default_state(ix: Index) -> dict:
    bt = "male"
    st = {
        "v": 1,
        "bodyType": bt,
        "matchBody": True,
        "identity": {"name": "", "gender": "auto", "age": "auto", "height": "", "build": "", "role": "", "personality": "", "backstory": "", "marks": "", "extraTags": ""},
        "slots": {},
        "traits": {},
        "colors": {"body": "body.ulpc.light", "eyes": "eye.ulpc.brown", "hair": "hair.ulpc.dark_brown"},
        "scene": {"style": "fantasy", "framing": "full", "background": "plain", "bgCustom": "", "lighting": "soft", "camera": "eye",
                  "colorMood": "none", "animation": "idle", "direction": "down", "mood": "", "styleMods": {}},
        "prompt": {
            "model": "sdxl", "weightSyntax": "a1111", "detail": "standard", "quality": True, "includeColors": True, "emphasizeKey": True,
            "autoNeg": True, "negPresets": ["quality", "anatomy", "composition", "style", "sfw"], "embeddings": [],
            "posExtra": "", "negExtra": "", "steps": 30, "cfg": 6, "sampler": "DPM++ 2M Karras", "width": 832, "height": 1216, "seed": -1, "batch": 10,
        },
        "random": {"theme": "any", "density": 1, "fantasySkin": False},
        "locks": {},
        "lm": dict(LM_DEFAULTS),
        "comfy": {**copy.deepcopy(COMFY_DEFAULTS), "loras": []},
        "voice": dict(VOICE_DEFAULTS),
        "ai": {"description": "", "positive": "", "negative": "", "useDescription": False, "usePrompts": False},
    }

    def pick(slot, rx):
        it = _by_name(ix, slot, rx, bt)
        if it:
            st["slots"][slot] = {"id": it["id"], "variant": it["variants"][0] if it["variants"] else "", "weight": 1}

    st["slots"]["body"] = {"id": "body/body", "variant": "", "weight": 1}
    head = default_head_for(ix, bt)
    if head:
        st["slots"]["head"] = {"id": head["id"], "variant": "", "weight": 1}
    pick("expression", r"^Neutral$")
    pick("hair", r"^Parted$")
    pick("clothes", r"^Longsleeve$")
    pick("legs", r"^Pants$")
    pick("shoes", r"^Basic Boots$")
    pick("belt", r"^Leather Belt$")
    st["colors"].update({"clothes": "cloth.ulpc.forest", "legs": "cloth.ulpc.brown", "shoes": "cloth.ulpc.leather", "belt": "cloth.ulpc.walnut"})
    return st


def apply_body_type(ix: Index, state: dict, bt: str) -> None:
    """When the body type changes, swap the head to a compatible one and drop nothing else (UI flags the rest)."""
    state["bodyType"] = bt
    cur_sel = state["slots"].get("head")
    cur = cur_sel and ix.by_id.get(cur_sel.get("id"))
    if not cur or bt not in cur["bodyTypes"] or re.search(r"^Human (Male|Female|Child)$", cur["name"]):
        if re.search(r"^Human", (cur or {}).get("name") or "Human"):
            h = default_head_for(ix, bt)
        else:
            h = next((i for i in ix.by_slot.get("head", []) if bt in i["bodyTypes"] and ",".join(i["category"]) == ",".join(cur["category"])), None) or default_head_for(ix, bt)
        if h:
            state["slots"]["head"] = {**(cur_sel or {}), "id": h["id"], "variant": "", "weight": (cur_sel or {}).get("weight") or 1}


# ------------------------------------------------------------------ randomizer
FANTASY_SKIN = re.compile(r"blue|green|lavender|zombie|fur_")
ANTHRO_HEAD = re.compile(r"boar|minotaur|wartotaur|wolf|mouse|rat|pig|rabbit|sheep|lizard", re.I)
NATURAL_HAIR = re.compile(r"black|brown|blonde|chestnut|gray|white|platinum|ginger|auburn|redhead|sandy|ash|carrot|strawberry|raven|charcoal|silver")


def randomize(ix: Index, state: dict, all_: bool = False, rng: random.Random | None = None) -> dict:
    R = rng or random
    cat = ix.cat
    theme = V.THEMES.get(state["random"]["theme"]) or V.THEMES.get("any") or {"slots": {}}
    density = state["random"]["density"]

    def locked(s):
        return not all_ and bool(state["locks"].get(s))

    if not locked("__bodyType"):
        state["bodyType"] = R.choice([b for b in ["male", "female", "male", "female", "muscular", "teen", "pregnant", "child"] if b != "pregnant" or R.random() < 0.3])
    bt = state["bodyType"]

    slot_order = sorted((s["type_name"] for s in ix.slots), key=lambda a: 1 if a in V.CHILD_OF else 0)
    # head first so required tags resolve
    slot_order.sort(key=lambda a: (0 if a == "head" else 1, 0 if a == "body" else 1))

    for slot in slot_order:
        if locked(slot):
            continue
        info = V.slot_info(slot)
        pool = [i for i in ix.by_slot.get(slot, []) if availability(ix, state, i)["ok"]]
        rx = theme["slots"].get(slot)
        if rx:
            themed = [i for i in pool if rx.search(i["name"])]
            if themed:
                pool = themed
        parent = V.CHILD_OF.get(slot)
        p = info["prob"]
        if slot == "body":
            p = 1
        if rx:
            p = max(p, 0.85)
        elif p < 1:
            p = min(0.97, p * density)
        if parent and not (state["slots"].get(parent) or {}).get("id"):
            p = 0
        if slot == "head":
            p = 1
        if slot == "head" and not rx and R.random() < 0.8:
            humans = [i for i in pool if re.search("human", i["name"], re.I)]
            if humans:
                pool = humans
        if slot == "body":
            pool = [i for i in pool if i["id"] == "body/body"] + ([i for i in ix.by_slot.get("body", []) if bt in i["bodyTypes"]] if R.random() < 0.04 else [])
        if slot == "shadow":
            p = 0
        if slot in ("beard", "mustache") and bt not in ("male", "muscular"):
            p = 0
        if not pool or R.random() > p:
            state["slots"].pop(slot, None)
            continue
        it = R.choice(pool)
        state["slots"][slot] = {"id": it["id"], "variant": R.choice(it["variants"]) if it["variants"] else "",
                                "weight": (state["slots"].get(slot) or {}).get("weight") or 1}

    # colours: a small harmonious cloth palette, natural skin unless monster/fantasy
    head_sel = state["slots"].get("head")
    head = head_sel and ix.by_id.get(head_sel["id"])
    fantasy = state["random"].get("fantasySkin") or (head and ANTHRO_HEAD.search(head["name"])) or theme is V.THEMES.get("monster")
    cloth_opts = list(cat["palettes"]["cloth"]["versions"]["ulpc"].keys())
    scheme = [R.choice(cloth_opts), R.choice(cloth_opts), R.choice(cloth_opts)]
    metal_opts = list(cat["palettes"]["metal"]["versions"]["ulpc"].keys())
    metal = R.choice(metal_opts)
    seen = set()
    for s in selected_items(ix, state):
        for ch in s["item"]["recolors"]:
            if ch["type_name"] in seen or locked("color:" + ch["type_name"]):
                continue
            seen.add(ch["type_name"])
            if ch["material"] == "body":
                if ch["type_name"] != "body" and state["matchBody"]:
                    continue
                opts = list(cat["palettes"]["body"]["versions"]["ulpc"].keys()) + ["lpcr:" + n for n in (cat["palettes"]["body"]["versions"].get("lpcr") or {})]
                if not fantasy:
                    opts = [n for n in opts if not FANTASY_SKIN.search(n)]
                elif head and ANTHRO_HEAD.search(head["name"]) and R.random() < 0.6:
                    opts = [n for n in opts if "fur_" in n]
                n = R.choice(opts)
                key = f"body.lpcr.{n[5:]}" if n.startswith("lpcr:") else f"body.ulpc.{n}"
            elif ch["material"] == "cloth":
                key = f"cloth.ulpc.{R.choice(scheme) if R.random() < 0.8 else R.choice(cloth_opts)}"
            elif ch["material"] == "metal":
                key = f"metal.ulpc.{metal if R.random() < 0.75 else R.choice(metal_opts)}"
            else:
                groups = [g for g in channel_options(cat, ch) if not re.search("ANY", g["group"], re.I)]
                opts = [o for g in groups for o in g["options"]]
                if not opts:
                    continue
                o = R.choice(opts)
                if ch["material"] == "hair" and not fantasy:
                    natural = [x for x in opts if NATURAL_HAIR.search(x["name"])]
                    if natural and R.random() < 0.85:
                        o = R.choice(natural)
                key = o["key"]
            state["colors"][ch["type_name"]] = key
    if not locked("__scene"):
        state["scene"]["animation"] = R.choice(["idle", "walk", "combat", "idle", "spellcast", "slash", "shoot", "run"])
        state["scene"]["direction"] = R.choice(["down", "down", "down", "left", "right"])
    return state
