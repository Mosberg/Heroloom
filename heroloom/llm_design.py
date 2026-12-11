# Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
""""Design from concept": an LLM picks real catalog items & palette colours through a JSON schema whose enums ARE the
catalog, so every answer maps 1:1 onto equippable sprite parts. Python port of app/llm-design.js.
  core   – required slots (object, one item + colour each)
  extras – optional slots as an array of {slot, item, color}; anyOf ties each item enum to its slot
"""
from __future__ import annotations

import re

from . import vocab as V
from .model import apply_body_type, availability, channel_options, provided_tags

CORE_SLOTS = ["head", "expression", "hair", "clothes", "legs", "shoes"]
EXTRA_SLOTS = [
    "beard", "mustache", "ears", "horns", "eyebrows", "hat", "facial_eyes", "facial_mask", "bandana", "earrings", "neck", "necklace",
    "vest", "jacket", "dress", "armour", "chainmail", "cape", "shoulders", "bracers", "gloves", "belt", "sash", "apron", "socks",
    "weapon", "shield", "backpack", "quiver", "wings", "tail", "prosthesis_hand", "prosthesis_leg",
]
DESIGN_SLOTS = CORE_SLOTS + EXTRA_SLOTS
OPTIONAL_CORE = {"clothes"}  # core slots the concept may leave empty ("shirtless", "bare-chested")
NONE = "None"
NO_COLOR = {"head", "expression", "ears", "horns", "eyebrows"}


def _uniq(a):
    return list(dict.fromkeys(a))


def label_for(item: dict) -> str:
    """unambiguous display label for an item (enum value)"""
    last = item["category"][-1] if item["category"] else ""
    if item["type_name"] == "weapon" and last == "bow":
        return f"{item['name']} bow"
    if item["name"] == "Armour":
        return f"{item['name']} ({(V.SLOTS.get(item['type_name']) or {}).get('label') or item['type_name']})"
    return item["name"]


def _labels(ix, slot):
    return _uniq(label_for(i) for i in ix.by_slot.get(slot, []))


def _palettes(cat):
    def pal(m, vs):
        return _uniq(k for v in vs for k in (((cat["palettes"].get(m) or {}).get("versions") or {}).get(v) or {}))
    return {"skin": pal("body", ["ulpc", "lpcr"]), "eyes": pal("eye", ["ulpc"]), "hair": pal("hair", ["ulpc"]),
            "fabric": _uniq(pal("cloth", ["ulpc"]) + pal("metal", ["ulpc"]) + pal("wood", ["ulpc"]))}


def _color_enum(P, slot):
    return P["hair"] if slot in ("hair", "beard", "mustache") else P["fabric"]


def design_schema(ix) -> dict:
    P = _palettes(ix.cat)
    core = {}
    for s in CORE_SLOTS:
        if not ix.by_slot.get(s):
            continue
        opts = _labels(ix, s) + ([NONE] if s in OPTIONAL_CORE else [])
        core[s] = {"type": "string", "enum": opts} if s in NO_COLOR else {
            "type": "object", "properties": {"item": {"type": "string", "enum": opts}, "color": {"type": "string", "enum": _color_enum(P, s)}},
            "required": ["item", "color"], "additionalProperties": False}
    extra = []
    for s in EXTRA_SLOTS:
        if not ix.by_slot.get(s):
            continue
        props = {"slot": {"type": "string", "const": s}, "item": {"type": "string", "enum": _labels(ix, s)}}
        if s not in NO_COLOR:
            props["color"] = {"type": "string", "enum": _color_enum(P, s)}
        extra.append({"type": "object", "properties": props, "required": ["slot", "item"] if s in NO_COLOR else ["slot", "item", "color"],
                      "additionalProperties": False})
    return {
        "type": "object",
        "properties": {
            "features": {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 10},
            "name": {"type": "string"}, "role": {"type": "string"}, "personality": {"type": "string"},
            "bodyType": {"type": "string", "enum": ix.cat["bodyTypes"]},
            "skin": {"type": "string", "enum": P["skin"]},
            "eyes": {"type": "string", "enum": P["eyes"]},
            "core": {"type": "object", "properties": core, "required": list(core), "additionalProperties": False},
            "extras": {"type": "array", "items": {"anyOf": extra}, "maxItems": 12},
        },
        "required": ["features", "name", "role", "personality", "bodyType", "skin", "eyes", "core", "extras"],
        "additionalProperties": False,
    }


def _body_type_limits(ix) -> str:
    """ "only for female: Robe, Bodice…" lines, so the model doesn't put a female-only robe on a male body"""
    by: dict = {}
    for slot in DESIGN_SLOTS:
        if slot == "head":
            continue
        for it in ix.by_slot.get(slot, []):
            by.setdefault(label_for(it), set()).update(it["bodyTypes"])
    groups: dict = {}
    for l, bts in by.items():
        if not ("male" in bts and "female" in bts):
            groups.setdefault(", ".join(sorted(bts)), []).append(l)
    return "\n".join(f"only for {k}: {'|'.join(ls)}" for k, ls in groups.items())


