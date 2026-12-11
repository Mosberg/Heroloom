# Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
"""The Python studio's web UI: a standard-library HTTP server that renders every pane on the server.
`python -m heroloom serve` → http://127.0.0.1:5174. It reuses the browser app's stylesheet and fonts. A few lines of
script post one changed field at a time and reload, and a status poll picks up finished jobs."""
from __future__ import annotations

import email.parser
import email.policy
import hashlib
import html
import json
import mimetypes
import re
import threading
import urllib.parse
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import __version__, comic, sprite
from . import generator as G
from . import integrations as I
from . import model as M
from . import story as S
from . import vocab as V
from .data import ROOT
from .studio import DEFAULT_SYSTEM, Studio, slug, task_groups

STUDIO: Studio | None = None
STATIC = {"app/styles.css", "home.css", "favicon.ico", "site.webmanifest"}
STATIC_DIRS = ("app/fonts/", "brand/", "content/styles/previews/")
mimetypes.add_type("image/webp", ".webp")
EDITOR_TABS = [("character", "Character"), ("appearance", "Appearance"), ("scene", "Scene & Style"), ("prompt", "Prompt"), ("batch", "Batch"),
               ("lmstudio", "LM Studio"), ("comfy", "ComfyUI"), ("assets", "Assets")]
OUT_TABS = [("desc", "Description"), ("pos", "Positive"), ("neg", "Negative"), ("params", "A1111"), ("tags", "Tags"), ("card", "Card"), ("json", "JSON"),
            ("credits", "Credits"), ("ai", "✦ AI"), ("renders", "Renders"), ("comic", "📖 Comic")]
_SPRITE_CACHE: dict = {}


# ================================================================== HTML helpers
def esc(s) -> str:
    return html.escape("" if s is None else str(s), quote=True)


def attrs(**a) -> str:
    out = []
    for k, v in a.items():
        k = k.rstrip("_").replace("_", "-")
        if v is True:
            out.append(f" {k}")
        elif v is not None and v is not False:
            out.append(f' {k}="{esc(v)}"')
    return "".join(out)


def opts_of(d: dict) -> list:
    return [(k, v.get("label") or k) for k, v in d.items()]


def select(name: str, options: list, cur, **a) -> str:
    """options: [(value, label)] or [(value, label, disabled)] or [("group", label, [(value, label), …])]"""
    def one(o):
        v, label = o[0], o[1]
        dis = len(o) > 2 and o[2] is True
        return f'<option value="{esc(v)}"{" selected" if str(v) == str(cur) else ""}{" disabled" if dis else ""}>{esc(label)}</option>'
    body = []
    for o in options:
        if len(o) == 3 and isinstance(o[2], list):
            body.append(f'<optgroup label="{esc(o[1])}">' + "".join(one(x) for x in o[2]) + "</optgroup>")
        else:
            body.append(one(o))
    return f'<select name="{esc(name)}"{attrs(**a)}>' + "".join(body) + "</select>"


def text(name: str, value, **a) -> str:
    return f'<input type="text" name="{esc(name)}" value="{esc(value)}"{attrs(**a)}>'


def num(name: str, value, **a) -> str:
    return f'<input type="number" name="{esc(name)}" value="{esc(value)}"{attrs(**a)}>'


def area(name: str, value, rows: int = 3, **a) -> str:
    return f'<textarea name="{esc(name)}" rows="{rows}"{attrs(**a)}>{esc(value)}</textarea>'


def chk(name: str, label: str, on, title: str = "") -> str:
    return f'<label class="chk"{attrs(title=title or None)}><input type="checkbox" name="{esc(name)}" value="1"{" checked" if on else ""}> {esc(label)}</label>'


def field(label: str, control: str, hint: str = "") -> str:
    return f'<div class="field"><span>{esc(label)}</span>{control}' + (f'<p class="hint">{esc(hint)}</p>' if hint else "") + "</div>"


def seg(name: str, options: list, cur, action: str = "/set") -> str:
    """segmented buttons: each one submits its value"""
    return '<div class="seg">' + "".join(
        f'<button type="submit" formaction="{action}" name="{esc(name)}" value="{esc(v)}" aria-pressed="{str(str(v) == str(cur)).lower()}">{esc(label)}</button>'
        for v, label in options) + "</div>"


def act(action: str, label: str, cls: str = "small", title: str = "", disabled: bool = False, **extra) -> str:
    """a button that posts one action (with extra hidden fields) to /act"""
    hidden = "".join(f'<input type="hidden" name="{esc(k)}" value="{esc(v)}">' for k, v in extra.items())
    return (f'<form method="post" action="/act" class="inline">{hidden}<button type="submit" name="act" value="{esc(action)}"'
            f'{attrs(class_=cls or None, title=title or None, disabled=disabled)}>{label}</button></form>')


def h3(t: str) -> str:
    return f'<h3 class="section-title">{esc(t)}</h3>'


def hint(t: str, style: str = "") -> str:
    return f'<p class="hint"{attrs(style=style or None)}>{esc(t)}</p>'


def ramp(colors) -> str:
    return '<span class="ramp">' + "".join(f'<i style="background:{esc(c)}"></i>' for c in colors or []) + "</span>"


def auto_form(body: str, action: str = "/set") -> str:
    """fields inside post themselves one at a time when changed (see SCRIPT)"""
    return f'<form method="post" action="{action}" class="auto" onsubmit="return true">{body}</form>'


def highlight_weights(t: str) -> str:
    return re.sub(r"(\([^()]+:\d(?:\.\d+)?\)|\{+[^{}]+\}+|\[+[^\[\]]+\]+)", r'<span class="w">\1</span>', esc(t))


