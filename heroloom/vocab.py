# Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
"""Descriptive vocabulary: maps the raw LPC catalog to natural-language phrases and Stable Diffusion tags.

Python port of app/vocab.js. All data lives in content/ and is compiled to data/content.json; the module-level
containers below are filled in place by apply_content(), so other modules import them once and always see the
current content. Only logic (and BODY_TYPE_INFO, which the generator's safety rules depend on) stays in code.
"""
from __future__ import annotations

import json
import re

from .jsutil import js_re, js_str

# ------------------------------------------------------------------ containers (filled by apply_content)
GROUPS: list = []            # [{id, label, icon}]
SLOTS: dict = {}             # type_name → {label, group, noun, prob, nounWords, parent}
CHILD_OF: dict = {}          # child slot → parent slot
EXPRESSIONS: dict = {}       # id → [prose, tags]
POSES: dict = {}             # animation id → [prose, tags]
DIRECTIONS: dict = {}        # up/down/left/right → [prose, tags]
ART_STYLES: dict = {}        # id → {label, tags, prose, neg}
FRAMINGS: dict = {}
BACKGROUNDS: dict = {}
LIGHTING: dict = {}
COLOR_MOODS: dict = {}
CAMERAS: dict = {}
STYLE_MODIFIERS: dict = {}   # id → {label, options: {id: {label, tags}}}
MODELS: dict = {}
NEG_PRESETS: dict = {}
EMBEDDINGS: list = []        # names
THEMES: dict = {}            # id → {label, slots: {slot: Pattern}}
SIZE_PRESETS: list = []      # [{group, sizes: [[w, h]]}]
TRAITS: dict = {}            # id → {label, section, options: {id: {label, prose, tags, neg}}}
ROLES: list = []             # role strings
CHARACTER_PRESETS: dict = {}
COMFY_PRESETS: dict = {}     # id → {name, desc, match: {k: Pattern}, loras: [{re, model, clip}], …}
LLM_TASKS: dict = {}         # id → {label, hint, output, schema, join, apply, input, system, template, …}
WORKFLOWS: list = []         # [{file, name, description, family, mode, …}]
CONTENT: dict = {"system": "", "sources": {}, "stats": {}, "loaded": False}

_ITEM_PHRASE: dict = {}
_HAIR_PHRASE: dict = {}
_HAIR_RULES: list = []       # [(Pattern, tag)]
_SPECIES: list = []          # [(Pattern, species, tag, anthro)]
_COLOR_WORDS: dict = {}
_SKIN_WORDS: dict = {}
_SKIN_TAGS: dict = {}
_NAMED: dict = {}


def _reset(o):
    o.clear()
    return o


def _re(src: str) -> re.Pattern:
    return js_re(src, "i")


def apply_content(content: dict) -> None:
    """Fill every container from a compiled data/content.json object. Safe to call again (hot reload)."""
    K = (content or {}).get("kinds") or {}

    def kind(name):
        return K.get(name) or {}

    def pair(target, src):
        _reset(target)
        for id_, e in src.items():
            target[id_] = [e.get("prose"), e.get("tags")]

    def copy(target, src):
        _reset(target)
        for id_, e in src.items():
            target[id_] = {k: v for k, v in e.items() if k != "order"}

    _reset(GROUPS).extend({"id": id_, "label": g.get("label"), "icon": g.get("icon") or ""} for id_, g in kind("groups").items())
    _reset(SLOTS)
    _reset(CHILD_OF)
    for id_, s in kind("slots").items():
        SLOTS[id_] = {"label": s.get("label"), "group": s.get("group"), "noun": s.get("noun") or "",
                      "prob": s["prob"] if s.get("prob") is not None else 0.3,
                      "nounWords": s.get("nounWords") or None, "parent": s.get("parent") or None}
        if s.get("parent"):
            CHILD_OF[id_] = s["parent"]
    pair(EXPRESSIONS, kind("expressions"))
    pair(POSES, kind("poses"))
    pair(DIRECTIONS, kind("directions"))
    copy(ART_STYLES, kind("styles"))
    copy(FRAMINGS, kind("framings"))
    copy(BACKGROUNDS, kind("backgrounds"))
    copy(LIGHTING, kind("lighting"))
    copy(COLOR_MOODS, kind("color-moods"))
    copy(CAMERAS, kind("cameras"))
    copy(STYLE_MODIFIERS, kind("style-modifiers"))
    copy(MODELS, kind("models"))
    copy(NEG_PRESETS, kind("negative-presets"))
    _reset(EMBEDDINGS).extend(kind("embeddings").keys())
    _reset(THEMES)
    for id_, t in kind("themes").items():
        THEMES[id_] = {"label": t.get("label"), "slots": {s: _re(r) for s, r in (t.get("slots") or {}).items()}}
    _reset(SIZE_PRESETS).extend({"group": s.get("group"), "sizes": s.get("sizes")} for s in kind("sizes").values())
    copy(TRAITS, kind("traits"))
    _reset(ROLES).extend(r.get("label") for r in kind("roles").values())
    copy(CHARACTER_PRESETS, kind("character-presets"))
    _reset(COMFY_PRESETS)
    for id_, p in kind("comfy-presets").items():
        e = dict(p)
        e["match"] = {k: _re(r) for k, r in (p.get("match") or {}).items()}
        e["loras"] = [{"re": _re(l["match"]), "model": l.get("model", 1) if l.get("model") is not None else 1,
                       "clip": l.get("clip", 1) if l.get("clip") is not None else 1} for l in p["loras"]] if p.get("loras") else None
        COMFY_PRESETS[id_] = e
    copy(LLM_TASKS, kind("llm-tasks"))
    _reset(WORKFLOWS).extend((content or {}).get("workflows") or [])

    _reset(_ITEM_PHRASE).update(kind("item-phrases"))
    _reset(_HAIR_PHRASE).update(kind("hair-phrases"))
    _reset(_HAIR_RULES).extend((_re(r["match"]), r["tags"]) for r in kind("hair-tags").values())
    _reset(_SPECIES).extend((_re(s["match"]), s["species"], s["tag"], bool(s.get("anthro"))) for s in kind("species").values())
    _reset(_COLOR_WORDS).update(kind("color-words"))
    _reset(_SKIN_WORDS).update(kind("skin-words"))
    _reset(_SKIN_TAGS).update(kind("skin-tags"))
    _reset(_NAMED).update(kind("named-colors"))

    CONTENT["system"] = (content or {}).get("system") or ""
    CONTENT["sources"] = (content or {}).get("sources") or {}
    CONTENT["stats"] = (content or {}).get("stats") or {}
    CONTENT["loaded"] = True


