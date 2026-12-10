// Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
// Validates every workflows/*.json (API format) statically and, when ComfyUI is reachable, against its live
// /object_info: node classes exist, required inputs are present, combo values (model files, samplers…) are
// installed, links point at real outputs, numbers are in range.
//
//   node scripts/validate-workflows.mjs                    static + live checks (all workflows)
//   node scripts/validate-workflows.mjs --run              …and render each one once (PreviewImage, nothing saved)
//   node scripts/validate-workflows.mjs --run z_image_turbo_pixel_art sdxl_dmd2_fast   only these
//   node scripts/validate-workflows.mjs --run --pose my_pose.png --ref my_face.png     own test images
//   COMFY=http://127.0.0.1:8188 node scripts/validate-workflows.mjs
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { compileContent } from "./build-content.mjs";
import { fillWorkflow } from "../app/integrations.js";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const COMFY = (process.env.COMFY || "http://127.0.0.1:8188").replace(/\/$/, "");
const args = process.argv.slice(2);
const RUN = args.includes("--run");
const only = () => args.filter((a, i) => !a.startsWith("--") && !["--pose", "--ref"].includes(args[i - 1]));
let failures = 0;
const ok = (m) => console.log(`  ✓ ${m}`), bad = (m) => { failures++; console.log(`  ✕ ${m}`); }, note = (m) => console.log(`  · ${m}`);

const { content, errors } = compileContent(ROOT);
for (const e of errors) bad(e);
const workflows = content.workflows.filter((w) => !only().length || only().some((o) => w.file.includes(o)));

let info = null;
try { const r = await fetch(`${COMFY}/object_info`, { signal: AbortSignal.timeout(8000) }); if (r.ok) info = await r.json(); } catch {}
console.log(info ? `ComfyUI at ${COMFY}: ${Object.keys(info).length} node types` : `ComfyUI not reachable at ${COMFY}: static checks only`);

const comboOptions = (spec) => (Array.isArray(spec?.[0]) ? spec[0] : spec?.[0] === "COMBO" ? spec[1]?.options || [] : null);
const SAMPLE = { POSITIVE: "a knight in plate armour, full body, plain white background", NEGATIVE: "blurry, lowres", SEED: 42, STEPS: 8, CFG: 1, WIDTH: 512, HEIGHT: 768, SAMPLER: "euler", SCHEDULER: "simple", DENOISE: 0.6, CHECKPOINT: "", BATCH: 1, PREFIX: "Heroloom/validate", INIT_IMAGE: "heroloom_validate_init.png", POSE_IMAGE: "heroloom_validate_pose.png", REF_IMAGE: "heroloom_validate_ref.png", END_IMAGE: "heroloom_validate_end.png", DESCRIPTION: "A knight." };
const argVal = (n) => { const i = args.indexOf(`--${n}`); return i >= 0 ? args.splice(i, 2)[1] : null; };
const POSE_FILE = path.resolve(argVal("pose") || path.join(ROOT, "scripts", "fixtures", "pose.png"));
const REF_FILE = path.resolve(argVal("ref") || path.join(ROOT, "scripts", "fixtures", "reference.png"));