def design_catalog_text(ix) -> str:
    P = _palettes(ix.cat)

    def line(s):
        return f"{s}: {'|'.join(_labels(ix, s) + ([NONE] if s in OPTIONAL_CORE else []))}"

    limits = _body_type_limits(ix)
    core = "\n".join(line(s) for s in CORE_SLOTS if s in ix.by_slot)
    extra = "\n".join(line(s) for s in EXTRA_SLOTS if s in ix.by_slot)
    lim = f"\n\nBODY-TYPE LIMITS (these are not drawn on other body types; pick something else for them)\n{limits}" if limits else ""
    return (f"CORE SLOTS (all required):\n{core}\n\nOPTIONAL EXTRA SLOTS (add only what fits):\n{extra}{lim}\n\nCOLOURS\n"
            f"skin: {'|'.join(P['skin'])}\neyes: {'|'.join(P['eyes'])}\nhair/beard/mustache: {'|'.join(P['hair'])}\n"
            f"clothing & gear (cloth|metal|wood): {'|'.join(P['fabric'])}")


def apply_design(ix, state: dict, d) -> dict:
    """apply an LLM design onto a state. Returns {applied: [], skipped: []}"""
    cat = ix.cat
    applied, skipped = [], []
    if not isinstance(d, dict):
        return {"applied": applied, "skipped": ["no design"]}
    if d.get("bodyType") in cat["bodyTypes"]:
        apply_body_type(ix, state, d["bodyType"])
    for k in ("name", "role", "personality"):
        if d.get(k):
            state["identity"][k] = d[k]

    def key_for(ch, name):
        for g in channel_options(cat, ch):
            o = next((x for x in g["options"] if x["name"] == name), None)
            if o:
                return o["key"]
        return None

    if d.get("skin"):
        k = key_for({"material": "body", "palettes": ["ulpc", "lpcr"]}, d["skin"])
        if k:
            state["colors"]["body"] = k
    if d.get("eyes"):
        k = key_for({"material": "eye", "palettes": ["ulpc"]}, d["eyes"])
        if k:
            state["colors"]["eyes"] = k

    locks = state.get("locks") or {}
    prev_clothes = state["slots"].get("clothes")
    for s in DESIGN_SLOTS:  # a design replaces the outfit: clear all designable slots first
        if s != "head" and not locks.get(s):
            state["slots"].pop(s, None)
    picks = []
    for slot, v in (d.get("core") or {}).items():
        picks.append({"slot": slot, "item": v} if isinstance(v, str) else {"slot": slot, **(v or {})})
    for e in d.get("extras") or []:
        if isinstance(e, dict) and e.get("slot"):
            picks.append(e)
    picks.sort(key=lambda p: 0 if p["slot"] == "head" else 1)  # head first: faces need its tags

    for p in picks:
        slot, label, color = p["slot"], p.get("item"), p.get("color")
        if slot not in DESIGN_SLOTS or locks.get(slot):
            continue
        if label == NONE:
            applied.append(f"{(V.SLOTS.get(slot) or {}).get('label') or slot}: none")
            continue
        cands = [i for i in ix.by_slot.get(slot, []) if label_for(i) == label or i["name"] == label]
        tags = provided_tags(ix, state)
        it = next((i for i in cands if availability(ix, state, i, tags)["ok"]), None) or (cands[0] if cands else None)
        if not it:
            skipped.append(f"{slot}: {label}")
            continue
        state["slots"][slot] = {"id": it["id"], "variant": it["variants"][0] if it["variants"] else "", "weight": 1}
        if color:
            if it["variants"]:
                v = next((x for x in it["variants"] if x.replace(" ", "_") == color or x == color), None)
                if v:
                    state["slots"][slot]["variant"] = v
            ch = it["recolors"][0] if it["recolors"] else None
            if ch and not (it.get("matchBodyColor") and ch["material"] == "body"):
                k = key_for(ch, color)
                if k:
                    state["colors"][ch["type_name"]] = k
        applied.append(f"{(V.SLOTS.get(slot) or {}).get('label') or slot}: {label}{f' ({color})' if color else ''}")
    # "None" is for shirtless concepts; keep the torso bare only when the checklist asks for it or something else covers it.
    core = d.get("core") or {}
    no_top = any(k == "clothes" and (v == NONE or (isinstance(v, dict) and v.get("item") == NONE)) for k, v in core.items())
    bare = re.search(r"shirtless|bare[- ]?chest|topless|no shirt|naked torso", " ".join(d.get("features") or []), re.I)
    covered = any(state["slots"].get(s) for s in ("dress", "armour", "jacket", "vest", "chainmail"))
    if no_top and not bare and not covered and prev_clothes and not locks.get("clothes"):
        state["slots"]["clothes"] = prev_clothes
        it = ix.by_id.get(prev_clothes["id"])
        ch = it["recolors"][0] if it and it["recolors"] else None
        color = core.get("clothes", {}).get("color") if isinstance(core.get("clothes"), dict) else None
        if ch and color:
            k = key_for(ch, color)
            if k:
                state["colors"][ch["type_name"]] = k
        applied.append(f"{(V.SLOTS.get('clothes') or {}).get('label') or 'clothes'}: kept (the concept does not ask for a bare torso)")
    return {"applied": applied, "skipped": skipped}


