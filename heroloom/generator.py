# Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
"""Turns a character state into descriptions and Stable Diffusion prompts. Python port of app/generator.js.

Safety is enforced here: child and teen characters always get SFW negatives.
"""
from __future__ import annotations

import math
import re

from . import vocab as V
from .vocab import article, cap, list_join
from .jsutil import js_re, js_round, js_str, to_fixed
from .model import (availability, channel_source_colors, item_channel_keys, key_colors, key_name, provided_tags,
                    selected_items)


def _first_upper(s: str) -> str:
    return s[0].upper() + s[1:] if s else s


# ------------------------------------------------------------------ item colour words
def channel_color_word(ix, ch: dict, key, detail: str) -> str:
    name = key_name(key)
    if name:
        word = re.sub(r" skin$", "", V.skin_phrase(name), count=1) if ch["material"] == "body" and ch.get("type_name") in ("body", "head") else V.color_word(name)
    else:
        src = channel_source_colors(ix.cat, ch)
        word = V.nearest_color_name(src[min(len(src) - 1, len(src) // 2)]) if src else ""
    if ch["material"] == "wood" and word and "wood" not in word:
        word = f"{word}-wood"
    if detail == "detailed" and word:
        cols = (key_colors(ix.cat, key) if name else channel_source_colors(ix.cat, ch)) or []
        mid = cols[min(len(cols) - 1, 3)] if cols else None
        if mid:
            word = f"{word} ({mid.lower()})"
    return word


def describe_item(ix, state: dict, item: dict, sel: dict, opts: dict | None = None) -> dict:
    """{phrase, tag, color, extras[]} for one selected item"""
    opts = opts or {}
    include_colors = opts["includeColors"] if opts.get("includeColors") is not None else state["prompt"]["includeColors"]
    detail = opts.get("detail") or "standard"
    is_hair = item["type_name"] in ("hair", "hairextl", "hairextr", "ponytail", "updo")
    base = V.hair_phrase(item) if is_hair else V.item_phrase(item)
    color = ""
    tag_color = ""
    extras: list = []
    extra_tags: list = []
    vname = (sel.get("variant") or "").lower().replace("_", " ")
    own_name = item["name"].lower() + " " + item["id"].lower().replace("_", " ")
    if item["variants"] and vname and vname.split(" ")[0] not in own_name and not re.match(r"^\d", vname):
        v = sel["variant"]
        color = f"{V.color_word(v)}-furred" if v.startswith("fur_") else V.color_word(v)
        tag_color = color
    for i, k in enumerate(item_channel_keys(ix, state, item)):
        ch, key = k["ch"], k["key"]
        if i == 0:
            if item.get("matchBodyColor") and ch["material"] == "body":
                continue  # skin-coloured parts are covered by the skin sentence
            color = channel_color_word(ix, ch, key, detail)
            tag_color = channel_color_word(ix, ch, key, "standard")
        elif ch["material"] not in ("eye", "body"):
            label = re.sub(r" color$", "", (ch.get("label") or ch["type_name"].replace("_", " ")).lower(), count=1)
            w = channel_color_word(ix, ch, key, detail)
            wt = channel_color_word(ix, ch, key, "standard")
            if w:
                extras.append(f"{w} {label}")
                extra_tags.append(f"{wt} {label}")
    if not include_colors:
        color = tag_color = ""
        extras, extra_tags = [], []
    phrase = " ".join(x for x in (color, base) if x) + (f" with {list_join(extras)}" if extras else "")
    tag = " ".join(x for x in (tag_color, base) if x)
    return {"phrase": phrase.strip(), "tag": tag.strip(), "extraTags": extra_tags, "extras": extras, "base": base, "color": color}


# ------------------------------------------------------------------ weights
def weight_tag(tag: str, w, syntax: str) -> str:
    if not tag:
        return ""
    if not w or abs(w - 1) < 0.001 or syntax == "none":
        return tag
    if syntax == "nai":
        n = js_round(math.log(w) / math.log(1.05))
        return "{" * n + tag + "}" * n if n > 0 else "[" * -n + tag + "]" * -n
    return f"({tag}:{re.sub(r'0$', '', to_fixed(float(w), 2), count=1)})"


_TOKEN = re.compile(r"[a-z]+|\d+|[^\s\w]", re.I | re.A)


def approx_tokens(text: str) -> int:
    return sum(2 if len(w) > 8 else 1 for w in _TOKEN.findall(text))


# ------------------------------------------------------------------ analysis
def _analyze(ix, state: dict) -> dict:
    tags0 = provided_tags(ix, state)
    sel = [s for s in selected_items(ix, state) if availability(ix, state, s["item"], tags0).get("kind") != "parent"]
    by = {s["slot"]: s for s in sel}
    tags = provided_tags(ix, state)
    unavailable = [s["slot"] for s in sel if not availability(ix, state, s["item"], tags)["ok"]]
    head = by["head"]["item"] if "head" in by else None
    sp = V.species_from_head(head)
    bt = V.BODY_TYPE_INFO[state["bodyType"]]
    id_ = state["identity"]
    body_item = by["body"]["item"] if "body" in by else None
    if body_item and re.search("skeleton", body_item["name"], re.I):
        sp.update(species="skeleton", tag="skeleton, bones", anthro=False)
    if body_item and re.search("zombie", body_item["name"], re.I) and sp["species"] == "human":
        sp.update(species="zombie", tag="zombie, undead")
    gender = id_["gender"] if id_["gender"] != "auto" else bt["gender"]
    age = id_["age"] if id_["age"] != "auto" else ("elderly" if "elderly" in (sp.get("mods") or []) else bt["age"])
    skin_key = state["colors"].get("body")
    if skin_key is None:
        skin_key = ""
    body_sel = state["slots"].get("body") or {}
    skin_name = key_name(skin_key) or (body_sel.get("variant") if body_item and body_item["variants"] else "")
    eyes_key = None
    for s in sel:
        for k in item_channel_keys(ix, state, s["item"]):
            if k["ch"]["material"] == "eye":
                eyes_key = k["key"]
                break
        else:
            continue
        break
    return {"sel": sel, "by": by, "unavailable": unavailable, "head": head, "sp": sp, "bt": bt, "id": id_, "gender": gender,
            "age": age, "skinName": skin_name, "eyesKey": eyes_key}


def subject_noun(a: dict):
    age, gender, sp, bt = a["age"], a["gender"], a["sp"], a["bt"]
    g = {"feminine": "female", "masculine": "male", "androgynous": "androgynous"}.get(gender, "")
    human = sp["species"] == "human"
    kid = "child" if age == "child" else "teenager" if age == "teen" else ""
    if human:
        if kid:
            return ["girl" if g == "female" else "boy" if g == "male" else kid, kid]
        if gender == "androgynous":
            return ["person", "androgynous person"]
        return ["woman" if gender == "feminine" else "man" if gender == "masculine" else bt["noun"], ""]
    return [sp["species"], " ".join(x for x in (g, kid) if x)]


AGE_WORD = {"child": "young", "teen": "teenage", "young adult": "young", "adult": "", "middle-aged": "middle-aged", "elderly": "elderly", "ancient": "ancient"}


# ------------------------------------------------------------------ prose
def selected_traits(state: dict) -> list:
    """Selected extra traits (content/traits) → [{id, trait, option, opt}]"""
    out = []
    for id_, o in (state.get("traits") or {}).items():
        t = V.TRAITS.get(id_)
        if o and t and (t.get("options") or {}).get(o):
            out.append({"id": id_, "trait": t, "option": o, "opt": t["options"][o]})
    return out


_BG_LEAD = ("in ", "on ", "against", "inside", "among", "beneath", "amid", "deep")


def describe(ix, state: dict) -> dict:
    a = _analyze(ix, state)
    P = state["prompt"]
    detail = P["detail"]
    by = a["by"]

    def d(slot):
        return describe_item(ix, state, by[slot]["item"], by[slot]["sel"], {"detail": detail}) if slot in by else None

    def has(slot):
        return slot in by

    name = a["id"]["name"].strip()
    noun, qual = subject_noun(a)
    they = "She" if a["gender"] == "feminine" else "He" if a["gender"] == "masculine" else "They"
    their = "her" if they == "She" else "his" if they == "He" else "their"
    is_ = "are" if they == "They" else "is"
    has_ = "have" if they == "They" else "has"
    wears = "wear" if they == "They" else "wears"
    carries = "carry" if they == "They" else "carries"
    they_wear = "they wear" if they == "They" else they.lower() + " wears"

    # ---- opening
    adjs = []
    if AGE_WORD.get(a["age"]):
        adjs.append(AGE_WORD[a["age"]])
    if a["id"]["height"]:
        adjs.append(a["id"]["height"])
    if a["id"]["build"]:
        adjs.append(a["id"]["build"])
    elif a["bt"]["build"] and state["bodyType"] not in ("teen", "child"):
        adjs.append(a["bt"]["build"])
    for m in a["sp"].get("mods") or []:
        if m not in ("elderly", "young") and m not in adjs:
            adjs.append(m)
    if qual and not re.search(r"teen|child", qual):
        adjs.append(qual)
    role = a["id"]["role"].strip()
    subject = re.sub(r"^,?\s*", "", f"{', '.join(adjs)} {noun}", count=1).strip()
    if name:
        opening = f"{name} is {article(subject)}{', ' + _role_clause(role) if role else ''}"
    else:
        opening = _first_upper(f"{cap(article(subject))}{', ' + _role_clause(role) if role else ''}")

    paras = []
    intro = []
    skin = V.skin_phrase(a["skinName"], a["sp"]["anthro"]) if a["skinName"] else ""
    intro.append(f"{opening}{' with ' + skin if skin else ''}.")
    if a["sp"]["species"] != "human" and a["head"]:
        head_word = V.item_phrase(a["head"]) or a["sp"]["species"]
        if a["sp"]["anthro"]:
            intro.append(f"{they} {has_} the head of {article(re.sub(r' (male|female|child)$', '', head_word, count=1))}, with a pronounced muzzle and animal features.")
    if has("body") and re.search(r"skeleton|zombie", by["body"]["item"]["name"], re.I):
        intro.append(f"{_first_upper(their)} body is {d('body')['base']}.")
    if a["id"]["personality"].strip():
        intro.append(f"{they} come{'' if they == 'They' else 's'} across as {re.sub(r'[.]$', '', a['id']['personality'].strip(), count=1)}.")
    paras.append(" ".join(intro))

    # ---- face & head
    face = []
    eye_word = channel_color_word(ix, {"material": "eye", "source": None, "base": None}, a["eyesKey"], detail) if a["eyesKey"] is not None else ""
    if has("eyes"):
        face.append(f"{_first_upper(their)} face is dominated by {article(d('eyes')['phrase'])}.")
    elif eye_word:
        face.append(f"{cap(their)} eyes are {eye_word}.")
    expr_item = by["expression"]["item"] if "expression" in by else None
    expr = V.expression_for(expr_item)
    feats = []
    if has("eyebrows"):
        feats.append(d("eyebrows")["base"])
    if has("nose"):
        feats.append(article(d("nose")["base"]))
    if has("ears"):
        feats.append(d("ears")["phrase"])
    if has("furry_ears"):
        feats.append(d("furry_ears")["phrase"])
    if has("horns"):
        feats.append(d("horns")["phrase"])
    if has("fins"):
        feats.append(article(d("fins")["phrase"]))
    if has("wrinkles"):
        feats.append("deeply lined, wrinkled skin")
    if feats:
        face.append(f"{they} {has_} {list_join(feats)}.")
    expr_text = [x for x in ((expr[0] if expr else None), "tears streaming down the cheeks" if has("expression_crying") else "") if x]
    if state["scene"]["mood"].strip():
        expr_text.append(state["scene"]["mood"].strip())
    if expr_text:
        face.append(f"{cap(their)} face shows {list_join(expr_text)}.")
    traits = selected_traits(state)

    def tr(section):
        return [t["opt"].get("prose") for t in traits if (t["trait"].get("section") or "body") == section and t["opt"].get("prose")]

    if tr("face"):
        face.append(f"{they} {has_} {list_join(tr('face'))}.")
    if face:
        paras.append(" ".join(face))

    # ---- hair
    hair = []
    if has("hair"):
        h = d("hair")
        hname = by["hair"]["item"]["name"]
        bald = re.search(r"balding|buzz", hname, re.I)
        hc = h["color"] + " " if h["color"] else ""
        if bald:
            hair.append(f"{cap(their)} {hc}hair is {'buzzed close to the scalp' if re.search('buzz', hname, re.I) else 'thinning to a balding crown'}.")
        else:
            hair.append(f"{cap(their)} {hc}hair is worn in {article(h['base'])}{' with ' + list_join(h['extras']) if h['extras'] else ''}.")
    elif not has("hat") and a["sp"]["species"] == "human":
        hair.append(f"{they} {is_} bald.")
    ext = [article(d(s)["phrase"]) for s in ("hairextl", "hairextr", "ponytail", "updo", "hairtie") if has(s)]
    if ext:
        hair.append(f"{cap(their)} hair is accented with {list_join(ext)}.")
    fh = [article(re.sub(r" beard$", " beard", d(s)["phrase"], count=1)) for s in ("beard", "mustache") if has(s)]
    if fh:
        hair.append(f"{they} {has_} {list_join(fh)}.")
    if hair:
        paras.append(" ".join(hair))

    def subs(parent):
        return [d(c)["phrase"] for c, p in V.CHILD_OF.items() if p == parent and has(c)]

    # ---- outfit
    outfit = []
    head = []
    for s in ("hat", "bandana", "headcover"):
        if has(s):
            sub = subs(s)
            head.append(article(d(s)["phrase"]) + (f" adorned with {list_join([article(x) for x in sub])}" if sub else ""))
    if head:
        outfit.append(f"On {their} head {they_wear} {list_join(head)}.")
    face_acc = [article(d(s)["phrase"]) for s in ("facial_eyes", "facial_mask", "facial_left", "facial_right") if has(s)]
    if face_acc:
        outfit.append(f"{they} {wears} {list_join(face_acc)}.")
    torso = []
    for s in ("dress", "clothes", "vest", "overalls", "chainmail", "armour", "jacket", "sleeves", "bandages"):
        if has(s):
            sub = subs(s)
            torso.append(article(d(s)["phrase"]) + (f" with {list_join(sub)}" if sub else ""))
    if torso:
        outfit.append(f"{they} {wears} {list_join(torso)}.")
    arms = [article(d(s)["phrase"]) for s in ("arms", "bauldron", "shoulders", "bracers", "wrists", "gloves", "ring") if has(s)]
    if arms:
        outfit.append(f"{cap(their)} arms are fitted with {list_join(arms)}.")
    waist = []
    for s in ("belt", "sash", "buckles", "apron"):
        if has(s):
            sub = subs(s)
            waist.append(article(d(s)["phrase"]) + (f" tied with {list_join([article(x) for x in sub])}" if sub else ""))
    if waist:
        outfit.append(f"At the waist {they_wear} {list_join(waist)}.")
    lower = []
    if has("legs"):
        lower.append(article(d("legs")["phrase"]))
    if has("socks"):
        lower.append(d("socks")["phrase"])
    if has("shoes"):
        lower.append(d("shoes")["phrase"] + (f" with {d('shoes_toe')['phrase']}" if has("shoes_toe") else ""))
    if lower:
        outfit.append(f"Below, {they_wear} {list_join(lower)}.")
    neck = [article(d(s)["phrase"]) for s in ("neck", "necklace", "charm", "earrings", "earring_left", "earring_right") if has(s)]
    if neck:
        outfit.append(f"{cap(their)} jewelry and neckwear include {list_join(neck)}.")
    if has("cape"):
        outfit.append(f"{cap(article(d('cape')['phrase']))}{' with ' + d('cape_trim')['phrase'] if has('cape_trim') else ''} hangs from {their} shoulders.")
    if outfit:
        paras.append(" ".join(outfit))

    # ---- gear & body extras
    gear = []
    if has("weapon"):
        sub = [article(d(s)["phrase"]) for s in ("weapon_magic_crystal", "ammo") if has(s)]
        gear.append(f"{they} {carries} {article(d('weapon')['phrase'])}{' set with ' + list_join(sub) if sub else ''}")
    if has("shield"):
        sub = [d(s)["phrase"] for s in ("shield_trim", "shield_pattern", "shield_paint") if has(s)]
        lead = "and" if has("weapon") else f"{they} {carries}"
        gear.append(f"{lead} {article(d('shield')['phrase'])}{' bearing ' + list_join([article(x) for x in sub]) if sub else ''}")
    if gear:
        paras.append(" ".join(gear) + ".")
    back = []
    for s in ("backpack", "quiver"):
        if has(s):
            sub = [d(c)["phrase"] for c in ("backpack_straps", "cargo") if s == "backpack" and has(c)]
            back.append(article(d(s)["phrase"]) + (f" loaded with {list_join([article(x) for x in sub])}" if sub else ""))
    body = []
    if has("wings"):
        marks_w = [s for s in ("wings_dots", "wings_edge") if has(s)]
        body.append(f"{article(d('wings')['phrase'])}{' marked with ' + list_join([d(s)['phrase'] for s in marks_w]) if marks_w else ''}")
    if has("tail"):
        body.append(article(d("tail")["phrase"]))
    body_text = []
    if back:
        body_text.append(f"On {their} back {'they carry' if they == 'They' else they.lower() + ' carries'} {list_join(back)}.")
    if body:
        body_text.append(f"{they} {has_} {list_join(body)}.")
    marks = [_wound_phrase(s) for s in ("wound_arm", "wound_brain", "wound_eye_left", "wound_eye_right", "wound_mouth", "wound_ribs") if has(s)]
    if has("prosthesis_hand"):
        marks.append(article(d("prosthesis_hand")["phrase"]))
    if has("prosthesis_leg"):
        marks.append(article(d("prosthesis_leg")["phrase"]))
    if marks:
        body_text.append(f"{they} {has_} {list_join(marks)}.")
    if has("wheelchair"):
        body_text.append(f"{they} {is_} seated in {article(d('wheelchair')['phrase'])}.")
    if tr("body"):
        body_text.append(f"{they} {has_} {list_join(tr('body'))}.")
    if tr("aura"):
        body_text.append(f"{they} {is_} surrounded by {list_join(tr('aura'))}.")
    for p in tr("style"):
        p = re.sub(r"^Their\b", cap(their), p, count=1, flags=re.A)
        p = re.sub(r"^They are\b", f"{they} {is_}", p, count=1, flags=re.A)
        p = re.sub(r"^They\b", they, p, count=1, flags=re.A)
        body_text.append(p)
    if a["id"]["marks"].strip():
        m = a["id"]["marks"].strip()
        body_text.append(cap(m if m.endswith(".") else m + "."))
    if body_text:
        paras.append(" ".join(body_text))

    # ---- pose & scene
    sc = state["scene"]
    scene = []
    pose = (V.POSES.get(sc["animation"]) or [None])[0]
    dir_ = (V.DIRECTIONS.get(sc["direction"]) or [None])[0]
    fr = V.FRAMINGS.get(sc["framing"])
    if sc["framing"] in ("pose", "full", "cowboy"):
        tail = f", {fr['prose']}" if fr and fr.get("prose") and sc["framing"] != "pose" else ""
        scene.append(f"{they} {is_} {', '.join(x for x in (pose, dir_) if x)}{tail}")
    elif fr and fr.get("prose"):
        scene.append(f"{they} {is_} {fr['prose']}")
    bg = sc["bgCustom"].strip() if sc["background"] == "custom" else (V.BACKGROUNDS.get(sc["background"]) or {}).get("prose")
    light = (V.LIGHTING.get(sc["lighting"]) or {}).get("prose")
    st = (V.ART_STYLES.get(sc["style"]) or {}).get("prose")
    scene_line = " ".join(scene)
    if bg:
        scene_line += f" {bg if bg.startswith(_BG_LEAD) else 'with a backdrop of ' + bg}"
    if light:
        scene_line += f", lit by {light}"
    scene_line = scene_line.strip()
    if scene_line:
        paras.append(cap(scene_line) + "." + (f" The image is {st}." if st else ""))

    if a["id"]["backstory"].strip():
        paras.append(a["id"]["backstory"].strip())

    # detail level shaping
    prose = (" " if detail == "brief" else "\n\n").join(p for p in paras if p)
    if detail == "brief":
        sentences = re.findall(r"[^.!?]+[.!?]+", prose) or [prose]
        prose = " ".join(sentences[:4]).strip()
    summary = _summary_line(ix, state, a)
    return {"prose": prose, "summary": summary, "analysis": a}


def _role_clause(role: str) -> str:
    return role if re.match(r"^(a|an|the)\s", role, re.I) else article(role.lower())


_WOUNDS = {"wound_arm": "a gashed, wounded arm", "wound_brain": "a grisly head wound", "wound_eye_left": "a wounded left eye",
           "wound_eye_right": "a wounded right eye", "wound_mouth": "a bloodied mouth", "wound_ribs": "a wound exposing the ribs"}


def _wound_phrase(s: str) -> str:
    return _WOUNDS[s]


def _summary_line(ix, state: dict, a: dict) -> str:
    by = a["by"]

    def d(slot):
        return describe_item(ix, state, by[slot]["item"], by[slot]["sel"], {"detail": "standard"}) if slot in by else None

    noun = subject_noun(a)[0]
    bits = []
    if "hair" in by:
        bits.append((d("hair")["color"] + "-haired" if d("hair")["color"] else "").strip())
    role = a["id"]["role"].strip()
    # "a chestnut-haired hedge knight", not "…man hedge knight": the role names an adult human; species and kids keep their noun
    keep_noun = not role or a["sp"]["species"] != "human" or a["age"] in ("child", "teen")
    subject = " ".join(x for x in [AGE_WORD.get(a["age"])] + bits + [noun if keep_noun else ""] if x)
    parts = []
    top = next((s for s in ("armour", "dress", "jacket", "clothes") if s in by), None)
    if top:
        parts.append(f"in {article(d(top)['tag'])}")
    if "hat" in by:
        parts.append(f"wearing {article(d('hat')['tag'])}")
    if "weapon" in by:
        parts.append(f"wielding {article(d('weapon')['tag'])}")
    nm = a["id"]["name"].strip()
    return _first_upper(f"{nm + ', ' if nm else ''}{article(subject)}{' ' + role.lower() if role else ''}{' ' + list_join(parts) if parts else ''}.")


# ------------------------------------------------------------------ SD prompts
SLOT_TAG_ORDER = [
    "hair", "hairextl", "hairextr", "ponytail", "updo", "hairtie", "beard", "mustache", "ears", "furry_ears", "horns", "fins", "eyebrows", "nose", "wrinkles", "eyes",
    "hat", "hat_trim", "hat_accessory", "hat_overlay", "hat_buckle", "accessory", "visor", "bandana", "bandana_overlay", "headcover", "headcover_rune",
    "facial_eyes", "facial_mask", "facial_left", "facial_right", "earrings", "earring_left", "earring_right", "neck", "necklace", "charm",
    "dress", "dress_sleeves", "dress_trim", "clothes", "sleeves", "vest", "overalls", "chainmail", "armour", "jacket", "jacket_trim", "jacket_collar", "jacket_pockets", "bandages",
    "cape", "cape_trim", "arms", "bauldron", "shoulders", "bracers", "wrists", "gloves", "ring", "belt", "sash", "sash_tie", "buckles", "apron",
    "legs", "socks", "shoes", "shoes_toe", "weapon", "weapon_magic_crystal", "ammo", "shield", "shield_trim", "shield_pattern", "shield_paint",
    "backpack", "backpack_straps", "cargo", "quiver", "wings", "wings_dots", "wings_edge", "tail",
    "wound_arm", "wound_brain", "wound_eye_left", "wound_eye_right", "wound_mouth", "wound_ribs", "prosthesis_hand", "prosthesis_leg", "wheelchair",
]
_SPLIT = re.compile(r"\s*,\s*")
_STYLE_VERB = re.compile(r"^rendered as |^painted as |^drawn as |^drawn in |^presented as |^illustrated like |^depicted in |^styled like |^captured as |^built as |^inked with |^painted in ")


def build_prompts(ix, state: dict, desc: dict | None = None) -> dict:
    if desc is None:
        desc = describe(ix, state)
    a = desc["analysis"]
    by = a["by"]
    P = state["prompt"]
    sc = state["scene"]
    model = V.MODELS.get(P["model"]) or V.MODELS.get("sdxl") or {}
    style = V.ART_STYLES.get(sc["style"]) or V.ART_STYLES.get("none") or {}
    tags: list = []  # [{tag, w, group}]
    seen_tags: set = set()

    def add(t, w=1, group=""):
        if t:
            for x in _SPLIT.split(js_str(t)):
                if x and x not in seen_tags:
                    seen_tags.add(x)
                    tags.append({"tag": x, "w": w, "group": group})

    kids = a["age"] in ("child", "teen")
    key_boost = 1.1 if P["emphasizeKey"] else 1

    if P["quality"] and model.get("quality"):
        add(model["quality"], 1, "quality")
    add(style.get("tags"), 1, "style")
    mod_tags = V.style_modifier_tags(sc)
    for t in mod_tags:
        add(t, 1, "style")

    # subject
    subj = []
    if not kids:
        subj.append("1girl" if a["gender"] == "feminine" else "1boy" if a["gender"] == "masculine" else "1other")
    subj.append("solo")
    if a["age"] == "child":
        subj.append("child")
    if a["age"] == "teen":
        subj.append("teenager")
    if a["age"] in ("elderly", "ancient"):
        subj.append("old")
    if a["age"] == "middle-aged":
        subj.append("middle-aged")
    if a["age"] == "adult":
        subj.append("adult")  # without it, anime checkpoints drift young for 1boy/1girl
    if a["sp"]["species"] == "human":
        if a["gender"] == "feminine" and not kids:
            subj.append("woman")
        elif a["gender"] == "masculine" and not kids:
            subj.append("man")
    for t in subj:
        add(t, 1, "subject")
    if a["sp"]["species"] != "human":
        add(a["sp"]["tag"], key_boost, "subject")
    if a["id"]["role"].strip():
        add(a["id"]["role"].strip().lower(), key_boost, "subject")
    if a["id"]["build"]:
        add(f"{a['id']['build']} build", 1, "subject")
    elif a["bt"]["build"] and not kids:
        add(a["bt"]["build"].split(",")[0], 1, "subject")
    if a["id"]["height"]:
        add(a["id"]["height"], 1, "subject")
    if a["skinName"] and P["includeColors"]:
        add(V.skin_tag(a["skinName"]), 1, "subject")

    # eyes & expression
    if a["eyesKey"] and P["includeColors"] and "eyes" not in by:
        add(f"{V.color_word(key_name(a['eyesKey'])) or V.nearest_color_name((key_colors(ix.cat, a['eyesKey']) or ['#888', '#888'])[1])} eyes", key_boost, "face")
    expr = V.expression_for(by["expression"]["item"] if "expression" in by else None)
    if expr:
        add(expr[1], by["expression"]["sel"].get("weight") or 1, "face")
    if "expression_crying" in by:
        add("crying, tears", 1, "face")
    if sc["mood"].strip():
        add(sc["mood"].strip(), 1, "face")

    # items
    for slot in SLOT_TAG_ORDER:
        s = by.get(slot)
        if not s:
            continue
        w = s["sel"].get("weight") or 1
        di = describe_item(ix, state, s["item"], s["sel"])
        if slot == "hair":
            ht = V.hair_tags(s["item"])
            if di["color"]:
                add(f"{di['color']} hair", max(w, key_boost), "hair")
            for t in ht:
                add(t, w, "hair")
            for e in di["extraTags"]:
                add(e, w, "hair")
            continue
        if slot == "eyes":
            add("cyclops, one eye" if "cyclops" in s["item"]["name"].lower() else di["tag"], w, "face")
            continue
        if slot.startswith("wound_"):
            add(re.sub(r"^a ", "", _wound_phrase(slot), count=1), w, "body")
            continue
        grp = (V.SLOTS.get(slot) or {}).get("group") or "item"
        add(di["tag"], w, grp)
        for e in di["extraTags"]:
            add(e, w, grp)
    if "weapon" in by:
        add("holding bow" if "ranged" in by["weapon"]["item"]["category"] else "holding weapon", 1, "gear")
    if a["id"]["marks"].strip():
        add(a["id"]["marks"].strip(), 1, "body")
    for t in selected_traits(state):
        add(t["opt"].get("tags"), 1, "traits")

    # pose / framing / scene
    fr = V.FRAMINGS.get(sc["framing"])
    if fr and fr.get("tags"):
        add(fr["tags"], 1, "framing")
    if sc["framing"] not in ("turnaround", "sprite"):
        add((V.POSES.get(sc["animation"]) or [None, None])[1], 1, "pose")
        add((V.DIRECTIONS.get(sc["direction"]) or [None, None])[1], 1, "pose")
    add((V.CAMERAS.get(sc["camera"]) or {}).get("tags"), 1, "framing")
    bg_tags = sc["bgCustom"].strip() if sc["background"] == "custom" else (V.BACKGROUNDS.get(sc["background"]) or {}).get("tags")
    add(bg_tags, 1, "scene")
    add((V.LIGHTING.get(sc["lighting"]) or {}).get("tags"), 1, "scene")
    add((V.COLOR_MOODS.get(sc["colorMood"]) or {}).get("tags"), 1, "scene")
    add(state["identity"]["extraTags"], 1, "custom")
    add(P["posExtra"], 1, "custom")

    # positive
    if model.get("natural"):
        lead = cap(_STYLE_VERB.sub("", style["prose"], count=1)) if style.get("prose") else ""
        style_tags = ", ".join(t for t in [(style.get("tags") or "").strip(), *mod_tags] if t)
        if style_tags:
            lead = f"{lead}: {style_tags}" if lead else cap(style_tags)
        flat = re.sub(r"\n+", " ", desc["prose"])
        extra = " " + P["posExtra"].strip() if P["posExtra"].strip() else ""
        positive = f"{lead + '. ' if lead else ''}{flat}{extra}"
        # the style's own keywords close the prompt, so a long description does not drown the look
        if (style.get("tags") or "").strip():
            positive += f" Art style: {style['tags'].strip()}."
        if P["quality"] and model.get("quality"):
            positive += f" {cap(model['quality'])}."
    else:
        positive = ", ".join(weight_tag(t["tag"], t["w"], P["weightSyntax"]) for t in tags)

    # negative
    neg: list = []

    def nadd(t):
        if t:
            for x in _SPLIT.split(js_str(t)):
                if x and x not in neg and x not in seen_tags:
                    neg.append(x)

    if P["quality"] and model.get("negQuality"):
        nadd(model["negQuality"])
    presets = list(dict.fromkeys(P["negPresets"]))
    if kids and "sfw" not in presets:
        presets.append("sfw")  # always enforced for minors
    has_wounds = any(s.startswith("wound_") for s in by)
    for k in presets:
        if k == "style":
            nadd(style.get("neg"))
            continue
        if k == "gore" and has_wounds:
            continue
        t = (V.NEG_PRESETS.get(k) or {}).get("tags") or ""
        if k == "composition" and sc["framing"] in ("turnaround", "sprite"):
            t = re.sub(r"multiple views, |duplicate, ", "", t)
        nadd(t)
    if kids:
        nadd("mature, sexualized, revealing clothes, cleavage")
    if P["autoNeg"]:
        if "hat" not in by and "bandana" not in by and "headcover" not in by:
            nadd("hat, helmet, headwear")
        if "weapon" not in by:
            nadd("weapon")
        if "shield" not in by:
            nadd("shield")
        if "facial_eyes" not in by:
            nadd("glasses")
        if "beard" not in by and "mustache" not in by and a["gender"] == "masculine":
            nadd("facial hair")
        if "wings" not in by:
            nadd("wings")
        if "tail" not in by and a["sp"]["species"] == "human":
            nadd("tail, animal ears")
        if a["sp"]["species"] == "human" and not a["sp"]["anthro"]:
            nadd("furry, anthro")
        head_name = (a["head"] or {}).get("name") or ""
        if "horns" not in by and not re.search(r"minotaur|sheep|wartotaur", head_name, re.I) and not ("hat" in by and re.search(r"horn|viking", by["hat"]["item"]["name"], re.I)):
            nadd("horns")
    if P["model"] == "pony" and not a["sp"]["anthro"]:
        nadd("source_furry, source_pony")
    for t in selected_traits(state):
        nadd(t["opt"].get("neg"))
    nadd(P["negExtra"])
    negative = ", ".join(list(P["embeddings"]) + neg)

    params = f"{positive}\nNegative prompt: {negative}\nSteps: {js_str(P['steps'])}, Sampler: {P['sampler']}, CFG scale: {js_str(P['cfg'])}, Seed: {js_str(P['seed'])}, Size: {js_str(P['width'])}x{js_str(P['height'])}"
    return {"positive": positive, "negative": negative, "params": params, "tags": tags,
            "tokens": {"pos": approx_tokens(positive), "neg": approx_tokens(negative)}, "natural": bool(model.get("natural"))}


# ------------------------------------------------------------------ extras: card, JSON, credits
def character_json(ix, state: dict, desc: dict, prompts: dict) -> dict:
    a = desc["analysis"]
    items = []
    for s in a["sel"]:
        slot, sel, item = s["slot"], s["sel"], s["item"]
        e = {"slot": slot, "id": item["id"], "name": item["name"]}
        if sel.get("variant"):
            e["variant"] = sel["variant"]
        e["weight"] = sel.get("weight")
        e["colors"] = {k["ch"]["type_name"]: k["key"] or "source" for k in item_channel_keys(ix, state, item)}
        e["description"] = describe_item(ix, state, item, sel)["phrase"]
        e["available"] = availability(ix, state, item)["ok"]
        items.append(e)
    P = state["prompt"]
    return {
        "$schema": "../schema/character.schema.json",
        "generator": "heroloom",
        "version": 1,
        "state": state,
        "resolved": {"bodyType": state["bodyType"], "species": a["sp"]["species"], "gender": a["gender"], "age": a["age"], "items": items},
        "description": desc["prose"],
        "summary": desc["summary"],
        "prompt": {"positive": prompts["positive"], "negative": prompts["negative"], "model": P["model"], "steps": P["steps"], "cfg": P["cfg"],
                   "sampler": P["sampler"], "seed": P["seed"], "width": P["width"], "height": P["height"]},
    }


def character_card(ix, state: dict, desc: dict, prompts: dict) -> str:
    a = desc["analysis"]
    title = state["identity"]["name"].strip() or cap(re.sub(r"\.$", "", desc["summary"], count=1).split(",")[0])
    lines = [f"# {title}", "", f"> {desc['summary']}", ""]
    lines += ["| Trait | Value |", "|---|---|"]
    lines += [f"| Species | {cap(a['sp']['species'])} |", f"| Body type | {state['bodyType']} |", f"| Presentation | {a['gender'] or 'unspecified'} |", f"| Age | {a['age']} |"]
    if a["skinName"]:
        lines.append(f"| Skin | {V.skin_phrase(a['skinName'], a['sp']['anthro'])} |")
    if state["identity"]["role"]:
        lines.append(f"| Role | {state['identity']['role']} |")
    if state["identity"]["personality"]:
        lines.append(f"| Personality | {state['identity']['personality']} |")
    lines += ["", "## Appearance", "", desc["prose"], "", "## Equipment & features", ""]
    for s in a["sel"]:
        if s["slot"] in ("body", "shadow"):
            continue
        lines.append(f"- **{(V.SLOTS.get(s['slot']) or {}).get('label') or s['slot']}:** {describe_item(ix, state, s['item'], s['sel'])['phrase'] or V.clean_name(s['item']['name'])}")
    lines += ["", "## Stable Diffusion", "", "**Positive**", "", "```", prompts["positive"], "```", "", "**Negative**", "", "```", prompts["negative"], "```", ""]
    lines += ["", "---", "*Made with [Heroloom](https://github.com/Mosberg/heroloom) by Mosberg. Sprite art: LPC contributors (see credits).*"]
    return "\n".join(lines)


def credits(ix, state: dict) -> list:
    seen: dict = {}
    for s in selected_items(ix, state):
        for c in s["item"]["credits"]:
            k = c["file"]
            if k not in seen:
                seen[k] = {**c, "items": []}
            if s["item"]["name"] not in seen[k]["items"]:
                seen[k]["items"].append(s["item"]["name"])
    return list(seen.values())


def credits_text(lst: list) -> str:
    def one(c):
        urls = "\n".join("  " + u for u in c.get("urls") or [])
        note = "\n  note: " + c["notes"] if c.get("notes") else ""
        return f"{', '.join(c['items'])} ({c['file']})\n  by {', '.join(c['authors'])}\n  license: {' / '.join(c['licenses'])}\n{urls}{note}"
    return ("Sprite art credits for this character (Liberated Pixel Cup / Universal LPC Spritesheet contributors).\n"
            "Character assembled with Heroloom (https://github.com/Mosberg/heroloom) by Mosberg.\n\n" + "\n\n".join(one(c) for c in lst))
