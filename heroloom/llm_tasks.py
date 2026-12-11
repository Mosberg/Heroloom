# Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
"""LM Studio tasks defined in content/llm-tasks/*.md: builds the character sheet + template variables and turns a task
into a chat request. Python port of app/llm-tasks.js."""
from __future__ import annotations

from . import vocab as V
from .generator import character_json
from .llm_design import design_catalog_text, design_schema

DEFAULT_SYSTEM = ("You are an expert character artist and prompt engineer. Treat every listed item, colour, species and body trait in the "
                  "character sheet as ground truth. Never sexualize characters, and never describe a child or teen in a mature way.")


def task_list() -> list:
    """Tasks sorted for display."""
    return sorted(({"id": id_, **t} for id_, t in V.LLM_TASKS.items()), key=lambda t: t["order"] if t.get("order") is not None else 1e9)


def character_sheet(ix, state: dict, out: dict) -> dict:
    """Compact JSON "character sheet" the model reads. out = {desc, prompts, baseDesc?}"""
    j = character_json(ix, state, out["desc"], out["prompts"])
    sc = state["scene"]
    traits = [((V.TRAITS.get(t) or {}).get("options") or {}).get(o, {}).get("prose") for t, o in (state.get("traits") or {}).items()]
    traits = [t for t in traits if t]
    r = j["resolved"]
    sheet = {
        "identity": {k: v for k, v in state["identity"].items() if v and v != "auto"},
        "bodyType": r["bodyType"], "species": r["species"], "presentation": r["gender"], "age": r["age"],
        "items": [{"slot": (V.SLOTS.get(i["slot"]) or {}).get("label") or i["slot"], "item": i["description"] or i["name"]} for i in r["items"]],
    }
    if traits:
        sheet["traits"] = traits
    scene = {
        "style": (V.ART_STYLES.get(sc["style"]) or {}).get("label"), "framing": (V.FRAMINGS.get(sc["framing"]) or {}).get("label"),
        "pose": (V.POSES.get(sc["animation"]) or [None])[0], "facing": (V.DIRECTIONS.get(sc["direction"]) or [None])[0],
        "background": sc["bgCustom"] if sc["background"] == "custom" else (V.BACKGROUNDS.get(sc["background"]) or {}).get("label"),
        "lighting": (V.LIGHTING.get(sc["lighting"]) or {}).get("label"), "mood": sc["mood"] or None,
    }
    sheet["scene"] = {k: v for k, v in scene.items() if v is not None}  # JSON.stringify drops undefined
    sheet["generatedDescription"] = (out.get("baseDesc") or {}).get("prose") or out["desc"]["prose"]
    return sheet


DETAIL_LENGTH = {"brief": "concise (60–90 words)", "standard": "detailed (140–220 words)", "detailed": "highly detailed (250–400 words, several paragraphs)"}
WEIGHT_INSTRUCTION = {"none": "Do not use weights.", "nai": "Use NovelAI {curly brace} emphasis sparingly.", "a1111": "Use (tag:1.1–1.3) weights sparingly on the most defining traits."}


def task_vars(ix, state: dict, out: dict, input_: str = "", structured: bool = True) -> dict:
    """Every variable a template can use (documented in content/README.md). out = {desc, prompts, baseDesc?, baseprompts?}"""
    P = state["prompt"]
    M = V.MODELS.get(P["model"]) or {}
    age = out["desc"]["analysis"]["age"]
    return {
        "sheet": character_sheet(ix, state, out),
        "description": (out.get("baseDesc") or {}).get("prose") or out["desc"]["prose"],
        "summary": out["desc"]["summary"],
        "positive": (out.get("baseprompts") or {}).get("positive") or out["prompts"]["positive"],
        "negative": (out.get("baseprompts") or {}).get("negative") or out["prompts"]["negative"],
        "detail": P["detail"], "detailLength": DETAIL_LENGTH.get(P["detail"], DETAIL_LENGTH["standard"]),
        "model": M.get("label") or P["model"], "modelId": P["model"], "natural": bool(M.get("natural")),
        "weights": P["weightSyntax"], "weightInstruction": WEIGHT_INSTRUCTION.get(P["weightSyntax"], ""),
        "minor": age in ("child", "teen"), "age": age,
        "name": state["identity"]["name"].strip(), "role": state["identity"]["role"].strip(),
        "style": (V.ART_STYLES.get(state["scene"]["style"]) or {}).get("label") or "",
        "input": input_.strip(), "structured": structured,
        "catalog": lambda: design_catalog_text(ix),  # lazy: large (render_template calls it)
    }


def build_task_request(ix, task: dict, vars_: dict, system_override: str = "", images: list | None = None) -> dict:
    """task + vars → {messages, schema, temperature?, maxTokens?, forceStructured}.
    images: data URLs for the task's `images` (vision models), attached after the text in that order."""
    images = images or []
    system = task.get("system") or system_override or V.CONTENT["system"] or DEFAULT_SYSTEM
    user = V.render_template(task.get("template") or "{{input}}\n\nCHARACTER SHEET:\n{{sheet}}", vars_)
    schema = (design_schema(ix) if task.get("schema") == "$design" else task.get("schema")) if task.get("output") == "json" else None
    if schema and task.get("join") and not vars_.get("structured"):
        schema = None  # a json task with `join` degrades to free prose when structured output is switched off
    content = [{"type": "text", "text": user}, *({"type": "image_url", "image_url": {"url": u}} for u in images)] if images else user
    return {
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": content}],
        "schema": schema,
        "forceStructured": task.get("schema") == "$design",
        "temperature": task.get("temperature"), "maxTokens": task.get("maxTokens"),
    }


def join_result(task: dict, data) -> str:
    """Join a json result into prose per task.join (falls back to all string fields)."""
    data = data if isinstance(data, dict) else {}
    keys = task.get("join") or list(data.keys())
    return "\n\n".join(x for x in ((data.get(k).strip() if isinstance(data.get(k), str) else "") for k in keys) if x)
