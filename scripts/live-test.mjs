// Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
// Live integration test against running LM Studio + ComfyUI, through serve.mjs' proxy.
//   node serve.mjs &   then   node scripts/live-test.mjs [--no-render] [--lm-model <id>]
// Renders use PreviewImage (ComfyUI temp folder), so nothing is written to your output folder.
import fs from "node:fs";
import { buildIndex, defaultState } from "../app/model.js";
import { describe, buildPrompts, characterJSON } from "../app/generator.js";
import { loadAll } from "./lib.mjs";
import * as V from "../app/vocab.js";
import { taskVars, buildTaskRequest } from "../app/llm-tasks.js";
import { LM_DEFAULTS, COMFY_DEFAULTS, lmModels, lmChat, extractJSON, comfyDiscover, comfyQueue, comfyHistory, comfyImage, comfySocketURL, buildWorkflow, fillWorkflow } from "../app/integrations.js";

const PAGE = process.env.PAGE || "http://127.0.0.1:5173/";
const realFetch = globalThis.fetch;
globalThis.fetch = (u, o) => realFetch(/^https?:/.test(u) ? u : new URL(u, PAGE), o);
globalThis.location = new URL(PAGE);
const args = process.argv.slice(2);
const noRender = args.includes("--no-render");
const ok = (m) => console.log("  ✓ " + m), bad = (m) => { console.log("  ✕ " + m); process.exitCode = 1; };

const { cat, ix } = loadAll();
const st = defaultState(ix);
st.identity.role = "wandering knight";
const desc = describe(ix, st), prompts = buildPrompts(ix, st, desc);

// ------------------------------------------------------------- LM Studio
console.log("LM Studio");
const lm = { ...LM_DEFAULTS };
try {
  const models = await lmModels(lm);
  ok(`${models.length} models, loaded: ${models.filter((m) => m.loaded).map((m) => m.id).join(", ") || "none"}`);
  const i = args.indexOf("--lm-model");
  lm.model = i > 0 ? args[i + 1] : models.find((m) => m.loaded)?.id || "";
  lm.maxTokens = 2500; lm.temperature = 0.7;
  // the persona task exactly as the UI runs it: content/llm-tasks/persona.md → template → structured request
  const req = buildTaskRequest(ix, V.LLM_TASKS.persona, taskVars(ix, st, { desc, prompts }, { structured: true }));
  let n = 0;
  const t0 = Date.now();
  const text = await lmChat(lm, { messages: req.messages, schema: req.schema, onToken: () => n++ });
  const data = extractJSON(text);
  if (data?.name && data?.backstory) ok(`persona (structured, ${n} streamed chunks, ${((Date.now() - t0) / 1000).toFixed(1)}s): ${data.name}, ${data.role}`);
  else bad(`persona JSON not parsed: ${text.slice(0, 200)}`);
} catch (e) { bad(e.message); }

// ------------------------------------------------------------- ComfyUI
console.log("ComfyUI");
const K = { ...COMFY_DEFAULTS, save: false };
let info;
try {
  info = await comfyDiscover(K);
  ok(`${info.nodeCount} nodes · ckpts ${info.checkpoints.length} · unets ${info.unets.length} · clips ${info.singleClips.length} · loras ${info.loras.length} · ${info.devices[0]?.name || "?"}`);
} catch (e) { bad(e.message); process.exit(1); }

// custom workflow from workflows/ (placeholder %prompt% + auto-patch)
const wfText = fs.readFileSync(new URL("../workflows/z_image_turbo_api.json", import.meta.url), "utf8");
const values = { POSITIVE: "TEST POS", NEGATIVE: "TEST NEG", SEED: 1234, STEPS: 30, CFG: 6, WIDTH: 640, HEIGHT: 896, SAMPLER: "euler", SCHEDULER: "normal", BATCH: 1, PREFIX: "x" };
const f = fillWorkflow(wfText, values);
const w = f.workflow;
if (w["5"].inputs.text === "TEST POS" && w["8"].inputs.seed === 1234 && w["7"].inputs.width === 640 && w["8"].inputs.steps === 8 && w["8"].inputs.cfg === 1 && w["8"].inputs.sampler_name === "res_multistep")
  ok(`z_image_turbo_api.json filled (${f.mode}): prompt+seed+size injected, 8 steps / CFG 1 / res_multistep kept`);
