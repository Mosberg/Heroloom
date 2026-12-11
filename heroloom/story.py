# Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
"""Story features adapted from Manga Studio: comic-script panels → character state, voice delivery per bubble type,
and the varied shots of a character-LoRA training set. Python port of app/story.js."""
from __future__ import annotations

import copy
import re

from . import vocab as V
from .generator import build_prompts, describe

# ------------------------------------------------------------------ comic script → panels
SHOTS = {  # shot sizes the comic-page task may use → framing ids (content/framings)
    "extreme close-up": "extreme-closeup", "close-up": "portrait", "medium close-up": "medium-closeup", "medium shot": "upper",
    "cowboy shot": "cowboy", "full body": "full", "wide shot": "wide", "establishing shot": "establishing",
}
ANGLES = {  # camera angles → camera ids (content/cameras)
    "eye level": "eye", "low angle": "low", "high angle": "high", "bird's eye": "birds-eye", "worm's eye": "worms-eye",
    "dutch angle": "dutch", "over the shoulder": "over-shoulder", "from behind": "behind", "profile": "profile",
}
BUBBLE_TYPES = ["speech", "thought", "shout", "whisper", "narration"]


def _pick(table: dict, id_: str, fallback: str) -> str:
    """first id that exists in the table, so a pack that disables an entry never breaks a panel"""
    return id_ if table.get(id_) else fallback


def _s(x) -> str:
    return "" if x is None else str(x)


def panel_state(state: dict, panel: dict | None = None) -> dict:
    """The character state for one panel: framing from the shot, camera from the angle, the expression as the mood,
    action + visual description as extra prompt text, and the location as a custom background."""
    panel = panel or {}
    s = copy.deepcopy(state)
    shot = SHOTS.get(_s(panel.get("shot")).lower())
    angle = ANGLES.get(_s(panel.get("angle")).lower())
    if shot:
        s["scene"]["framing"] = _pick(V.FRAMINGS, shot, s["scene"]["framing"])
    if angle:
        s["scene"]["camera"] = _pick(V.CAMERAS, angle, s["scene"]["camera"])
    if panel.get("expression"):
        s["scene"]["mood"] = _s(panel["expression"]).strip()
    if panel.get("location"):
        s["scene"]["background"] = "custom"
        s["scene"]["bgCustom"] = _s(panel["location"]).strip()
    extra = ", ".join(x for x in (_s(panel.get("action")).strip(), _s(panel.get("desc")).strip()) if x)
    if extra:
        s["prompt"]["posExtra"] = ", ".join(x for x in (extra, s["prompt"]["posExtra"]) if x and x.strip())
    return s


def panel_prompts(ix, state: dict, panel: dict) -> dict:
    """prompts for one panel (ignores stored AI prompts: a panel is always built from the sheet)"""
    s = panel_state(state, panel)
    desc = describe(ix, s)
    return {"state": s, "desc": desc, "prompts": build_prompts(ix, s, desc)}


def clean_script(d) -> dict | None:
    """Tidy a model's script: keep panels with something to draw, drop empty bubbles and SFX (small models emit them)."""
    if not isinstance(d, dict) or not isinstance(d.get("panels"), list):
        return None
    panels = []
    for p in d["panels"]:
        if not isinstance(p, dict):
            continue
        bubbles = [{"speaker": _s(b.get("speaker") or ""), "type": b.get("type") if b.get("type") in BUBBLE_TYPES else "speech", "text": _s(b.get("text")).strip()}
                   for b in (p.get("bubbles") if isinstance(p.get("bubbles"), list) else []) if isinstance(b, dict) and _s(b.get("text") or "").strip()]
        sfx = [x for x in (_s(x or "").strip() for x in (p.get("sfx") if isinstance(p.get("sfx"), list) else [])) if x]
        panels.append({**p, "bubbles": bubbles, "sfx": sfx})
    return {**d, "panels": panels} if panels else None


# ------------------------------------------------------------------ voice delivery (Manga Studio's VoiceBox hints)
DELIVERY = {
    "speech": "", "thought": "quiet inner monologue, reflective, close to the microphone",
    "shout": "shouting, loud and intense", "whisper": "whispering, soft and breathy", "narration": "calm storyteller narration, even pace",
}


def delivery_for(type_: str, direction: str = "") -> str:
    """Voicebox instruct for a bubble: the character's voice direction plus the bubble type's delivery"""
    return ". ".join(x for x in (direction.strip(), (DELIVERY.get(type_) or "").strip()) if x)