def token_info(n: int) -> str:
    chunks = -(-n // 75) or 1
    return f"~{n} tokens" + (f" · {chunks} chunks of 75" if chunks > 1 else "")


# ================================================================== panes
def pane_character(st: Studio) -> str:
    s, I_ = st.state, st.state["identity"]
    cat = st.cat
    traits = ""
    if V.TRAITS:
        traits = h3("Extra traits") + hint("Appearance details that have no sprite layer. Add more in content/traits/.", "margin:0 0 6px") + '<div class="row">' + "".join(
            field(t["label"], select(f"@trait:{tid}", [("", "—"), *[(o, x["label"]) for o, x in t["options"].items()]], (s.get("traits") or {}).get(tid, "")))
            for tid, t in V.TRAITS.items()) + "</div>"
    body = (
        h3("Identity")
        + '<div class="row">' + field("Name", text("identity.name", I_["name"], placeholder="optional"))
        + field("Role / class", text("identity.role", I_["role"], list="roles", placeholder="e.g. wandering knight")
                + '<datalist id="roles">' + "".join(f'<option value="{esc(r)}">' for r in V.ROLES) + "</datalist>") + "</div>"
        + field("Body type (sprite base)", seg("@bodyType", [(b, V.cap(b)) for b in cat["bodyTypes"]], s["bodyType"]))
        + '<div class="row">'
        + field("Presentation", select("identity.gender", [("auto", "Auto (from body)"), ("masculine", "Masculine"), ("feminine", "Feminine"), ("androgynous", "Androgynous")], I_["gender"]))
        + field("Age", select("identity.age", [(a, "Auto (from body/head)" if a == "auto" else V.cap(a)) for a in ["auto", "child", "teen", "young adult", "adult", "middle-aged", "elderly", "ancient"]], I_["age"]))
        + "</div><div class=\"row\">"
        + field("Height", select("identity.height", [(a, V.cap(a) if a else "Unspecified") for a in ["", "short", "petite", "average-height", "tall", "towering"]], I_["height"]))
        + field("Build", select("identity.build", [(a, V.cap(a) if a else "Auto (from body)") for a in ["", "slender", "lean", "wiry", "athletic", "stocky", "muscular", "heavyset", "plump", "lanky", "curvy"]], I_["build"]))
        + "</div>"
        + h3("Core colors") + '<div class="row3">'
        + field("Skin / fur", color_select(st, {"type_name": "body", "material": "body", "palettes": ["ulpc", "lpcr", "all.lpcr"]}))
        + field("Eyes", color_select(st, {"type_name": "eyes", "material": "eye", "palettes": ["ulpc", "lpcr"]}))
        + field("Hair", color_select(st, {"type_name": "hair", "material": "hair", "palettes": ["ulpc", "lpcr", "all.lpcr"]}))
        + "</div>"
        + '<div class="checks">' + chk("matchBody", "Skin-coloured parts (head, ears, nose…) match the body", s["matchBody"]) + "</div>"
        + traits
        + h3("Personality & story")
        + field("Personality / demeanor", text("identity.personality", I_["personality"], placeholder="e.g. stern but kind, quietly confident"), "Shapes the description's opening, not the image prompt.")
        + field("Distinguishing marks", text("identity.marks", I_["marks"], placeholder="e.g. a jagged scar across the left cheek"), "Added to both the description and the prompt.")
        + field("Backstory / notes", area("identity.backstory", I_["backstory"], 3, placeholder="Appended as a closing paragraph of the description."))
        + field("Extra prompt tags", text("identity.extraTags", I_["extraTags"], placeholder="comma-separated, e.g. freckles, glowing runes"))
    )
    return auto_form(body)


def current_key(st: Studio, ch: dict, item: dict | None = None):
    if item:
        r = next((x for x in M.item_channel_keys(st.ix, st.state, item) if x["ch"]["type_name"] == ch["type_name"]), None)
        if r:
            return r["key"]
    return st.state["colors"].get(ch["type_name"], M.channel_default_key(st.cat, ch))


def color_select(st: Studio, ch: dict, item: dict | None = None) -> str:
    key = current_key(st, ch, item)
    colors = M.key_colors(st.cat, key) if key else M.channel_source_colors(st.cat, ch)
    groups = [("group", g["group"], [(o["key"], V.color_word(o["name"]) or o["name"]) for o in g["options"]]) for g in M.channel_options(st.cat, ch)]
    first = [("", "original")] if ch.get("source") or not key else []
    return (f'<span class="swatch-sel">{ramp(colors)}'
            + select(f"@color:{ch['type_name']}", [*first, *groups], key or "", **{"aria-label": ch["type_name"]}) + "</span>")


def pane_appearance(st: Studio) -> str:
    ui, s, ix = st.ui, st.state, st.ix
    tags = M.provided_tags(ix, s)
    q = ui["search"]

    def matches(slot):
        if ui["only"] and slot["type_name"] not in s["slots"]:
            return False
        if not q:
            return True
        if q in slot["info"]["label"].lower() or q in slot["type_name"]:
            return True
        return any(q in i["name"].lower() for i in ix.by_slot.get(slot["type_name"], []))

    out = ['<form method="post" action="/act" class="appearance-tools">'
           f'<input type="search" name="search" value="{esc(q)}" placeholder="Search slots and items, e.g. “katana”, “hood”, “braid”" aria-label="Search slots and items">'
           f'<label class="chk"><input type="checkbox" name="only" value="1"{" checked" if ui["only"] else ""} onchange="this.form.requestSubmit(this.form.querySelector(\'[value=search]\'))"> Equipped only</label>'
           '<button type="submit" name="act" value="search" class="small">Search</button>'
           f'<button type="submit" name="act" value="expand" class="ghost small">{"Collapse all" if len(ui["open"]) >= len(V.GROUPS) else "Expand all"}</button>'
           '<button type="submit" name="act" value="strip" class="ghost small" title="Unequip every unlocked slot except body and head">Strip</button></form>']
    any_ = False
    for g in ix.groups:
        slots = [x for x in g["slots"] if matches(x)]
        if not slots:
            continue
        any_ = True
        is_open = g["id"] in ui["open"] or bool(q) or ui["only"]
        n = sum(1 for x in g["slots"] if x["type_name"] in s["slots"])
        items = sum(x["count"] for x in g["slots"])
        rows = "".join(slot_row(st, x, tags) for x in slots) if is_open else ""
        out.append(f'<details class="group" id="grp-{esc(g["id"])}" data-group="{esc(g["id"])}"{" open" if is_open else ""}>'
                   f'<summary><span>{g["icon"]}</span><b>{esc(g["label"])}</b><span class="group-count"><b>{n}</b> equipped · {len(g["slots"])} slots · {items} items</span></summary>'
                   f'<div class="group-body">{auto_form(rows)}</div></details>')
    if not any_:
        out.append('<p class="empty">No slots or items match.</p>')
    return "".join(out)


def slot_row(st: Studio, slot: dict, tags) -> str:
    s, ix = st.state, st.ix
    t = slot["type_name"]
    cur = s["slots"].get(t)
    item = ix.by_id.get(cur["id"]) if cur else None
    q = st.ui["search"]
    options = [("", "— none —")]
    for it in ix.by_slot.get(t, []):
        if q and q not in it["name"].lower() and q not in slot["info"]["label"].lower() and it is not item:
            continue
        av = M.availability(ix, s, it, tags)
        options.append((it["id"], it["name"] if av["ok"] else f"{it['name']}  ✕ {av['why']}", not av["ok"] and it is not item))
    locked = bool(s["locks"].get(t))
    lock = (f'<button type="submit" formaction="/act" name="act" value="lock:{esc(t)}" class="lock" aria-pressed="{str(locked).lower()}" '
            f'title="{"Locked: randomize keeps this slot" if locked else "Unlocked: randomize may change this slot"}">{"🔒" if locked else "🔓"}</button>')
    head = (f'<div class="slot-head"><span class="slot-label">{esc(slot["info"]["label"])}</span>'
            + select(f"@slot:{t}", options, cur["id"] if cur else "", class_="item", **{"aria-label": slot["info"]["label"]})
            + (num(f"@weight:{t}", cur.get("weight", 1), class_="weight", min=0.1, max=2, step=0.05, title="Prompt weight for this item") if item else "")
            + "</div>")
    cls = "slot" + (" equipped" if item else "") + (" child" if t in V.CHILD_OF else "")
    extra = ""
    if item:
        colors = []
        if item["variants"]:
            colors.append(select(f"@variant:{t}", [(v, V.cap(V.color_word(v) or v)) for v in item["variants"]], cur.get("variant"), class_="variant-select",
                                 **{"aria-label": "Variant"}))
        for ch in item["recolors"]:
            label = ch.get("label") or ("Color" if ch["type_name"] == t else V.cap(ch["type_name"].replace("_", " ")))
            if item.get("matchBodyColor") and ch.get("material") == "body" and s["matchBody"]:
                colors.append('<span class="slot-meta">matches skin</span>')
                continue
            colors.append(f'<span class="slot-meta">{esc(label)}</span>' + color_select(st, ch, item))
        colors.append(f'<span class="slot-meta">{item["pngCount"]} sprites · {len(item["animations"])} poses</span>')
        extra = f'<div class="slot-colors">{"".join(colors)}</div>'
        av = M.availability(ix, s, item, tags)
        if not av["ok"]:
            extra += f'<div class="slot-warn">⚠ {esc(av["why"])}{", so it is described but not drawn" if av.get("kind") == "body" else ", so it is hidden"}</div>'
    return f'<div class="{cls}" id="slot-{esc(t)}" data-slot="{esc(t)}">{lock}{head}{extra}</div>'


def style_options() -> list:
    """Art styles for select(): ungrouped first, then one optgroup per `group`, in style order."""
    flat, groups = [], {}
    for k, st in V.ART_STYLES.items():
        if st.get("group"):
            groups.setdefault(st["group"], []).append((k, st.get("label") or k))
        else:
            flat.append((k, st.get("label") or k))
    return flat + [("group", g, items) for g, items in groups.items()]


def img_src(path: str) -> str:
    return path if re.match(r"https?:", path) else "/" + path.lstrip("/")


def style_previews(st: Studio) -> str:
    """Preview of the chosen style, and a gallery of every style that has one (click to pick)."""
    cur_id = st.state["scene"]["style"]
    with_img = [(k, s) for k, s in V.ART_STYLES.items() if s.get("image")]
    if not with_img:
        return ""
    cur = V.ART_STYLES.get(cur_id) or {}
    thumb = (f'<img class="style-preview" src="{esc(img_src(cur["image"]))}" alt="{esc(cur.get("label"))} preview" title="{esc(cur.get("label"))}">'
             if cur.get("image") else "")
    sections: dict = {}
    for k, s in with_img:
        sections.setdefault(s.get("group") or "General", []).append(
            f'<button type="submit" name="scene.style" value="{esc(k)}" class="style-card{" on" if k == cur_id else ""}" title="{esc(s.get("prose") or s.get("label"))}">'
            f'<img src="{esc(img_src(s["image"]))}" alt="" loading="lazy"><span>{esc(s.get("label"))}</span></button>')
    is_open = " open" if "styles" in st.ui.get("open", []) else ""
    body = "".join(f"<h4>{esc(g)}</h4><div class=\"style-grid\">{''.join(cards)}</div>" for g, cards in sections.items())
    return (thumb + f'<details class="group style-browser" data-group="styles"{is_open}><summary>🖼 Browse {len(with_img)} styles</summary>'
            + body + "</details>")


def style_modifier_rows(scene: dict) -> str:
    """The selects of the chosen art style's modifiers (shot, colour, effect, genre…), two to a row."""
    groups = V.style_modifier_groups(scene)
    mods = scene.get("styleMods") or {}
    cells = [field(g["label"], select(f"@stylemod:{g['id']}", [("", "—"), *[(o, x["label"]) for o, x in g["options"].items()]], mods.get(g["id"], "")))
             for g in groups]
    return "".join('<div class="row">' + "".join(cells[i:i + 2]) + "</div>" for i in range(0, len(cells), 2))


def pane_scene(st: Studio) -> str:
    S_ = st.state["scene"]
    body = (
        h3("Art direction")
        + field("Art style", select("scene.style", style_options(), S_["style"]))
        + style_previews(st)
        + style_modifier_rows(S_)
        + '<div class="row">' + field("Framing", select("scene.framing", opts_of(V.FRAMINGS), S_["framing"]))
        + field("Camera angle", select("scene.camera", opts_of(V.CAMERAS), S_["camera"])) + "</div>"
        + '<div class="row">' + field("Lighting", select("scene.lighting", opts_of(V.LIGHTING), S_["lighting"]))
        + field("Color mood", select("scene.colorMood", opts_of(V.COLOR_MOODS), S_["colorMood"])) + "</div>"
        + field("Background", select("scene.background", opts_of(V.BACKGROUNDS), S_["background"]))
        + (field("Custom background", text("scene.bgCustom", S_["bgCustom"], placeholder="e.g. ruined elven temple at dusk")) if S_["background"] == "custom" else "")
        + h3("Pose")
        + field("Pose (sprite animation)", select("scene.animation", [(k, V.cap((V.POSES.get(k) or [k])[0])) for k in st.cat["animations"]], S_["animation"]))
        + field("Facing", seg("scene.direction", [("down", "Front"), ("left", "Left"), ("right", "Right"), ("up", "Back")], S_["direction"]))
        + field("Mood / extra expression", text("scene.mood", S_["mood"], placeholder="e.g. determined, smirking"))
    )
    return auto_form(body)


def size_control(st: Studio) -> str:
    P = st.state["prompt"]
    cur = f"{P['width']}x{P['height']}"
    groups = [("group", g["group"], [(f"{w}x{h}", V.size_label(w, h)) for w, h in g["sizes"]]) for g in V.SIZE_PRESETS]
    known = any(f"{w}x{h}" == cur for g in V.SIZE_PRESETS for w, h in g["sizes"])
    return ('<div class="size-ctl">' + select("@size", ([] if known else [(cur, f"Custom · {V.size_label(P['width'], P['height'])}")]) + groups, cur,
                                              **{"aria-label": "Size preset"})
            + f'<button type="submit" class="small" name="@size" value="{P["height"]}x{P["width"]}" title="Swap portrait / landscape">⇄</button></div>')


def pane_prompt(st: Studio) -> str:
    s = st.state
    P = s["prompt"]
    fam = V.MODELS.get(P["model"]) or {}
    minor = s["bodyType"] in ("child", "teen") or s["identity"]["age"] in ("child", "teen")
    body = (
        h3("Target model")
        + field("Model family", select("@model", opts_of(V.MODELS), P["model"]),
                "This model reads natural language, so the positive prompt is written as prose." if fam.get("natural") else "Tag-style prompt; quality tags follow this model's conventions.")
        + '<div class="row">'
        + field("Weight syntax", select("prompt.weightSyntax", [("a1111", "(tag:1.2): A1111 / Comfy / Forge"), ("nai", "{tag}: NovelAI"), ("none", "No weights")], P["weightSyntax"]))
        + field("Description detail", select("prompt.detail", [("brief", "Brief"), ("standard", "Standard"), ("detailed", "Detailed (with hex colors)")], P["detail"]))
        + "</div><div class=\"checks\">"
        + chk("prompt.quality", "Quality tags", P["quality"]) + chk("prompt.includeColors", "Include colors", P["includeColors"])
        + chk("prompt.emphasizeKey", "Emphasize key traits", P["emphasizeKey"], "Adds 1.1 weight to hair colour, eye colour, species and role")
        + chk("prompt.autoNeg", "Auto-negate absent gear", P["autoNeg"], "e.g. no hat equipped → 'hat, helmet' goes to the negative prompt")
        + "</div>" + h3("Negative prompt") + '<div class="checks">'
        + "".join(chk(f"@toggle:prompt.negPresets:{k}", n["label"], k in P["negPresets"], n.get("tags") or "Removes tags that fight the chosen art style")
                  for k, n in V.NEG_PRESETS.items()) + "</div>"
        + (hint("Safe-for-work negatives are always on for child and teen characters.") if minor else "")
        + field("Negative embeddings", '<div class="checks">' + "".join(chk(f"@toggle:prompt.embeddings:{e}", e, e in P["embeddings"]) for e in V.EMBEDDINGS) + "</div>",
                "Only tick embeddings you have installed.")
        + field("Extra positive", area("prompt.posExtra", P["posExtra"], 2, placeholder="appended to the positive prompt, e.g. <lora:myStyle:0.8>"))
        + field("Extra negative", area("prompt.negExtra", P["negExtra"], 2, placeholder="appended to the negative prompt"))
        + h3("Generation parameters") + '<div class="row3">'
        + field("Steps", num("prompt.steps", P["steps"], min=1, max=150)) + field("CFG", num("prompt.cfg", P["cfg"], min=1, max=30, step=0.5))
        + field("Seed", '<div style="display:flex;gap:4px">' + num("prompt.seed", P["seed"], style="width:100%")
                + '<button type="submit" formaction="/act" name="act" value="random-seed" class="small" title="Random seed">🎲</button></div>')
        + '</div><div class="row3">'
        + field("Width", num("prompt.width", P["width"], min=64, step=8)) + field("Height", num("prompt.height", P["height"], min=64, step=8))
        + field("Sampler", select("prompt.sampler", [(x, x) for x in ["Euler a", "Euler", "DPM++ 2M Karras", "DPM++ 2M SDE Karras", "DPM++ SDE Karras", "DDIM", "UniPC", "LCM"]], P["sampler"]))
        + "</div>" + field("Size presets", size_control(st))
    )
    return auto_form(body)


def pane_batch(st: Studio) -> str:
    s, ui = st.state, st.ui
    R = s["random"]
    return (hint("Roll many random characters with the current theme, scene and prompt settings, then export them for batch generation (e.g. the A1111 “Prompts from file” script).", "margin:0 0 12px")
            + auto_form('<div class="row">' + field("How many", num("prompt.batch", s["prompt"]["batch"], min=1, max=500))
                        + field("Theme", select("random.theme", opts_of(V.THEMES), R["theme"])) + "</div>"
                        + field("Accessory density", f'<input type="range" name="random.density" min="0.3" max="2.5" step="0.1" value="{esc(R["density"])}">',
                                "Left: minimal outfits. Right: lots of gear and accessories. Also applies to 🎲 Randomize.")
                        + '<div class="checks">' + chk("random.fantasySkin", "Allow fantasy skin tones", R["fantasySkin"])
                        + chk("@ui:batchLocks", "Respect slot locks", ui["batchLocks"]) + chk("@ui:batchSeeds", "Random seed per character", ui["batchSeeds"])
                        + chk("@lock:__bodyType", "Lock body type on 🎲", s["locks"].get("__bodyType")) + chk("@lock:__scene", "Lock pose on 🎲", s["locks"].get("__scene")) + "</div>"
                        + '<div style="display:flex;gap:8px;margin-bottom:10px">'
                        + select("@ui:batchFmt", [("txt", "Prompts (.txt)"), ("jsonl", "JSON lines (.jsonl)"), ("csv", "CSV (.csv)"), ("md", "Character cards (.md)")], ui["batchFmt"])
                        + '<button type="submit" formaction="/act" name="act" value="batch" class="primary">Generate batch</button>'
                        + (f'<a class="button" href="/dl/batch">Download</a>' if ui["batch"] else "") + "</div>")
            + f'<textarea rows="14" readonly class="code" placeholder="Generated batch appears here.">{esc(ui["batch"])}</textarea>')


def pane_assets(st: Studio) -> str:
    cat, ui, s, ix = st.cat, st.ui, st.state, st.ix
    stt = cat["stats"]
    pct = f"{stt['pngCovered'] / stt['pngTotal'] * 100:.1f}" if stt["pngTotal"] else "0"
    named = sum(len(v) for m in cat["palettes"].values() for v in m["versions"].values())

    def stat(n, label):
        return f'<div class="stat"><b>{n:,}</b><span>{esc(label)}</span></div>'
    out = [h3("What's in assets/"), '<div class="stat-grid">', stat(stt["definitions"], "item definitions"), stat(stt["slots"], "equipment slots"),
           stat(stt["metaFiles"], "category meta files"), stat(stt["paletteFiles"], "palette files"), stat(named, "named colours"), stat(stt["pngTotal"], "sprite PNGs"),
           stat(stt["assetFiles"], "files in total"), "</div>",
           f'<div class="field"><span>Sprite coverage: {stt["pngCovered"]:,} of {stt["pngTotal"]:,} PNGs referenced by a definition ({pct}%)</span><div class="bar"><i style="width:{pct}%"></i></div></div>']
    if stt["warnings"]:
        out.append(f'<div class="warn">{len(stt["warnings"])} build warnings: {esc(" · ".join(stt["warnings"][:5]))}</div>')
    out.append(h3("Item browser"))
    slot_opts = [("", "All slots"), *sorted(((x["type_name"], f"{x['info']['label']} ({x['count']})") for x in ix.slots), key=lambda o: o[1].lower())]
    out.append('<form method="get" action="/" style="display:flex;gap:8px;margin-bottom:8px">'
               f'<input type="search" name="aq" value="{esc(ui["assetQuery"])}" placeholder="Search all items by name, id, author or license…" style="flex:1">'
               + select("as", slot_opts, ui["assetSlot"], onchange="this.form.submit()") + '<button type="submit" class="small">Search</button></form>')
    query = ui["assetQuery"].lower()
    tags = M.provided_tags(ix, s)
    hits = [i for i in cat["items"] if (not ui["assetSlot"] or i["type_name"] == ui["assetSlot"])
            and (not query or query in f"{i['name']} {i['id']} {' '.join(a for c in i['credits'] for a in c['authors'] + c['licenses'])}".lower())]
    rows = []
    for i in hits[:250]:
        av = M.availability(ix, s, i, tags)
        on = (s["slots"].get(i["type_name"]) or {}).get("id") == i["id"]
        lic = ", ".join(dict.fromkeys(lc for c in i["credits"] for lc in c["licenses"]))
        rows.append(f'<tr><td><b>{esc(i["name"])}</b><br><code>{esc(i["id"])}</code></td><td>{esc(V.slot_info(i["type_name"], i["category"][0])["label"])}</td>'
                    f'<td title="{esc(", ".join(i["bodyTypes"]))}">{esc("".join(b[0].upper() for b in i["bodyTypes"]))}</td><td class="num">{len(i["animations"])}</td>'
                    f'<td class="num">{i["pngCount"]}</td><td>{esc(lic)}</td><td>'
                    + act("equip", "Equipped" if on else "Equip", "small primary" if on else "small", "Equip" if av["ok"] else av["why"], not av["ok"] and not on, id=i["id"])
                    + "</td></tr>")
    out.append('<div class="browser"><table class="tbl"><thead><tr>' + "".join(f"<th>{x}</th>" for x in ["Item", "Slot", "Bodies", "Poses", "PNGs", "License", ""])
               + "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>")
    out.append(hint(f"{len(hits)} items" + (f", showing the first 250" if len(hits) > 250 else "") + ". Bodies: M=male F=female T=teen C=child M=muscular P=pregnant.", "margin:6px 0 0"))
    return "".join(out)


def status_span(s: str, attr: str = "") -> str:
    cls = "ok" if s.startswith("✓") else "bad" if s.startswith("✕") else ""
    return f'<span class="status {cls}"{attr}>{esc(s)}</span>'


def pane_lm(st: Studio) -> str:
    s, L = st.state, st.state["lm"]
    models = st.lm["models"]
    model_ctl = (select("lm.model", [("", "(model currently loaded in LM Studio)"),
                                      *[(m["id"], f"{'● ' if m.get('loaded') else ''}{m['id']}{'  👁' if m.get('vision') else ''}{'  ·  ' + m['arch'] if m.get('arch') else ''}") for m in models]], L["model"])
                 if models else text("lm.model", L["model"], placeholder="leave empty to use the loaded model"))
    input_tasks, button_tasks = task_groups()
    busy = st.lm["busy"]
    parts = [auto_form(
        h3("LM Studio connection")
        + hint("Start LM Studio's local server (Developer → Start Server, default port 1234) and load an instruct model.", "margin:0 0 10px")
        + '<div class="row">' + field("Server URL", text("lm.url", L["url"])) + field("Model", model_ctl) + "</div>"
        + '<div class="checks">' + chk("lm.structured", "Structured JSON output", L["structured"], "Uses response_format json_schema for JSON tasks (falls back automatically)")
        + '<label class="chk" title="Sent as reasoning_effort. \'none\' makes thinking models answer directly.">Reasoning '
        + select("lm.reasoning", [("", "model default"), ("none", "none"), ("low", "low"), ("medium", "medium"), ("high", "high")], L["reasoning"]) + "</label>"
        + '<button type="submit" formaction="/act" name="act" value="lm-connect" class="small">Connect / refresh models</button>' + status_span(st.lm["status"]) + "</div>"
        + '<div class="row">' + field(f"Temperature ({L['temperature']})", f'<input type="range" name="lm.temperature" min="0" max="1.5" step="0.05" value="{esc(L["temperature"])}">')
        + field("Max tokens", num("lm.maxTokens", L["maxTokens"], min=64, max=32768, step=64)) + "</div>")]
    for t in input_tasks:
        inp = t["input"]
        val = st.lm["inputs"].get(t["id"], "")
        ctl = (area("input", val, 5, placeholder=inp.get("placeholder") or inp.get("label") or "", style="flex:1", **{"aria-label": inp.get("label") or t["label"]})
               if inp.get("multiline") else text("input", val, placeholder=inp.get("placeholder") or inp.get("label") or "", style="flex:1", **{"aria-label": inp.get("label") or t["label"]}))
        parts.append(h3(t["label"]) + (hint(t["hint"], "margin:0 0 8px") if t.get("hint") else "")
                     + f'<form method="post" action="/act" style="display:flex;gap:8px;margin-bottom:12px;align-items:{"flex-start" if inp.get("multiline") else "stretch"}">'
                     + f'<input type="hidden" name="task" value="{esc(t["id"])}">{ctl}'
                     + f'<button type="submit" name="act" value="task" data-task="{esc(t["id"])}"{attrs(class_="primary" if t.get("apply") == "design" else None, disabled=busy)}>'
                     + ("✦ Design" if t.get("apply") == "design" else "Run") + "</button></form>")
    parts.append(h3("Ask the model") + '<div class="task-grid">' + "".join(
        f'<form method="post" action="/act" class="inline"><input type="hidden" name="task" value="{esc(t["id"])}"><button type="submit" name="act" value="task" class="task" data-task="{esc(t["id"])}" title="{esc(t.get("hint") or "")}"{" disabled" if busy else ""}>'
        f'<b>{esc(t["label"])}</b><span>{esc(t.get("hint") or "")}</span></button></form>' for t in button_tasks) + "</div>")
    if busy:
        parts.append(act("lm-stop", "■ Stop", "danger"))
    parts.append(hint("Add your own tasks: drop a Markdown file into content/llm-tasks/ (see content/README.md) and restart."))
    parts.append(auto_form('<details><summary class="hint" style="cursor:pointer">System prompt</summary>'
                           + area("lm.system", L["system"] or V.CONTENT["system"] or DEFAULT_SYSTEM, 6)
                           + '<button type="submit" formaction="/act" name="act" value="system-default" class="small ghost">Restore default</button></details>'))
    ai = s["ai"]
    parts.append(auto_form(h3("Use AI results") + '<div class="checks">'
                           + chk("ai.useDescription", "Replace description with the AI version", ai["useDescription"], "" if ai["description"] else "Run a description task first")
                           + chk("ai.usePrompts", "Replace SD prompts with the AI versions", ai["usePrompts"], "" if ai["positive"] else "Run a prompt task first") + "</div>"))
    parts.append(hint(f"Stored: {'AI description ✓' if ai['description'] else 'no AI description'} · {'AI prompts ✓' if ai['positive'] else 'no AI prompts'}. They stay until you re-run or clear them."))
    if ai["description"] or ai["positive"]:
        parts.append(act("ai-clear", "Clear AI results", "small ghost"))
    parts.append(voice_section(st))
    return "".join(parts)


def voice_section(st: Studio) -> str:
    VB = st.state["voice"]
    profs = st.vb["profiles"]
    vopts = lambda first: [("", first), *[(p["id"], f"{p['name']}{'  ·  ' + p['engine'] if p.get('engine') else ''}") for p in profs or []]]  # noqa: E731
    voice_ctl = select("voice.profile", vopts("(choose a voice)" if profs else "(no voices yet: design one below)"), VB["profile"]) if profs is not None else \
        text("voice.profile", VB["profile"], placeholder="Connect to list voices (or paste a profile id)")
    busy = bool(st.vb["busy"])
    return (auto_form(
        h3("Voicebox (speech)")
        + hint("Speak the character's lines with Voicebox, a local voice studio (voicebox.sh: Qwen3-TTS, Kokoro, Chatterbox…). Start the Voicebox app, connect, and pick or design a voice. Run the Voice lines task above to get a 🔊 button per line.", "margin:0 0 10px")
        + '<div class="row">' + field("Voicebox URL", text("voice.url", VB["url"])) + field("Voice", voice_ctl) + "</div>"
        + '<div class="checks"><label class="chk">Language ' + select("voice.language", [(x, x) for x in I.VOICE_LANGS], VB.get("language") or "en") + "</label>"
        + chk("voice.useDirection", "Use the voice direction", VB.get("useDirection") is not False, "Sends the Voice lines task's voice_direction as Voicebox's delivery instruction")
        + '<button type="submit" formaction="/act" name="act" value="vb-connect" class="small">Connect / refresh voices</button>' + status_span(st.vb["status"], " data-vb-status") + "</div>"
        + (('<div class="row" style="margin-top:8px">' + field("Narrator voice (comic narration and other speakers)", select("voice.narrator", vopts("(same as the character)"), VB.get("narrator") or "")) + "</div>") if profs else ""))
        + '<form method="post" action="/act" style="display:flex;gap:8px;margin:8px 0">'
        + f'<input type="text" name="text" value="{esc(st.vb["text"])}" placeholder="Something for the character to say…" aria-label="Text to speak" style="flex:1">'
        + f'<button type="submit" name="act" value="speak" class="primary"{" disabled" if not VB["profile"] or busy else ""}>🔊 Speak</button></form>'
        + '<div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">'
        + act("vb-design", "✦ Design a voice for this character", "small", f"Creates a Voicebox designed voice from: {st.voice_direction()}", profs is None)
        + f'<span class="hint">{"uses the voice direction from the Voice lines / Character voice task" if st.vb["direction"] else "run Voice lines or Character voice first for a better voice description"}</span></div>')


def pane_comfy(st: Studio) -> str:
    s = st.state
    K, info = s["comfy"], st.comfy["info"]

    def pick(lst, value, k, placeholder="— choose —"):
        return select(f"comfy.{k}", [("", placeholder), *[(x, x) for x in lst]], value) if lst else \
            text(f"comfy.{k}", value, placeholder="connect to list, or type a filename")
    fam = V.MODELS.get(s["prompt"]["model"]) or {}
    msam, msch = fam.get("comfySampler") or I.SAMPLER_MAP.get(s["prompt"]["sampler"]) or ["euler", "normal"]
    gpu = I.gpu_share_on(K, info)
    mine = st.user_comfy_presets()
    presets = (h3("Presets") + '<div class="preset-grid">' + "".join(
        f'<form method="post" action="/act" class="inline"><input type="hidden" name="key" value="{esc(p["key"])}"><button type="submit" name="act" value="comfy-preset" class="task" title="{esc(p.get("desc") or "")}">'
        f'<b>{esc(p["name"])}</b><span>{esc(p.get("desc") or "")}</span></button></form>' for p in st.preset_list()) + "</div>"
        + ('<div class="lbl">Saved presets</div>' if mine else "")
        + '<div class="saved-presets">' + "".join(f'<span class="chip">{act("comfy-preset", esc(k), "small ghost", "Apply", key="u:" + k)}{act("comfy-preset-del", "✕", "small ghost", "Delete", name=k)}</span>' for k in mine) + "</div>"
        + '<form method="post" action="/act" style="display:flex;gap:6px;margin:8px 0 4px"><input type="text" name="name" placeholder="Preset name" style="flex:1;min-width:0">'
        + '<button type="submit" name="act" value="comfy-preset-save" class="small primary">Save current</button></form>')
    if K["workflow"] == "custom":
        meta = next((w for w in V.WORKFLOWS if w["file"] == K["workflowFile"]), None)
        miss = st.missing_for(meta)
        wf_info = ""
        if meta:
            chips = [x for x in [meta.get("family") and f"family: {meta['family']}", meta.get("mode"), *(meta.get("tags") or []),
                                 meta.get("placeholders") and "placeholders: " + " ".join(meta["placeholders"])] if x]
            wf_info = ('<div class="wf-info">' + (hint(meta["description"], "margin:0 0 4px") if meta.get("description") else "")
                       + '<div class="chips">' + "".join(f'<span class="chip">{esc(c)}</span>' for c in chips) + "</div>"
                       + (f'<div class="warn">Not installed in ComfyUI: {esc(", ".join(miss))}. See workflows/README.md for download links.</div>' if miss else "") + "</div>")
        refs = ""
        need = st.needed_images()
        if need:
            rr = []
            for r in need:
                cur = (K.get("images") or {}).get(r["name"])
                thumb = f'<img src="/ref/{esc(r["name"])}?v={esc(cur)}" alt="{esc(r["label"])}">' if r["name"] in getattr(st, "ref_thumbs", {}) else f'<div class="ref-empty">{"✓" if cur else "?"}</div>'
                rr.append(f'<div class="ref" data-ref="{esc(r["name"])}">{thumb}<div><b>{esc(r["label"])}</b><p class="hint" style="margin:2px 0 6px">{esc(r.get("hint") or "")}</p>'
                          f'<div style="display:flex;gap:6px;flex-wrap:wrap"><form method="post" action="/upload" enctype="multipart/form-data" class="inline">'
                          f'<input type="hidden" name="act" value="ref-upload"><input type="hidden" name="name" value="{esc(r["name"])}">'
                          f'<input type="file" name="file" accept="image/*" onchange="this.form.submit()" aria-label="Upload"></form>'
                          + act("ref-sprite", "Sprite preview", "small", "Use the current sprite preview (scaled up, white background)", name=r["name"])
                          + act("ref-latest", "Latest render", "small", "Use the newest image in the Renders gallery", not st.images(), name=r["name"])
                          + f'</div><span class="slot-meta">{esc("ComfyUI input: " + cur if cur else "not set: required before generating")}</span></div></div>')
            refs = '<div class="ref-images">' + "".join(rr) + "</div>"
        source = (
            (field("Workflow library (workflows/ folder)", select("@workflow", [("", "— load a workflow —"), *[(w["file"], f"{w['name']} · {w['nodes']} nodes" + (" · ⚠ missing models" if st.missing_for(w) else "")) for w in V.WORKFLOWS]], K["workflowFile"])) if V.WORKFLOWS else "")
            + wf_info + "</form>" + refs + '<form method="post" action="/set" class="auto">'
            + '<div class="checks">' + chk("comfy.overrideSampling", "Override the workflow's steps / CFG / sampler / scheduler with the Prompt tab", K["overrideSampling"], "Off (recommended) keeps model-specific settings") + "</div>"
            + field("API-format workflow JSON", area("comfy.customWorkflow", K["customWorkflow"], 7, class_="code", placeholder='{"3": {"class_type": "KSampler", "inputs": {"seed": "%SEED%", ...}}, ...}'),
                    "In ComfyUI: Workflow → Export (API). Placeholders (any case): " + " ".join(f"%{x}%" for x in I.PLACEHOLDERS) + ". Anything without a placeholder is auto-patched.")
            + '<div style="display:flex;gap:6px;margin-bottom:12px"><button type="submit" formaction="/act" name="act" value="wf-builtin" class="small ghost">Start from built-in (with placeholders)</button></div>')
    else:
        loader = K["loader"]
        if loader == "checkpoint":
            models = field("Checkpoint", pick((info or {}).get("checkpoints"), K["ckpt"], "ckpt"))
        elif loader == "zimage":
            models = ('<div class="row">' + field("Diffusion model (UNET)", pick((info or {}).get("unets"), K["unet"], "unet")) + field("Weight dtype", pick((info or {}).get("weightDtypes"), K["weightDtype"], "weightDtype")) + "</div>"
                      + '<div class="row">' + field("Text encoder (CLIP)", pick((info or {}).get("singleClips"), K["clip"], "clip")) + field("CLIP type", pick((info or {}).get("singleClipTypes"), K["clipSingleType"], "clipSingleType")) + "</div>"
                      + '<div class="row">' + field("AuraFlow shift", num("comfy.shift", K["shift"], step=0.1, min=0, max=20))
                      + field("AuraFlow sampling", pick(info["auraSampling"], K.get("auraSampling") or info["auraSampling"][0], "auraSampling") if (info or {}).get("auraSampling") else '<span class="hint">n/a in this ComfyUI</span>') + "</div>")
        else:
            models = ('<div class="row">' + field("Diffusion model (UNET)", pick((info or {}).get("unets"), K["unet"], "unet")) + field("Weight dtype", pick((info or {}).get("weightDtypes"), K["weightDtype"], "weightDtype")) + "</div>"
                      + '<div class="row">' + field("CLIP 1", pick((info or {}).get("clips"), K["clip1"], "clip1")) + field("CLIP 2", pick((info or {}).get("clips"), K["clip2"], "clip2")) + "</div>"
                      + field("CLIP type", pick((info or {}).get("clipTypes"), K["clipType"], "clipType")))
        note = {"flux": "Flux: CFG becomes FluxGuidance, KSampler CFG = 1, empty negative.", "sd3": "SD3 latent node is used.",
                "zimage": "Z-Image Turbo: ModelSamplingAuraFlow, zeroed negative, EmptySD3LatentImage, ~8 steps at CFG 1, res_multistep/simple."}.get(s["prompt"]["model"], "")
        loras = "".join(
            f'<div class="lora">{chk(f"@lora:{i}:enabled", "", lo.get("enabled") is not False, "enabled")}'
            + (select(f"@lora:{i}:name", [(x, x) for x in info["loras"]], lo["name"]) if (info or {}).get("loras") else text(f"@lora:{i}:name", lo["name"], placeholder="lora filename"))
            + num(f"@lora:{i}:model", lo["model"], step=0.05, title="model strength") + num(f"@lora:{i}:clip", lo["clip"], step=0.05, title="clip strength")
            + f'<button type="submit" formaction="/act" name="act" value="lora-del:{i}" class="small ghost" title="remove">✕</button></div>' for i, lo in enumerate(K.get("loras") or []))
        source = (field("Model loader", seg("@loader", [("checkpoint", "Checkpoint (SD1.5 / SDXL / Pony / SD3)"), ("unet", "UNET + 2 CLIPs (Flux)"), ("zimage", "UNET + 1 CLIP (Z-Image)")], loader))
                  + models + field("VAE" if loader != "checkpoint" else "VAE override (optional)", pick((info or {}).get("vaes"), K["vae"], "vae", "— choose —" if loader != "checkpoint" else "(use checkpoint VAE)"))
                  + hint(f"Prompt family: {fam.get('label')} (set in the Prompt tab). {note}")
                  + '<div class="lbl">LoRAs</div><div class="lora-list">' + loras + "</div>"
                  + '<button type="submit" formaction="/act" name="act" value="lora-add" class="small" style="margin-bottom:12px">+ Add LoRA</button>')
    settings = (
        '<div class="row">' + field("Sampler", select("comfy.sampler", [("", f"From Prompt tab → {msam}"), *[(x, x) for x in ((info or {}).get("samplers") or [v[0] for v in I.SAMPLER_MAP.values()])]], K["sampler"]))
        + field("Scheduler", select("comfy.scheduler", [("", f"From Prompt tab → {msch}"), *[(x, x) for x in ((info or {}).get("schedulers") or ["normal", "karras", "exponential", "sgm_uniform", "simple", "ddim_uniform", "beta"])]], K["scheduler"])) + "</div>"
        + '<div class="row3">' + field("Batch size", num("comfy.batch", K["batch"], min=1, max=16)) + field("CLIP skip", num("comfy.clipSkip", K["clipSkip"], min=1, max=12))
        + field("Filename prefix", text("comfy.prefix", K["prefix"])) + "</div>"
        + '<div class="row3">' + field("Steps", num("prompt.steps", s["prompt"]["steps"], min=1, max=150)) + field("CFG / guidance", num("prompt.cfg", s["prompt"]["cfg"], min=0, max=30, step=0.1))
        + field("Seed (-1 = random)", num("prompt.seed", s["prompt"]["seed"])) + "</div>"
        + field("Size", size_control(st))
        + field("Mode", seg("comfy.mode", [("txt2img", "Text → image"), ("img2img", "Sprite → image (img2img)")], K["mode"]))
        + (('<div class="row3">' + field(f"Denoise ({K['denoise']})", f'<input type="range" name="comfy.denoise" min="0.2" max="1" step="0.01" value="{esc(K["denoise"])}">')
            + field(f"Sprite size ({round(K['initScale'] * 100)}%)", f'<input type="range" name="comfy.initScale" min="0.3" max="1" step="0.05" value="{esc(K["initScale"])}">')
            + field("Init background", f'<input type="color" name="comfy.initBg" value="{esc(K["initBg"])}">') + "</div>"
            + hint("The current preview frame (pose, direction, colours) is upscaled with nearest-neighbour onto the background and used as the init image. Lower denoise keeps the sprite's layout."))
           if K["mode"] == "img2img" else "")
        + '<div class="checks">' + chk("comfy.hires", "Hires fix (2nd pass)", K["hires"])
        + chk("comfy.faceDetail", "Face detail", K["faceDetail"], "Re-draws every face in a 768 px crop (needs ComfyUI-Impact-Pack + Impact-Subpack and models/ultralytics/bbox/face_yolov8m.pt)")
        + chk("comfy.greyscale", "True greyscale (B&W)", K["greyscale"], "Converts the image to neutral greyscale, for the · B&W manga and comic styles")
        + chk("comfy.save", "Save to ComfyUI output folder", K["save"], "Off = PreviewImage (temp files only)") + "</div>"
        + (('<div class="row">' + field(f"Upscale ×{K['hiresScale']}", f'<input type="range" name="comfy.hiresScale" min="1.1" max="2.5" step="0.05" value="{esc(K["hiresScale"])}">')
            + field(f"Hires denoise ({K['hiresDenoise']})", f'<input type="range" name="comfy.hiresDenoise" min="0.1" max="0.9" step="0.01" value="{esc(K["hiresDenoise"])}">') + "</div>") if K["hires"] else ""))
    pr = st.comfy["progress"]
    progress = (f'<div class="progress-wrap" id="comfy-progress"><div class="bar"><i style="width:{round(pr["value"] / max(1, pr["max"]) * 100)}%"></i></div>'
                f'<div class="hint" style="margin:4px 0 0">{esc(pr["label"])}</div></div>') if pr else ""
    return (
        '<form method="post" action="/set" class="auto">'
        + h3("ComfyUI connection") + hint("Start ComfyUI normally (default port 8188). The Python studio talks to it directly, so no CORS flags are needed.", "margin:0 0 10px")
        + '<div class="row">' + field("Server URL", text("comfy.url", K["url"]))
        + field("Status", '<div style="display:flex;gap:6px;align-items:center"><button type="submit" formaction="/act" name="act" value="comfy-connect" class="small">'
                + ("Refresh" if info else "Connect") + "</button>" + status_span(st.comfy["status"]) + "</div>") + "</div>"
        + '<div class="checks">' + chk("@gpuShare", f"Share the GPU with LM Studio{' (auto: ' + ('on' if gpu else 'off') + ')' if K['gpuShare'] == 'auto' else ''}", gpu,
                                       "Unload LM Studio's model before a render and free ComfyUI's models before an LM task.") + "</div></form>"
        + presets
        + '<form method="post" action="/set" class="auto">' + h3("Workflow")
        + field("Source", seg("comfy.workflow", [("builtin", "Built-in (from settings below)"), ("custom", "My API workflow")], K["workflow"]))
        + source + settings + "</form>"
        + node_editor(st)
        + '<div class="gen-bar">' + act("generate", "▶ Generate in ComfyUI", "primary") + act("interrupt", "■ Interrupt", "")
        + '<a class="button ghost" href="/dl/workflow" title="Download the API-format workflow that would be queued">Export workflow</a>'
        + act("free", "Free VRAM", "ghost", "Unload models and free VRAM") + "</div>"
        + progress + training_section(st))


def node_editor(st: Studio) -> str:
    K = st.state["comfy"]
    try:
        wf = st.assemble(st.params(0), "heroloom_init.png" if K["mode"] == "img2img" else None, skip_overrides=True)["workflow"]
    except Exception as e:  # noqa: BLE001
        return h3("Node settings") + hint(f"Configure the workflow first: {e}")
    keys, key = I.node_keys(wf, st.wf_mode()), st.wf_key()
    ov = (K.get("nodeOverrides") or {}).get(key) or {}
    raw = (st.comfy["info"] or {}).get("raw")
    total = sum(len(o) for o in ov.values())
    q = st.ui["nodeFilter"].lower()
    nodes = [(i, nd) for i, nd in wf.items() if not q or q in f"{i} {nd['class_type']} {(nd.get('_meta') or {}).get('title') or ''}".lower()]
    out = [h3("Node settings"), hint(f"Every input of every node in the {st.wf_mode()} workflow. Changes are stored per workflow ({key}) and applied last, so they win. "
                                      "“auto” inputs are filled from the character and Prompt tab unless you override them." + ("" if raw else " Connect to get dropdowns and ranges from ComfyUI."), "margin:0 0 8px"),
           '<form method="post" action="/act" style="display:flex;gap:6px;margin-bottom:8px">'
           f'<input type="search" name="filter" value="{esc(st.ui["nodeFilter"])}" placeholder="Filter nodes…" style="flex:1">'
           '<button type="submit" name="act" value="node-filter" class="small">Filter</button>'
           f'<button type="submit" name="act" value="overrides-reset" class="small ghost"{"" if total else " disabled"}>Reset {total or ""} overrides</button></form>']

    def auto(nd, k):
        return ((nd["class_type"] == "CLIPTextEncode" and k == "text") or k in ("seed", "noise_seed")
                or (nd["class_type"].endswith("LatentImage") and k in ("width", "height", "batch_size")) or (nd["class_type"] == "LoadImage" and k == "image"))
    for nid, nd in nodes:
        nk, o = keys[nid], ov.get(keys[nid]) or {}
        title = (nd.get("_meta") or {}).get("title")
        rows = []
        for k, v in (nd.get("inputs") or {}).items():
            if I.is_link(v):
                rows.append(f'<div class="ni"><label>{esc(k)}</label><span class="slot-meta">← #{esc(v[0])} {esc((wf.get(str(v[0])) or {}).get("class_type") or "")} [{esc(v[1])}]</span></div>')
                continue
            eff = o.get(k, v)
            spec = I.input_spec(raw, nd["class_type"], k) or {"kind": "bool" if isinstance(v, bool) else "number" if isinstance(v, (int, float)) else "string",
                                                              "int": isinstance(v, int) and not isinstance(v, bool), "multiline": isinstance(v, str) and len(v) > 60}
            name = f"@node:{nk}:{k}:{spec['kind']}{':int' if spec.get('int') else ''}"
            if spec["kind"] == "combo":
                optlist = spec.get("options") or []
                ctl = select(name, ([] if eff in optlist else [(eff, f"{eff} (not installed?)")]) + [(x, str(x)) for x in optlist], eff)
            elif spec["kind"] == "number":
                ctl = num(name, eff, min=spec.get("min"), max=spec.get("max"), step=spec.get("step") or "any")
            elif spec["kind"] == "bool":
                ctl = f'<input type="checkbox" name="{esc(name)}" value="1"{" checked" if eff else ""}>'
            elif spec.get("multiline") or len(str(eff)) > 60:
                ctl = area(name, eff, 3)
            else:
                ctl = text(name, eff)
            tail = (f'<button type="submit" formaction="/act" name="act" value="override-reset" class="small ghost" title="Reset to default" '
                    f'onclick="this.form.querySelector(\'[name=target]\').value={esc(json.dumps([nk, k]))}">↺</button>') if k in o else \
                ('<span class="auto">auto</span>' if auto(nd, k) else "<span></span>")
            rows.append(f'<div class="ni{" changed" if k in o else ""}"><label>{esc(k)}</label>{ctl}{tail}</div>')
        badge = f'<span class="badge">{len(o)} changed</span>' if o else ""
        out.append(f'<details class="node" data-node="{esc(nk)}"><summary><code>#{esc(nid)}</code><b>{esc(nd["class_type"])}</b>'
                   + (f'<span class="slot-meta">{esc(title)}</span>' if title and title != nd["class_type"] else "") + badge + "</summary>"
                   + '<form method="post" action="/set" class="auto node-inputs"><input type="hidden" name="target" value="">' + "".join(rows) + "</form></details>")
    return '<div id="node-editor">' + "".join(out) + "</div>"


def training_section(st: Studio) -> str:
    T = st.train
    used = sum(1 for x in T["items"] if x["use"])
    trig = st.trigger()
    grid = ""
    if T["items"]:
        grid = '<div class="train-grid">' + "".join(
            f'<div class="train-item{" on" if x["use"] else ""}"><a href="/media/{x["id"]}" target="_blank"><img src="/media/{x["id"]}" alt="training image {i + 1}" loading="lazy"></a>'
            + auto_form(f'<label class="chk"><input type="checkbox" name="@train:{x["id"]}:use" value="1"{" checked" if x["use"] else ""}> #{i + 1}</label>'
                        + area(f"@train:{x['id']}:caption", x["caption"], 3)) + "</div>" for i, x in enumerate(T["items"])) + "</div>"
    return (h3("Character LoRA training set")
            + hint("The strongest consistency for a long story: a small LoRA that has learned this character. This renders the character in varied shots, angles, expressions and backgrounds with the workflow above (best: ⚙ Animagine · likeness lock with a 👤 reference), captions each image, and downloads a dataset for kohya sd-scripts. Untick images where the face or outfit drifted, then train with npm run lora:train (about 20–40 min on an 8 GB card).", "margin:0 0 8px")
            + auto_form('<div class="row3">' + field("Images", num("@train-n", T["n"], min=4, max=60)) + field("Trigger word", text("@train-trigger", T["trigger"], placeholder=S.auto_trigger(st.state["identity"]["name"])))
                        + field("Steps (auto)", f'<input type="text" readonly value="{S.train_steps(used) if used else "–"}">') + "</div>")
            + '<div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px">'
            + act("train-gen", "Queueing…" if T["busy"] else f"✨ Generate {T['n']} training images", "primary small", "" if st.comfy["info"] else "Connect ComfyUI first", not st.comfy["info"] or T["busy"])
            + (f'<a class="button small" href="/dl/dataset.zip">⬇ Dataset ({used} images, .zip)</a>' if used >= 4 else f'<button class="small" disabled title="Select at least 4 images (15–30 is best)">⬇ Dataset ({used} images, .zip)</button>')
            + act("train-clear", "Clear", "small ghost", disabled=not T["items"]) + "</div>"
            + (f'<p class="hint train-status">{esc(T["status"])}</p>' if T["status"] else "") + grid
            + hint(f"Train: npm run lora:train -- <the .zip> --checkpoint {st.state['comfy']['ckpt'] or 'animagine-xl-4.0-opt.safetensors'}. The LoRA is installed into ComfyUI's models/loras/heroloom/; add it in the LoRA list above (built-in workflow) with the trigger “{trig}” in Prompt → extra positive."))


# ================================================================== outputs
def ai_output(st: Studio) -> tuple[str, str]:
    s, a = st.state, st.lm["ai"]
    t = V.LLM_TASKS.get(a["task"]) or {}
    busy = st.lm["busy"]
    if not a["task"] and not s["ai"]["description"] and not s["ai"]["positive"]:
        return ('<p class="legend" style="margin-top:0">Use the LM Studio tab to have a local LLM enhance the description, write prompts, invent a persona or design a character from a concept. Results stream in here.</p>', "LM Studio")
    out = []
    if a["task"]:
        out.append(f'<div class="lbl">{esc(t.get("label") or a["task"])}{" · streaming…" if busy else ""}</div>')
        if a.get("error"):
            out.append(f'<div class="warn">{esc(a["error"])}</div>')
        if a.get("input"):
            out.append(f'<p class="legend" style="margin-top:0">{esc((t.get("input") or {}).get("label") or "Input")}: “{esc(a["input"])}”</p>')
        d = a.get("data")
        if t.get("apply") == "design" and a.get("result"):
            res = a["result"]
            out.append(f'<div class="lbl">Equipped {len(res["applied"])} pieces</div><ul class="design-list">' + "".join(f"<li>{esc(x)}</li>" for x in res["applied"]) + "</ul>")
            if res.get("skipped"):
                out.append(f'<div class="warn">Skipped: {esc(", ".join(res["skipped"]))}</div>')
            out.append(f'<details><summary class="hint" style="cursor:pointer">Raw JSON</summary><pre class="code">{esc(json.dumps(d, indent=2, ensure_ascii=False))}</pre></details>')
        elif isinstance(d, dict) and t.get("apply") in ("persona", "identity"):
            out.append('<table class="tbl"><tbody>' + "".join(f"<tr><th>{esc(k)}</th><td>{esc(d[k] or '—')}</td></tr>" for k in ["name", "role", "personality", "marks", "backstory"] if k in d) + "</tbody></table>")
            out.append('<div style="display:flex;gap:6px;margin-top:10px">' + act("persona-apply", "Apply to character", "small primary") + act("persona-name", "Apply name only") + "</div>"
                       if t.get("apply") == "persona" else hint("Applied to the character (↶ to undo)."))
        elif isinstance(d, dict) and t.get("apply") == "prompts":
            out.append(f'<div class="lbl">Positive</div><pre class="code">{esc(d.get("positive"))}</pre><div class="lbl">Negative</div><pre class="code">{esc(d.get("negative"))}</pre>')
        elif d and t.get("apply") == "script" and st.script and not busy:
            out.append(script_view(st))
        elif isinstance(d, dict):
            speakable = set() if busy else set(t.get("speak") or [])
            then = t.get("then") or {}
            then_key, _, then_sub = (then.get("field") or "").partition("[].")

            def then_btn(value):
                return act("then", esc(then.get("label") or "Run next"), "small", task=then.get("task"), input=value)

            def cell(k, v):
                spoken = k in speakable
                if isinstance(v, list):
                    if all(not isinstance(x, (dict, list)) for x in v):
                        return "".join(f'<div class="line-speak"><span>{esc(x)}</span>{speak_btn(st, str(x)) if spoken else ""}</div>' for x in v)
                    rows = []
                    for x in v:
                        if isinstance(x, dict) and isinstance(x.get("text"), str):
                            who = f"{x['speaker']}{' (' + x['type'] + ')' if x.get('type') and x['type'] != 'speech' else ''}: " if x.get("speaker") else "Narration: " if x.get("type") == "narration" else ""
                            line = f'<div class="line-speak"><span>{esc(who + x["text"])}</span></div>'
                        else:
                            line = "<span>" + esc(" · ".join(str(vv) if kk == then_sub else f"{kk.replace('_', ' ')}: {json.dumps(vv) if isinstance(vv, (dict, list)) else vv}" for kk, vv in (x or {}).items())) + "</span>"
                        rows.append(f'<div class="sub-item">{line}' + (speak_btn(st, x["text"], x.get("type") or "speech") if spoken and isinstance(x, dict) and x.get("text") else "")
                                    + (then_btn(str(x[then_sub])) if k == then_key and then_sub and isinstance(x, dict) and x.get(then_sub) else "") + "</div>")
                    return "".join(rows)
                if isinstance(v, dict):
                    return f'<pre class="code">{esc(json.dumps(v, indent=2, ensure_ascii=False))}</pre>'
                return (esc("" if v is None else v) + (f'<div class="line-speak">{speak_btn(st, str(v))}</div>' if spoken and v else "")
                        + (f"<div>{then_btn(str(v))}</div>" if k == then_key and not then_sub and v else ""))
            if a["task"] == "likeness-check" and isinstance(d.get("score"), (int, float)):
                out.append(f'<div class="score s{max(0, min(10, round(d["score"])))}">{esc(d["score"])}/10</div>')
            out.append('<table class="tbl"><tbody>' + "".join(f'<tr><th>{esc(k.replace("_", " "))}</th><td>{cell(k, v)}</td></tr>' for k, v in d.items()) + "</tbody></table>")
            if speakable:
                out.append(hint("🔊 speaks a line with Voicebox." if s["voice"]["profile"] else "Choose a Voicebox voice in the LM Studio tab to hear these lines."))
        else:
            txt_ = I.strip_think(a.get("text") or "") or (f"thinking… ({a.get('thinking'):,} chars of reasoning)" if a.get("thinking") else "…")
            out.append(f'<div class="{"code" if t.get("output") == "json" and busy else "prose"}" id="ai-stream">{esc(txt_)}</div>')
    if s["ai"]["description"] and t.get("apply") != "description":
        out.append(f'<div class="lbl" style="margin-top:14px">Stored AI description {"(in use)" if s["ai"]["useDescription"] else "(not in use)"}</div><div class="prose">{esc(s["ai"]["description"])}</div>')
    tx = st.ai_text() or ""
    return "".join(out), ("streaming…" if busy else f"{len(tx.split())} words")


def speak_btn(st: Studio, text_: str, type_: str = "speech") -> str:
    busy = text_ in st.vb["busy"]
    prof = st.state["voice"]["profile"]
    clip = st.vb["clips"].get(text_)
    audio = f'<audio src="/media/{clip}" controls preload="metadata" class="line-audio"></audio>' if clip and st.render_by_id(clip) else ""
    return act("speak", "…" if busy else "🔊", "small ghost", "Speak this line with Voicebox" if prof else "Choose a Voicebox voice in the LM Studio tab first",
               busy or not prof, text=text_, type=type_) + audio


def script_view(st: Studio) -> str:
    sc, ok = st.script, bool(st.comfy["info"])
    name = st.state["identity"]["name"] or "The character"
    out = [f'<div class="lbl">{esc(sc.get("title") or "Comic page")}</div>', f'<p class="legend" style="margin-top:0">{esc(sc["summary"])}</p>' if sc.get("summary") else "",
           '<div class="script-actions">' + act("panels-render", f"▶ Render all {len(sc['panels'])} panels", "small primary",
                                                "Queue one ComfyUI render per panel with the current workflow" if ok else "Connect ComfyUI first", not ok)
           + act("voice-page", "🔊 Voice the page", "small", "Speak every bubble with Voicebox and join them into one clip", not st.state["voice"]["profile"])
           + '<a class="button small" href="/?o=comic">📖 Lay out the page</a><a class="button small ghost" href="/dl/script.json">⬇ Script JSON</a></div>', '<ol class="script">']
    imgs = st.images()
    for i, p in enumerate(sc["panels"]):
        r = next((x for x in imgs if x.get("panel") == i and x.get("script") == sc.get("id")), None)
        thumb = f'<img src="/media/{r["id"]}" alt="panel {i + 1}" class="panel-thumb">' if r else f'<div class="panel-thumb empty">{i + 1}</div>'
        desc = " ".join(x for x in (p.get("desc"), p.get("action") and f"{name}: {p['action']}", p.get("expression") and f"({p['expression']})") if x)
        bubbles = "".join(
            f'<div class="bubble-line {esc(b["type"])}"><b>{esc(("Narration" if b["type"] == "narration" else b.get("speaker") or "?") + (" (" + b["type"] + ")" if b["type"] not in ("speech", "narration") else ""))}: </b>{esc(b["text"])}{speak_btn(st, b["text"], b["type"])}</div>'
            for b in p.get("bubbles") or [])
        out.append(f'<li class="panel-row">{thumb}<div><div class="slot-meta">{esc(p.get("shot"))} · {esc(p.get("angle"))}{" · " + esc(p["location"]) if p.get("location") else ""}</div>'
                   f'<div>{esc(desc)}</div>{bubbles}' + (f'<div class="slot-meta">SFX: {esc(", ".join(p["sfx"]))}</div>' if p.get("sfx") else "")
                   + act("panel-render", "↻ Re-render" if r else "▶ Render", "small ghost", disabled=not ok, i=i) + "</div></li>")
    out.append("</ol>")
    return "".join(out)


def renders_output(st: Studio) -> tuple[str, str]:
    pr, rs = st.comfy["progress"], st.comfy["renders"]
    out = []
    if pr:
        out.append(f'<div class="bar"><i style="width:{round(pr["value"] / max(1, pr["max"]) * 100)}%"></i></div><p class="hint" style="margin:4px 0 10px">{esc(pr["label"])}</p>')
    if not rs:
        out.append('<p class="legend" style="margin-top:0">Images generated through the ComfyUI tab appear here.</p>')
        return "".join(out), "ComfyUI"
    figs = []
    for r in rs:
        src = f"/media/{r['id']}"
        if r["audio"]:
            media = f'<div class="audio-card"><span class="audio-icon">{"🗣" if r.get("voice") else "🎵"}</span><audio src="{src}" controls preload="metadata" title="{esc(r.get("filename"))}"></audio></div>'
        elif r["video"]:
            media = f'<video src="{src}" controls loop muted autoplay playsinline preload="metadata" title="{esc(r.get("filename"))}"></video>'
        else:
            media = f'<a href="{src}" target="_blank" rel="noopener"><img src="{src}" alt="{esc(r.get("filename"))}" loading="lazy"></a>'
        cap = f"🗣 {r['voice']}: “{r['prompt']}”" if r.get("voice") else f"{'🎬 ' if r['video'] else '🎵 ' if r['audio'] else ''}seed {r['seed']}"
        btns = ""
        if not r.get("voice"):
            btns += act("seed-reuse", "♻", "small ghost", "Reuse this seed", seed=r["seed"])
        if not r["video"] and not r["audio"]:
            btns += act("ref-from", "👤", "small ghost", "Use as character reference / start frame / image to edit (%REF_IMAGE%)", id=r["id"], name="REF_IMAGE")
            btns += act("ref-from", "🕺", "small ghost", "Use as pose reference (%POSE_IMAGE%)", id=r["id"], name="POSE_IMAGE")
            btns += act("ref-from", "🏁", "small ghost", "Use as the end frame of a video (%END_IMAGE%)", id=r["id"], name="END_IMAGE")
        btns += f'<a class="button small ghost" href="{src}?dl=1" title="Download">⬇</a>'
        figs.append(f'<figure class="{"video" if r["video"] else "audio" if r["audio"] else ""}">{media}<figcaption><span title="{esc(r.get("prompt"))}">{esc(cap)}</span>{btns}</figcaption></figure>')
    out.append('<div class="gallery">' + "".join(figs) + "</div>")
    return "".join(out), f"{len(rs)} render{'' if len(rs) == 1 else 's'}"


def comic_output(st: Studio) -> tuple[str, str]:
    sc, renders = st.script, st.images()
    if not sc and not renders:
        return ('<p class="legend" style="margin-top:0">Lay out a manga or comic page: run the “Comic page script” task in the LM Studio tab (or just render a few images in the ComfyUI tab), render the panels, and they appear here with their speech bubbles. Export the page as a PNG.</p>', "Comic")
    o, d = st.comic_opts, comic.style_defaults(st.state["scene"]["style"])
    n = st.comic_panel_count()
    rects = comic.layout_for(n, o["layout"])
    slots = st.comic_slots(len(rects))
    eff = st.comic_effective()
    controls = (
        '<div class="row3">'
        + field("Layout", select("@comic:layout", [("auto", f"Auto ({comic.LAYOUT_LABELS[str(max(1, min(6, n)))]})"), *comic.LAYOUT_LABELS.items()], o["layout"]))
        + field("Page", select("@comic:page", [(p, p) for p in comic.PAGES], o["page"]))
        + field("Reading", seg("@comic:dir", [("auto", f"Auto ({'R→L' if d['dir'] == 'rtl' else 'L→R'})"), ("rtl", "R→L"), ("ltr", "L→R")], o["dir"])) + "</div>"
        + '<div class="row3">'
        + field("Lettering", select("@comic:font", [("auto", f"Auto ({comic.FONTS[d['font']]['label'].split(' (')[0]})"), *[(k, f["label"]) for k, f in comic.FONTS.items()]], o["font"]))
        + field("Sound effects", select("@comic:sfxFont", [("auto", f"Auto ({comic.SFX_FONTS[d['sfxFont']]['label']})"), *[(k, f["label"]) for k, f in comic.SFX_FONTS.items()]], o["sfxFont"]))
        + field("Black & white", seg("@comic:bw", [("auto", f"Auto ({'on' if d['bw'] else 'off'})"), ("on", "On"), ("off", "Off")], o["bw"])) + "</div>"
        + '<div class="checks">' + chk("@comic:lettering", "Letter the page (bubbles + SFX from the script)", o["lettering"])
        + f'<label class="chk">Gutter <input type="range" name="@comic:gutter" min="0" max="60" value="{esc(o["gutter"])}"></label></div>'
        + '<div class="comic-slots">' + "".join(
            f'<label class="comic-slot">' + (f'<img src="/media/{slots[i]["id"]}" alt="">' if slots[i] else f'<span class="panel-thumb empty">{i + 1}</span>')
            + select(f"@comic-slot:{i}", [("", f"Panel {i + 1}: auto"), *[(r["id"], f"#{len(renders) - k}" + (f" · panel {r['panel'] + 1}" if r.get("panel") is not None and sc and r.get("script") == sc.get("id") else "") + f" · seed {r['seed']}") for k, r in enumerate(renders)]],
                     o["slots"].get(str(i), "")) + "</label>" for i in range(len(rects))) + "</div>")
    key = hashlib.sha1(json.dumps([o, [r["id"] if r else None for r in slots], sc, st.state["scene"]["style"]], sort_keys=True, default=str).encode()).hexdigest()[:12]
    body = (auto_form(controls)
            + '<div style="display:flex;gap:6px;margin:8px 0"><a class="button small primary" href="/dl/comic.png">⬇ PNG</a>'
            + '<a class="button small" href="/dl/comic.cbz" title="A one-page comic book archive (.cbz) for comic readers">⬇ CBZ</a>'
            + (act("panels-render", "▶ Render the panels", "small", "Queue one ComfyUI render per script panel" if st.comfy["info"] else "Connect ComfyUI in the ComfyUI tab first", not st.comfy["info"]) if sc else "")
            + act("comic-reset", "Reset panel picks", "small ghost") + "</div>"
            + f'<img class="comic-page" src="/comic.png?k={key}" alt="comic page">')
    return body, f"{len(rects)} panels · {'right to left' if eff['dir'] == 'rtl' else 'left to right'}"


def output_body(st: Studio) -> tuple[str, str]:
    tab, s = st.ui["out"], st.state
    desc, prompts = st.out["desc"], st.out["prompts"]
    if tab == "desc":
        pre = '<p class="legend" style="margin-top:0">✦ Showing the LM Studio-enhanced description (toggle in the LM Studio tab).</p>' if s["ai"]["useDescription"] and s["ai"]["description"] else ""
        return pre + f'<div class="prose">{esc(desc["prose"])}</div>', f"{len(desc['prose'].split())} words · {s['prompt']['detail']} detail"
    if tab in ("pos", "neg", "params"):
        t = prompts["positive"] if tab == "pos" else prompts["negative"] if tab == "neg" else prompts["params"]
        pre = '<p class="legend" style="margin-top:0">✦ Using LM Studio-written prompts (toggle in the LM Studio tab).</p>' if tab in ("pos", "neg") and s["ai"]["usePrompts"] and s["ai"]["positive"] else ""
        post = ""
        if tab == "pos" and prompts.get("natural"):
            post = '<p class="legend">Natural-language model: the prompt is prose. Weights are not used.</p>'
        if tab == "neg" and (V.MODELS.get(s["prompt"]["model"]) or {}).get("label", "").startswith("Flux"):
            post = '<p class="legend">Flux ignores negative prompts at CFG 1. Use this only with CFG-based workflows.</p>'
        return pre + f'<pre class="code">{highlight_weights(t)}</pre>' + post, token_info(G.approx_tokens(t))
    if tab == "tags":
        return ('<div class="tag-cloud">' + "".join(f'<span class="tag" data-g="{esc(t["group"])}" title="{esc(t["group"])}">{esc(t["tag"])}' + (f"<small>×{t['w']}</small>" if t["w"] != 1 else "") + "</span>" for t in prompts["tags"])
                + '</div><p class="legend">Colour key: teal = quality/style · amber = subject · violet = hair/face · blue = pose/scene · grey = outfit &amp; gear.</p>', f"{len(prompts['tags'])} tags")
    if tab == "ai":
        return ai_output(st)
    if tab == "renders":
        return renders_output(st)
    if tab == "comic":
        return comic_output(st)
    if tab == "credits":
        lst = G.credits(st.ix, s)
        return ('<p class="legend" style="margin-top:0">Attribution for the sprite assets this character uses (required by CC-BY / CC-BY-SA / OGA-BY / GPL if you redistribute the sprites).</p><div class="credits-list">'
                + "".join(f'<div class="credit"><b>{esc(", ".join(c["items"]))}</b><div>by {esc(", ".join(c["authors"]))}</div><div class="lic">{esc(" / ".join(c["licenses"]))}</div>'
                          + "".join(f'<div><a href="{esc(u)}" target="_blank" rel="noopener">{esc(u)}</a></div>' for u in c["urls"])
                          + (f'<div class="slot-meta">{esc(c["notes"])}</div>' if c.get("notes") else "") + "</div>" for c in lst) + "</div>", f"{len(lst)} sources")
    o = st.output(tab)
    return f'<pre class="code">{esc(o["text"])}</pre>', f"{len(o['text']):,} chars"


# ================================================================== page
def stage(st: Studio) -> str:
    s, ix, cat = st.state, st.ix, st.cat
    S_ = s["scene"]
    k = sprite_key(st)
    tags = M.provided_tags(ix, s)
    sel_items = M.selected_items(ix, s)
    issues = [(x, M.availability(ix, s, x["item"], tags)) for x in sel_items]
    issues = [(x, av) for x, av in issues if not av["ok"]]
    warn = ('<div class="warn"><b>Not drawn: </b>' + esc(" · ".join(f"{x['item']['name']} ({av['why']})" for x, av in issues)) + "</div>") if issues else ""
    chips = []
    for x in sel_items:
        if x["slot"] in ("body", "shadow"):
            continue
        item = x["item"]
        c = None
        if item["recolors"]:
            key = M.item_channel_keys(ix, s, item)[0]["key"]
            c = M.key_colors(cat, key) if key else M.channel_source_colors(cat, item["recolors"][0])
        dot = (c[3] if len(c) > 3 else c[1]) if c else "#666"
        chips.append(f'<a class="chip" href="/?e=appearance&amp;focus={esc(x["slot"])}#slot-{esc(x["slot"])}" title="{esc(V.slot_info(x["slot"])["label"])}: {esc(G.describe_item(ix, s, item, x["sel"])["phrase"])}">'
                     f'<span class="dot" style="background:{esc(dot)}"></span>{esc(item["name"])}</a>')
    info = sprite_info(st, k)
    anim_opts = [(a, f"Pose: {((V.POSES.get(a) or [None, a])[1] or a).split(',')[0]}") for a in cat["animations"]]
    hud = f"{info.get('layers', 0)} layers" + (f" · {info['derived']} derived" if info.get("derived") else "") + (f" · {info['missing']} missing" if info.get("missing") else "") + f" · {info.get('frames', 1)} frames"
    return (f'<div class="canvas-wrap" id="canvas-wrap" data-bg="{esc(st.ui["bg"])}"><img id="sprite" src="/sprite.gif?k={k}" width="320" height="320" alt="Animated sprite preview">'
            f'<div class="canvas-hud"><span id="hud-layers">{esc(hud)}</span></div></div>'
            '<form method="post" action="/set" class="auto stage-controls">' + select("scene.animation", anim_opts, S_["animation"], **{"aria-label": "Animation"})
            + '<div class="dirpad" role="group" aria-label="Direction">' + "".join(
                f'<button type="submit" name="scene.direction" value="{d}" title="{t}" aria-pressed="{str(S_["direction"] == d).lower()}">{g}</button>'
                for d, t, g in (("up", "Back", "▲"), ("left", "Left", "◀"), ("down", "Front", "▼"), ("right", "Right", "▶"))) + "</div>"
            + select("@ui:bg", [("checker", "Checker"), ("dark", "Dark"), ("light", "Light"), ("grass", "Grass")], st.ui["bg"], **{"aria-label": "Preview background"})
            + f'<a class="button small" href="/sprite.png?size=512&amp;k={k}" download="{esc(slug(s["identity"]["name"]))}-{esc(S_["animation"])}-{esc(S_["direction"])}.png" title="Download this frame as a PNG">⬇ PNG</a></form>'
            f'<p class="summary" id="summary">{esc(st.out["desc"]["summary"])}</p><div id="warnings">{warn}</div><div class="chips" id="chips" aria-label="Equipped">{"".join(chips)}</div>')


def sprite_info(st: Studio, k: str) -> dict:
    if ("info", k) not in _SPRITE_CACHE:
        _SPRITE_CACHE[("info", k)] = sprite.render_frame(st.ix, st.state)[1]
    return _SPRITE_CACHE[("info", k)]


def sprite_key(st: Studio) -> str:
    return hashlib.sha1(sprite.plan_key(st.ix, st.state).encode()).hexdigest()[:12]


def presets_menu(st: Studio) -> str:
    mine = st.presets()
    out = ['<details class="menu"><summary class="button">★ Presets</summary><div class="menu-pop">']
    out += [f'<div class="preset">{act("preset-load", esc(k), "small", f"Load “{k}”", name=k)}{act("preset-del", "✕", "small ghost", "Delete", name=k)}</div>' for k in mine] or ['<p class="empty">No saved presets yet.</p>']
    if V.CHARACTER_PRESETS:
        out.append('<div class="lbl">Examples</div>')
        out += [f'<div class="preset">{act("example", esc(p["name"]), "small", p.get("description") or p["name"], id=pid)}</div>' for pid, p in V.CHARACTER_PRESETS.items()]
    out.append(f'<form method="post" action="/act" class="save"><input type="text" name="name" placeholder="Preset name" value="{esc(st.state["identity"]["name"])}">'
               '<button type="submit" name="act" value="preset-save" class="small primary">Save current</button></form>'
               '<div class="save"><a class="button small" href="/dl/presets">Export all</a><a class="button small" href="/dl/out?tab=json">Export current</a></div>'
               '<form method="post" action="/upload" enctype="multipart/form-data" class="save"><input type="hidden" name="act" value="import">'
               '<label class="small">⇪ Import JSON <input type="file" name="file" accept=".json,application/json" onchange="this.form.submit()"></label></form></div></details>')
    return "".join(out)


def busy_sig(st: Studio) -> str:
    """changes whenever a background job reports something the page should show"""
    a = st.lm["ai"]
    pr = st.comfy["progress"] or {}
    return json.dumps([st.lm["busy"], len(a.get("text") or ""), a.get("thinking"), a.get("error"), st.lm["status"], pr.get("label"), len(st.comfy["renders"]),
                       st.comfy["status"], st.vb["status"], sorted(st.vb["busy"]), st.train["status"], len(st.train["items"]), st.train["busy"],
                       len(st.undo_stack), st.ui["toast"], (st.script or {}).get("id")], default=str)


def page(st: Studio) -> str:
    s, ui = st.state, st.ui
    panes = {"character": pane_character, "appearance": pane_appearance, "scene": pane_scene, "prompt": pane_prompt, "batch": pane_batch,
             "lmstudio": pane_lm, "comfy": pane_comfy, "assets": pane_assets}
    pane = panes.get(ui["editor"], pane_character)(st)
    body, meta = output_body(st)
    prompts = st.out["prompts"]
    toast_ = ui.pop("toast", "") if ui.get("toast") else ""
    ui["toast"] = ""
    tabs_e = "".join(f'<a role="tab" href="/?e={k}" aria-selected="{str(k == ui["editor"]).lower()}">{esc(label)}</a>' for k, label in EDITOR_TABS)
    tabs_o = "".join(f'<a role="tab" href="/?o={k}" aria-selected="{str(k == ui["out"]).lower()}">{esc(label)}</a>' for k, label in OUT_TABS)
    copyable = "" if ui["out"] in ("ai", "renders", "comic", "credits", "tags") else esc(st.output(ui["out"])["text"])
    tp, tn = prompts["tokens"]["pos"], prompts["tokens"]["neg"]
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Heroloom (Python studio)</title>
<meta name="author" content="Mosberg (https://github.com/Mosberg)">
<meta name="theme-color" content="#121419">
<link rel="icon" href="/brand/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="/app/styles.css">
<style>{EXTRA_CSS}</style>
</head>
<body data-sig="{esc(hashlib.sha1(busy_sig(st).encode()).hexdigest()[:10])}">
<header class="topbar">
  <div class="brand"><img class="logo" src="/brand/logo.svg" alt="" width="38" height="38"><div>
    <h1>Hero<span class="accent">loom</span> <small class="py">Python</small></h1>
    <p class="tagline">Weave sprite heroes into words, prompts &amp; art · {st.cat['stats']['definitions']:,} LPC assets · by <a href="https://github.com/Mosberg" target="_blank" rel="noopener">Mosberg</a></p></div></div>
  <div class="actions">
    <form method="post" action="/act" class="split"><button type="submit" name="act" value="random" class="primary" title="Randomize unlocked slots (R)">🎲 Randomize</button>
      {select("theme", opts_of(V.THEMES), s["random"]["theme"], title="Randomizer theme", onchange="this.form.requestSubmit(this.form.querySelector('[value=theme]'))")}<button type="submit" name="act" value="theme" hidden></button></form>
    {act("colors", "🎨 Colors", "", "Re-roll colours only (C)")}
    {act("undo", "↶", "", "Undo (Ctrl+Z)", not st.undo_stack)}
    {act("redo", "↷", "", "Redo (Ctrl+Y)", not st.redo_stack)}
    {presets_menu(st)}
    <a class="button" href="/dl/state" title="Download this character as JSON (import it in either studio)">⬇ Save</a>
    <form method="post" action="/act" class="inline" onsubmit="return confirm('Reset to the default character? (You can undo.)')"><button type="submit" name="act" value="reset" class="ghost" title="Reset to the default character">Reset</button></form>
  </div>
</header>
<main class="layout">
  <section class="panel editor" aria-label="Customizer"><nav class="tabs" role="tablist">{tabs_e}</nav><div class="tab-body" id="pane-{esc(ui['editor'])}">{pane}</div></section>
  <section class="panel stage" aria-label="Preview">{stage(st)}</section>
  <section class="panel output" aria-label="Generated output">
    <nav class="tabs" role="tablist">{tabs_o}</nav>
    <div class="out-head"><span class="out-meta" id="out-meta">{esc(meta)}</span><div class="out-actions">
      {f'<button class="small primary" data-copy="{copyable}">Copy</button>' if copyable else ''}<a class="button small" href="/dl/out?tab={esc(ui['out'])}">Download</a></div></div>
    <div class="out-body" id="out-body">{body}</div>
    <div class="quick">
      <div class="quick-row"><b>Positive</b><span class="tok{' over' if tp > 225 else ''}">{esc(token_info(tp))}</span><button class="small ghost" data-copy="{esc(prompts['positive'])}">Copy</button></div>
      <div class="quick-row"><b>Negative</b><span class="tok{' over' if tn > 225 else ''}">{esc(token_info(tn))}</span><button class="small ghost" data-copy="{esc(prompts['negative'])}">Copy</button></div>
    </div>
  </section>
</main>
<footer class="site-footer">Heroloom © 2026 <a href="https://github.com/Mosberg" target="_blank" rel="noopener">Mosberg</a> · MIT · Python studio v{__version__} · sprite art by the <a href="https://github.com/LiberatedPixelCup/Universal-LPC-Spritesheet-Character-Generator" target="_blank" rel="noopener">LPC contributors</a> (see Credits)</footer>
<div id="toast" class="toast{' show' if toast_ else ''}" role="status" aria-live="polite">{esc(toast_)}</div>
<script>{SCRIPT}</script>
</body>
</html>"""


EXTRA_CSS = """
form.inline { display: inline; margin: 0; }
a.chip { color: inherit; text-decoration: none; }
.preset-grid form.inline, .task-grid form.inline { display: contents; }
.stage-controls { flex-wrap: wrap; }
a.button { display: inline-flex; align-items: center; justify-content: center; gap: 6px; padding: 7px 12px; border-radius: 8px; border: 1px solid var(--line, #2a2f3a);
  background: var(--btn, #1c2029); color: inherit; text-decoration: none; font: inherit; font-size: 13px; cursor: pointer; }
a.button.small { padding: 4px 9px; font-size: 12px; }
a.button.primary { background: var(--accent, #f0b44c); color: #1a1205; border-color: transparent; font-weight: 600; }
a.button.ghost { background: transparent; }
.tabs a { display: inline-block; padding: 8px 11px; color: var(--muted, #9aa3b5); text-decoration: none; border-bottom: 2px solid transparent; font-size: 13px; white-space: nowrap; }
.tabs a[aria-selected="true"] { color: var(--text, #e8eaf0); border-bottom-color: var(--accent, #f0b44c); }
#sprite { image-rendering: pixelated; width: 320px; height: 320px; display: block; margin: 0 auto; }
.swatch-sel { display: inline-flex; align-items: center; gap: 6px; }
.swatch-sel select { max-width: 150px; }
details.menu { position: relative; }
details.menu > summary { list-style: none; }
details.menu > summary::-webkit-details-marker { display: none; }
details.menu .menu-pop { display: block; position: absolute; right: 0; top: calc(100% + 6px); z-index: 30; }
.h1 small.py, h1 small.py { font-size: 11px; font-weight: 600; letter-spacing: .06em; text-transform: uppercase; color: #1a1205; background: var(--accent, #f0b44c); border-radius: 5px; padding: 1px 6px; vertical-align: middle; }
.toast.show { opacity: 1; transform: translate(-50%, 0); }
.save label.small { cursor: pointer; font-size: 12px; }
.save label.small input { max-width: 170px; }
"""

SCRIPT = r"""
(() => {
  const key = 'heroloom-py-scroll';
  const save = () => { const s = {}; document.querySelectorAll('.tab-body, .out-body').forEach((el, i) => { s[i] = el.scrollTop; }); s.y = scrollY;
    const a = document.activeElement; if (a && a.name) s.focus = a.name; sessionStorage.setItem(key, JSON.stringify(s)); };
  try { const s = JSON.parse(sessionStorage.getItem(key) || '{}'); document.querySelectorAll('.tab-body, .out-body').forEach((el, i) => { if (s[i]) el.scrollTop = s[i]; });
    if (s.y) scrollTo(0, s.y); if (s.focus) { const el = document.querySelector(`[name="${CSS.escape(s.focus)}"]`); if (el && el.type !== 'submit') el.focus({ preventScroll: true }); } } catch {}
  addEventListener('beforeunload', save);
  // auto forms: a button posts just its own name / value (plus a node target), not the whole form
  document.addEventListener('submit', (e) => {
    const f = e.target, b = e.submitter;
    if (!f.classList.contains('auto')) return;
    e.preventDefault();
    const fd = new URLSearchParams();
    if (b && b.name) fd.append(b.name, b.value);
    const tg = f.querySelector('[name=target]'); if (tg) fd.append('target', tg.value);
    fetch((b && b.getAttribute('formaction')) || f.getAttribute('action'), { method: 'POST', body: fd, headers: { 'X-Heroloom': 'fetch' } }).then(() => { save(); location.reload(); });
  });
  // auto forms: post just the changed field, then reload
  document.addEventListener('change', (e) => {
    const el = e.target, f = el.form;
    if (!f || !f.classList.contains('auto') || !el.name || el.type === 'file') return;
    const fd = new URLSearchParams();
    fd.append(el.name, el.type === 'checkbox' ? (el.checked ? '1' : '0') : el.value);
    if (el.name.startsWith('@node:') && f.querySelector('[name=target]')) fd.append('target', '');
    setTimeout(() => fetch(f.getAttribute('action'), { method: 'POST', body: fd, headers: { 'X-Heroloom': 'fetch' } }).then(() => { save(); location.reload(); }), 0);
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && e.target.form && e.target.form.classList.contains('auto') && e.target.tagName === 'INPUT') { e.preventDefault(); e.target.blur(); }
    const typing = /INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName);
    if (typing || e.altKey) return;
    const post = (a) => fetch('/act', { method: 'POST', body: new URLSearchParams({ act: a }), headers: { 'X-Heroloom': 'fetch' } }).then(() => { save(); location.reload(); });
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') { e.preventDefault(); post(e.shiftKey ? 'redo' : 'undo'); }
    else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'y') { e.preventDefault(); post('redo'); }
    else if (!e.ctrlKey && !e.metaKey && e.key === 'r') post('random');
    else if (!e.ctrlKey && !e.metaKey && e.key === 'c') post('colors');
  });
  // copy buttons
  document.addEventListener('click', (e) => { const b = e.target.closest('[data-copy]'); if (!b) return; navigator.clipboard?.writeText(b.dataset.copy);
    const t = document.getElementById('toast'); t.textContent = 'Copied'; t.classList.add('show'); setTimeout(() => t.classList.remove('show'), 1500); });
  // appearance groups: remember open / closed
  document.querySelectorAll('details.group').forEach((d) => d.addEventListener('toggle', () => {
    fetch('/set', { method: 'POST', body: new URLSearchParams({ ['@group:' + d.dataset.group]: d.open ? '1' : '0' }), headers: { 'X-Heroloom': 'fetch' } })
      .then(() => { if (d.open && !d.querySelector('.slot')) { save(); location.reload(); } });
  }));
  // node editor: keep open nodes across reloads
  const openNodes = new Set(JSON.parse(sessionStorage.getItem('heroloom-py-nodes') || '[]'));
  document.querySelectorAll('details.node').forEach((d) => { if (openNodes.has(d.dataset.node)) d.open = true;
    d.addEventListener('toggle', () => { d.open ? openNodes.add(d.dataset.node) : openNodes.delete(d.dataset.node); sessionStorage.setItem('heroloom-py-nodes', JSON.stringify([...openNodes])); }); });
  const t = document.getElementById('toast'); if (t.classList.contains('show')) setTimeout(() => t.classList.remove('show'), 3000);
  // background jobs (LM Studio, ComfyUI, Voicebox): reload when their status changes and nothing is being edited
  const sig = document.body.dataset.sig;
  setInterval(() => fetch('/status').then((r) => r.json()).then((j) => {
    const a = document.activeElement, editing = a && /INPUT|TEXTAREA|SELECT/.test(a.tagName) && a.type !== 'submit';
    if (j.sig !== sig && !editing) { save(); location.reload(); }
  }).catch(() => {}), 1200);
})();
"""


# ================================================================== request handling
def set_path(state: dict, path: str, raw: str) -> bool:
    """state[a][b] = raw coerced to the current value's type; False if the path does not exist"""
    *parents, last = path.split(".")
    obj = state
    for p in parents:
        obj = obj.get(p) if isinstance(obj, dict) else None
        if obj is None:
            return False
    if not isinstance(obj, dict) or last not in obj:
        return False
    cur = obj[last]
    if isinstance(cur, bool):
        obj[last] = raw in ("1", "true", "on")
    elif isinstance(cur, (int, float)):
        try:
            v = float(raw)
        except ValueError:
            return False
        obj[last] = int(v) if v.is_integer() and isinstance(cur, int) else v
    else:
        obj[last] = raw.strip() if path.endswith(("url", "profile")) else raw
    return True


def apply_set(st: Studio, form: list) -> None:
    """POST /set: plain dotted paths into the state, plus special @-keys"""
    ui = st.ui
    plain, special = [], []
    for k, v in form:
        (special if k.startswith("@") else plain).append((k, v))
    for k, v in special:
        if k.startswith("@ui:"):
            name = k[4:]
            ui[name] = v in ("1", "true") if isinstance(ui.get(name), bool) else v
            st.save()
        elif k.startswith("@group:"):
            g = k[7:]
            ui["open"] = [x for x in ui["open"] if x != g] + ([g] if v == "1" else [])
            st.save()
        elif k.startswith("@comic:"):
            name = k[7:]
            st.comic_opts[name] = (v == "1") if name == "lettering" else int(v) if name == "gutter" else v
        elif k.startswith("@comic-slot:"):
            i = k.split(":")[1]
            if v:
                st.comic_opts["slots"][i] = v
            else:
                st.comic_opts["slots"].pop(i, None)
        elif k.startswith("@train:"):
            _, rid, what = k.split(":")
            x = next((x for x in st.train["items"] if x["id"] == rid), None)
            if x:
                x[what] = (v == "1") if what == "use" else v
        elif k == "@train-n":
            try:
                st.train["n"] = max(4, min(60, round(float(v)) or 20))
            except ValueError:
                pass
        elif k == "@train-trigger":
            st.train["trigger"] = v
    before = json.dumps(st.state, sort_keys=True)

    def go(s):
        for k, v in plain:
            set_path(s, k, v)
        for k, v in special:
            apply_special(st, s, k, v)
    workflow = next((v for k, v in special if k == "@workflow" and v), None)
    special = [(k, v) for k, v in special if k != "@workflow"]
    with st.lock:
        snap = json.loads(before)
        go(st.state)
        if json.dumps(st.state, sort_keys=True) != before:
            st.undo_stack.append(json.dumps(snap))
            del st.undo_stack[:-80]
            st.redo_stack.clear()
            st.save()
        st.render_outputs()
    if workflow:
        st.load_library_workflow(workflow)


def apply_special(st: Studio, s: dict, k: str, v: str) -> None:
    ix = st.ix
    if k == "@bodyType" and v in st.cat["bodyTypes"]:
        M.apply_body_type(ix, s, v)
    elif k == "@model" and v in V.MODELS:
        m = V.MODELS[v]
        s["prompt"].update(model=v, width=m["size"][0], height=m["size"][1], cfg=m["cfg"], steps=m["steps"], sampler=m["sampler"])
    elif k == "@size" and re.fullmatch(r"\d+x\d+", v):
        w, h = map(int, v.split("x"))
        s["prompt"].update(width=w, height=h)
    elif k == "@loader":
        s["comfy"]["loader"] = v
        if v == "zimage":
            s["prompt"].update(model="zimage", cfg=1, steps=8)
        if v == "unet" and s["prompt"]["model"] != "flux":
            s["prompt"].update(model="flux", cfg=3.5, steps=25)
    elif k == "@gpuShare":
        s["comfy"]["gpuShare"] = v == "1"
    elif k.startswith("@stylemod:"):
        gid = k[10:]
        mods = s["scene"].setdefault("styleMods", {})
        if v and v in ((V.STYLE_MODIFIERS.get(gid) or {}).get("options") or {}):
            mods[gid] = v
        else:
            mods.pop(gid, None)
    elif k.startswith("@trait:"):
        tid = k[7:]
        s.setdefault("traits", {})
        if v:
            s["traits"][tid] = v
        else:
            s["traits"].pop(tid, None)
    elif k.startswith("@toggle:"):
        _, path, val = k.split(":", 2)
        obj, *rest = path.split(".")
        lst = s[obj][rest[0]]
        if v == "1" and val not in lst:
            lst.append(val)
        elif v != "1" and val in lst:
            lst.remove(val)
    elif k.startswith("@lock:"):
        s["locks"][k[6:]] = v == "1"
    elif k.startswith("@slot:"):
        t = k[6:]
        if not v:
            s["slots"].pop(t, None)
        elif v in ix.by_id:
            it, old = ix.by_id[v], s["slots"].get(t) or {}
            s["slots"][t] = {"id": v, "variant": old.get("variant") if old.get("variant") in it["variants"] else (it["variants"][0] if it["variants"] else ""), "weight": old.get("weight") or 1}
    elif k.startswith("@weight:"):
        t = k[8:]
        if t in s["slots"]:
            try:
                s["slots"][t]["weight"] = max(0.1, min(2, float(v) or 1))
            except ValueError:
                pass
    elif k.startswith("@variant:"):
        t = k[9:]
        if t in s["slots"]:
            s["slots"][t]["variant"] = v
    elif k.startswith("@color:"):
        s["colors"][k[7:]] = v
    elif k.startswith("@lora:"):
        _, i, what = k.split(":")
        lo = (s["comfy"].get("loras") or [])[int(i)] if int(i) < len(s["comfy"].get("loras") or []) else None
        if lo is not None:
            lo[what] = (v == "1") if what == "enabled" else float(v) if what in ("model", "clip") else v
    elif k.startswith("@node:"):
        _, nk, inp, kind, *intf = k.split(":")
        if kind == "bool":
            val = v == "1"
        elif kind == "number":
            try:
                val = round(float(v)) if intf else float(v)
            except ValueError:
                return
        else:
            val = v
        w = s["comfy"].setdefault("nodeOverrides", {}).setdefault(st.wf_key(), {})
        w.setdefault(nk, {})[inp] = val


def run_action(st: Studio, f: dict) -> str | None:
    """POST /act → optional redirect target"""
    a = f.get("act", "")
    s = st.state
    if a == "random":
        st.randomize()
    elif a == "theme":
        st.update(lambda x: x["random"].update(theme=f.get("theme") or "any"), history=False)
    elif a == "colors":
        st.reroll_colors()
    elif a == "undo":
        st.undo()
    elif a == "redo":
        st.redo()
    elif a == "reset":
        st.reset()
    elif a == "preset-save":
        st.save_preset(f.get("name", ""))
    elif a == "preset-load":
        st.load_preset(f.get("name", ""))
    elif a == "preset-del":
        st.delete_preset(f.get("name", ""))
    elif a == "example":
        st.load_example(f.get("id", ""))
    elif a == "search":
        st.ui["search"] = f.get("search", "").strip().lower()
        st.ui["only"] = f.get("only") == "1"
    elif a == "expand":
        st.ui["open"] = [] if len(st.ui["open"]) >= len(V.GROUPS) else [g["id"] for g in V.GROUPS]
        st.save()
    elif a == "strip":
        st.update(lambda x: [x["slots"].pop(k) for k in list(x["slots"]) if k not in ("body", "head") and not x["locks"].get(k)])
    elif a.startswith("lock:"):
        t = a[5:]
        st.update(lambda x: x["locks"].__setitem__(t, not x["locks"].get(t)), history=False)
    elif a == "equip":
        it = st.ix.by_id.get(f.get("id", ""))
        if it:
            st.update(lambda x: x["slots"].__setitem__(it["type_name"], {"id": it["id"], "variant": it["variants"][0] if it["variants"] else "", "weight": 1}))
    elif a == "random-seed":
        st.update(lambda x: x["prompt"].update(seed=__import__("random").randrange(2 ** 32)))
    elif a == "batch":
        st.batch(int(s["prompt"]["batch"]))
        st.toast(f"Generated {max(1, min(500, int(s['prompt']['batch'])))} characters")
    # ---- LM Studio
    elif a == "lm-connect":
        st.lm_connect()
    elif a in ("task", "then"):
        st.run_task(f.get("task", ""), f.get("input", ""))
    elif a == "lm-stop":
        st.lm["cancel"] = True
    elif a == "system-default":
        st.update(lambda x: x["lm"].update(system=""), history=False)
    elif a == "ai-clear":
        st.update(lambda x: x.__setitem__("ai", {"description": "", "positive": "", "negative": "", "useDescription": False, "usePrompts": False}))
    elif a == "persona-apply":
        st.apply_persona()
    elif a == "persona-name":
        st.apply_persona(name_only=True)
    # ---- Voicebox
    elif a == "vb-connect":
        st.vb_connect()
    elif a == "vb-design":
        st.design_voice()
    elif a == "speak":
        st.vb["text"] = f.get("text", "") if f.get("type") is None else st.vb["text"]
        st.speak(f.get("text", ""), f.get("type") or "speech")
    elif a == "voice-page":
        st.voice_page()
    # ---- ComfyUI
    elif a == "comfy-connect":
        st.comfy_connect()
    elif a == "comfy-preset":
        st.apply_comfy_preset(f.get("key", ""))
    elif a == "comfy-preset-save":
        st.save_comfy_preset(f.get("name", ""))
    elif a == "comfy-preset-del":
        st.delete_comfy_preset(f.get("name", ""))
    elif a == "wf-builtin":
        st.update(lambda x: x["comfy"].update(customWorkflow=json.dumps(st.builtin_workflow(True), indent=2)))
    elif a == "lora-add":
        st.update(lambda x: x["comfy"]["loras"].append({"name": ((st.comfy["info"] or {}).get("loras") or [""])[0], "model": 0.8, "clip": 0.8, "enabled": True}))
    elif a.startswith("lora-del:"):
        i = int(a[9:])
        st.update(lambda x: x["comfy"]["loras"].pop(i) if i < len(x["comfy"]["loras"]) else None)
    elif a == "node-filter":
        st.ui["nodeFilter"] = f.get("filter", "")
    elif a == "overrides-reset":
        st.update(lambda x: x["comfy"].get("nodeOverrides", {}).pop(st.wf_key(), None))
    elif a == "override-reset":
        try:
            nk, inp = json.loads(f.get("target") or "[]")
            st.set_override(nk, inp, None)
        except ValueError:
            pass
    elif a == "generate":
        threading.Thread(target=st.generate, daemon=True).start()
        st.ui["out"] = "renders"
    elif a == "interrupt":
        try:
            st.interrupt()
            st.toast("Interrupted")
        except Exception as e:  # noqa: BLE001
            st.toast(str(e))
    elif a == "free":
        try:
            st.free_vram()
            st.toast("VRAM freed")
        except Exception as e:  # noqa: BLE001
            st.toast(str(e))
    elif a == "seed-reuse":
        try:
            seed = int(f.get("seed", ""))
            st.update(lambda x: x["prompt"].update(seed=seed))
        except ValueError:
            pass
    elif a == "ref-sprite":
        st.set_ref_image(f.get("name", "REF_IMAGE"), st.sprite_png(512, "#ffffff"), "sprite preview")
    elif a == "ref-latest":
        im = st.images()
        if im:
            st.set_ref_image(f.get("name", "REF_IMAGE"), im[0]["data"], "latest render")
    elif a == "ref-from":
        r = st.render_by_id(f.get("id", ""))
        if r:
            st.set_ref_image(f.get("name", "REF_IMAGE"), r["data"], f"render seed {r.get('seed')}")
    elif a == "train-gen":
        st.gen_train_set()
    elif a == "train-clear":
        st.train["items"] = []
    elif a == "panel-render":
        threading.Thread(target=st.render_panel, args=(int(f.get("i", "0")),), daemon=True).start()
        st.ui["out"] = "renders"
    elif a == "panels-render":
        st.render_all_panels()
        st.ui["out"] = "renders"
    elif a == "comic-reset":
        st.comic_opts["slots"] = {}
    return None


class Handler(BaseHTTPRequestHandler):
    server_version = f"Heroloom/{__version__}"

    def log_message(self, fmt, *args):  # quiet
        pass

    # ---- responses
    def send(self, body: bytes | str, ctype: str = "text/html; charset=utf-8", status: int = 200, headers: dict | None = None):
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def redirect(self, to: str = "/"):
        if self.headers.get("X-Heroloom") == "fetch":
            self.send(b"", "text/plain", 204)
            return
        self.send_response(303)
        self.send_header("Location", to)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def download(self, name: str, data: bytes | str, ctype: str = "text/plain; charset=utf-8"):
        self.send(data, ctype, headers={"Content-Disposition": f'attachment; filename="{name}"'})

    # ---- GET
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):  # noqa: C901
        st = STUDIO
        u = urllib.parse.urlsplit(self.path)
        q = dict(urllib.parse.parse_qsl(u.query))
        p = urllib.parse.unquote(u.path)
        try:
            if p == "/":
                with st.lock:
                    if q.get("e") in dict(EDITOR_TABS):
                        st.ui["editor"] = q["e"]
                    if q.get("o") in dict(OUT_TABS):
                        st.ui["out"] = q["o"]
                    if "aq" in q or "as" in q:
                        st.ui["assetQuery"], st.ui["assetSlot"] = q.get("aq", ""), q.get("as", "")
                    if q.get("focus"):
                        g = V.slot_info(q["focus"], (st.cat["slots"].get(q["focus"]) or {}).get("top"))["group"]
                        st.ui["search"], st.ui["only"] = "", False
                        if g not in st.ui["open"]:
                            st.ui["open"].append(g)
                    st.save()
                    return self.send(page(st))
            if p == "/status":
                return self.send(json.dumps({"sig": hashlib.sha1(busy_sig(st).encode()).hexdigest()[:10]}), "application/json")
            if p == "/sprite.gif":
                k = sprite_key(st)
                if ("gif", k) not in _SPRITE_CACHE:
                    fps = 3 if st.state["scene"]["animation"] in ("idle", "combat") else 9
                    info = sprite_info(st, k)
                    _SPRITE_CACHE.clear()
                    _SPRITE_CACHE[("info", k)] = info
                    _SPRITE_CACHE[("gif", k)] = sprite.sprite_gif(st.ix, st.state, 320, ms=round(1000 / fps))
                return self.send(_SPRITE_CACHE[("gif", k)], "image/gif")
            if p == "/sprite.png":
                return self.send(st.sprite_png(int(q.get("size", "320"))), "image/png")
            if p == "/comic.png":
                return self.send(comic.page_png(st.comic_page()), "image/png")
            if p.startswith("/media/"):
                r = st.render_by_id(p[7:])
                if not r:
                    return self.send("not found", "text/plain", 404)
                ctype = r.get("mime") or mimetypes.guess_type(r.get("filename") or "")[0] or "application/octet-stream"
                hd = {"Content-Disposition": f'attachment; filename="{r.get("filename") or "render"}"'} if q.get("dl") else {}
                return self.send(r["data"], ctype, headers=hd)
            if p.startswith("/ref/"):
                data = getattr(st, "ref_thumbs", {}).get(p[5:])
                return self.send(data, "image/png") if data else self.send("not found", "text/plain", 404)
            if p.startswith("/dl/"):
                return self.get_download(st, p[4:], q)
            rel = p.lstrip("/")
            if rel in STATIC or rel.startswith(STATIC_DIRS):
                f = (ROOT / rel).resolve()
                if ROOT in f.parents and f.is_file():
                    return self.send(f.read_bytes(), mimetypes.guess_type(f.name)[0] or "application/octet-stream")
            return self.send("not found", "text/plain", 404)
        except (BrokenPipeError, ConnectionResetError):
            return None
        except Exception as e:  # noqa: BLE001
            return self.send(f"<pre>{esc(repr(e))}</pre>", status=500)

    def get_download(self, st: Studio, what: str, q: dict):
        name = slug(st.state["identity"]["name"])
        if what == "out":
            o = st.output(q.get("tab") or st.ui["out"])
            return self.download(o["file"], o["text"], (o.get("type") or "text/plain") + "; charset=utf-8")
        if what == "batch":
            return self.download(f"character-batch.{st.ui['batchFmt']}", st.ui["batch"])
        if what == "presets":
            return self.download("heroloom-presets.json", json.dumps(st.presets(), indent=2, ensure_ascii=False), "application/json")
        if what == "state":
            return self.download(f"{name}-state.json", json.dumps({"state": st.state}, indent=2, ensure_ascii=False), "application/json")
        if what == "workflow":
            try:
                return self.download(f"{name}-comfy-api-workflow.json", json.dumps(st.export_workflow(), indent=2), "application/json")
            except Exception as e:  # noqa: BLE001
                st.toast(str(e))
                return self.redirect("/")
        if what == "comic.png":
            return self.download(f"{slug((st.script or {}).get('title') or name)}-page.png", comic.page_png(st.comic_page()), "image/png")
        if what == "comic.cbz":
            png = comic.page_png(st.comic_page())
            return self.download(f"{slug((st.script or {}).get('title') or 'comic')}.cbz",
                                 comic.page_cbz(png, (st.script or {}).get("title") or "Heroloom page", st.comic_effective()["dir"] == "rtl"), "application/vnd.comicbook+zip")
        if what == "script.json":
            return self.download(f"{slug((st.script or {}).get('title') or 'comic-page')}.json", json.dumps(st.script, indent=2, ensure_ascii=False), "application/json")
        if what == "dataset.zip":
            fn, data = st.dataset_zip()
            return self.download(fn, data, "application/zip")
        return self.send("not found", "text/plain", 404)

    # ---- POST
    def read_body(self) -> bytes:
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else b""

    def do_POST(self):
        st = STUDIO
        p = urllib.parse.urlsplit(self.path).path
        try:
            if p == "/set":
                apply_set(st, urllib.parse.parse_qsl(self.read_body().decode("utf-8"), keep_blank_values=True))
                return self.redirect(self.back())
            if p == "/act":
                f = dict(urllib.parse.parse_qsl(self.read_body().decode("utf-8"), keep_blank_values=True))
                # a field's own form may submit to /act (seg/lock buttons inside an auto form): apply known fields first
                run_action(st, f)
                return self.redirect(self.back())
            if p == "/upload":
                fields, files = parse_multipart(self.headers.get("Content-Type", ""), self.read_body())
                a = fields.get("act")
                data = files.get("file", (None, b""))[1]
                if a == "import" and data:
                    try:
                        st.import_json(json.loads(data.decode("utf-8-sig")))
                    except ValueError as e:
                        st.toast(f"Could not import: {e}")
                elif a == "ref-upload" and data:
                    st.set_ref_image(fields.get("name", "REF_IMAGE"), data, files["file"][0] or "upload")
                return self.redirect(self.back())
            return self.send("not found", "text/plain", 404)
        except (BrokenPipeError, ConnectionResetError):
            return None
        except Exception as e:  # noqa: BLE001
            st.toast(f"Error: {e}")
            return self.redirect("/")

    def back(self) -> str:
        return "/"


def parse_multipart(ctype: str, body: bytes) -> tuple[dict, dict]:
    msg = email.parser.BytesParser(policy=email.policy.HTTP).parsebytes(f"Content-Type: {ctype}\r\n\r\n".encode() + body)
    fields, files = {}, {}
    for part in msg.iter_parts() if msg.is_multipart() else []:
        name = part.get_param("name", header="content-disposition")
        fn = part.get_filename()
        payload = part.get_payload(decode=True) or b""
        if fn is not None:
            files[name] = (fn, payload)
        else:
            fields[name] = payload.decode("utf-8", "replace")
    return fields, files


def serve(host: str = "127.0.0.1", port: int = 5174, open_browser: bool = False) -> None:
    global STUDIO
    STUDIO = Studio()
    httpd = ThreadingHTTPServer((host, port), Handler)
    url = f"http://{host}:{port}/"
    print(f"Heroloom Python studio → {url}  ({STUDIO.cat['stats']['definitions']} items · {len(V.LLM_TASKS)} LM tasks · {len(V.WORKFLOWS)} workflows · state in {STUDIO.home})")
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