# ------------------------------------------------------------------ slots
_TOP_GROUP = {"arms": "arms", "body": "body", "feet": "feet", "hair": "hair", "head": "head", "headwear": "headwear",
              "legs": "legs", "tools": "gear", "torso": "torso", "weapons": "gear"}


def slot_info(type_name: str, fallback_top: str | None = None) -> dict:
    if type_name in SLOTS:
        return SLOTS[type_name]
    return {"label": title_case(type_name.replace("_", " ")), "group": _TOP_GROUP.get(fallback_top or "", "extras"),
            "noun": "", "prob": 0.1, "nounWords": None, "parent": None}


# ------------------------------------------------------------------ helpers
_WORD_START = re.compile(r"\b\w", re.A)


def title_case(s: str) -> str:
    return _WORD_START.sub(lambda m: m.group(0).upper(), s)


def cap(s: str) -> str:
    return s[0].upper() + s[1:] if s else s


_NO_ARTICLE = re.compile(r"(glasses|shades|pants|leggings|boots|shoes|gloves|bracers|cuffs|earrings|horns|fins|ears|hooves|sandals|slippers|socks|suspenders|overalls|bandages|sleeves|straps|buckles|ghillies|shorts|pantaloons|hose|wings|pauldrons|epaulets|tears|wrinkles|eyebrows|greaves|sabatons|toes|arrows|ammunition|chainmail|armour|pockets|lapels|spots|edging|texture|trim)$", re.I)
_VOWEL = re.compile(r"^[aeiou]", re.I)
_CONSONANT_SOUND = re.compile(r"^(one|uni|eu|u[bcfhjkqrst][aeiou])", re.I)


def article(phrase: str) -> str:
    if not phrase:
        return ""
    # plural / mass nouns take no article
    if _NO_ARTICLE.search(phrase):
        return phrase
    return ("an " if _VOWEL.search(phrase) and not _CONSONANT_SOUND.search(phrase) else "a ") + phrase


def list_join(arr, conj: str = "and") -> str:
    a = [x for x in arr if x]
    if len(a) <= 1:
        return a[0] if a else ""
    if len(a) == 2:
        return f"{a[0]} {conj} {a[1]}"
    return f"{', '.join(a[:-1])}, {conj} {a[-1]}"


# ------------------------------------------------------------------ item phrases (content/item-phrases)
def clean_name(name: str) -> str:
    s = name.lower()
    s = s.replace("(alt colors)", "")
    s = re.sub(r"\balt\b", "", s, flags=re.A)
    s = re.sub(r"\brevised\b", "", s, flags=re.A)
    s = re.sub(r"\boriginal\b", "", s, flags=re.A)
    s = s.replace("w/", "with ")
    s = re.sub(r"\bxlong\b", "extra-long", s, flags=re.A)
    s = re.sub(r"\btshirt\b", "t-shirt", s, flags=re.A)
    s = re.sub(r"\blongsleeves?\b", "long-sleeved", s, flags=re.A)
    s = re.sub(r"\bshortsleeves?\b", "short-sleeved", s, flags=re.A)
    s = re.sub(r"\bvneck\b", "v-neck", s, flags=re.A)
    s = re.sub(r"\b\d+\b", "", s, flags=re.A)
    s = re.sub(r"\s+", " ", s).strip()
    return s