else bad("z_image workflow fill wrong: " + JSON.stringify({ t: w["5"].inputs.text, s: w["8"].inputs, l: w["7"].inputs }));
const f2 = fillWorkflow(wfText, values, { overrideSampling: true });
if (f2.workflow["8"].inputs.steps === 30 && f2.workflow["8"].inputs.sampler_name === "euler") ok("override sampling works"); else bad("override sampling failed");

async function run(label, workflow) {
  const ws = new WebSocket(comfySocketURL(K, "live-test"));
  const events = [];
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = () => rej(new Error("websocket via proxy failed")); setTimeout(() => rej(new Error("websocket timeout")), 8000); });
  ok(`${label}: websocket through proxy connected`);
  const t0 = Date.now();
  const r = await comfyQueue(K, workflow, "live-test");
  if (Object.keys(r.node_errors || {}).length) throw new Error(JSON.stringify(r.node_errors));
  const images = await new Promise((res, rej) => {
    const imgs = [];
    const timer = setTimeout(() => rej(new Error("render timeout")), 600000);
    ws.onmessage = (ev) => {
      if (typeof ev.data !== "string") { events.push("preview"); return; }
      const m = JSON.parse(ev.data); const d = m.data || {};
      if (d.prompt_id !== r.prompt_id) return;
      events.push(m.type);
      if (m.type === "executed" && d.output?.images) imgs.push(...d.output.images);
      if (m.type === "execution_error") { clearTimeout(timer); rej(new Error(`${d.exception_type}: ${d.exception_message}`)); }
      if ((m.type === "executing" && d.node === null) || m.type === "execution_success") { clearTimeout(timer); res(imgs); }
    };
  });
  ws.close();
  const progress = events.filter((e) => e === "progress").length, previews = events.filter((e) => e === "preview").length;
  ok(`${label}: done in ${((Date.now() - t0) / 1000).toFixed(1)}s, ${progress} progress events, ${previews} live previews`);
  const hist = await comfyHistory(K, r.prompt_id);
  if (hist[r.prompt_id]) ok(`${label}: /history ok`);
  const blob = await comfyImage(K, images[0]);
  const buf = Buffer.from(await blob.arrayBuffer());
  const out = new URL(`../data/live-test-${label.replace(/\W+/g, "_")}.png`, import.meta.url);
  fs.writeFileSync(out, buf);
  ok(`${label}: fetched ${images[0].filename} (${buf.length} bytes) via /view → ${out.pathname.slice(1)}`);
}

if (!noRender) {
  try {
    // 1. built-in Z-Image graph (UNET + 1 CLIP), natural-language prompt
    const zst = defaultState(ix); zst.prompt.model = "zimage"; zst.identity.role = "wandering knight";
    const zd = describe(ix, zst), zp = buildPrompts(ix, zst, zd);
    const zK = { ...K, loader: "zimage", unet: info.unets.find((u) => /z.?image/i.test(u)), clip: info.singleClips.find((c) => /qwen_3_4b/.test(c)), vae: "ae.safetensors", weightDtype: "fp8_e4m3fn", auraSampling: info.auraSampling[0] };
    if (zK.unet && zK.clip) await run("builtin-zimage", buildWorkflow(zK, { positive: zp.positive, negative: zp.negative, seed: 42, steps: 8, cfg: 1, width: 512, height: 768, sampler: "res_multistep", scheduler: "simple", family: "zimage" }));
    // 2. the user's own API workflow, filled, with SaveImage swapped for PreviewImage
    const filled = fillWorkflow(wfText, { ...values, POSITIVE: zp.positive, WIDTH: 512, HEIGHT: 768 }).workflow;
    for (const nd of Object.values(filled)) if (nd.class_type === "SaveImage") { nd.class_type = "PreviewImage"; delete nd.inputs.filename_prefix; }
    await run("custom-z_image_turbo_api", filled);
    // 3. checkpoint graph (SDXL-family) with tag prompt
    if (info.checkpoints[0]) {
      const sst = defaultState(ix); sst.prompt.model = "illustrious";
      const sp = buildPrompts(ix, sst);
      await run("builtin-checkpoint", buildWorkflow({ ...K, loader: "checkpoint", ckpt: info.checkpoints[0] }, { positive: sp.positive, negative: sp.negative, seed: 7, steps: 28, cfg: 5.5, width: 832, height: 1216, sampler: "euler_ancestral", scheduler: "normal", family: "sd" }));
    }
  } catch (e) { bad(e.message); }
}
console.log(process.exitCode ? "live test FAILED" : "live test passed");