for (const meta of workflows) {
  console.log(`\n${meta.file}  —  ${meta.name}`);
  const wf = JSON.parse(fs.readFileSync(path.join(ROOT, meta.file), "utf8"));
  // ---- static
  if (!Object.values(wf).some((n) => /^Save|^Preview/.test(n.class_type))) bad("no SaveImage / PreviewImage output node");
  if (meta.output === "video" && !Object.values(wf).some((n) => /SaveVideo|VideoCombine|SaveAnimated/.test(n.class_type))) bad("meta says output \"video\" but there is no SaveVideo / VHS_VideoCombine node");
  if (meta.output === "audio" && !Object.values(wf).some((n) => /SaveAudio/.test(n.class_type))) bad("meta says output \"audio\" but there is no SaveAudio node");
  if (!meta.description) note("no .meta.json sidecar (name/description/family/requires): add one so the app can describe it");
  const hasPrompt = meta.placeholders.some((p) => ["POSITIVE", "PROMPT", "TEXT", "POS", "POSITIVE_PROMPT"].includes(p)) || Object.values(wf).some((n) => n.class_type === "CLIPTextEncode");
  const samples = Object.values(wf).some((n) => /KSampler|SamplerCustom/.test(n.class_type)); // utilities (upscale, cut-out) need no prompt
  if (!hasPrompt && samples && !meta.placeholders.includes("DESCRIPTION")) bad("no %POSITIVE% placeholder and no CLIPTextEncode to auto-patch");
  if (meta.mode === "img2img" && !meta.placeholders.includes("INIT_IMAGE") && !Object.values(wf).some((n) => n.class_type === "LoadImage")) bad('mode "img2img" but no %INIT_IMAGE% / LoadImage');
  let filled;
  try { filled = fillWorkflow(wf, SAMPLE).workflow; ok(`fills (${meta.placeholders.length ? meta.placeholders.map((p) => `%${p}%`).join(" ") : "auto-patch"})`); }
  catch (e) { bad(`fillWorkflow: ${e.message}`); continue; }
  for (const [id, nd] of Object.entries(filled)) for (const [k, v] of Object.entries(nd.inputs || {})) {
    if (Array.isArray(v) && (typeof v[0] !== "string" || !filled[v[0]])) bad(`#${id} ${nd.class_type}.${k}: link to missing node ${v[0]}`);
    if (typeof v === "string" && /^%[A-Z_]+%$/i.test(v)) bad(`#${id} ${nd.class_type}.${k}: unfilled placeholder ${v}`);
  }
  if (!info) continue;

  // ---- live: against object_info
  let liveErr = 0;
  for (const [id, nd] of Object.entries(filled)) {
    const def = info[nd.class_type];
    if (!def) { bad(`#${id}: node type ${nd.class_type} is not installed (custom node pack missing?)`); liveErr++; continue; }
    const req = def.input?.required || {}, opt = def.input?.optional || {};
    for (const [k, spec] of Object.entries(req)) {
      if (!(k in (nd.inputs || {})) && !String(spec?.[0]).startsWith("COMFY_AUTOGROW")) { bad(`#${id} ${nd.class_type}: missing required input "${k}"`); liveErr++; }
    }
    for (const [k, v] of Object.entries(nd.inputs || {})) {
      const spec = req[k] || opt[k];
      if (!spec) continue; // hidden / dynamic inputs
      if (Array.isArray(v)) {
        const src = filled[v[0]], sdef = info[src?.class_type];
        if (sdef && !(v[1] < sdef.output.length)) { bad(`#${id} ${nd.class_type}.${k}: #${v[0]} has no output ${v[1]}`); liveErr++; }
        else if (sdef && typeof spec[0] === "string" && spec[0] !== "*" && !String(spec[0]).includes(sdef.output[v[1]]) && !String(sdef.output[v[1]]).includes(spec[0]) && sdef.output[v[1]] !== "*") { bad(`#${id} ${nd.class_type}.${k}: expects ${spec[0]}, got ${sdef.output[v[1]]} from #${v[0]} ${src.class_type}`); liveErr++; }
        continue;
      }
      const opts = comboOptions(spec);
      if (opts && opts.length && !opts.includes(v) && !(nd.class_type === "LoadImage" && k === "image")) { bad(`#${id} ${nd.class_type}.${k} = "${v}" not available (installed: ${opts.slice(0, 6).join(", ")}${opts.length > 6 ? ", …" : ""})`); liveErr++; }
      if (["INT", "FLOAT"].includes(spec[0]) && typeof v === "number") {
        const o = spec[1] || {};
        if ((o.min !== undefined && v < o.min) || (o.max !== undefined && v > o.max)) { bad(`#${id} ${nd.class_type}.${k} = ${v} outside ${o.min}…${o.max}`); liveErr++; }
      }
    }
  }
  if (!liveErr) ok(`${Object.keys(filled).length} nodes valid against live ComfyUI`);
  if (!RUN || liveErr) continue;

  // ---- run once (outputs swapped to PreviewImage → ComfyUI temp folder, nothing saved)
  for (const nd of Object.values(filled)) if (nd.class_type === "SaveImage") { nd.class_type = "PreviewImage"; delete nd.inputs.filename_prefix; }
  // videos: a short clip is enough to prove the graph runs; SaveVideo has no preview twin, so it writes to output/Heroloom/validate*
  if (meta.output === "video" || meta.output === "audio") for (const nd of Object.values(filled)) if (/^Duration/.test(nd._meta?.title || "") && "value" in nd.inputs) nd.inputs.value = meta.output === "audio" ? 30 : 2; // ACE-Step plans intros: under ~30 s an instrumental can be silence
  // test images: %INIT_IMAGE% = grey pixel, %POSE_IMAGE% / %REF_IMAGE% = scripts/fixtures/*.png (override with --pose / --ref)
  const upload = async (buf, name) => { const fd = new FormData(); fd.append("image", new Blob([buf], { type: "image/png" }), name); fd.append("overwrite", "true"); await fetch(`${COMFY}/upload/image`, { method: "POST", body: fd }); };
  if (meta.placeholders.includes("INIT_IMAGE") || meta.mode === "img2img") await upload(fs.readFileSync(path.join(ROOT, "scripts", "fixtures", "pose.png")), SAMPLE.INIT_IMAGE);
  if (meta.placeholders.includes("POSE_IMAGE")) await upload(fs.readFileSync(POSE_FILE), SAMPLE.POSE_IMAGE);
  if (meta.placeholders.includes("REF_IMAGE")) await upload(fs.readFileSync(REF_FILE), SAMPLE.REF_IMAGE);
  if (meta.placeholders.includes("END_IMAGE")) await upload(fs.readFileSync(POSE_FILE), SAMPLE.END_IMAGE);
  const t0 = Date.now();
  const r = await fetch(`${COMFY}/prompt`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ prompt: filled, client_id: "validate-workflows" }) });
  const j = await r.json();
  if (!r.ok || j.error) { bad(`queue rejected: ${JSON.stringify(j.error || j).slice(0, 300)} ${JSON.stringify(j.node_errors || {}).slice(0, 400)}`); continue; }
  let h = null;
  for (let i = 0; i < 900; i++) {
    await new Promise((res) => setTimeout(res, 1000));
    const hr = await fetch(`${COMFY}/history/${j.prompt_id}`).then((x) => x.json());
    if (hr[j.prompt_id]?.status?.completed || hr[j.prompt_id]?.status?.status_str === "error") { h = hr[j.prompt_id]; break; }
  }
  if (!h) { bad("timed out after 15 min"); continue; }
  if (h.status.status_str === "error") { const m = h.status.messages?.find((x) => x[0] === "execution_error")?.[1]; bad(`execution error in ${m?.node_type}: ${m?.exception_message?.trim()}`); continue; }
  const imgs = Object.values(h.outputs).flatMap((o) => [...(o.images || o.gifs || []), ...(o.audio || [])]);
  const vids = imgs.filter((x) => /\.(mp4|webm|mov|mkv)$/i.test(x.filename)).length, auds = imgs.filter((x) => /\.(mp3|flac|wav|ogg|opus)$/i.test(x.filename)).length;
  ok(`rendered ${imgs.length - vids - auds} image(s)${vids ? ` and ${vids} video(s)` : ""}${auds ? ` and ${auds} audio file(s)` : ""} in ${((Date.now() - t0) / 1000).toFixed(1)}s`);
}
console.log(`\n${failures ? `${failures} problem(s)` : "all workflows valid"}`);
process.exit(failures ? 1 : 0);
