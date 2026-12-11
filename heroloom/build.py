# Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
"""Builds data/catalog.json from assets/ and compiles content/ + workflows/ into data/content.json.

Python port of scripts/build-catalog.mjs and scripts/build-content.mjs (same output). The content kinds come from
schema/content/kinds.json, which build-content.mjs generates from scripts/content-kinds.mjs (the single source of
truth); it is committed, so the Python build needs no Node.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from .jsutil import icu_key, js_re

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
DEFS = ASSETS / "spritesheet_definitions"
PALS = ASSETS / "palette_definitions"
SHEETS = ASSETS / "spritesheets"
DATA = ROOT / "data"

BODY_TYPES = ["male", "female", "teen", "child", "muscular", "pregnant"]
ANIMATION_DEFAULTS = ["spellcast", "thrust", "walk", "slash", "shoot", "hurt", "watering"]
ANIMATIONS = {
    "spellcast": {"row": 0, "num": 4, "cycle": [0, 1, 2, 3, 4, 5, 6]},
    "thrust": {"row": 4, "num": 4, "cycle": [0, 1, 2, 3, 4, 5, 6, 7]},
    "walk": {"row": 8, "num": 4, "cycle": [1, 2, 3, 4, 5, 6, 7, 8]},
    "slash": {"row": 12, "num": 4, "cycle": [0, 1, 2, 3, 4, 5]},
    "shoot": {"row": 16, "num": 4, "cycle": [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]},
    "hurt": {"row": 20, "num": 1, "cycle": [0, 1, 2, 3, 4, 5]},
    "climb": {"row": 21, "num": 1, "cycle": [0, 1, 2, 3, 4, 5]},
    "idle": {"row": 22, "num": 4, "cycle": [0, 0, 1]},
    "jump": {"row": 26, "num": 4, "cycle": [0, 1, 2, 3, 4, 1]},
    "sit": {"row": 30, "num": 4, "cycle": [0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 2, 2, 2, 2, 2]},
    "emote": {"row": 34, "num": 4, "cycle": [0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 2, 2, 2, 2, 2]},
    "run": {"row": 38, "num": 4, "cycle": [0, 1, 2, 3, 4, 5, 6, 7]},
    "watering": {"row": 4, "num": 4, "cycle": [0, 1, 4, 4, 4, 4, 5], "folder": "thrust"},
    "combat": {"row": 42, "num": 4, "cycle": [0, 0, 1], "folder": "combat_idle"},
    "1h_slash": {"row": 46, "num": 4, "cycle": [0, 1, 2, 3, 4, 5, 6], "folder": "backslash"},
    "1h_backslash": {"row": 46, "num": 4, "cycle": [0, 1, 2, 3, 4, 5, 7, 8, 9, 10, 11, 12], "folder": "backslash"},
    "1h_halfslash": {"row": 50, "num": 4, "cycle": [0, 1, 2, 3, 4, 5], "folder": "halfslash"},
}


# ------------------------------------------------------------------ JSON as JavaScript writes it
def _js_numbers(o):
    if isinstance(o, float) and o.is_integer() and abs(o) < 1e21:
        return int(o)
    if isinstance(o, dict):
        return {k: _js_numbers(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_js_numbers(v) for v in o]
    return o


def js_dumps(o, indent: int | None = None) -> str:
    """JSON.stringify(o[, null, indent]): no spaces, 1 not 1.0, non-ASCII kept."""
    return json.dumps(_js_numbers(o), ensure_ascii=False, indent=indent, separators=(",", ": ") if indent else (",", ":"))


_ARRAY_INDEX = re.compile(r"0|[1-9][0-9]*")


def js_object(pairs) -> dict:
    """a parsed JSON object with JavaScript's key order: array-index keys ("0", "12") ascending first, then the rest in
    insertion order (ComfyUI node ids are such keys)"""
    d = dict(pairs)
    idx = [k for k in d if _ARRAY_INDEX.fullmatch(k) and int(k) < 4294967295]
    if not idx:
        return d
    idx.sort(key=int)
    return {**{k: d[k] for k in idx}, **{k: v for k, v in d.items() if k not in set(idx)}}


def read_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8-sig"), object_pairs_hook=js_object)


def _listdir(d: Path) -> list:
    """directory entries in the order Node's fs.readdirSync gives them (the file system's on Windows, sorted elsewhere)"""
    names = os.listdir(d)
    return names if os.name == "nt" else sorted(names)


def _walk(d: Path, on_file):
    with os.scandir(d) as it:
        ents = list(it)
    if os.name != "nt":
        ents.sort(key=lambda e: e.name)
    for e in ents:
        if e.is_dir():
            _walk(Path(e.path), on_file)
        else:
            on_file(Path(e.path))


def _walk_rel(d: Path, rel: str = ""):
    """every file under d as a relative POSIX path string, depth-first in listing order like the Node walk (fast: for
    the 89k-file asset scans)"""
    with os.scandir(d) as it:
        ents = list(it)
    if os.name != "nt":
        ents.sort(key=lambda e: e.name)
    for e in ents:
        r = f"{rel}/{e.name}" if rel else e.name
        if e.is_dir():
            yield from _walk_rel(e.path, r)
        else:
            yield r


def _rel(p: Path, base: Path = ROOT) -> str:
    return p.relative_to(base).as_posix()


# ------------------------------------------------------------------ catalog
def _build_palettes():
    materials, file_count = {}, 0
    for mat in _listdir(PALS):
        d = PALS / mat
        if not d.is_dir():
            continue
        entry = {"id": mat, "label": mat, "desc": "", "default": None, "base": None, "versions": {}}
        for f in _listdir(d):
            if not f.endswith(".json"):
                continue
            file_count += 1
            j = read_json(d / f)
            if f.startswith("meta_"):
                entry.update(label=j.get("label"), desc=j.get("desc"), default=j.get("default"), base=j.get("base"))
            else:
                entry["versions"][f[: -len(".json")][len(mat) + 1:]] = j  # <material>_<version>.json
        materials[mat] = entry
    return materials, file_count


def _index_spritesheets():
    dir_counts: dict = {}  # dir (relative to spritesheets, trailing slash) → png count (recursive)
    total = 0
    for r in _walk_rel(SHEETS):
        if not r.endswith(".png"):
            continue
        total += 1
        i = r.rfind("/")
        d = r[:i] if i >= 0 else ""
        while True:
            key = d + "/" if d else ""
            dir_counts[key] = dir_counts.get(key, 0) + 1
            if not d:
                break
            i = d.rfind("/")
            d = "" if i < 0 else d[:i]
    return dir_counts, total


def _normalize_recolors(j):
    r = j.get("recolors")
    if not r:
        return []
    if r.get("material"):
        return [{"type_name": j.get("type_name"), "label": None, "material": r["material"], "base": r.get("base"), "source": r.get("source"),
                 "palettes": r.get("palettes") or []}]
    out = []
    for k in sorted(k for k in r if re.fullmatch(r"color_\d+", k)):
        c = r[k]
        out.append({"type_name": c.get("type_name") or j.get("type_name"), "label": c.get("label") or None, "material": c.get("material"),
                    "base": c.get("base"), "source": c.get("source"), "palettes": c.get("palettes") or []})
    return out


def _build_items(dir_counts, warnings):
    metas: dict = {}
    meta_files = 0

    def on_meta(p: Path):
        nonlocal meta_files
        if p.name.endswith(".json") and p.name.startswith("meta_"):
            meta_files += 1
            metas[_rel(p.parent, DEFS) if p.parent != DEFS else ""] = read_json(p)

    _walk(DEFS, on_meta)

    def meta_chain(d):
        chain = []
        while True:
            if d in metas:
                chain.append(metas[d])
            if not d:
                break
            i = d.rfind("/")
            d = "" if i < 0 else d[:i]
        return chain  # nearest first

    items = []

    def on_def(p: Path):
        if not p.name.endswith(".json") or p.name.startswith("meta_"):
            return
        try:
            j = read_json(p)
        except Exception as e:  # noqa: BLE001
            warnings.append(f"Unparseable definition {_rel(p)}: {e}")
            return
        id_ = _rel(p, DEFS)[: -len(".json")]
        d = id_.rsplit("/", 1)[0] if "/" in id_ else ""
        chain = meta_chain(d)
        layers = []
        n = 1
        while j.get(f"layer_{n}"):
            L = j[f"layer_{n}"]
            paths = {bt: L[bt] for bt in BODY_TYPES if isinstance(L.get(bt), str)}
            extra = {k: v for k, v in L.items() if k != "zPos" and k not in BODY_TYPES}
            layers.append({"zPos": L.get("zPos") if L.get("zPos") is not None else 0, "paths": paths, **extra})
            n += 1
        if not layers:
            warnings.append(f"Definition without layers: {id_}")
        prefixes: list = []
        for L in layers:
            for pth in L["paths"].values():
                cut = pth.find("${")
                pre = pth[:cut] if cut >= 0 else pth
                if pre and not pre.endswith("/"):
                    pre = pre[: pre.rfind("/") + 1]
                if pre not in prefixes:
                    prefixes.append(pre)
        files = sum(dir_counts.get(pre, 0) for pre in prefixes)
        if not files:
            warnings.append(f"No PNGs found for {id_} ({', '.join(prefixes)})")
        animations = j.get("animations") or next((m["animations"] for m in chain if m.get("animations")), None) or ANIMATION_DEFAULTS
        credits = [{"file": c.get("file"), "authors": c.get("authors") or [], "licenses": c.get("licenses") or [], "urls": c.get("urls") or [],
                    "notes": c.get("notes") or ""} for c in j.get("credits") or []]
        prio = j.get("priority")
        if prio is None:
            prio = next((m["priority"] for m in chain if m.get("priority") is not None), None)
        items.append({
            "id": id_, "name": j.get("name"), "type_name": j.get("type_name"), "category": [x for x in d.split("/") if x],
            "priority": prio, "bodyTypes": list((layers[0]["paths"] if layers else {}).keys()), "layers": layers, "animations": animations,
            "variants": j.get("variants") or [], "recolors": _normalize_recolors(j), "matchBodyColor": bool(j.get("match_body_color")),
            "tags": j.get("tags") or [], "requiredTags": j.get("required_tags") or [], "replaceInPath": j.get("replace_in_path") or None,
            "aliases": j.get("aliases") or None,
            "preview": {"row": j.get("preview_row"), "column": j.get("preview_column"),
                        "x": j.get("preview_x_offset") if j.get("preview_x_offset") is not None else 0,
                        "y": j.get("preview_y_offset") if j.get("preview_y_offset") is not None else 0},
            "credits": credits, "pngCount": files, "_prefixes": prefixes,
        })

    _walk(DEFS, on_def)
    items.sort(key=lambda i: icu_key(i["id"]))
    return items, metas, meta_files


def _inventory(referenced: list, dir_counts: dict):
    by_top: dict = {}
    total = 0

    for rp in _walk_rel(ASSETS):
        total += 1
        r = rp.split("/")
        top = r[0] if len(r) > 1 else "(root)"
        ext = os.path.splitext(r[-1])[1].lower() or "(none)"
        t = by_top.setdefault(top, {"files": 0, "ext": {}})
        t["files"] += 1
        t["ext"][ext] = t["ext"].get(ext, 0) + 1

    def covered(d):
        return any(p.startswith(d) or d.startswith(p) for p in referenced)

    orphans = []
    for d, count in dir_counts.items():
        if len(d.split("/")) - 1 == 0:
            continue
        if not covered(d):
            parent = d[: d[:-1].rfind("/") + 1]
            if parent and not covered(parent):
                continue
            orphans.append({"dir": d, "pngs": count})
    roots = sorted({p for p in referenced if not any(q != p and p.startswith(q) for q in referenced)}, key=lambda x: x)
    covered_pngs = sum(dir_counts.get(r, 0) for r in roots)
    orphans.sort(key=lambda o: -o["pngs"])
    return total, by_top, orphans, covered_pngs


def build_catalog(write: bool = True, quiet: bool = False) -> dict:
    t0 = time.time()
    warnings: list = []
    materials, pal_files = _build_palettes()
    dir_counts, png_total = _index_spritesheets()
    items, metas, meta_files = _build_items(dir_counts, warnings)
    all_prefixes = list(dict.fromkeys(p for i in items for p in i["_prefixes"]))
    inv_total, by_top, orphans, covered = _inventory(all_prefixes, dir_counts)
    for i in items:
        del i["_prefixes"]
    slots: dict = {}
    tops: dict = {}
    for it in items:
        s = slots.setdefault(it["type_name"], {"type_name": it["type_name"], "count": 0, "priority": it["priority"]})
        s["count"] += 1
        t = tops.setdefault(it["type_name"], {})
        top = it["category"][0] if it["category"] else "misc"
        t[top] = t.get(top, 0) + 1
    for name, s in slots.items():
        s["top"] = sorted(tops[name].items(), key=lambda kv: -kv[1])[0][0]
    wf_dir = ROOT / "workflows"
    workflows = []
    if wf_dir.exists():
        for f in _listdir(wf_dir):
            if not f.endswith(".json"):
                continue
            nodes, kind = 0, "api"
            try:
                j = read_json(wf_dir / f)
                if isinstance(j, dict) and j.get("nodes") and j.get("links"):
                    kind = "ui"
                else:
                    nodes = len(j)
            except Exception:  # noqa: BLE001
                kind = "invalid"
            workflows.append({"file": f"workflows/{f}", "name": re.sub(r"[_-]+", " ", f[:-5]), "nodes": nodes, "kind": kind})
    catalog = {
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + f"{datetime.now(timezone.utc).microsecond // 1000:03d}Z",
        "workflows": workflows, "bodyTypes": BODY_TYPES, "animations": ANIMATIONS, "directions": ["up", "left", "down", "right"], "frameSize": 64,
        "palettes": materials, "categoryMeta": metas, "slots": slots, "items": items,
        "stats": {"definitions": len(items), "metaFiles": meta_files, "paletteFiles": pal_files, "slots": len(slots), "pngTotal": png_total,
                  "pngCovered": covered, "assetFiles": inv_total, "byTop": by_top, "orphanDirs": orphans, "warnings": warnings},
    }
    if write:
        DATA.mkdir(exist_ok=True)
        text = js_dumps(catalog)
        (DATA / "catalog.json").write_text(text, encoding="utf-8")
        (DATA / "catalog.js").write_text(f"window.CATALOG={text};\n", encoding="utf-8")
    if not quiet:
        print(f"catalog: {len(items)} items in {len(slots)} slots, {len(materials)} palette materials, {png_total} PNGs ({covered} referenced), "
              f"{inv_total} asset files, {len(workflows)} ComfyUI workflows, {len(warnings)} warnings, {int((time.time() - t0) * 1000)} ms")
    return catalog


# ------------------------------------------------------------------ content
def load_kinds() -> tuple[list, dict]:
    k = read_json(ROOT / "schema" / "content" / "kinds.json")
    return k["kinds"], k["workflowMeta"]


def _type_of(v) -> str:
    if isinstance(v, list):
        return "array"
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "boolean"
    if isinstance(v, int) or (isinstance(v, float) and v.is_integer()):
        return "integer"
    if isinstance(v, float):
        return "number"
    if isinstance(v, str):
        return "string"
    return "object"


def validate(schema, value, path: str = "$", errors: list | None = None) -> list:
    """Mini JSON-schema validator (the subset content-kinds uses), same messages as the JS one."""
    errors = [] if errors is None else errors
    if not schema:
        return errors
    types = schema["type"] if isinstance(schema.get("type"), list) else [schema["type"]] if schema.get("type") else None
    if types:
        t = _type_of(value)
        if not any(x == t or (x == "number" and t == "integer") for x in types):
            errors.append(f"{path}: expected {'|'.join(types)}, got {t}")
            return errors
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: must be one of {', '.join(str(x) for x in schema['enum'])}")
    if isinstance(value, str):
        if schema.get("pattern") and not js_re(schema["pattern"]).search(value):
            errors.append(f"{path}: does not match {schema['pattern']}")
        if schema.get("format") == "regex":
            try:
                js_re(value, "i")
            except re.error as e:
                errors.append(f"{path}: invalid regex ({e})")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path}: below {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{path}: above {schema['maximum']}")
    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            errors.append(f"{path}: needs ≥ {schema['minItems']} items")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errors.append(f"{path}: allows ≤ {schema['maxItems']} items")
        if schema.get("items"):
            for i, v in enumerate(value):
                validate(schema["items"], v, f"{path}[{i}]", errors)
    if isinstance(value, dict):
        for r in schema.get("required") or []:
            if r not in value:
                errors.append(f'{path}: missing "{r}"')
        props = schema.get("properties") or {}
        for k, v in value.items():
            if k in ("$schema", "$comment"):
                continue
            if k in props:
                validate(props[k], v, f"{path}.{k}", errors)
            elif schema.get("additionalProperties") is False:
                errors.append(f'{path}: unknown property "{k}"')
            elif isinstance(schema.get("additionalProperties"), dict):
                validate(schema["additionalProperties"], v, f"{path}.{k}", errors)
    return errors


_FRONT = re.compile(r"^---\s*\r?\n([\s\S]*?)\r?\n---\s*\r?\n?([\s\S]*)$")


def parse_front_matter(text: str) -> dict:
    """"---\\n{json}\\n---\\nbody" → {meta, body}"""
    m = _FRONT.match(text.lstrip("﻿"))
    if not m:
        return {"meta": {}, "body": text.strip()}
    return {"meta": json.loads(m.group(1)), "body": m.group(2).strip()}


def _list_files(d: Path, exts) -> list:
    """core.json first, then everything else in collation order (so packs override core)"""
    if not d.exists():
        return []
    files: list = []
    _walk(d, lambda p: files.append(p) if any(p.name.endswith(x) for x in exts) else None)
    return sorted(files, key=lambda p: (0 if p.name.startswith("core.") else 1, icu_key(str(p))))


def _order(e) -> float:
    return e[1].get("order") if isinstance(e[1], dict) and e[1].get("order") is not None else 1e9


def compile_content(root: Path = ROOT) -> dict:
    kinds, workflow_meta = load_kinds()
    errors: list = []
    warnings: list = []
    content = {"kinds": {}, "sources": {}, "system": "", "workflows": []}

    def rel(p):
        return _rel(p, root)

    for K in kinds:
        kind = K["id"]
        d = root / "content" / kind
        merged: dict = {}
        sources: list = []

        def add(id_, entry, file, extra=None):
            if isinstance(entry, dict) and entry.get("disabled"):
                merged.pop(id_, None)
                return
            errs = validate(K["entry"], entry, f"{file} → {id_}")
            if errs:
                errors.extend(errs)
                return
            merged[id_] = {**entry, **extra} if extra else entry  # like Map.set: an existing id keeps its position

        if K.get("markdown"):
            for f in _list_files(d, [".md"]):
                r = rel(f)
                try:
                    parsed = parse_front_matter(f.read_text(encoding="utf-8"))
                except Exception as e:  # noqa: BLE001
                    errors.append(f"{r}: front-matter is not valid JSON ({e})")
                    continue
                sources.append(r)
                base = f.name[:-3]
                if base == "_system":
                    content["system"] = parsed["body"]
                    continue
                if base.startswith("_"):
                    continue
                meta = dict(parsed["meta"])
                id_ = meta.pop("id", base)
                add(id_, meta, r, {"template": parsed["body"]})
            for id_, e in merged.items():
                if not e.get("template"):
                    warnings.append(f"llm-tasks/{id_}: empty prompt body")
        else:
            for f in _list_files(d, [".json"]):
                r = rel(f)
                try:
                    data = read_json(f)
                except Exception as e:  # noqa: BLE001
                    errors.append(f"{r}: invalid JSON ({e})")
                    continue
                sources.append(f"{r} ({data['author']})" if isinstance(data, dict) and data.get("author") else r)
                if isinstance(data, dict) and isinstance(data.get("entries"), dict):
                    for id_, entry in data["entries"].items():
                        add(id_, entry, r)
                elif not K.get("map") and isinstance(data, dict) and data.get("id"):
                    entry = {k: v for k, v in data.items() if k not in ("id", "$schema", "$comment", "author")}
                    add(data["id"], entry, r)
                else:
                    single = "" if K.get("map") else ' or a single entry with "id"'
                    errors.append(f'{r}: expected {{ "entries": {{ … }} }}{single}')
        lst = list(merged.items())
        if not K.get("map"):
            lst.sort(key=_order)
        content["kinds"][kind] = dict(lst)
        content["sources"][kind] = sources

    # style previews: content/styles/previews/<id>.webp unless the entry names its own image
    for id_, s in content["kinds"]["styles"].items():
        default = f"content/styles/previews/{id_}.webp"
        if not s.get("image") and (root / default).is_file():
            s["image"] = default
        elif s.get("image") and not re.match(r"https?:", s["image"]) and not (root / s["image"]).is_file():
            warnings.append(f'styles → {id_}: image "{s["image"]}" not found')

    # ---------------------------------------------------------------- workflows (+ optional .meta.json sidecars)
    wf_dir = root / "workflows"
    for f in [f for f in _list_files(wf_dir, [".json"]) if not f.name.endswith(".meta.json")]:
        r = rel(f)
        try:
            wf = read_json(f)
        except Exception as e:  # noqa: BLE001
            errors.append(f"{r}: invalid JSON ({e})")
            continue
        is_api = isinstance(wf, dict) and not isinstance(wf.get("nodes"), list) and all(isinstance(n, dict) and "class_type" in n for n in wf.values())
        if not is_api:
            warnings.append(f'{r}: not an API-format workflow (export with "Save (API)" in ComfyUI) — skipped')
            continue
        meta_file = f.with_name(f.name[:-5] + ".meta.json")
        meta: dict = {}
        if meta_file.exists():
            try:
                meta = read_json(meta_file)
            except Exception as e:  # noqa: BLE001
                errors.append(f"{rel(meta_file)}: invalid JSON ({e})")
            meta.pop("$schema", None)
            meta.pop("$comment", None)
            errors.extend(validate(workflow_meta, meta, rel(meta_file)))
        text = js_dumps(wf)
        placeholders = list(dict.fromkeys(m.group(1).upper() for m in re.finditer(r"%([A-Za-z_][A-Za-z0-9_]*)%", text)))
        classes = [n["class_type"] for n in wf.values()]
        entry = {"file": r, "name": meta.get("name") or re.sub(r"[_-]+", " ", f.name[:-5]), "nodes": len(classes), "kind": "api",
                 "classes": list(dict.fromkeys(classes)), "placeholders": placeholders}
        entry.update(meta)
        content["workflows"].append(entry)
    content["workflows"].sort(key=lambda w: (w.get("order") if w.get("order") is not None else 1e9, icu_key(w["file"])))

    # ---------------------------------------------------------------- cross-checks
    k = content["kinds"]
    for id_, s in k["slots"].items():
        if s.get("group") and s["group"] not in k["groups"]:
            errors.append(f'slots → {id_}: unknown group "{s["group"]}"')
        if s.get("parent") and s["parent"] not in k["slots"]:
            warnings.append(f'slots → {id_}: parent "{s["parent"]}" is not a known slot')
    for id_, s in k["styles"].items():
        for m in s.get("modifiers") or []:
            if m not in (k.get("style-modifiers") or {}):
                errors.append(f'styles → {id_}: unknown style modifier "{m}"')
    for id_, t in k["llm-tasks"].items():
        if t.get("output") == "json" and not t.get("schema"):
            errors.append(f'llm-tasks → {id_}: output "json" needs a "schema"')
        if t.get("input") and not re.search(r"\{\{\s*input\s*\}\}", t.get("template") or ""):
            warnings.append(f"llm-tasks → {id_}: has an input but the template never uses {{{{input}}}}")
    for id_, p in k["comfy-presets"].items():
        if (p.get("prompt") or {}).get("model") and p["prompt"]["model"] not in k["models"]:
            errors.append(f'comfy-presets → {id_}: unknown model family "{p["prompt"]["model"]}"')
        if p.get("file") and not any(w["file"] == p["file"] for w in content["workflows"]):
            errors.append(f'comfy-presets → {id_}: workflow "{p["file"]}" not found')
    for w in content["workflows"]:
        if w.get("family") and w["family"] not in k["models"]:
            errors.append(f'{w["file"]}: meta family "{w["family"]}" is not in content/models')
    for id_, p in k["character-presets"].items():
        for t, v in ((p.get("state") or {}).get("traits") or {}).items():
            if t not in k["traits"]:
                errors.append(f'character-presets → {id_}: unknown trait "{t}"')
            elif v and v not in k["traits"][t]["options"]:
                errors.append(f'character-presets → {id_}: trait {t} has no option "{v}"')
    content["stats"] = {n: len(v) for n, v in k.items()}
    return {"content": content, "errors": errors, "warnings": warnings}


def build_content(root: Path = ROOT, quiet: bool = False) -> dict:
    t0 = time.time()
    res = compile_content(root)
    if not res["errors"]:
        (root / "data").mkdir(exist_ok=True)
        (root / "data" / "content.json").write_text(js_dumps(res["content"]), encoding="utf-8")
    if not quiet:
        for w in res["warnings"]:
            print("warn:", w, file=sys.stderr)
        for e in res["errors"]:
            print("error:", e, file=sys.stderr)
        s = res["content"]["stats"]
        print(f"content: {', '.join(f'{v} {k}' for k, v in s.items())}; {len(res['content']['workflows'])} workflows; "
              f"{len(res['errors'])} errors, {len(res['warnings'])} warnings ({int((time.time() - t0) * 1000)} ms)")
    return res


def _newest(*dirs: Path) -> float:
    t = 0.0
    for d in dirs:
        if d.exists():
            for dp, _, fs in os.walk(d):
                for f in fs:
                    t = max(t, os.path.getmtime(os.path.join(dp, f)))
    return t


def ensure_built(quiet: bool = True) -> None:
    """Build data/catalog.json and data/content.json when missing or older than assets/, content/ or workflows/."""
    cat, con = DATA / "catalog.json", DATA / "content.json"
    if not cat.exists() or cat.stat().st_mtime < _newest(DEFS, PALS):
        build_catalog(quiet=quiet)
    if not con.exists() or con.stat().st_mtime < _newest(ROOT / "content", ROOT / "workflows", ROOT / "schema" / "content"):
        res = build_content(quiet=quiet)
        if res["errors"]:
            raise RuntimeError("content errors:\n" + "\n".join(res["errors"]))