_SLEEVE = re.compile(r"^(long-sleeved|short-sleeved|sleeveless)( |$)")


def item_phrase(item: dict) -> str:
    """noun phrase for an item (no color, no article)."""
    key = f"{item['type_name']}:{item['name']}"
    if key in _ITEM_PHRASE:
        return _ITEM_PHRASE[key]
    if item["name"] in _ITEM_PHRASE:
        return _ITEM_PHRASE[item["name"]]
    slot = SLOTS.get(item["type_name"]) or {}
    p = clean_name(item["name"])
    if item["type_name"] == "shield_pattern":
        return f"heraldic {re.sub(r'^revised_', '', p, count=1).replace('_', ' ')} design"
    if _SLEEVE.search(p) and item["type_name"] == "clothes":
        rest = re.sub(r"^(long-sleeved|short-sleeved|sleeveless)\s*", "", p, count=1)
        kind = re.match(r"^(long-sleeved|short-sleeved|sleeveless)", p).group(0)
        return f"{rest + ' ' if rest else ''}{kind} shirt".strip()
    if p == "mustache":
        return "mustache"
    if item["type_name"] == "clothes":
        p = re.sub(r"^(t-shirt|polo) (.+)$", r"\2 \1", p, count=1)
    words = slot.get("nounWords") or ([slot["noun"]] if slot.get("noun") else [])
    if slot.get("noun") and not any(w in p for w in words):
        p = f"{p} {slot['noun']}"
    return p.strip()


# ------------------------------------------------------------------ hair (content/hair-tags, content/hair-phrases)
def hair_tags(item: dict) -> list:
    n = item["name"].lower()
    tags: list = []
    for rx, t in _HAIR_RULES:
        if rx.search(n) and t not in tags:
            tags.append(t)
    if not any(re.search(r"long|short|bob|cut|afro|balding|shoulder", t) for t in tags):
        cat = "/".join(item["category"])
        if re.search(r"/?long|xlong", cat):
            tags.append("long hair")
        elif "short" in cat:
            tags.append("short hair")
    return tags


def hair_phrase(item: dict) -> str:
    n = clean_name(item["name"])
    side = re.match(r"^(left|right) ", n)
    if side:
        rest = re.sub(r"\bbang\b", "fringe", n[len(side.group(0)):], count=1, flags=re.A)
        return f"{rest} lock falling on the {side.group(1)}"
    if n.endswith(" extra-long"):
        n = "extra-long " + n[: -len(" extra-long")]
    if n in _HAIR_PHRASE:
        return _HAIR_PHRASE[n]
    return n if re.search(r"hair|cut|style|braid|bun|knot|tail|locks|afro|mohawk|fade|curls|bangs|twists|cornrows", n) else f"{n} hairstyle"


# ------------------------------------------------------------------ species from head (content/species)
def species_from_head(item: dict | None) -> dict:
    if not item:
        return {"species": "human", "tag": "human", "anthro": False, "mods": []}
    n = item["name"].lower()
    for rx, species, tag, anthro in _SPECIES:
        if rx.search(n):
            mods = []
            if "elderly" in n:
                mods.append("elderly")
            if "plump" in n:
                mods.append("plump-faced")
            if "gaunt" in n:
                mods.append("gaunt")
            if "small" in n:
                mods.append("small-featured")
            if "child" in n:
                mods.append("young")
            return {"species": species, "tag": tag, "anthro": anthro, "mods": mods}
    return {"species": clean_name(item["name"]), "tag": clean_name(item["name"]), "anthro": False, "mods": []}


# Kept in code: the generator's age/safety rules (forced SFW negatives for child/teen) depend on these.
BODY_TYPE_INFO = {
    "male": {"noun": "man", "gender": "masculine", "sdSubject": "1boy", "age": "adult", "build": ""},
    "female": {"noun": "woman", "gender": "feminine", "sdSubject": "1girl", "age": "adult", "build": ""},
    "muscular": {"noun": "man", "gender": "masculine", "sdSubject": "1boy", "age": "adult", "build": "muscular, broad-shouldered"},
    "pregnant": {"noun": "woman", "gender": "feminine", "sdSubject": "1girl", "age": "adult", "build": "visibly pregnant"},
    "teen": {"noun": "teenager", "gender": "", "sdSubject": "", "age": "teen", "build": "slim, youthful"},
    "child": {"noun": "child", "gender": "", "sdSubject": "", "age": "child", "build": "small, child-sized"},
}