# ------------------------------------------------------------------ gap check + one repair round
_W = r"\b"
FEATURE_SLOTS = [
    (r"\b(dress|gown|kimono)\b", ["dress"], "dress"),
    (r"\b(plate|armou?r|cuirass|breastplate)\b", ["armour", "chainmail"], "body armour"),
    (r"\bchainmail|mail shirt\b", ["chainmail", "armour"], "chainmail"),
    (r"\bshield\b", ["shield"], "shield"),
    (r"\bwing(s|ed)?\b", ["wings"], "wings"),
    (r"\bhorn(s|ed)?\b(?! helm)", ["horns", "hat"], "horns"),
    (r"\btail(ed)?\b", ["tail"], "tail"),
    (r"\beye ?patch\b", ["facial_eyes"], "eyepatch"),
    (r"\bmask(ed)?\b", ["facial_mask"], "mask"),
    (r"\b(cape|cloak)\b", ["cape", "jacket"], "cape or cloak"),
    (r"\b(hat|hood(ed)?|helm|helmet|crown|tiara|cap|headdress)\b", ["hat", "bandana"], "headwear"),
    (r"\bbeard(ed)?\b", ["beard"], "beard"),
    (r"\b(mustache|moustache)\b", ["mustache"], "mustache"),
    (r"\b(elf|elven|elvish)\b", ["ears"], "elven ears"),
    (r"\bpeg ?leg\b", ["prosthesis_leg"], "peg leg"),
    (r"\bhook(ed)? hand|\bhook\b", ["prosthesis_hand"], "hook hand"),
    (r"\b(backpack|rucksack)\b", ["backpack"], "backpack"),
    (r"\bquiver\b", ["quiver"], "quiver"),
    (r"\b(gloves?|gauntlets?)\b", ["gloves"], "gloves"),
    (r"\b(necklace|amulet|pendant)\b", ["necklace", "neck"], "necklace"),
    (r"\bbelt\b", ["belt"], "belt"),
    (r"\b(sword|axe|bow|spear|staff|dagger|knife|mace|hammer|wand|katana|trident|scythe|whip|halberd|flail|club|cutlass|rapier|saber|sabre|scimitar|hoe|pickaxe|crossbow|slingshot|boomerang|pitchfork|lance|glaive)\b", ["weapon"], "weapon"),
]
FEATURE_SLOTS = [(re.compile(r, re.A), s, l) for r, s, l in FEATURE_SLOTS]


def design_gaps(concept: str, d) -> list:
    """what the concept (and the model's own checklist) asks for that the design leaves empty"""
    if not isinstance(d, dict):
        return []
    filled = set()
    for slot, v in (d.get("core") or {}).items():
        if v and v != NONE and not (isinstance(v, dict) and v.get("item") == NONE):
            filled.add(slot)
    for e in d.get("extras") or []:
        if isinstance(e, dict) and e.get("slot"):
            filled.add(e["slot"])
    text = f"{concept} . {' . '.join(d.get('features') or [])}".lower()
    gaps = []
    for rx, slots, label in FEATURE_SLOTS:
        m = rx.search(text)
        if not m or any(s in filled for s in slots):
            continue
        before = text[max(0, m.start() - 12): m.start()]
        if re.search(r"\b(no|without|lost|missing)\s+(\w+\s)?$", before, re.A):
            continue  # "no shield", "without a hat"
        gaps.append({"label": label, "slot": slots[0], "word": m.group(0)})
    return gaps


def design_repair_messages(messages: list, answer: str, gaps: list) -> list:
    """follow-up turn asking the model to fix exactly the gaps found"""
    want = "; ".join(f"{g['label']} (the concept says \"{g['word']}\"; add it to \"{g['slot']}\")" for g in gaps)
    return [*messages, {"role": "assistant", "content": answer}, {
        "role": "user",
        "content": f"Your design is missing: {want}. Return the complete corrected JSON with every feature present. Keep everything else that already fits.",
    }]
