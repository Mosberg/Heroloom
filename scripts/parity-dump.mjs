// Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
// Dumps characters and everything the JS generator makes from them, so tests/parity.py can check that the Python
// port (heroloom/) produces exactly the same text.   node scripts/parity-dump.mjs <out.json> [randomCount]
import fs from "node:fs";
import { defaultState, randomize, applyBodyType } from "../app/model.js";
import { loadAll } from "./lib.mjs";
import * as V from "../app/vocab.js";
import { taskList, taskVars, buildTaskRequest } from "../app/llm-tasks.js";
import { designSchema, designCatalogText, designGaps } from "../app/llm-design.js";
import { describe, buildPrompts, characterJSON, characterCard, credits, creditsText } from "../app/generator.js";
import { panelPrompts, trainVariants, scriptLines, cleanScript } from "../app/story.js";
import { buildWorkflow, fillWorkflow, COMFY_DEFAULTS, applyOverrides } from "../app/integrations.js";

const out = process.argv[2];
const N = +(process.argv[3] || 300);
const { cat, ix } = loadAll();

// deterministic Math.random, so a failing case can be reproduced
let seed = 12345;
Math.random = () => ((seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648);

const states = [];
const MODELS = Object.keys(V.MODELS), STYLES = Object.keys(V.ART_STYLES), FRAMINGS = Object.keys(V.FRAMINGS);
const BGS = Object.keys(V.BACKGROUNDS), LIGHTS = Object.keys(V.LIGHTING), CAMS = Object.keys(V.CAMERAS), MOODS = Object.keys(V.COLOR_MOODS);
const THEMES = Object.keys(V.THEMES);
const pick = (a) => a[Math.floor(Math.random() * a.length)];
for (let i = 0; i < N; i++) {
  const s = defaultState(ix);
  s.random.theme = pick(THEMES);
  randomize(ix, s, { all: true });
  s.prompt.model = pick(MODELS);
  s.prompt.detail = pick(["brief", "standard", "detailed"]);
  s.prompt.weightSyntax = pick(["a1111", "nai", "none"]);
  s.prompt.includeColors = Math.random() < 0.85;
  s.prompt.emphasizeKey = Math.random() < 0.7;
  s.prompt.quality = Math.random() < 0.8;
  s.scene.style = pick(STYLES); s.scene.framing = pick(FRAMINGS); s.scene.background = pick(BGS);
  s.scene.lighting = pick(LIGHTS); s.scene.camera = pick(CAMS); s.scene.colorMood = pick(MOODS);
  for (const g of V.styleModifierGroups(s.scene)) if (Math.random() < 0.5) s.scene.styleMods[g.id] = pick(Object.keys(g.options));
  if (Math.random() < 0.3) { s.scene.background = "custom"; s.scene.bgCustom = "in a rainy harbour town"; }
  if (Math.random() < 0.3) s.scene.mood = "grim determination";
  if (Math.random() < 0.4) Object.assign(s.identity, { name: pick(["Ser Aldous", "Mira", "Kael"]), role: pick(["hedge knight", "a wandering bard", "Smith"]), personality: "gruff but kind." });
  if (Math.random() < 0.2) Object.assign(s.identity, { gender: pick(["feminine", "masculine", "androgynous"]), age: pick(["young adult", "middle-aged", "elderly", "ancient"]), height: "tall", build: "wiry", marks: "a scar across the nose", backstory: "Born in the hills.", extraTags: "masterpiece, cinematic" });
  for (const [t, tr] of Object.entries(V.TRAITS)) if (Math.random() < 0.15) s.traits[t] = pick(Object.keys(tr.options));
  for (const sel of Object.values(s.slots)) if (Math.random() < 0.15) sel.weight = pick([0.8, 1.15, 1.3, 1.25]);
  if (Math.random() < 0.2) { s.prompt.posExtra = "rim light, bokeh"; s.prompt.negExtra = "text, watermark"; s.prompt.embeddings = ["easynegative"]; }
  states.push(s);
}
// every item once, in its first body type
for (const it of cat.items) {
  const s = defaultState(ix);
  applyBodyType(ix, s, it.bodyTypes[0] || "male");
  s.slots[it.type_name] = { id: it.id, variant: it.variants[0] || "", weight: 1.2 };
  s.prompt.detail = "detailed";
  states.push(s);
}

const tasks = taskList();
const panel = { shot: "close-up", angle: "low angle", expression: "furious", action: "draws a sword", desc: "rain, torchlight", location: "a burning village" };
const script = cleanScript({ title: "T", panels: [{ ...panel, bubbles: [{ speaker: "Ser Aldous", type: "shout", text: "Run!" }, { speaker: "", type: "narration", text: "Night fell." }, { speaker: "Guard", type: "speech", text: "" }], sfx: ["CLANG", ""] }] });
const cases = states.map((s, i) => {
  const d = describe(ix, s), p = buildPrompts(ix, s, d);
  const o = { state: JSON.parse(JSON.stringify(s)), prose: d.prose, summary: d.summary, positive: p.positive, negative: p.negative, params: p.params, tokens: p.tokens,
    card: characterCard(ix, s, d, p), json: JSON.stringify(characterJSON(ix, s, d, p)), credits: creditsText(credits(ix, s)) };
  if (i < 60) {
    const vars = taskVars(ix, s, { desc: d, prompts: p }, { input: "a test input", structured: i % 2 === 0 });
    o.tasks = Object.fromEntries(tasks.filter((t) => t.schema !== "$design").map((t) => { const r = buildTaskRequest(ix, t, vars); return [t.id, { system: r.messages[0].content, user: r.messages[1].content, schema: JSON.stringify(r.schema ?? null) }]; }));
    const pp = panelPrompts(ix, s, panel);
    o.panel = { prose: pp.desc.prose, positive: pp.prompts.positive, negative: pp.prompts.negative };
    o.train = trainVariants(ix, s, 8, "hero_hl").map((v) => v.caption);
    o.lines = scriptLines(script, s.identity.name);
  }
  return o;
});
// ComfyUI: the built-in graph in several configurations, and every library workflow filled with values
const P = { positive: "a knight", negative: "blurry", seed: 42, steps: 25, cfg: 6.5, width: 832, height: 1216, sampler: "euler", scheduler: "normal" };
const configs = [
  [{}, { family: "sd" }],
  [{ loader: "zimage", unet: "z.safetensors", clip: "q.safetensors", vae: "ae.safetensors", auraSampling: "x" }, { family: "zimage" }],
  [{ loader: "unet", unet: "f.gguf", clip1: "l", clip2: "t5", vae: "ae" }, { family: "flux" }],
  [{ ckpt: "a.safetensors", vae: "v", loras: [{ name: "x.safetensors", model: 0.8, clip: "1" }, { name: "off", enabled: false }], clipSkip: 2, hires: true, faceDetail: true, greyscale: true, save: false }, { family: "sd" }],
  [{ ckpt: "a", mode: "img2img", batch: 3, denoise: 0.55 }, { family: "sd3", initImage: "in.png" }],
].map(([c, p]) => buildWorkflow({ ...COMFY_DEFAULTS, ...c }, { ...P, ...p }));
const ov = { "KSampler": { steps: 9, model: ["9", 0] }, "Positive": { text: "over" } };
applyOverrides(configs[0], ov, "builtin");
const values = { POSITIVE: "pos text", NEGATIVE: "neg text", SEED: 7, STEPS: 9, CFG: 1.5, WIDTH: 512, HEIGHT: 768, SAMPLER: "euler", SCHEDULER: "simple", DENOISE: 0.6, CHECKPOINT: "c.safetensors", BATCH: 1, PREFIX: "HL", INIT_IMAGE: "init.png", DESCRIPTION: "desc", POSE_IMAGE: "pose.png", REF_IMAGE: "ref.png", END_IMAGE: "end.png" };
const fills = Object.fromEntries(fs.readdirSync("workflows").filter((f) => f.endsWith(".json") && !f.endsWith(".meta.json")).map((f) => {
  try { return [f, fillWorkflow(fs.readFileSync(`workflows/${f}`, "utf8"), values, { overrideSampling: true })]; } catch (e) { return [f, { error: e.message }]; }
}));
fs.writeFileSync(out, JSON.stringify({
  cases, script, comfy: { configs: configs.map((w) => JSON.stringify(w)), fills: Object.fromEntries(Object.entries(fills).map(([k, v]) => [k, JSON.stringify(v)])) },
  design: { schema: JSON.stringify(designSchema(ix)), catalog: designCatalogText(ix), gaps: designGaps("a bearded dwarf with no shield and a horned helm, a cloak and an axe", { core: {}, extras: [], features: ["wings"] }) },
}));
console.log(`dumped ${cases.length} cases → ${out}`);
