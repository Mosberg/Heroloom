// Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
// Exercises the generator against the full catalog: every item, every body type, many random characters.
import fs from "node:fs";
import { defaultState, randomize, availability, applyBodyType } from "../app/model.js";
import { loadAll } from "./lib.mjs";
import * as V from "../app/vocab.js";
import { taskList, taskVars, buildTaskRequest } from "../app/llm-tasks.js";
import { keyColors } from "../app/model.js";
import { designGaps } from "../app/llm-design.js";
import { describe, buildPrompts, characterJSON, characterCard, credits, describeItem } from "../app/generator.js";

const { cat, ix, content } = loadAll();
let failures = 0;
const fail = (m) => { failures++; if (failures < 25) console.error("FAIL:", m); };

// 1. default character
const st = defaultState(ix);
const d = describe(ix, st);
const p = buildPrompts(ix, st, d);
console.log("--- default ---\n" + d.prose + "\n\nSUMMARY: " + d.summary + "\n\nPOS: " + p.positive + "\n\nNEG: " + p.negative + "\n");

// 2. every item in every body type it supports must describe & prompt without throwing or leaking junk
let n = 0;
for (const it of cat.items) {
  for (const bt of it.bodyTypes) {
    const s = defaultState(ix);
    applyBodyType(ix, s, bt);
    s.slots[it.type_name] = { id: it.id, variant: it.variants[0] || "", weight: 1.2 };
    try {
      const dd = describe(ix, s);
      const pp = buildPrompts(ix, s, dd);
      characterJSON(ix, s, dd, pp); characterCard(ix, s, dd, pp); credits(ix, s);
      const txt = dd.prose + pp.positive + pp.negative;
      if (/undefined|NaN|null|\[object/.test(txt)) fail(`${it.id}/${bt}: junk in output`);
      const di = describeItem(ix, s, it, s.slots[it.type_name]);
      if (!di.phrase && !["body/body", "body/shadow"].includes(it.id) && !it.matchBodyColor) fail(`${it.id}: empty phrase`);
      n++;
    } catch (e) { fail(`${it.id}/${bt}: ${e.stack}`); }
  }
}
console.log(`checked ${n} item/body-type combinations`);

// 3. random characters across all themes
for (const theme of Object.keys(V.THEMES)) {
  for (let i = 0; i < 40; i++) {
    const s = defaultState(ix);
    s.random.theme = theme;
    randomize(ix, s, { all: true });
    try {
      const dd = describe(ix, s);
      const pp = buildPrompts(ix, s, dd);
      if (/undefined|NaN|\[object/.test(dd.prose + pp.positive)) fail(`random ${theme}: junk: ${dd.prose}`);
      if (i === 0) console.log(`--- random ${theme} (${s.bodyType}) ---\n${dd.prose}\nPOS: ${pp.positive}\n`);
    } catch (e) { fail(`random ${theme}: ${e.stack}`); }
  }
}
// 4. minors always get SFW negatives
for (const bt of ["teen", "child"]) {
  const s = defaultState(ix); applyBodyType(ix, s, bt); s.prompt.negPresets = [];
  const pp = buildPrompts(ix, s);
  if (!/nsfw/.test(pp.negative)) fail(`${bt}: SFW negatives not enforced`);
}

// 5. drop-in content (content/**): everything referenced must exist and every option must render cleanly
const JUNK = /undefined|NaN|\[object|\{\{|\}\}/;
for (const id of Object.keys(V.POSES)) if (!cat.animations[id]) fail(`content/poses → ${id}: not an animation id in the catalog`);
for (const id of Object.keys(V.SLOTS)) if (!cat.slots[id]) fail(`content/slots → ${id}: no sprite item uses this type_name`);
for (const [id, p] of Object.entries(V.CHARACTER_PRESETS)) {
  for (const [slot, sel] of Object.entries(p.state.slots || {})) {
    const it = ix.byId.get(sel.id);
    if (!it) fail(`character-presets → ${id}: unknown item ${sel.id}`);
    else if (it.type_name !== slot) fail(`character-presets → ${id}: ${sel.id} belongs in slot ${it.type_name}, not ${slot}`);
  }
  for (const [ch, key] of Object.entries(p.state.colors || {})) if (key && !keyColors(cat, key)) fail(`character-presets → ${id}: unknown colour ${key} (${ch})`);
  // the preset as the app loads it: every piece drawn, every colour landing on a real recolour channel
  const ps = defaultState(ix);
  if (p.state.bodyType) applyBodyType(ix, ps, p.state.bodyType);
  Object.assign(ps.slots, p.state.slots || {});
  const channels = new Set();
  for (const [slot, sel] of Object.entries(ps.slots)) {
    const it = sel?.id && ix.byId.get(sel.id);
    if (!it) continue;
    it.recolors.forEach((r) => channels.add(r.type_name));
    if (slot in (p.state.slots || {}) && !it.bodyTypes.includes(ps.bodyType)) fail(`character-presets → ${id}: ${it.name} is not drawn for the ${ps.bodyType} body type`);
  }
  for (const ch of Object.keys(p.state.colors || {})) if (!channels.has(ch)) fail(`character-presets → ${id}: colour "${ch}" matches no recolour channel (variant-coloured items take "variant" in slots instead)`);
}
// design gap check (llm-design.js): finds what a concept asks for but the answer leaves out, ignores negations
{
  const ans = { features: ["pink dress"], core: { clothes: { item: "None", color: "pink" } }, extras: [{ slot: "hat", item: "Tiara" }] };
  const g = designGaps("a princess with a tiara and a pink dress, without a shield", ans).map((x) => x.slot);
  if (!g.includes("dress")) fail("designGaps: missing dress not found");
  if (g.includes("hat") || g.includes("shield")) fail(`designGaps: false positives ${g.join(", ")}`);
}
const base = defaultState(ix);
for (const [tid, t] of Object.entries(V.TRAITS)) for (const oid of Object.keys(t.options)) {
  const s = defaultState(ix); s.traits = { [tid]: oid };
  const dd = describe(ix, s), pp = buildPrompts(ix, s, dd);
  if (JUNK.test(dd.prose + pp.positive + pp.negative)) fail(`traits → ${tid}.${oid}: junk in output`);
  if (!dd.prose.includes(t.options[oid].prose.replace(/^Their\b/, "His").replace(/^They are\b/, "He is"))) fail(`traits → ${tid}.${oid}: prose missing from description`);
  for (const tag of t.options[oid].tags.split(/\s*,\s*/)) if (!pp.positive.includes(tag)) fail(`traits → ${tid}.${oid}: tag "${tag}" missing from prompt`);
}
for (const kind of ["ART_STYLES", "FRAMINGS", "BACKGROUNDS", "LIGHTING", "COLOR_MOODS", "CAMERAS", "MODELS"]) for (const id of Object.keys(V[kind])) {
  const s = defaultState(ix);
  const key = { ART_STYLES: "style", FRAMINGS: "framing", BACKGROUNDS: "background", LIGHTING: "lighting", COLOR_MOODS: "colorMood", CAMERAS: "camera" }[kind];
  if (key) s.scene[key] = id; else s.prompt.model = id;
  const dd = describe(ix, s), pp = buildPrompts(ix, s, dd);
  if (JUNK.test(dd.prose + pp.positive + pp.negative)) fail(`${kind} → ${id}: junk in output`);
}
const outB = { desc: describe(ix, base) }; outB.prompts = buildPrompts(ix, base, outB.desc);
for (const t of taskList()) {
  const req = buildTaskRequest(ix, t, taskVars(ix, base, outB, { input: "a test concept", structured: true }));
  const user = req.messages[1].content;
  if (/\{\{|\}\}/.test(user)) fail(`llm-tasks → ${t.id}: unrendered template syntax`);
  if (t.output === "json" && !req.schema) fail(`llm-tasks → ${t.id}: json task without schema`);
  if (!req.messages[0].content) fail(`llm-tasks → ${t.id}: empty system prompt`);
}
console.log(`content: ${Object.entries(content.stats).map(([k, v]) => `${v} ${k}`).join(", ")}`);

console.log(failures ? `${failures} failures` : "all smoke checks passed");
process.exit(failures ? 1 : 0);