def script_lines(script: dict | None, name: str = "") -> list:
    """every spoken line of a script in reading order: [{panel, bubble, type, text, speaker, narrator}]"""
    me = name.strip().lower()
    out = []
    for pi, p in enumerate((script or {}).get("panels") or []):
        for bi, b in enumerate(p.get("bubbles") or []):
            sp = _s(b.get("speaker") or "").strip().lower()
            narrator = b.get("type") == "narration" or bool(sp and me and sp != me and not re.match(r"^(me|self|character|hero)$", sp))
            out.append({"panel": pi, "bubble": bi, "type": b.get("type"), "text": b.get("text"), "speaker": b.get("speaker") or "", "narrator": narrator})
    return out


# ------------------------------------------------------------------ character-LoRA training set
TRAIN_SHOTS = [("portrait", 1024, 1024), ("upper", 896, 1152), ("cowboy", 832, 1216), ("full", 832, 1216)]
TRAIN_ANGLES = ["front view, looking at viewer", "three-quarter view", "from side, profile", "looking to the side", "from above", "from below", "looking back"]
TRAIN_EXPR = ["neutral expression", "smiling", "angry", "surprised", "sad", "determined", "laughing", "embarrassed, blush", "serious", "worried"]
TRAIN_BG = ["simple background, white background", "simple background, grey background", "outdoors", "indoors"]
TRAIN_POSE = ["standing", "arms crossed", "hand on hip", "sitting", "walking", "pointing", "hands at sides"]


def auto_trigger(name: str) -> str:
    """a LoRA trigger word from the name: lower-case letters/digits, ≤ 12 chars, + "_hl" """
    return f"{re.sub(r'[^a-z0-9]', '', (name or 'char').lower())[:12] or 'char'}_hl"


def clean_trigger(t) -> str:
    return re.sub(r"[^a-z0-9_]", "", _s(t or "").lower())


def train_variants(ix, state: dict, n: int, trigger: str) -> list:
    """n variations → [{state, width, height, caption, vary}]"""
    out = []
    a = describe(ix, state)["analysis"]
    g = "" if a["age"] in ("child", "teen") else "1girl" if a["gender"] == "feminine" else "1boy" if a["gender"] == "masculine" else ""
    for i in range(n):
        framing, width, height = TRAIN_SHOTS[i % 4]
        angle = TRAIN_ANGLES[(i * 3 + i // 4) % len(TRAIN_ANGLES)]
        expr = TRAIN_EXPR[(i * 7) % len(TRAIN_EXPR)]
        bg = TRAIN_BG[(i + i // 4) % len(TRAIN_BG)]
        pose = "" if i % 4 == 0 else TRAIN_POSE[(i * 5) % len(TRAIN_POSE)]
        s = copy.deepcopy(state)
        s["scene"]["framing"] = _pick(V.FRAMINGS, framing, s["scene"]["framing"])
        s["scene"]["camera"] = _pick(V.CAMERAS, "eye", s["scene"]["camera"])
        s["scene"]["mood"] = expr
        s["scene"]["background"] = "custom"
        s["scene"]["bgCustom"] = bg
        s["prompt"]["posExtra"] = ", ".join(x for x in (angle, pose, "solo", s["prompt"]["posExtra"]) if x and x.strip())
        s["prompt"]["width"], s["prompt"]["height"] = width, height
        shot_tag = (V.FRAMINGS.get(s["scene"]["framing"]) or {}).get("tags") or framing
        vary = ", ".join(x for x in (shot_tag, angle, expr, pose, bg) if x)
        out.append({"state": s, "width": width, "height": height, "vary": vary,
                    "caption": ", ".join(x for x in (clean_trigger(trigger), g, "solo", vary) if x)})
    return out


def dataset_toml(resolution: int = 1024, repeats: int = 10) -> str:
    """kohya sd-scripts dataset config for img/ (read by scripts/lora_train.py; paths are filled in there)"""
    return "\n".join(["[general]", "shuffle_caption = false", "caption_extension = '.txt'", "keep_tokens = 1", "",
                      "[[datasets]]", f"resolution = {resolution}", "batch_size = 1", "enable_bucket = true", "min_bucket_reso = 512",
                      "max_bucket_reso = 1536", "bucket_no_upscale = true", "",
                      "  [[datasets.subsets]]", "  image_dir = 'img'", f"  num_repeats = {repeats}", ""])


def train_steps(n: int) -> int:
    """default steps for n images (Manga Studio: 60 per image, 600–2000)"""
    return max(600, min(2000, n * 60))
