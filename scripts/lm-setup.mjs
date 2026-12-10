// Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
// Writes tuned load settings into LM Studio's per-model defaults, so the model also loads well when Heroloom
// triggers a just-in-time load (LM Studio's REST API cannot set the GPU offload ratio).
//
//   node scripts/lm-setup.mjs [model] [--ctx 8192] [--gpu max|0.95] [--kv q8_0|f16] [--load] [--restore]
//
// Defaults are the measured sweet spot for a 9B Q4_K_M model on an 8 GB RTX 3070: 8192 context, every layer on the
// GPU, flash attention and a q8_0 KV cache (~48 tok/s; 16384 context or an f16 cache spill into shared memory and
// drop to ~8 tok/s). The original file is kept as <name>.heroloom-backup; --restore puts it back.
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { LM_DEFAULTS } from "../app/integrations.js";

const args = process.argv.slice(2);
const opt = (k, d) => { const i = args.indexOf(`--${k}`); return i >= 0 ? args[i + 1] : d; };
const model = args.find((a, i) => !a.startsWith("--") && !args[i - 1]?.startsWith("--")) || LM_DEFAULTS.model;
const ctx = +opt("ctx", 8192), gpu = opt("gpu", "max"), kv = opt("kv", "q8_0");
const DIR = path.join(os.homedir(), ".lmstudio", ".internal", "user-concrete-model-default-config");

const norm = (s) => s.toLowerCase().replace(/[^a-z0-9.]+/g, "-");
function find(dir) {
  if (!fs.existsSync(dir)) return [];
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) => {
    const p = path.join(dir, e.name);
    return e.isDirectory() ? find(p) : e.name.endsWith(".json") ? [p] : [];
  });
}
const base = norm(model.split("/").pop());
const hits = find(DIR).filter((f) => norm(path.relative(DIR, f)).includes(base));
if (!hits.length) {
  console.error(`No LM Studio default config for "${model}" under ${DIR}.\nOpen the model once in LM Studio (My Models → gear icon → save any load setting) and run this again.`);
  process.exit(1);
}
const file = hits[0];
const backup = file + ".heroloom-backup";
if (args.includes("--restore")) {
  if (!fs.existsSync(backup)) { console.error("No backup to restore."); process.exit(1); }
  fs.copyFileSync(backup, file); fs.unlinkSync(backup);
  console.log(`Restored ${file}`);
  process.exit(0);
}
if (!fs.existsSync(backup)) fs.copyFileSync(file, backup);
const j = JSON.parse(fs.readFileSync(file, "utf8"));
j.load ??= { fields: [] };
const set = (key, value) => { const e = j.load.fields.find((x) => x.key === key); if (e) e.value = value; else j.load.fields.push({ key, value }); };
set("llm.load.contextLength", ctx);
set("llm.load.llama.acceleration.offloadRatio", gpu === "max" ? "max" : +gpu);
set("llm.load.llama.flashAttention", true);
const q = { checked: kv !== "f16", value: kv === "f16" ? "q8_0" : kv };
set("llm.load.llama.kCacheQuantizationType", q);
set("llm.load.llama.vCacheQuantizationType", q);
fs.writeFileSync(file, JSON.stringify(j, null, 2));
console.log(`${model}: context ${ctx}, GPU offload ${gpu}, flash attention on, KV cache ${kv}\n  → ${file}\n  (backup: ${path.basename(backup)}; undo with --restore)`);

if (args.includes("--load")) {
  const lms = path.join(os.homedir(), ".lmstudio", "bin", process.platform === "win32" ? "lms.exe" : "lms");
  const bin = fs.existsSync(lms) ? lms : "lms";
  try { execFileSync(bin, ["unload", model], { stdio: "ignore" }); } catch {}
  execFileSync(bin, ["load", model, "-y"], { stdio: "inherit" });
}
