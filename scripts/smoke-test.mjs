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
import { SHOTS, ANGLES, panelPrompts, cleanScript, scriptLines, deliveryFor, trainVariants, datasetToml } from "../app/story.js";
import { joinWavs, encodeWav, parseWav } from "../app/wav.js";
import { makeZip } from "../app/zip.js";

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
// style modifiers: every option of every style that offers it reaches the tag prompt and the natural-language lead
const natural = Object.keys(V.MODELS).find((m) => V.MODELS[m].natural);
for (const [sid, st] of Object.entries(V.ART_STYLES)) for (const g of V.styleModifierGroups({ style: sid })) for (const [oid, o] of Object.entries(g.options)) {
  for (const model of ["sdxl", natural].filter(Boolean)) {
    const s = defaultState(ix); s.scene.style = sid; s.scene.styleMods = { [g.id]: oid }; s.prompt.model = model;
    const pp = buildPrompts(ix, s);
    if (JUNK.test(pp.positive + pp.negative)) fail(`styles → ${sid} + ${g.id}.${oid}: junk in output`);
    for (const tag of o.tags.split(/\s*,\s*/)) if (!pp.positive.includes(tag)) { fail(`styles → ${sid} + ${g.id}.${oid}: tag "${tag}" missing (${model})`); break; }
  }
}
const outB = { desc: describe(ix, base) }; outB.prompts = buildPrompts(ix, base, outB.desc);
for (const t of taskList()) {
  const req = buildTaskRequest(ix, t, taskVars(ix, base, outB, { input: "a test concept", structured: true }));
  const user = req.messages[1].content;
  if (/\{\{|\}\}/.test(user)) fail(`llm-tasks → ${t.id}: unrendered template syntax`);
  if (t.output === "json" && !req.schema) fail(`llm-tasks → ${t.id}: json task without schema`);
  if (!req.messages[0].content) fail(`llm-tasks → ${t.id}: empty system prompt`);
}
// task extras: images / speak / then must point at real things
for (const t of taskList()) {
  if (t.then && !V.LLM_TASKS[t.then.task]) fail(`llm-tasks → ${t.id}: then.task "${t.then.task}" does not exist`);
  if (t.then && V.LLM_TASKS[t.then.task] && !V.LLM_TASKS[t.then.task].input) fail(`llm-tasks → ${t.id}: then.task "${t.then.task}" takes no input`);
  const props = typeof t.schema === "object" ? t.schema.properties || {} : null;
  if (props) for (const f of [...(t.speak || []), ...(t.then ? [t.then.field.split("[].")[0]] : [])]) if (!props[f]) fail(`llm-tasks → ${t.id}: field "${f}" is not in the schema`);
  if (t.images?.length) {
    const req = buildTaskRequest(ix, t, taskVars(ix, base, outB, { input: "x", structured: true }), "", t.images.map(() => "data:image/png;base64,AA=="));
    if (!Array.isArray(req.messages[1].content) || req.messages[1].content.length !== t.images.length + 1) fail(`llm-tasks → ${t.id}: images not attached`);
  }
}
// 6. story (app/story.js): every script shot / angle maps to real content, and a panel renders cleanly
for (const [k, id] of Object.entries(SHOTS)) if (!V.FRAMINGS[id]) fail(`story SHOTS → "${k}": framing ${id} missing`);
for (const [k, id] of Object.entries(ANGLES)) if (!V.CAMERAS[id]) fail(`story ANGLES → "${k}": camera ${id} missing`);
const comicTask = V.LLM_TASKS["comic-page"];
if (comicTask) {
  const ps = comicTask.schema.properties.panels.items.properties;
  for (const sh of ps.shot.enum) if (!SHOTS[sh]) fail(`comic-page shot "${sh}" has no framing`);
  for (const an of ps.angle.enum) if (!ANGLES[an]) fail(`comic-page angle "${an}" has no camera`);
}
{
  const script = cleanScript({ title: "T", panels: [
    { shot: "close-up", angle: "low angle", desc: "rain on the window", expression: "narrowed eyes", action: "drawing a sword", location: "a dark alley", bubbles: [{ speaker: "", type: "narration", text: "Midnight." }, { speaker: "Hero", type: "shout", text: "Stop!" }, { speaker: "x", type: "speech", text: "  " }], sfx: ["KRAK", ""] },
    { shot: "nonsense", angle: "", desc: "", bubbles: [], sfx: [] }] });
  if (script.panels[0].bubbles.length !== 2 || script.panels[0].sfx.length !== 1) fail("cleanScript: empty bubbles / sfx not dropped");
  const { state: ps, prompts } = panelPrompts(ix, base, script.panels[0]);
  if (ps.scene.framing !== "portrait" || ps.scene.camera !== "low" || ps.scene.bgCustom !== "a dark alley") fail("panelState: shot / angle / location not mapped");
  if (!prompts.positive.includes("drawing a sword") || !prompts.positive.includes("dark alley") || JUNK.test(prompts.positive)) fail(`panelPrompts: ${prompts.positive}`);
  if (base.scene.framing !== defaultState(ix).scene.framing) fail("panelState mutated the base state");
  const lines = scriptLines(script, "Hero");
  if (lines.length !== 2 || !lines[0].narrator || lines[1].narrator) fail("scriptLines: narrator detection");
  if (!deliveryFor("whisper", "gravelly").includes("whispering")) fail("deliveryFor: whisper hint missing");
}
{
  const vs = trainVariants(ix, base, 12, "hero_hl");
  if (vs.length !== 12 || new Set(vs.map((v) => v.caption)).size < 10) fail("trainVariants: too few distinct variations");
  for (const v of vs) {
    if (!v.caption.startsWith("hero_hl, ")) fail(`trainVariants caption: ${v.caption}`);
    const pp = buildPrompts(ix, v.state, describe(ix, v.state));
    if (JUNK.test(pp.positive) || !pp.positive.includes("solo")) fail(`trainVariants prompt: ${pp.positive}`);
  }
  if (!/num_repeats = 10/.test(datasetToml())) fail("datasetToml");
}
// 7. WAV joining and ZIP writing (pure helpers used by voicing and the dataset / CBZ downloads)
{
  const tone = (rate, sec) => Float32Array.from({ length: rate * sec }, (_, i) => 0.3 * Math.sin(i / 10));
  const j = joinWavs([encodeWav(tone(24000, 1), 24000), encodeWav(tone(48000, 0.5), 48000)], { gapMs: 500 });
  if (Math.abs(j.seconds - 2) > 0.01 || j.rate !== 24000 || parseWav(j.wav).samples.length !== 48000) fail(`joinWavs: ${j.seconds}s @ ${j.rate}`);
  const z = makeZip([{ name: "a.txt", data: "hello" }]);
  if (z[0] !== 0x50 || z[1] !== 0x4b || z.length !== 30 + 5 + 5 + 46 + 5 + 22) fail("makeZip: bad layout");
}
console.log(`content: ${Object.entries(content.stats).map(([k, v]) => `${v} ${k}`).join(", ")}`);

console.log(failures ? `${failures} failures` : "all smoke checks passed");
process.exit(failures ? 1 : 0);