# ------------------------------------------------------------------ colours
def color_word(name: str) -> str:
    if not name:
        return ""
    if name in _COLOR_WORDS:
        return _COLOR_WORDS[name]
    s = re.sub(r"^(fur|base)_", "", name, count=1).replace("_", " ")
    return re.sub(r"^(light|dark|pale|deep|bright)(?=[a-z])", r"\1 ", s, count=1)


def skin_phrase(name: str, anthro: bool = False) -> str:
    """"fair skin", "brown fur", "blue skin" …"""
    if not name:
        return ""
    if name.startswith("fur_"):
        return f"{color_word(name)} fur"
    w = _SKIN_WORDS.get(name) or color_word(name)
    return f"{w} {'skin and hide' if anthro else 'skin'}"


def skin_tag(name: str) -> str:
    if not name:
        return ""
    if name.startswith("fur_"):
        return f"{color_word(name)} fur"
    return _SKIN_TAGS.get(name) or f"{_SKIN_WORDS.get(name) or color_word(name)} skin"


def _hex_rgb(h: str):
    n = int(h.replace("#", ""), 16)
    return (n >> 16) & 255, (n >> 8) & 255, n & 255


def nearest_color_name(hex_: str) -> str:
    r, g, b = _hex_rgb(hex_)
    best, bd = "", float("inf")
    for name, h in _NAMED.items():
        R, G, B = _hex_rgb(h)
        d = (r - R) ** 2 * 0.3 + (g - G) ** 2 * 0.59 + (b - B) ** 2 * 0.11
        if d < bd:
            bd, best = d, name
    return best


# ------------------------------------------------------------------ expressions
def expression_for(item: dict | None):
    if not item:
        return None
    k = re.sub(r" alt$", "", item["name"].lower(), count=1)
    return EXPRESSIONS.get(k) or [clean_name(item["name"]), clean_name(item["name"])]


# ------------------------------------------------------------------ sizes
def size_label(w: int, h: int) -> str:
    from math import gcd
    d = gcd(w, h)
    return f"{w}×{h} · {w // d}:{h // d} · {w * h / 1e6:.2f} MP"


# ------------------------------------------------------------------ prompt templates (content/llm-tasks/*.md)
_BLOCK = re.compile(r"\{\{#(if|unless)\s+([\w.]+)\s*\}\}((?:(?!\{\{#(?:if|unless)\s)[\s\S])*?)\{\{/\1\}\}", re.A)
_VAR = re.compile(r"\{\{\s*([\w.]+)\s*\}\}", re.A)


def style_modifier_groups(scene: dict) -> list:
    """The style-modifier selects the scene's art style offers: [{id, label, options}]."""
    st = ART_STYLES.get(scene.get("style")) or {}
    return [{"id": m, **STYLE_MODIFIERS[m]} for m in (st.get("modifiers") or []) if m in STYLE_MODIFIERS]


def style_modifier_tags(scene: dict) -> list:
    """Tags of the chosen style-modifier options, in the order the style lists them."""
    mods = scene.get("styleMods") or {}
    out = []
    for g in style_modifier_groups(scene):
        o = g["options"].get(mods.get(g["id"])) if isinstance(mods.get(g["id"]), str) else None
        if o and o.get("tags"):
            out.append(o["tags"])
    return out


def render_template(tpl: str, vars_: dict) -> str:
    """Tiny Mustache-like renderer used for LLM task prompts.
      {{name}}                         value (objects are JSON-stringified)
      {{#if name}}…{{else}}…{{/if}}    conditional (nestable); {{#unless name}}…{{/unless}} is the inverse
      {{a.b}}                          dotted paths
    """
    def get(path):
        o = vars_
        for k in path.split("."):
            if o is None:
                return None
            o = o.get(k) if isinstance(o, dict) else getattr(o, k, None)
        return o() if callable(o) else o

    def truthy(v):
        return len(v) > 0 if isinstance(v, list) else bool(v)

    def block(m):
        kind, name, body = m.group(1), m.group(2), m.group(3)
        yes, _, no = body.partition("{{else}}")
        return yes if truthy(get(name)) == (kind == "if") else no

    s = tpl
    while True:
        prev = s
        s = _BLOCK.sub(block, s)
        if s == prev:
            break

    def var(m):
        v = get(m.group(1))
        if v is None:
            return ""
        if isinstance(v, (dict, list)):
            return json.dumps(v, indent=2, ensure_ascii=False)
        return js_str(v)

    s = _VAR.sub(var, s)
    return re.sub(r"\n{3,}", "\n\n", s).strip()
