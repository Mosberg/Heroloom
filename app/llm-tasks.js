// Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
// LM Studio tasks defined in content/llm-tasks/*.md: builds the character sheet + template variables and turns a
// task into a chat request. Pure (no DOM) so the UI and the Node test scripts share it.
import * as V from "./vocab.js";
import { characterJSON } from "./generator.js";
import { designSchema, designCatalogText } from "./llm-design.js";

/** Fallback when content/llm-tasks/_system.md is missing. */
export const DEFAULT_SYSTEM = "You are an expert character artist and prompt engineer. Treat every listed item, colour, species and body trait in the character sheet as ground truth. Never sexualize characters, and never describe a child or teen in a mature way.";

/** Tasks sorted for display. */
export function taskList() {
  return Object.entries(V.LLM_TASKS).map(([id, t]) => ({ id, ...t })).sort((a, b) => (a.order ?? 1e9) - (b.order ?? 1e9));
}

/** Compact JSON "character sheet" the model reads. out = { desc, prompts, baseDesc? } */
export function characterSheet(ix, state, out) {
  const j = characterJSON(ix, state, out.desc, out.prompts);
  const sc = state.scene;
  const traits = Object.entries(state.traits || {}).map(([t, o]) => V.TRAITS[t]?.options?.[o]?.prose).filter(Boolean);
  return {
    identity: Object.fromEntries(Object.entries(state.identity).filter(([, v]) => v && v !== "auto")),
    bodyType: j.resolved.bodyType, species: j.resolved.species, presentation: j.resolved.gender, age: j.resolved.age,
    items: j.resolved.items.map((i) => ({ slot: V.SLOTS[i.slot]?.label || i.slot, item: i.description || i.name })),
    ...(traits.length ? { traits } : {}),
    scene: {
      style: V.ART_STYLES[sc.style]?.label, framing: V.FRAMINGS[sc.framing]?.label, pose: V.POSES[sc.animation]?.[0],
      facing: V.DIRECTIONS[sc.direction]?.[0], background: sc.background === "custom" ? sc.bgCustom : V.BACKGROUNDS[sc.background]?.label,
      lighting: V.LIGHTING[sc.lighting]?.label, mood: sc.mood || undefined,
    },
    generatedDescription: out.baseDesc?.prose || out.desc.prose,
  };
}

const DETAIL_LENGTH = { brief: "concise (60–90 words)", standard: "detailed (140–220 words)", detailed: "highly detailed (250–400 words, several paragraphs)" };
const WEIGHT_INSTRUCTION = { none: "Do not use weights.", nai: "Use NovelAI {curly brace} emphasis sparingly.", a1111: "Use (tag:1.1–1.3) weights sparingly on the most defining traits." };

/**
 * Every variable a template can use. Documented in content/README.md — keep the two in sync.
 * out = { desc, prompts, baseDesc?, baseprompts? }
 */
export function taskVars(ix, state, out, { input = "", structured = true } = {}) {
  const P = state.prompt, M = V.MODELS[P.model] || {};
  const sheet = characterSheet(ix, state, out);
  const age = out.desc.analysis.age;
  return {
    sheet,                                   // object → pretty JSON when used as {{sheet}}
    description: out.baseDesc?.prose || out.desc.prose,
    summary: out.desc.summary,
    positive: out.baseprompts?.positive || out.prompts.positive,
    negative: out.baseprompts?.negative || out.prompts.negative,
    detail: P.detail, detailLength: DETAIL_LENGTH[P.detail] || DETAIL_LENGTH.standard,
    model: M.label || P.model, modelId: P.model, natural: !!M.natural,
    weights: P.weightSyntax, weightInstruction: WEIGHT_INSTRUCTION[P.weightSyntax] || "",
    minor: ["child", "teen"].includes(age), age,
    name: state.identity.name.trim(), role: state.identity.role.trim(),
    style: V.ART_STYLES[state.scene.style]?.label || "",
    input: input.trim(), structured,
    get catalog() { return designCatalogText(ix); }, // lazy: large
  };
}

/**
 * task + vars → { messages, schema, temperature?, maxTokens?, forceStructured }
 * images: data URLs for the task's `images` (vision models), attached after the text in that order.
 */
export function buildTaskRequest(ix, task, vars, systemOverride = "", images = []) {
  const system = task.system || systemOverride || V.CONTENT.system || DEFAULT_SYSTEM;
  const user = V.renderTemplate(task.template || "{{input}}\n\nCHARACTER SHEET:\n{{sheet}}", vars);
  let schema = task.output === "json" ? (task.schema === "$design" ? designSchema(ix) : task.schema) : undefined;
  // a json task with `join` degrades to free prose when structured output is switched off
  if (schema && task.join && !vars.structured) schema = undefined;
  const content = images.length ? [{ type: "text", text: user }, ...images.map((url) => ({ type: "image_url", image_url: { url } }))] : user;
  return {
    messages: [{ role: "system", content: system }, { role: "user", content }],
    schema,
    forceStructured: task.schema === "$design",
    temperature: task.temperature, maxTokens: task.maxTokens,
  };
}

/** Join a json result into prose per task.join (falls back to all string fields). */
export function joinResult(task, data) {
  const keys = task.join || Object.keys(data || {});
  return keys.map((k) => (typeof data?.[k] === "string" ? data[k].trim() : "")).filter(Boolean).join("\n\n");
}
