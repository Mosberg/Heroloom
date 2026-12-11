// Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
// UI for the LM Studio, ComfyUI and Voicebox integrations.
import { $, h, toast, copy, download, slug, field, sel, txt, area, chk, seg, fill } from "./dom.js";
import * as V from "./vocab.js";
import {
  lmModels, lmChat, extractJSON, stripThink,
  SAMPLER_MAP, PLACEHOLDERS, IMAGE_SLOTS, comfyDiscover, comfyQueue, comfyHistory, comfyInterrupt, comfyFree, comfyUpload, lmUnload, gpuShareOn, comfyImage,
  comfySocketURL, buildWorkflow, fillWorkflow, nodeKeys, applyOverrides, inputSpec, isLink,
  vbProfiles, vbSpeak, vbDesignVoice, VOICE_LANGS,
} from "./integrations.js";
import { applyDesign, designGaps, designRepairMessages } from "./llm-design.js";
import { taskList, taskVars, buildTaskRequest, joinResult, DEFAULT_SYSTEM } from "./llm-tasks.js";
import { renderFrame } from "./preview.js";
import { cleanScript, panelPrompts, scriptLines, deliveryFor, trainVariants, autoTrigger, cleanTrigger, datasetToml, trainSteps } from "./story.js";
import { joinWavs } from "./wav.js";
import { makeZip } from "./zip.js";
import { describe, buildPrompts } from "./generator.js";

let C; // context from app.js: { ix, getState, update, updateText, getOut, renderAll, showOutput }
export function initIntegrations(ctx) { C = ctx; }

const SCRIPT_STORE = "heroloom:comic-script"; // the last comic page script survives a reload (renders do not)
const ui = {
  lmModels: null, lmStatus: "", lmBusy: false, lmAbort: null, ai: { task: "", text: "", data: null, error: "" }, inputs: {},
  comfyInfo: null, comfyStatus: "", ws: null, clientId: crypto.randomUUID ? crypto.randomUUID() : String(Math.random()).slice(2),
  jobs: new Map(), // prompt_id -> {seed, started, done}
  progress: null, preview: null, renders: [], refThumbs: {}, lastWorkflow: null, openNodes: new Set(), nodeFilter: "",
  vbProfiles: null, vbStatus: "", vbBusy: new Set(), vbClips: new Map(), vbText: "", // Voicebox: profiles, status, lines being spoken, text → {url}
  script: (() => { try { return JSON.parse(localStorage.getItem(SCRIPT_STORE)) || null; } catch { return null; } })(), // comic page script (comic-page task): { title, summary, panels: [{ …, render?: index into renders by url }] }
  train: { items: [], n: 20, trigger: "", busy: false, status: "" }, // LoRA training set: items = [{ url, blob, caption, use }]
};
/** shared with the 📖 Comic tab (app/comic.js) */
export const comicSource = () => ({ script: ui.script, renders: ui.renders.filter((r) => !r.video && !r.audio), name: S().identity.name, comfyReady: !!ui.comfyInfo, renderPanels: () => renderAllPanels() });
const PRESET_STORE = "heroloom:comfy-presets";

// ------------------------------------------------------------------ size presets (shared with the Prompt tab)
export function sizeControl() {
  const st = S(), P = st.prompt, cur = `${P.width}x${P.height}`;
  const setWH = (w, hh) => C.update((s) => { s.prompt.width = w; s.prompt.height = hh; }, { structural: true });
  const groups = V.SIZE_PRESETS.map((g) => ({ group: g.group, options: g.sizes.map(([w, hh]) => ({ value: `${w}x${hh}`, label: V.sizeLabel(w, hh) })) }));
  const known = V.SIZE_PRESETS.some((g) => g.sizes.some(([w, hh]) => `${w}x${hh}` === cur));
  return h("div", { class: "size-ctl" },
    sel([...(known ? [] : [{ value: cur, label: `Custom · ${V.sizeLabel(P.width, P.height)}` }]), ...groups], cur, (v) => { const [w, hh] = v.split("x").map(Number); setWH(w, hh); }, { "aria-label": "Size preset" }),
    h("button", { class: "small", type: "button", title: "Swap portrait / landscape", onclick: () => setWH(P.height, P.width) }, "⇄"));
}

// ------------------------------------------------------------------ generation presets
// content/comfy-presets/*.json + one preset per workflows/*.json that has a .meta.json sidecar
function presetList() {
  const fromContent = Object.values(V.COMFY_PRESETS);
  const fromWorkflows = V.WORKFLOWS.filter((w) => w.description).map((w) => ({
    name: `⚙ ${w.name}`, desc: w.description, file: w.file, workflowMeta: w,
  }));
  return [...fromContent, ...fromWorkflows];
}
function userPresets() { try { return JSON.parse(localStorage.getItem(PRESET_STORE)) || {}; } catch { return {}; } }
function saveUserPresets(p) { localStorage.setItem(PRESET_STORE, JSON.stringify(p)); }
function applyPreset(p) {
  const I = ui.comfyInfo, missing = [];
  C.update((s) => {
    Object.assign(s.comfy, JSON.parse(JSON.stringify(p.comfy || {})));
    Object.assign(s.prompt, p.prompt || {});
    for (const [k, re] of Object.entries(p.match || {})) {
      const list = { ckpt: I?.checkpoints, unet: I?.unets, clip: I?.singleClips, vae: I?.vaes }[k];
      const hit = list?.find((x) => re.test(x));
      if (hit) s.comfy[k] = hit; else if (list) missing.push(k);
    }
    if (p.loras) s.comfy.loras = p.loras.map((l) => ({ name: I?.loras?.find((x) => l.re.test(x)) || "", model: l.model, clip: l.clip, enabled: true })).filter((l) => l.name || !I);
  }, { structural: true });
  if (p.file) loadLibraryWorkflow(p.file);
  toast(missing.length ? `Applied “${p.name}” (no matching ${missing.join(", ")} found)` : `Applied “${p.name}”`, 2500);
}
function presetsSection() {
  const mine = userPresets();
  const nameIn = h("input", { type: "text", placeholder: "Preset name", style: { flex: 1, minWidth: 0 } });
  return [
    h("h3", { class: "section-title", text: "Presets" }),
    h("div", { class: "preset-grid" }, presetList().map((p) => h("button", { class: "task", onclick: () => applyPreset(p), title: p.desc }, h("b", { text: p.name }), h("span", { text: p.desc })))),
    Object.keys(mine).length ? h("div", { class: "lbl", text: "Saved presets" }) : null,
    h("div", { class: "saved-presets" }, Object.entries(mine).map(([k, v]) => h("span", { class: "chip" },
      h("span", { onclick: () => applyPreset({ ...v, name: k }), text: k, title: "Apply" }),
      h("button", { class: "small ghost", title: "Delete", onclick: () => { const m = userPresets(); delete m[k]; saveUserPresets(m); C.rerenderPane("comfy"); } }, "✕")))),
    h("div", { style: { display: "flex", gap: "6px", margin: "8px 0 4px" } }, nameIn,
      h("button", { class: "small primary", onclick: () => {
        const st = S(), n = nameIn.value.trim() || `Preset ${Object.keys(userPresets()).length + 1}`;
        const { url, proxy, ...comfy } = JSON.parse(JSON.stringify(st.comfy));
        const m = userPresets(); m[n] = { comfy, prompt: { model: st.prompt.model, steps: st.prompt.steps, cfg: st.prompt.cfg, sampler: st.prompt.sampler, width: st.prompt.width, height: st.prompt.height, seed: st.prompt.seed } };
        saveUserPresets(m); toast(`Saved “${n}” (incl. node settings)`); C.rerenderPane("comfy");
      } }, "Save current"),
      h("button", { class: "small", title: "Export saved presets", onclick: () => download("comfy-presets.json", JSON.stringify(userPresets(), null, 2), "application/json") }, "Export"),
      h("button", { class: "small", title: "Import presets JSON", onclick: () => $("#preset-file").click() }, "Import"),
      h("input", { type: "file", id: "preset-file", accept: ".json", hidden: true, onchange: async (e) => { const f = e.target.files[0]; if (!f) return; try { const j = JSON.parse(await f.text()); saveUserPresets({ ...userPresets(), ...j }); toast(`Imported ${Object.keys(j).length} presets`); C.rerenderPane("comfy"); } catch (err) { toast(err.message); } } })),
  ];
}

// ------------------------------------------------------------------ node settings editor
const wfMode = () => (S().comfy.workflow === "custom" ? "custom" : "builtin");
const wfKey = () => { const K = S().comfy; return K.workflow === "custom" ? `custom:${K.workflowFile || "pasted"}` : `builtin:${K.loader}`; };
const AUTO = (nd, k) => (nd.class_type === "CLIPTextEncode" && k === "text") || ["seed", "noise_seed"].includes(k) || (/LatentImage$/.test(nd.class_type) && ["width", "height", "batch_size"].includes(k)) || (nd.class_type === "LoadImage" && k === "image");

function nodeEditor() {
  const K = S().comfy;
  let wf;
  try { wf = assemble(params(0), K.mode === "img2img" ? "heroloom_init.png" : undefined, { skipOverrides: true }).workflow; }
  catch (e) { return [h("h3", { class: "section-title", text: "Node settings" }), h("p", { class: "hint", text: `Configure the workflow first: ${e.message}` })]; }
  const keys = nodeKeys(wf, wfMode()), key = wfKey();
  const ov = K.nodeOverrides?.[key] || {};
  const raw = ui.comfyInfo?.raw;
  const total = Object.values(ov).reduce((a, o) => a + Object.keys(o).length, 0);
  const setOv = (nk, input, value) => C.update((s) => {
    const all = (s.comfy.nodeOverrides ||= {}); const w = (all[key] ||= {});
    if (value === undefined) { if (w[nk]) { delete w[nk][input]; if (!Object.keys(w[nk]).length) delete w[nk]; } }
    else (w[nk] ||= {})[input] = value;
  }, { structural: true, history: false });
  const q = ui.nodeFilter.toLowerCase();
  const nodes = Object.entries(wf).filter(([id, nd]) => !q || `${id} ${nd.class_type} ${nd._meta?.title || ""}`.toLowerCase().includes(q));
  return [
    h("h3", { class: "section-title", text: "Node settings" }),
    h("p", { class: "hint", style: { margin: "0 0 8px" }, text: `Every input of every node in the ${wfMode() === "custom" ? "custom" : "built-in"} workflow. Changes are stored per workflow (${key}) and applied last, so they win. “auto” inputs are filled from the character and Prompt tab unless you override them.${raw ? "" : " Connect to get dropdowns and ranges from ComfyUI."}` }),
    h("div", { style: { display: "flex", gap: "6px", marginBottom: "8px" } },
      h("input", { type: "search", placeholder: "Filter nodes…", value: ui.nodeFilter, style: { flex: 1 }, oninput: (e) => { ui.nodeFilter = e.target.value; const el = $("#node-editor"); if (el) el.replaceWith(h("div", { id: "node-editor" }, nodeEditor())); } }),
      h("button", { class: "small ghost", onclick: () => { ui.openNodes = new Set(Object.values(keys)); C.rerenderPane("comfy"); } }, "Expand all"),
      h("button", { class: "small ghost", disabled: !total, onclick: () => C.update((s) => { delete s.comfy.nodeOverrides[key]; }, { structural: true }) }, `Reset ${total || ""} overrides`)),
    nodes.map(([id, nd]) => {
      const nk = keys[id], o = ov[nk] || {};
      const inputs = Object.entries(nd.inputs || {});
      const n = Object.keys(o).length;
      const det = h("details", { class: "node", open: ui.openNodes.has(nk) },
        h("summary", {}, h("code", { text: `#${id}` }), h("b", { text: nd.class_type }), nd._meta?.title && nd._meta.title !== nd.class_type ? h("span", { class: "slot-meta", text: nd._meta.title }) : null, n ? h("span", { class: "badge", text: `${n} changed` }) : null),
        h("div", { class: "node-inputs" }, inputs.map(([k, v]) => {
          if (isLink(v)) return h("div", { class: "ni" }, h("label", { text: k }), h("span", { class: "slot-meta", text: `← #${v[0]} ${wf[v[0]]?.class_type || ""} [${v[1]}]` }));
          const eff = k in o ? o[k] : v;
          const spec = inputSpec(raw, nd.class_type, k) || { kind: typeof v === "number" ? "number" : typeof v === "boolean" ? "bool" : "string", int: Number.isInteger(v), multiline: typeof v === "string" && v.length > 60 };
          let ctl;
          if (spec.kind === "combo") ctl = sel([...(spec.options.includes(eff) ? [] : [{ value: eff, label: `${eff} (not installed?)` }]), ...spec.options.map((x) => ({ value: x, label: String(x) }))], eff, (x) => setOv(nk, k, x));
          else if (spec.kind === "number") ctl = h("input", { type: "number", value: eff, min: spec.min, max: spec.max, step: spec.step ?? "any", onchange: (e) => setOv(nk, k, spec.int ? Math.round(+e.target.value) : +e.target.value) });
          else if (spec.kind === "bool") ctl = h("input", { type: "checkbox", checked: !!eff, onchange: (e) => setOv(nk, k, e.target.checked) });
          else if (spec.multiline || String(eff).length > 60) ctl = h("textarea", { rows: 3, onchange: (e) => setOv(nk, k, e.target.value) }, String(eff));
          else ctl = h("input", { type: "text", value: String(eff), onchange: (e) => setOv(nk, k, e.target.value) });
          return h("div", { class: `ni${k in o ? " changed" : ""}` },
            h("label", { text: k, title: spec.kind === "number" ? `${spec.min ?? ""}…${spec.max ?? ""}` : "" }), ctl,
            k in o ? h("button", { class: "small ghost", title: "Reset to default", onclick: () => setOv(nk, k, undefined) }, "↺") : AUTO(nd, k) ? h("span", { class: "auto", text: "auto" }) : h("span"));
        })));
      det.addEventListener("toggle", () => { det.open ? ui.openNodes.add(nk) : ui.openNodes.delete(nk); });
      return det;
    }),
  ];
}
const S = () => C.getState();

// ================================================================== LM Studio pane
// Tasks come from content/llm-tasks/*.md (see app/llm-tasks.js). Tasks with an `input` get their own text box.
const out = () => C.getOut();
export function renderLMPane(p) {
  const st = S(), L = st.lm;
  p.replaceChildren();
  const set = (k, structural = false) => (v) => C.update((s) => { s.lm[k] = v; }, { structural, history: false });
  const models = ui.lmModels;
  const modelCtl = models
    ? sel([{ value: "", label: "(model currently loaded in LM Studio)" }, ...models.map((m) => ({ value: m.id, label: `${m.loaded ? "● " : ""}${m.id}${m.vision ? "  👁" : ""}${m.arch ? `  ·  ${m.arch}` : ""}` }))], L.model, set("model"))
    : txt(L.model, (v) => C.updateText((s) => { s.lm.model = v; }), { placeholder: "leave empty to use the loaded model" });
  const tasks = taskList();
  const inputTasks = tasks.filter((t) => t.input), buttonTasks = tasks.filter((t) => !t.input);
  fill(p,
    h("h3", { class: "section-title", text: "LM Studio connection" }),
    h("p", { class: "hint", style: { margin: "0 0 10px" }, text: "Start LM Studio's local server (Developer → Start Server, default port 1234) and load an instruct model. Requests go through this page's local proxy, so CORS doesn't need to be enabled." }),
    h("div", { class: "row" }, field("Server URL", txt(L.url, (v) => C.updateText((s) => { s.lm.url = v.trim(); }))), field("Model", modelCtl)),
    h("div", { class: "checks" },
      chk("Use local proxy", L.proxy, set("proxy"), "Off = call LM Studio directly (enable CORS in LM Studio's server settings)"),
      chk("Structured JSON output", L.structured, set("structured"), "Uses response_format json_schema for JSON tasks (falls back automatically)"),
      h("label", { class: "chk", title: "Sent as reasoning_effort. 'none' makes thinking models (Qwen3.x etc.) answer directly." }, "Reasoning", sel([{ value: "", label: "model default" }, { value: "none", label: "none" }, { value: "low", label: "low" }, { value: "medium", label: "medium" }, { value: "high", label: "high" }], L.reasoning, set("reasoning"))),
      h("button", { class: "small", onclick: refreshLM }, "Connect / refresh models"),
      h("span", { class: `status ${ui.lmStatus.startsWith("✓") ? "ok" : ui.lmStatus ? "bad" : ""}`, text: ui.lmStatus })),
    h("div", { class: "row" },
      field(`Temperature (${L.temperature})`, h("input", { type: "range", min: 0, max: 1.5, step: 0.05, value: L.temperature, onchange: (e) => C.update((s) => { s.lm.temperature = +e.target.value; }, { structural: true, history: false }) })),
      field("Max tokens", h("input", { type: "number", min: 64, max: 32768, step: 64, value: L.maxTokens, onchange: (e) => set("maxTokens")(+e.target.value) }))),
    inputTasks.map((t) => [
      h("h3", { class: "section-title", text: t.label }),
      t.hint ? h("p", { class: "hint", style: { margin: "0 0 8px" }, text: t.hint }) : null,
      h("div", { style: { display: "flex", gap: "8px", marginBottom: "12px", alignItems: t.input.multiline ? "flex-start" : "stretch" } },
        t.input.multiline
          ? h("textarea", { rows: 5, "data-task-input": t.id, placeholder: t.input.placeholder || t.input.label || "", "aria-label": t.input.label || t.label, style: { flex: 1 }, oninput: (e) => { ui.inputs[t.id] = e.target.value; } }, ui.inputs[t.id] || "")
          : h("input", { type: "text", "data-task-input": t.id, value: ui.inputs[t.id] || "", placeholder: t.input.placeholder || t.input.label || "", "aria-label": t.input.label || t.label, style: { flex: 1 }, oninput: (e) => { ui.inputs[t.id] = e.target.value; }, onkeydown: (e) => { if (e.key === "Enter") runTask(t.id); } }),
        h("button", { class: t.apply === "design" ? "primary" : "", "data-task": t.id, disabled: ui.lmBusy, onclick: () => runTask(t.id) }, t.apply === "design" ? "✦ Design" : "Run")),
    ]),
    h("h3", { class: "section-title", text: "Ask the model" }),
    h("div", { class: "task-grid" }, buttonTasks.map((t) =>
      h("button", { class: "task", "data-task": t.id, disabled: ui.lmBusy, onclick: () => runTask(t.id), title: t.hint || "" }, h("b", { text: t.label }), h("span", { text: t.hint || "" })))),
    ui.lmBusy ? h("button", { class: "danger", onclick: () => ui.lmAbort?.abort() }, "■ Stop") : null,
    h("p", { class: "hint", text: "Add your own tasks: drop a Markdown file into content/llm-tasks/ (see content/README.md) and reload." }),
    h("details", {}, h("summary", { class: "hint", style: { cursor: "pointer" }, text: "System prompt" }),
      area(L.system || V.CONTENT.system || DEFAULT_SYSTEM, (v) => C.updateText((s) => { s.lm.system = v; }), { rows: 6 }),
      h("button", { class: "small ghost", onclick: () => C.update((s) => { s.lm.system = ""; }, { structural: true }) }, "Restore default")),
    h("h3", { class: "section-title", text: "Use AI results" }),
    h("div", { class: "checks" },
      chk("Replace description with the AI version", st.ai.useDescription, (v) => C.update((s) => { s.ai.useDescription = v; }), st.ai.description ? "" : "Run a description task first"),
      chk("Replace SD prompts with the AI versions", st.ai.usePrompts, (v) => C.update((s) => { s.ai.usePrompts = v; }), st.ai.positive ? "" : "Run a prompt task first")),
    h("p", { class: "hint", text: `Stored: ${st.ai.description ? "AI description ✓" : "no AI description"} · ${st.ai.positive ? "AI prompts ✓" : "no AI prompts"}. They stay until you re-run or clear them.` }),
    st.ai.description || st.ai.positive ? h("button", { class: "small ghost", onclick: () => C.update((s) => { s.ai = { description: "", positive: "", negative: "", useDescription: false, usePrompts: false }; }, { structural: true }) }, "Clear AI results") : null,
    voiceSection(),
  );
}

// ================================================================== Voicebox (speech)
function voiceSection() {
  const st = S(), VB = st.voice || {};
  const set = (k) => (v) => C.update((s) => { (s.voice ||= {})[k] = v; }, { structural: true, history: false });
  const profs = ui.vbProfiles;
  const voiceCtl = profs
    ? sel([{ value: "", label: profs.length ? "(choose a voice)" : "(no voices yet: design one below)" }, ...profs.map((p) => ({ value: p.id, label: `${p.name}${p.engine ? `  ·  ${p.engine}` : ""}` }))], VB.profile, set("profile"))
    : txt(VB.profile || "", (v) => C.updateText((s) => { s.voice.profile = v.trim(); }), { placeholder: "Connect to list voices (or paste a profile id)" });
  const direction = voiceDirection();
  const sayIn = h("input", { type: "text", "data-voice-input": "", value: ui.vbText, placeholder: "Something for the character to say…", "aria-label": "Text to speak", style: { flex: 1 }, oninput: (e) => { ui.vbText = e.target.value; }, onkeydown: (e) => { if (e.key === "Enter") speak(ui.vbText); } });
  return [
    h("h3", { class: "section-title", text: "Voicebox (speech)" }),
    h("p", { class: "hint", style: { margin: "0 0 10px" }, text: "Speak the character's lines with Voicebox, a local voice studio (voicebox.sh: Qwen3-TTS, Kokoro, Chatterbox…). Start the Voicebox app, connect, and pick or design a voice. Run the Voice lines task above to get a 🔊 button per line. Needs the local server (npm start): Voicebox refuses direct calls from other web pages." }),
    h("div", { class: "row" }, field("Voicebox URL", txt(VB.url || "", (v) => C.updateText((s) => { s.voice.url = v.trim(); }))), field("Voice", voiceCtl)),
    h("div", { class: "checks" },
      h("label", { class: "chk" }, "Language", sel(VOICE_LANGS.map((l) => ({ value: l, label: l })), VB.language || "en", set("language"))),
      chk("Use the voice direction", VB.useDirection !== false, set("useDirection"), "Sends the Voice lines task's voice_direction as Voicebox's delivery instruction (Qwen voices follow it; others ignore it)"),
      h("button", { class: "small", "data-vb-connect": "", onclick: refreshVoices }, "Connect / refresh voices"),
      h("span", { class: `status ${ui.vbStatus.startsWith("✓") ? "ok" : ui.vbStatus.startsWith("✕") ? "bad" : ""}`, "data-vb-status": "", text: ui.vbStatus })),
    h("div", { style: { display: "flex", gap: "8px", margin: "8px 0" } }, sayIn,
      h("button", { class: "primary", "data-vb-speak": "", disabled: !VB.profile || ui.vbBusy.size > 0, onclick: () => speak(ui.vbText) }, "🔊 Speak")),
    h("div", { style: { display: "flex", gap: "8px", alignItems: "center", flexWrap: "wrap" } },
      h("button", { class: "small", disabled: !profs, title: `Creates a Voicebox "designed" voice (Qwen3-TTS VoiceDesign) from: ${direction}`, onclick: designVoice }, "✦ Design a voice for this character"),
      h("span", { class: "hint", text: ui.voiceDirection ? "uses the voice direction from the Voice lines / Character voice task" : "run Voice lines or Character voice first for a better voice description" })),
    profs ? h("div", { class: "row", style: { marginTop: "8px" } }, field("Narrator voice (comic narration and other speakers)", sel([{ value: "", label: "(same as the character)" }, ...profs.map((p) => ({ value: p.id, label: `${p.name}${p.engine ? `  ·  ${p.engine}` : ""}` }))], VB.narrator || "", set("narrator")))) : null,
  ];
}
/** a plain-language voice description for Voicebox's voice designer */
function voiceDirection() {
  const st = S(), id = st.identity, out = C.getOut();
  if (ui.voiceDirection) return ui.voiceDirection;
  return [`The voice of a fantasy RPG character: ${out?.desc?.summary || "an adventurer"}`, id.role && `Role: ${id.role}.`, id.personality && `Personality: ${id.personality}.`].filter(Boolean).join(" ");
}
async function refreshVoices() {
  ui.vbStatus = "connecting…"; C.rerenderPane("lmstudio");
  try {
    ui.vbProfiles = await vbProfiles(S().voice);
    ui.vbStatus = `✓ ${ui.vbProfiles.length} voice${ui.vbProfiles.length === 1 ? "" : "s"}`;
    if (!S().voice.profile && ui.vbProfiles[0]) C.update((s) => { s.voice.profile = ui.vbProfiles[0].id; }, { history: false });
  } catch (e) { ui.vbProfiles = null; ui.vbStatus = `✕ ${friendly(e)}`; }
  C.rerenderPane("lmstudio");
}
async function designVoice() {
  const st = S(), name = (st.identity.name || "Heroloom character").trim();
  ui.vbStatus = "designing voice…"; C.rerenderPane("lmstudio");
  try {
    const p = await vbDesignVoice(st.voice, { name: `${name} (Heroloom)`, prompt: voiceDirection() });
    C.update((s) => { s.voice.profile = p.id; }, { history: false });
    await refreshVoices();
    toast(`Created the voice “${p.name}” in Voicebox`);
  } catch (e) { ui.vbStatus = `✕ ${friendly(e)}`; C.rerenderPane("lmstudio"); }
}
/** speak one line; the clip appears in the AI tab (per line) and in the Renders gallery */
async function speak(text, type = "speech") {
  text = String(text || "").trim();
  if (!text) { toast("Type something to say first"); return; }
  const st = S(), VB = st.voice;
  const narrated = type === "narration" && VB.narrator;
  const instruct = deliveryFor(type, VB.useDirection !== false && !narrated ? ui.voiceDirection || "" : "");
  ui.vbBusy.add(text); ui.vbStatus = "speaking…"; C.rerenderPane("lmstudio"); C.renderAll();
  try {
    const r = await vbSpeak(VB, { text, instruct, ...(narrated ? { profile: VB.narrator } : {}), onStatus: (stt, secs) => { const el = $("[data-vb-status]"); if (el) el.textContent = `${stt.replace(/_/g, " ")}… ${Math.round(secs)}s`; } });
    const voice = ui.vbProfiles?.find((p) => p.id === VB.profile)?.name || "Voicebox";
    const url = URL.createObjectURL(r.blob);
    const prev = ui.vbClips.get(text); if (prev && !ui.renders.some((x) => x.url === prev.url)) URL.revokeObjectURL(prev.url);
    ui.vbClips.set(text, { url, voice });
    ui.renders.unshift({ url, blob: r.blob, filename: `${slug(st.identity.name || "character")}-${slug(text).slice(0, 40) || "line"}.wav`, audio: true, voice, seed: "", prompt: text, time: new Date() });
    if (ui.renders.length > 60) URL.revokeObjectURL(ui.renders.pop().url);
    ui.vbStatus = `✓ ${r.duration ? `${r.duration.toFixed(1)} s of speech` : "spoken"} (${r.engine || voice})`;
  } catch (e) { ui.vbStatus = `✕ ${friendly(e)}`; toast("Voicebox request failed", 2500); }
  ui.vbBusy.delete(text);
  C.rerenderPane("lmstudio"); C.renderAll();
}
const speakBtn = (text, type = "speech") => h("button", { class: "small ghost", "data-speak": text, disabled: ui.vbBusy.has(text) || !S().voice?.profile, title: S().voice?.profile ? `Speak this line with Voicebox${type !== "speech" ? ` (${type})` : ""}` : "Choose a Voicebox voice in the LM Studio tab first", onclick: () => speak(text, type) }, ui.vbBusy.has(text) ? "…" : "🔊");
const clipEl = (text) => { const c = ui.vbClips.get(text); return c ? h("audio", { src: c.url, controls: true, preload: "metadata", class: "line-audio", title: c.voice }) : null; };

async function refreshLM() {
  ui.lmStatus = "connecting…"; C.rerenderPane("lmstudio");
  try {
    ui.lmModels = await lmModels(S().lm);
    const loaded = ui.lmModels.filter((m) => m.loaded).length;
    ui.lmStatus = `✓ ${ui.lmModels.length} models${loaded ? `, ${loaded} loaded` : ""}`;
  } catch (e) { ui.lmModels = null; ui.lmStatus = `✕ ${friendly(e)}`; }
  C.rerenderPane("lmstudio");
}
function friendly(e) {
  const m = String(e.message || e);
  if (/Failed to fetch|NetworkError|ECONNREFUSED|proxy: /.test(m)) return `${m.replace(/^.*proxy: /, "")}: is the server running at that URL? (and is this page served by serve.mjs?)`;
  return m;
}

const IDENTITY_KEYS = ["name", "role", "personality", "marks", "backstory"];
/** Small models sometimes wrap a JSON string value in its own quotes ("\"a scar\""): trim them off top-level strings. */
function tidyStrings(d) {
  if (!d || typeof d !== "object" || Array.isArray(d)) return d;
  const wrapped = /^(?:"([^"\u201c\u201d]*)"|\u201c([^"\u201c\u201d]*)\u201d)$/;
  for (const [k, v] of Object.entries(d)) if (typeof v === "string") { const t = v.trim(), m = t.match(wrapped); d[k] = m ? (m[1] ?? m[2]).trim() : t; }
  return d;
}
/** an image Blob → JPEG data URL, longest side ≤ max (keeps vision requests small) */
async function dataURL(blob, max = 1024) {
  const bmp = await createImageBitmap(blob);
  const k = Math.min(1, max / Math.max(bmp.width, bmp.height));
  const c = document.createElement("canvas"); c.width = Math.round(bmp.width * k); c.height = Math.round(bmp.height * k);
  const g = c.getContext("2d"); g.fillStyle = "#fff"; g.fillRect(0, 0, c.width, c.height); g.drawImage(bmp, 0, 0, c.width, c.height);
  return c.toDataURL("image/jpeg", 0.9);
}
const IMAGE_SOURCES = {
  render: { label: "a render (generate one in the ComfyUI tab)", get: async () => ui.renders.find((x) => !x.video && !x.audio)?.blob },
  sprite: { label: "the sprite preview", get: () => spriteBlob(512) },
  ref: {
    label: "a reference image (ComfyUI tab → load a workflow with %REF_IMAGE%, or 👤 on a render)",
    get: async () => {
      if (ui.refThumbs.REF_IMAGE) return fetch(ui.refThumbs.REF_IMAGE).then((r) => r.blob());
      const f = S().comfy.images?.REF_IMAGE; if (!f) return null;
      const [subfolder, filename] = f.includes("/") ? [f.slice(0, f.lastIndexOf("/")), f.slice(f.lastIndexOf("/") + 1)] : ["", f];
      return comfyImage(S().comfy, { filename, subfolder, type: "input" }).catch(() => null);
    },
  },
};
async function taskImages(t) {
  const urls = [];
  for (const k of t.images || []) {
    const src = IMAGE_SOURCES[k], blob = src && (await src.get());
    if (!blob) throw new Error(`“${t.label}” needs ${src?.label || k}.`);
    urls.push(await dataURL(blob));
  }
  return urls;
}

async function runTask(id) {
  const st = S(), o = out(), t = V.LLM_TASKS[id];
  if (!t) { toast(`Unknown task ${id}`); return; }
  const input = (ui.inputs[id] || "").trim();
  if (t.input && !input) { toast(`${t.input.label || "Input"} is empty`); return; }
  let images;
  try { images = await taskImages(t); } catch (e) { toast(e.message, 4000); return; }
  if (images.length && ui.lmModels) { // warn early when the chosen (or loaded) model can't see images
    const m = ui.lmModels.find((x) => (st.lm.model ? x.id === st.lm.model : x.loaded));
    if (m && m.vision === false) toast(`${m.id} is not a vision model: pick one marked 👁 for “${t.label}”`, 5000);
  }
  const vars = taskVars(C.ix, st, o, { input, structured: st.lm.structured });
  const req = buildTaskRequest(C.ix, t, vars, st.lm.system, images);
  const cfg = { ...st.lm, ...(req.forceStructured ? { structured: true } : {}), ...(req.temperature !== undefined ? { temperature: req.temperature } : {}), ...(req.maxTokens ? { maxTokens: req.maxTokens } : {}) };
  ui.lmBusy = true; ui.lmAbort = new AbortController();
  ui.ai = { task: id, text: "", data: null, error: "", input };
  C.rerenderPane("lmstudio"); C.showOutput("ai");
  try {
    if (gpuShareOn(st.comfy, ui.comfyInfo)) await comfyFree(st.comfy).catch(() => {}); // shared GPU: give LM Studio the VRAM
    const text = await lmChat(cfg, {
      messages: req.messages, schema: req.schema, signal: ui.lmAbort.signal,
      onToken: (full) => { ui.ai.text = full; ui.ai.thinking = 0; renderAIStream(); },
      onReasoning: (n) => { ui.ai.thinking = n; renderAIStream(); },
    });
    ui.ai.text = stripThink(text);
    if (req.schema) {
      ui.ai.data = tidyStrings(extractJSON(text));
      if (!ui.ai.data) ui.ai.error = "The model did not return valid JSON. Raw output shown.";
    }
    // design: one repair round when the concept asks for something the answer left out (a dress, wings, a shield…)
    const gaps = t.apply === "design" && ui.ai.data ? designGaps(input, ui.ai.data) : [];
    if (gaps.length) {
      ui.ai.repair = gaps.map((g) => g.label);
      toast(`Adding what the model missed: ${ui.ai.repair.join(", ")}…`);
      const fixed = await lmChat(cfg, { messages: designRepairMessages(req.messages, text, gaps), schema: req.schema, signal: ui.lmAbort.signal, onToken: (full) => { ui.ai.text = full; renderAIStream(); } });
      const d2 = tidyStrings(extractJSON(fixed));
      if (d2) { ui.ai.data = d2; ui.ai.text = stripThink(fixed); }
    }
    if (typeof ui.ai.data?.voice_direction === "string" && ui.ai.data.voice_direction.trim()) ui.voiceDirection = ui.ai.data.voice_direction.trim();
    applyTaskResult(t, ui.ai, vars);
  } catch (e) {
    ui.ai.error = e.name === "AbortError" ? "Stopped." : friendly(e);
  } finally {
    ui.lmBusy = false; ui.lmAbort = null;
    C.rerenderPane("lmstudio"); C.renderAll();
  }
}

/** apply: none | description | prompts | persona (review, then apply) | identity (apply at once) | design */
function applyTaskResult(t, a, vars) {
  const d = a.data;
  switch (t.apply) {
    case "description": {
      const text = d ? joinResult(t, d) : a.text;
      a.text = text; a.data = null;
      if (text) C.update((s) => { s.ai.description = text; s.ai.useDescription = true; }, { structural: true });
      break;
    }
    case "prompts":
      if (d?.positive) {
        let neg = d.negative || "";
        if (vars.minor && !/nsfw/i.test(neg)) neg = `nsfw, nudity, suggestive, ${neg}`;
        C.update((s) => { s.ai.positive = d.positive; s.ai.negative = neg; s.ai.usePrompts = true; }, { structural: true });
      }
      break;
    case "identity":
      if (d) C.update((s) => { for (const k of IDENTITY_KEYS) if (typeof d[k] === "string") s.identity[k] = d[k]; }, { structural: true });
      break;
    case "design":
      if (d) {
        let result;
        C.update((s) => { result = applyDesign(C.ix, s, d); }, { structural: true });
        a.result = result;
        toast(`Applied ${result.applied.length} pieces (Ctrl+Z to undo)`, 2500);
      }
      break;
    case "script": {
      const sc = cleanScript(d);
      if (sc) { ui.script = { ...sc, panels: sc.panels.map((p) => ({ ...p, render: null })) }; try { localStorage.setItem(SCRIPT_STORE, JSON.stringify(ui.script)); } catch {} toast(`Script: ${sc.panels.length} panels. Render them below, or lay out the page in 📖 Comic.`, 3000); }
      else a.error = "The model returned no usable panels.";
      break;
    }
    default: break; // none / persona: shown in the AI tab
  }
}

// ================================================================== comic script: render, voice, lay out
/** panel i of the script → one ComfyUI job with that panel's framing, camera, expression, action and location */
async function renderPanel(i) {
  const p = ui.script?.panels[i];
  if (!p) return;
  const { desc, prompts } = panelPrompts(C.ix, S(), p);
  await generate({ positive: prompts.positive, negative: prompts.negative, description: desc.prose, tag: { panel: i, script: ui.script } });
}
async function renderAllPanels() {
  for (let i = 0; i < (ui.script?.panels.length || 0); i++) await renderPanel(i); // queued one after another in ComfyUI
}
/** Voice every bubble of the script with Voicebox (narration and other speakers use the narrator voice) and join them. */
async function voicePage() {
  const st = S(), VB = st.voice, lines = scriptLines(ui.script, st.identity.name);
  if (!lines.length) { toast("This script has no dialogue"); return; }
  if (!VB.profile) { toast("Choose a Voicebox voice first (LM Studio tab → Voicebox)"); return; }
  const dir = VB.useDirection !== false ? ui.voiceDirection || "" : "";
  const clips = [];
  ui.vbStatus = `voicing 0/${lines.length}…`; C.rerenderPane("lmstudio");
  try {
    for (const [k, l] of lines.entries()) {
      ui.vbStatus = `voicing ${k + 1}/${lines.length}: “${l.text.slice(0, 40)}”`; const el = $("[data-vb-status]"); if (el) el.textContent = ui.vbStatus;
      const r = await vbSpeak(VB, { text: l.text, instruct: deliveryFor(l.type, l.narrator ? "" : dir), profile: l.narrator && VB.narrator ? VB.narrator : VB.profile });
      clips.push(new Uint8Array(await r.blob.arrayBuffer()));
    }
    const j = joinWavs(clips, { gapMs: 450 });
    const blob = new Blob([j.wav], { type: "audio/wav" });
    ui.renders.unshift({ url: URL.createObjectURL(blob), blob, filename: `${slug(st.identity.name || "character")}-${slug(ui.script.title || "page")}.wav`, audio: true, voice: "page", seed: "", prompt: `${ui.script.title || "Comic page"}: ${lines.length} lines`, time: new Date() });
    ui.vbStatus = `✓ voiced the page: ${lines.length} lines, ${j.seconds.toFixed(1)} s`;
    C.showOutput("renders");
  } catch (e) { ui.vbStatus = `✕ ${friendly(e)}`; toast("Voicing failed", 2500); }
  C.rerenderPane("lmstudio"); C.renderAll();
}
function scriptView(body) {
  const sc = ui.script, comfyOk = !!ui.comfyInfo;
  body.append(h("div", { class: "lbl", text: sc.title || "Comic page" }), sc.summary ? h("p", { class: "legend", style: { marginTop: 0 }, text: sc.summary }) : null,
    h("div", { class: "script-actions" },
      h("button", { class: "small primary", disabled: !comfyOk, title: comfyOk ? "Queue one ComfyUI render per panel with the current workflow" : "Connect ComfyUI first", onclick: renderAllPanels }, `▶ Render all ${sc.panels.length} panels`),
      h("button", { class: "small", disabled: !S().voice?.profile, title: "Speak every bubble with Voicebox and join them into one clip", onclick: voicePage }, "🔊 Voice the page"),
      h("button", { class: "small", onclick: () => C.showOutput("comic") }, "📖 Lay out the page"),
      h("button", { class: "small ghost", onclick: () => download(`${slug(sc.title || "comic-page")}.json`, JSON.stringify(sc, null, 2), "application/json") }, "⬇ Script JSON")));
  const ol = h("ol", { class: "script" });
  sc.panels.forEach((p, i) => {
    const r = ui.renders.find((x) => x.panel === i && x.script === sc);
    ol.append(h("li", { class: "panel-row" },
      r ? h("img", { src: r.url, alt: `panel ${i + 1}`, class: "panel-thumb" }) : h("div", { class: "panel-thumb empty", text: String(i + 1) }),
      h("div", {},
        h("div", { class: "slot-meta", text: `${p.shot} · ${p.angle}${p.location ? ` · ${p.location}` : ""}` }),
        h("div", { text: [p.desc, p.action && `${S().identity.name || "The character"}: ${p.action}`, p.expression && `(${p.expression})`].filter(Boolean).join(" ") }),
        p.bubbles.map((b) => h("div", { class: `bubble-line ${b.type}` }, h("b", { text: `${b.type === "narration" ? "Narration" : b.speaker || "?"}${b.type !== "speech" && b.type !== "narration" ? ` (${b.type})` : ""}: ` }), b.text, speakBtn(b.text, b.type), clipEl(b.text))),
        p.sfx.length ? h("div", { class: "slot-meta", text: `SFX: ${p.sfx.join(", ")}` }) : null,
        h("button", { class: "small ghost", disabled: !comfyOk, onclick: () => renderPanel(i) }, r ? "↻ Re-render" : "▶ Render"))));
  });
  body.append(ol);
}

function renderAIStream() {
  if (C.outTab() !== "ai") return;
  const b = $("#ai-stream");
  const t = stripThink(ui.ai.text) || (ui.ai.thinking ? `thinking… (${ui.ai.thinking.toLocaleString()} chars of reasoning)` : "…");
  if (b) b.textContent = t; else C.renderAll();
}

export function renderAIOutput(body) {
  const st = S(), a = ui.ai, t = V.LLM_TASKS[a.task];
  if (!a.task && !st.ai.description && !st.ai.positive) {
    body.append(h("p", { class: "legend", style: { marginTop: 0 }, text: "Use the LM Studio tab to have a local LLM enhance the description, write prompts, invent a persona or design a character from a concept. Results stream in here." }));
    return { text: "", meta: "LM Studio" };
  }
  if (a.task) {
    body.append(h("div", { class: "lbl", text: `${t?.label || a.task}${ui.lmBusy ? " · streaming…" : ""}` }));
    if (a.error) body.append(h("div", { class: "warn", text: a.error }));
    if (a.input) body.append(h("p", { class: "legend", style: { marginTop: 0 }, text: `${t?.input?.label || "Input"}: “${a.input}”` }));
    const d = a.data;
    if (t?.apply === "design" && a.result) {
      body.append(h("div", { class: "lbl", text: `Equipped ${a.result.applied.length} pieces` }), h("ul", { class: "design-list" }, a.result.applied.map((x) => h("li", { text: x }))));
      if (a.result.skipped.length) body.append(h("div", { class: "warn", text: `Skipped: ${a.result.skipped.join(", ")}` }));
      body.append(h("details", {}, h("summary", { class: "hint", style: { cursor: "pointer" }, text: "Raw JSON" }), h("pre", { class: "code", text: JSON.stringify(d, null, 2) })));
    } else if (d && (t?.apply === "persona" || t?.apply === "identity")) {
      body.append(h("table", { class: "tbl" }, h("tbody", {}, IDENTITY_KEYS.filter((k) => k in d).map((k) => h("tr", {}, h("th", { text: k }), h("td", { text: d[k] || "—" }))))),
        t.apply === "persona" ? h("div", { style: { display: "flex", gap: "6px", marginTop: "10px" } },
          h("button", { class: "small primary", onclick: () => C.update((s) => { for (const k of IDENTITY_KEYS) if (d[k] !== undefined) s.identity[k] = String(d[k]); }, { structural: true }) }, "Apply to character"),
          h("button", { class: "small", onclick: () => C.update((s) => { if (d.name) s.identity.name = d.name; }, { structural: true }) }, "Apply name only")) : h("p", { class: "hint", text: "Applied to the character (Ctrl+Z to undo)." }));
    } else if (d && t?.apply === "prompts") {
      body.append(h("div", { class: "lbl", text: "Positive" }), h("pre", { class: "code", text: d.positive }), h("div", { class: "lbl", text: "Negative" }), h("pre", { class: "code", text: d.negative }));
    } else if (d && t?.apply === "script" && ui.script && !ui.lmBusy) {
      scriptView(body);
    } else if (d && typeof d === "object") {
      // generic JSON: a table of fields; lists as bullet lines, lists of objects as small tables. `speak` fields get 🔊.
      const speakable = new Set(ui.lmBusy ? [] : t?.speak || []);
      const line = (text, type, spoken) => h("div", { class: "line-speak" }, h("span", { text }), spoken ? [speakBtn(text, type), clipEl(text)] : null);
      const thenBtn = (value) => h("button", { class: "small", style: { marginLeft: "6px" }, disabled: ui.lmBusy, onclick: () => { ui.inputs[t.then.task] = value; runTask(t.then.task); } }, t.then.label || "Run next");
      const [thenKey, thenSub] = (t?.then?.field || "").split("[].");
      const cell = (k, v) => {
        const spoken = speakable.has(k);
        if (Array.isArray(v)) {
          if (v.every((x) => typeof x !== "object")) return v.map((x) => line(String(x), "speech", spoken));
          return v.map((x) => h("div", { class: "sub-item" },
            x?.text !== undefined && typeof x.text === "string"
              ? line(`${x.speaker ? `${x.speaker}${x.type && x.type !== "speech" ? ` (${x.type})` : ""}: ` : x.type === "narration" ? "Narration: " : ""}${x.text}`, x.type, false)
              : h("span", { text: Object.entries(x || {}).map(([kk, vv]) => (kk === thenSub ? String(vv) : `${kk.replace(/_/g, " ")}: ${typeof vv === "object" ? JSON.stringify(vv) : vv}`)).join(" · ") }),
            spoken && x?.text ? [speakBtn(x.text, x.type), clipEl(x.text)] : null,
            k === thenKey && thenSub && x?.[thenSub] ? thenBtn(String(x[thenSub])) : null));
        }
        if (v && typeof v === "object") return h("pre", { class: "code", text: JSON.stringify(v, null, 2) });
        return [String(v ?? ""), spoken && v ? h("div", { class: "line-speak" }, speakBtn(String(v)), clipEl(String(v))) : null, k === thenKey && !thenSub && v ? h("div", {}, thenBtn(String(v))) : null];
      };
      if (a.task === "likeness-check" && Number.isFinite(d.score)) body.append(h("div", { class: `score s${Math.max(0, Math.min(10, Math.round(d.score)))}`, text: `${d.score}/10` }));
      body.append(h("table", { class: "tbl" }, h("tbody", {}, Object.entries(d).map(([k, v]) => h("tr", {}, h("th", { text: k.replace(/_/g, " ") }), h("td", {}, cell(k, v)))))));
      if (speakable.size) body.append(h("p", { class: "hint", text: S().voice?.profile ? `🔊 speaks a line with Voicebox${S().voice.useDirection !== false && ui.voiceDirection ? ", using the voice direction" : ""}.` : "Choose a Voicebox voice in the LM Studio tab to hear these lines." }));
    } else body.append(h("div", { class: t?.output === "json" && !d && ui.lmBusy ? "code" : "prose", id: "ai-stream", text: stripThink(a.text) || "…" }));
  }
  if (st.ai.description && t?.apply !== "description") body.append(h("div", { class: "lbl", style: { marginTop: "14px" }, text: `Stored AI description ${st.ai.useDescription ? "(in use)" : "(not in use)"}` }), h("div", { class: "prose", text: st.ai.description }));
  const text = a.data ? (t?.apply === "prompts" ? `${a.data.positive}\nNegative prompt: ${a.data.negative}` : JSON.stringify(a.data, null, 2)) : stripThink(a.text) || st.ai.description;
  return { text, meta: ui.lmBusy ? "streaming…" : `${(text || "").split(/\s+/).filter(Boolean).length} words` };
}

// ================================================================== ComfyUI pane
export function renderComfyPane(p) {
  const st = S(), K = st.comfy, I = ui.comfyInfo;
  p.replaceChildren();
  const set = (k, structural = true) => (v) => C.update((s) => { s.comfy[k] = v; }, { structural, history: false });
  const pick = (list, value, k, placeholder) => list?.length
    ? sel([{ value: "", label: placeholder || "— choose —" }, ...list.map((x) => ({ value: x, label: x }))], value, set(k))
    : txt(value, (v) => C.updateText((s) => { s.comfy[k] = v; }), { placeholder: "connect to list, or type a filename" });
  const fam = V.MODELS[st.prompt.model];
  const [mappedSampler, mappedSched] = fam.comfySampler || SAMPLER_MAP[st.prompt.sampler] || ["euler", "normal"];

  fill(p, 
    h("h3", { class: "section-title", text: "ComfyUI connection" }),
    h("p", { class: "hint", style: { margin: "0 0 10px" }, text: "Start ComfyUI normally (default port 8188). The local proxy handles CORS and the WebSocket origin check, so no extra launch flags are needed." }),
    h("div", { class: "row" }, field("Server URL", txt(K.url, (v) => C.updateText((s) => { s.comfy.url = v.trim(); }))),
      field("Status", h("div", { style: { display: "flex", gap: "6px", alignItems: "center" } }, h("button", { class: "small", onclick: refreshComfy }, I ? "Refresh" : "Connect"), h("span", { class: `status ${ui.comfyStatus.startsWith("✓") ? "ok" : ui.comfyStatus ? "bad" : ""}`, text: ui.comfyStatus })))),
    h("div", { class: "checks" }, chk("Use local proxy", K.proxy, set("proxy", false), "Off = connect directly (start ComfyUI with --enable-cors-header)"),
      chk(`Share the GPU with LM Studio${K.gpuShare === "auto" ? ` (auto: ${gpuShareOn(K, I) ? "on" : "off"})` : ""}`, gpuShareOn(K, I), set("gpuShare", false), "Unload LM Studio's model before a render and free ComfyUI's models before an LM task. Needed on GPUs up to ~10 GB, where both cannot stay in VRAM; on by default there.")),
    presetsSection(),

    h("h3", { class: "section-title", text: "Workflow" }),
    field("Source", seg([{ value: "builtin", label: "Built-in (from settings below)" }, { value: "custom", label: "My API workflow" }], K.workflow, set("workflow"))),
    K.workflow === "custom" ? [
      V.WORKFLOWS.length ? field("Workflow library (workflows/ folder)", sel([{ value: "", label: "— load a workflow —" }, ...V.WORKFLOWS.map((w) => ({ value: w.file, label: `${w.name} · ${w.nodes} nodes${missingFor(w).length ? " · ⚠ missing models" : ""}` }))], K.workflowFile, loadLibraryWorkflow)) : null,
      workflowInfo(V.WORKFLOWS.find((w) => w.file === K.workflowFile)),
      referenceImages(),
      h("div", { class: "checks" }, chk("Override the workflow's steps / CFG / sampler / scheduler with the Prompt tab", K.overrideSampling, set("overrideSampling", false), "Off (recommended) keeps model-specific settings such as Z-Image Turbo's 8 steps @ CFG 1")),
      field("API-format workflow JSON", area(K.customWorkflow, (v) => C.updateText((s) => { s.comfy.customWorkflow = v; }), { rows: 7, class: "code", placeholder: '{"3": {"class_type": "KSampler", "inputs": {"seed": "%SEED%", ...}}, ...}' }),
        `In ComfyUI: Workflow → Export (API). Placeholders (any case): ${PLACEHOLDERS.map((x) => `%${x}%`).join(" ")}, plus %prompt% / %negative_prompt%. Anything without a placeholder is auto-patched: seed, latent size and batch always; the prompt text nodes wired to the KSampler if no prompt placeholder is used; sampling only when the override is ticked.`),
      h("div", { style: { display: "flex", gap: "6px", marginBottom: "12px" } },
        h("button", { class: "small", onclick: () => $("#wf-file").click() }, "Load .json file"),
        h("input", { type: "file", id: "wf-file", accept: ".json,application/json", hidden: true, onchange: async (e) => { const f = e.target.files[0]; if (f) { const t = await f.text(); C.update((s) => { s.comfy.customWorkflow = t; }, { structural: true }); } } }),
        h("button", { class: "small ghost", onclick: () => C.update((s) => { s.comfy.customWorkflow = JSON.stringify(builtinWorkflow(true), null, 2); }, { structural: true }) }, "Start from built-in (with placeholders)")),
    ] : [
      field("Model loader", seg([{ value: "checkpoint", label: "Checkpoint (SD1.5 / SDXL / Pony / SD3)" }, { value: "unet", label: "UNET + 2 CLIPs (Flux)" }, { value: "zimage", label: "UNET + 1 CLIP (Z-Image)" }], K.loader, (v) => C.update((s) => {
        s.comfy.loader = v;
        if (v === "zimage") { s.prompt.model = "zimage"; Object.assign(s.prompt, { cfg: 1, steps: 8 }); }
        if (v === "unet" && s.prompt.model !== "flux") { s.prompt.model = "flux"; Object.assign(s.prompt, { cfg: 3.5, steps: 25 }); }
      }, { structural: true }))),
      K.loader === "checkpoint"
        ? field("Checkpoint", pick(I?.checkpoints, K.ckpt, "ckpt"))
        : K.loader === "zimage"
        ? [h("div", { class: "row" }, field("Diffusion model (UNET)", pick(I?.unets, K.unet, "unet")), field("Weight dtype", pick(I?.weightDtypes, K.weightDtype, "weightDtype"))),
           h("div", { class: "row" }, field("Text encoder (CLIP)", pick(I?.singleClips, K.clip, "clip")), field("CLIP type", pick(I?.singleClipTypes, K.clipSingleType, "clipSingleType"))),
           h("div", { class: "row" }, field("AuraFlow shift", h("input", { type: "number", step: 0.1, min: 0, max: 20, value: K.shift, onchange: (e) => set("shift", false)(+e.target.value) })), field("AuraFlow sampling", I?.auraSampling?.length ? pick(I.auraSampling, K.auraSampling || I.auraSampling[0], "auraSampling") : h("span", { class: "hint", text: "n/a in this ComfyUI" })))]
        : [h("div", { class: "row" }, field("Diffusion model (UNET)", pick(I?.unets, K.unet, "unet")), field("Weight dtype", pick(I?.weightDtypes, K.weightDtype, "weightDtype"))),
           h("div", { class: "row" }, field("CLIP 1", pick(I?.clips, K.clip1, "clip1")), field("CLIP 2", pick(I?.clips, K.clip2, "clip2"))),
           field("CLIP type", pick(I?.clipTypes, K.clipType, "clipType"))],
      field(K.loader !== "checkpoint" ? "VAE" : "VAE override (optional)", pick(I?.vaes, K.vae, "vae", K.loader !== "checkpoint" ? "— choose —" : "(use checkpoint VAE)")),
      h("p", { class: "hint", text: `Prompt family: ${fam.label} (set in the Prompt tab). ${st.prompt.model === "flux" ? "Flux: CFG becomes FluxGuidance, KSampler CFG = 1, empty negative." : st.prompt.model === "sd3" ? "SD3 latent node is used." : st.prompt.model === "zimage" ? "Z-Image Turbo: ModelSamplingAuraFlow, zeroed negative, EmptySD3LatentImage, ~8 steps at CFG 1, res_multistep/simple." : ""}` }),
      h("div", { class: "lbl", text: "LoRAs" }),
      h("div", { class: "lora-list" }, (K.loras || []).map((l, i) => h("div", { class: "lora" },
        h("input", { type: "checkbox", checked: l.enabled !== false, title: "enabled", onchange: (e) => C.update((s) => { s.comfy.loras[i].enabled = e.target.checked; }, { history: false }) }),
        I?.loras?.length ? sel(I.loras.map((x) => ({ value: x, label: x })), l.name, (v) => C.update((s) => { s.comfy.loras[i].name = v; }, { history: false })) : txt(l.name, (v) => C.updateText((s) => { s.comfy.loras[i].name = v; }), { placeholder: "lora filename" }),
        h("input", { type: "number", step: 0.05, value: l.model, title: "model strength", onchange: (e) => C.update((s) => { s.comfy.loras[i].model = +e.target.value; }, { history: false }) }),
        h("input", { type: "number", step: 0.05, value: l.clip, title: "clip strength", onchange: (e) => C.update((s) => { s.comfy.loras[i].clip = +e.target.value; }, { history: false }) }),
        h("button", { class: "small ghost", title: "remove", onclick: () => C.update((s) => { s.comfy.loras.splice(i, 1); }, { structural: true }) }, "✕")))),
      h("button", { class: "small", style: { marginBottom: "12px" }, onclick: () => C.update((s) => { s.comfy.loras.push({ name: I?.loras?.[0] || "", model: 0.8, clip: 0.8, enabled: true }); }, { structural: true }) }, "+ Add LoRA"),
    ],
    h("div", { class: "row" },
      field("Sampler", sel([{ value: "", label: `From Prompt tab → ${mappedSampler}` }, ...(I?.samplers || Object.values(SAMPLER_MAP).map((x) => x[0])).map((x) => ({ value: x, label: x }))], K.sampler, set("sampler"))),
      field("Scheduler", sel([{ value: "", label: `From Prompt tab → ${mappedSched}` }, ...(I?.schedulers || ["normal", "karras", "exponential", "sgm_uniform", "simple", "ddim_uniform", "beta"]).map((x) => ({ value: x, label: x }))], K.scheduler, set("scheduler")))),
    h("div", { class: "row3" },
      field("Batch size", h("input", { type: "number", min: 1, max: 16, value: K.batch, onchange: (e) => set("batch", false)(+e.target.value) })),
      field("CLIP skip", h("input", { type: "number", min: 1, max: 12, value: K.clipSkip, onchange: (e) => set("clipSkip", false)(+e.target.value) })),
      field("Filename prefix", txt(K.prefix, (v) => C.updateText((s) => { s.comfy.prefix = v; })))),
    h("div", { class: "row3" },
      field("Steps", h("input", { type: "number", min: 1, max: 150, value: st.prompt.steps, onchange: (e) => C.update((s) => { s.prompt.steps = +e.target.value; }, { structural: true }) })),
      field("CFG / guidance", h("input", { type: "number", min: 0, max: 30, step: 0.1, value: st.prompt.cfg, onchange: (e) => C.update((s) => { s.prompt.cfg = +e.target.value; }, { structural: true }) })),
      field("Seed (-1 = random)", h("input", { type: "number", value: st.prompt.seed, onchange: (e) => C.update((s) => { s.prompt.seed = Math.round(+e.target.value); }, { structural: true }) }))),
    field("Size", sizeControl()),
    field("Mode", seg([{ value: "txt2img", label: "Text → image" }, { value: "img2img", label: "Sprite → image (img2img)" }], K.mode, set("mode"))),
    K.mode === "img2img" ? h("div", { class: "row3" },
      field(`Denoise (${K.denoise})`, h("input", { type: "range", min: 0.2, max: 1, step: 0.01, value: K.denoise, onchange: (e) => set("denoise")(+e.target.value) })),
      field(`Sprite size (${Math.round(K.initScale * 100)}%)`, h("input", { type: "range", min: 0.3, max: 1, step: 0.05, value: K.initScale, onchange: (e) => set("initScale")(+e.target.value) })),
      field("Init background", h("input", { type: "color", value: K.initBg, onchange: (e) => set("initBg")(e.target.value) }))) : null,
    K.mode === "img2img" ? h("p", { class: "hint", text: "The current preview frame (pose, direction, colours) is upscaled with nearest-neighbour onto the background and used as the init image. Lower denoise keeps the sprite's layout." }) : null,
    h("div", { class: "checks" },
      chk("Hires fix (2nd pass)", K.hires, set("hires")),
      chk("Face detail", K.faceDetail, set("faceDetail"), "Re-draws every face in a 768 px crop (needs ComfyUI-Impact-Pack + Impact-Subpack and models/ultralytics/bbox/face_yolov8m.pt)"),
      chk("True greyscale (B&W)", K.greyscale, set("greyscale"), "Converts the image to neutral greyscale, for the · B&W manga and comic styles"),
      chk("Save to ComfyUI output folder", K.save, set("save", false), "Off = PreviewImage (temp files only)")),
    K.hires ? h("div", { class: "row" },
      field(`Upscale ×${K.hiresScale}`, h("input", { type: "range", min: 1.1, max: 2.5, step: 0.05, value: K.hiresScale, onchange: (e) => set("hiresScale")(+e.target.value) })),
      field(`Hires denoise (${K.hiresDenoise})`, h("input", { type: "range", min: 0.1, max: 0.9, step: 0.01, value: K.hiresDenoise, onchange: (e) => set("hiresDenoise")(+e.target.value) }))) : null,

    h("div", { id: "node-editor" }, nodeEditor()),
    h("div", { class: "gen-bar" },
      h("button", { class: "primary", onclick: generate }, "▶ Generate in ComfyUI"),
      h("button", { onclick: () => comfyInterrupt(S().comfy).then(() => toast("Interrupted")).catch((e) => toast(friendly(e))) }, "■ Interrupt"),
      h("button", { class: "ghost", title: "Download the API-format workflow that would be queued", onclick: exportWorkflow }, "Export workflow"),
      h("button", { class: "ghost", title: "Unload models and free VRAM", onclick: () => comfyFree(S().comfy).then(() => toast("VRAM freed")).catch((e) => toast(friendly(e))) }, "Free VRAM")),
    progressEl(),
    trainingSection(),
  );
}

// ================================================================== character LoRA training set (from Manga Studio)
// Renders the character in varied shots / angles / expressions / backgrounds with the current workflow, captions each
// image with only the changeable parts (the trigger word absorbs the identity), and downloads a kohya dataset that
// scripts/lora_train.py trains into a LoRA (npm run lora:train).
function trainingSection() {
  const T = ui.train, name = S().identity.name, trig = cleanTrigger(T.trigger) || autoTrigger(name);
  const used = T.items.filter((x) => x.use).length;
  return [
    h("h3", { class: "section-title", text: "Character LoRA training set" }),
    h("p", { class: "hint", style: { margin: "0 0 8px" }, text: "The strongest consistency for a long story: a small LoRA that has learned this character. This renders the character in varied shots, angles, expressions and backgrounds with the workflow above (best: ⚙ Animagine · likeness lock with a 👤 reference), captions each image, and downloads a dataset for kohya sd-scripts. Untick images where the face or outfit drifted, then train with npm run lora:train (about 20–40 min on an 8 GB card)." }),
    h("div", { class: "row3" },
      field("Images", h("input", { type: "number", min: 4, max: 60, value: T.n, onchange: (e) => { T.n = Math.max(4, Math.min(60, Math.round(+e.target.value) || 20)); C.rerenderPane("comfy"); } })),
      field("Trigger word", h("input", { type: "text", value: T.trigger, placeholder: autoTrigger(name), oninput: (e) => { T.trigger = e.target.value; } })),
      field("Steps (auto)", h("input", { type: "text", readonly: true, value: used ? String(trainSteps(used)) : "–" }))),
    h("div", { style: { display: "flex", gap: "6px", flexWrap: "wrap", marginBottom: "8px" } },
      h("button", { class: "primary small", disabled: !ui.comfyInfo || T.busy, title: ui.comfyInfo ? "" : "Connect ComfyUI first", onclick: genTrainSet }, T.busy ? "Queueing…" : `✨ Generate ${T.n} training images`),
      h("button", { class: "small", disabled: used < 4, title: used < 4 ? "Select at least 4 images (15–30 is best)" : "", onclick: downloadDataset }, `⬇ Dataset (${used} images, .zip)`),
      h("button", { class: "small ghost", disabled: !T.items.length, onclick: () => { T.items = []; C.rerenderPane("comfy"); } }, "Clear")),
    T.status ? h("p", { class: "hint train-status", text: T.status }) : null,
    T.items.length ? h("div", { class: "train-grid" }, T.items.map((x, i) => h("div", { class: `train-item${x.use ? " on" : ""}` },
      h("img", { src: x.url, alt: `training image ${i + 1}`, loading: "lazy", onclick: () => { x.use = !x.use; C.rerenderPane("comfy"); } }),
      h("label", { class: "chk" }, h("input", { type: "checkbox", checked: x.use, onchange: (e) => { x.use = e.target.checked; C.rerenderPane("comfy"); } }), `#${i + 1}`),
      h("textarea", { rows: 3, oninput: (e) => { x.caption = e.target.value; } }, x.caption || "")))) : null,
    h("p", { class: "hint", text: `Train: npm run lora:train -- <the .zip> --checkpoint ${S().comfy.ckpt || "animagine-xl-4.0-opt.safetensors"}. The LoRA is installed into ComfyUI's models/loras/heroloom/; add it in the LoRA list above (built-in workflow) with the trigger “${trig}” in Prompt → extra positive.` }),
  ];
}
async function genTrainSet() {
  const T = ui.train, st = S(), trig = cleanTrigger(T.trigger) || autoTrigger(st.identity.name);
  T.busy = true; T.status = ""; C.rerenderPane("comfy");
  try {
    const vars = trainVariants(C.ix, st, T.n, trig);
    for (const [i, v] of vars.entries()) {
      const d = describe(C.ix, v.state), pr = buildPrompts(C.ix, v.state, d);
      T.status = `Queueing ${i + 1}/${vars.length}: ${v.vary}`; const el = $(".train-status"); if (el) el.textContent = T.status;
      await generate({ positive: pr.positive, negative: `${pr.negative}, multiple views, 2girls, 2boys, multiple people`, description: d.prose, width: v.width, height: v.height, tag: { train: true, caption: v.caption } });
    }
    T.status = `Queued ${vars.length} images. They appear below as they finish; untick any that drifted.`;
  } catch (e) { T.status = `✕ ${friendly(e)}`; }
  T.busy = false; C.rerenderPane("comfy");
}
async function downloadDataset() {
  const T = ui.train, st = S(), trig = cleanTrigger(T.trigger) || autoTrigger(st.identity.name);
  const use = T.items.filter((x) => x.use);
  const files = [];
  for (const [i, x] of use.entries()) {
    const n = String(i + 1).padStart(3, "0");
    files.push({ name: `img/${n}.png`, data: new Uint8Array(await x.blob.arrayBuffer()) });
    const cap = (x.caption || "").trim();
    files.push({ name: `img/${n}.txt`, data: cap.toLowerCase().startsWith(trig) ? cap : [trig, cap].filter(Boolean).join(", ") });
  }
  files.push({ name: "dataset.toml", data: datasetToml({ resolution: 1024, repeats: 10 }) });
  files.push({ name: "train.json", data: JSON.stringify({ trigger: trig, name: st.identity.name || "", images: use.length, steps: trainSteps(use.length), rank: 16, resolution: 1024, lr: 1e-4, checkpoint: st.comfy.ckpt || "animagine-xl-4.0-opt.safetensors", made: new Date().toISOString(), by: "Heroloom" }, null, 2) });
  download(`${slug(st.identity.name || trig)}-lora-dataset.zip`, new Blob([makeZip(files)], { type: "application/zip" }));
  toast(`Dataset: ${use.length} images, trigger “${trig}”`);
}

function progressEl() {
  const pr = ui.progress;
  return h("div", { class: "progress-wrap", id: "comfy-progress" },
    pr ? [h("div", { class: "bar" }, h("i", { style: { width: `${Math.round((pr.value / Math.max(1, pr.max)) * 100)}%` } })), h("div", { class: "hint", style: { margin: "4px 0 0" }, text: pr.label })] : null);
}
function updateProgress() { const el = $("#comfy-progress"); if (el) el.replaceWith(progressEl()); if (C.outTab() === "renders") C.renderAll(); }

async function refreshComfy() {
  ui.comfyStatus = "connecting…"; C.rerenderPane("comfy");
  try {
    ui.comfyInfo = await comfyDiscover(S().comfy);
    const I = ui.comfyInfo, dev = I.devices?.[0];
    ui.comfyStatus = `✓ ${I.checkpoints.length} checkpoints · ${I.loras.length} LoRAs · ${I.nodeCount} nodes${dev ? ` · ${dev.name?.replace(/^cuda:\d+ /, "").split(":")[0]} ${dev.vram_free ? `(${(dev.vram_free / 2 ** 30).toFixed(1)} GB free)` : ""}` : ""}`;
    // sensible auto-picks
    C.update((s) => {
      if (!s.comfy.ckpt && I.checkpoints[0]) s.comfy.ckpt = I.checkpoints[0];
      if (!s.comfy.unet && I.unets[0]) s.comfy.unet = I.unets.find((u) => /z.?image/i.test(u)) || I.unets[0];
      if (!s.comfy.clip && I.singleClips[0]) s.comfy.clip = I.singleClips.find((c) => /qwen_3_4b|qwen3.?4b/i.test(c)) || I.singleClips[0];
      if (!s.comfy.vae && I.vaes.includes("ae.safetensors") && s.comfy.loader !== "checkpoint") s.comfy.vae = "ae.safetensors";
      if (I.auraSampling?.length && !s.comfy.auraSampling) s.comfy.auraSampling = I.auraSampling[0];
      if (!s.comfy.clip1 && I.clips[0]) { s.comfy.clip1 = I.clips.find((c) => /clip_l/i.test(c)) || I.clips[0]; s.comfy.clip2 = I.clips.find((c) => /t5/i.test(c)) || I.clips[1] || I.clips[0]; }
    }, { history: false });
  } catch (e) { ui.comfyInfo = null; ui.comfyStatus = `✕ ${friendly(e)}`; }
  C.rerenderPane("comfy");
}

async function loadLibraryWorkflow(file) {
  if (!file) return;
  try {
    const t = await fetch(file).then((r) => { if (!r.ok) throw new Error(r.status); return r.text(); });
    JSON.parse(t);
    C.update((s) => {
      s.comfy.workflowFile = file; s.comfy.customWorkflow = t;
      s.comfy.workflow = "custom";
      const meta = V.WORKFLOWS.find((w) => w.file === file);
      if (meta?.family && V.MODELS[meta.family]) s.prompt.model = meta.family;
      // no meta: guess the family from the graph (Z-Image / Lumina2 and Flux want natural language)
      else if (/lumina2|z_image/i.test(t)) { s.prompt.model = "zimage"; Object.assign(s.prompt, { cfg: 1, steps: 8 }); }
      else if (/FluxGuidance|DualCLIPLoader/.test(t)) s.prompt.model = "flux";
      if (meta) {
        const R = meta.recommended || {};
        for (const k of ["width", "height", "steps", "cfg"]) if (R[k] !== undefined) s.prompt[k] = R[k];
        if (R.denoise !== undefined) s.comfy.denoise = R.denoise;
        s.comfy.mode = meta.mode || "txt2img";
        if (meta.overrideSampling !== undefined) s.comfy.overrideSampling = meta.overrideSampling;
      }
    }, { structural: true });
    const miss = missingFor(V.WORKFLOWS.find((w) => w.file === file));
    toast(miss.length ? `Loaded ${file}. Not installed in ComfyUI: ${miss.join(", ")}` : `Loaded ${file}`, miss.length ? 5000 : 2000);
  } catch (e) { toast(`Could not load ${file}: ${e.message}`, 3000); }
}
// meta.requires (folder → files) vs. what ComfyUI reports as installed; [] when not connected
const FOLDER_LIST = { checkpoints: "checkpoints", unet: "unets", diffusion_models: "unets", clip: "singleClips", text_encoders: "singleClips", vae: "vaes", loras: "loras", upscale_models: "upscalers", latent_upscale_models: "latentUpscalers", background_removal: "bgRemoval", controlnet: "controlnets", model_patches: "modelPatches", clip_vision: "clipVisions", ipadapter: "ipadapters" };
function missingFor(meta) {
  const I = ui.comfyInfo;
  if (!meta || !I) return [];
  const miss = (meta.classes || []).filter((c) => I.raw && !I.raw[c]).map((c) => `node ${c}`);
  for (const [folder, files] of Object.entries(meta.requires || {})) {
    const list = I[FOLDER_LIST[folder]];
    if (!list) continue;
    for (const f of files) if (!list.some((x) => x === f || x.split(/[\\/]/).pop() === f)) miss.push(f);
  }
  return miss;
}
// ---- reference images (%POSE_IMAGE%, %REF_IMAGE%) for the loaded custom workflow
function neededImages() {
  const K = S().comfy;
  if (K.workflow !== "custom") return [];
  const meta = V.WORKFLOWS.find((w) => w.file === K.workflowFile);
  const ph = meta?.placeholders || [...new Set([...(K.customWorkflow || "").matchAll(/%([A-Za-z_]+)%/g)].map((m) => m[1].toUpperCase()))];
  const canon = { POSE: "POSE_IMAGE", CONTROL_IMAGE: "POSE_IMAGE", FACE_IMAGE: "REF_IMAGE", REFERENCE_IMAGE: "REF_IMAGE", START_IMAGE: "REF_IMAGE", LAST_IMAGE: "END_IMAGE", END_FRAME: "END_IMAGE" };
  return [...new Set(ph.map((p) => canon[p] || p))].filter((p) => IMAGE_SLOTS[p]).map((p) => ({ name: p, ...IMAGE_SLOTS[p], ...(meta?.images?.[p] || {}) }));
}
async function setRefImage(name, blob, label) {
  const K = S().comfy;
  try {
    const up = await comfyUpload(K, blob, `heroloom_${name.toLowerCase()}.png`);
    const file = up.subfolder ? `${up.subfolder}/${up.name}` : up.name;
    if (ui.refThumbs[name]) URL.revokeObjectURL(ui.refThumbs[name]);
    ui.refThumbs[name] = URL.createObjectURL(blob);
    C.update((s) => { (s.comfy.images ||= {})[name] = file; }, { structural: true, history: false });
    toast(`${IMAGE_SLOTS[name].label}: ${label}`);
  } catch (e) { toast(`Upload failed: ${friendly(e)}`, 3500); }
}
async function spriteBlob(size = 512) {
  const st = S(), c = document.createElement("canvas"); c.width = c.height = size;
  const g = c.getContext("2d"); g.fillStyle = "#ffffff"; g.fillRect(0, 0, size, size);
  const sc = document.createElement("canvas"); sc.width = sc.height = 64;
  await renderFrame(C.ix, st, sc.getContext("2d"), { anim: st.scene.animation, dir: st.scene.direction, frame: 0 });
  g.imageSmoothingEnabled = false; g.drawImage(sc, 0, 0, size, size);
  return new Promise((res) => c.toBlob(res, "image/png"));
}
function referenceImages() {
  const need = neededImages();
  if (!need.length) return null;
  const K = S().comfy;
  return h("div", { class: "ref-images" }, need.map((r) => {
    const fileIn = h("input", { type: "file", accept: "image/*", hidden: true, onchange: (e) => { const f = e.target.files[0]; if (f) setRefImage(r.name, f, f.name); } });
    const cur = K.images?.[r.name];
    return h("div", { class: "ref", "data-ref": r.name },
      ui.refThumbs[r.name] ? h("img", { src: ui.refThumbs[r.name], alt: r.label }) : h("div", { class: "ref-empty", text: cur ? "✓" : "?" }),
      h("div", {},
        h("b", { text: r.label }), h("p", { class: "hint", style: { margin: "2px 0 6px" }, text: r.hint }),
        h("div", { style: { display: "flex", gap: "6px", flexWrap: "wrap" } },
          h("button", { class: "small", onclick: () => fileIn.click() }, "Upload…"), fileIn,
          h("button", { class: "small", title: "Use the current sprite preview (scaled up, white background)", onclick: async () => setRefImage(r.name, await spriteBlob(), "sprite preview") }, "Sprite preview"),
          h("button", { class: "small", disabled: !ui.renders.some((x) => !x.video && !x.audio), title: "Use the newest image in the Renders gallery", onclick: () => setRefImage(r.name, ui.renders.find((x) => !x.video && !x.audio).blob, "latest render") }, "Latest render")),
        h("span", { class: "slot-meta", text: cur ? `ComfyUI input: ${cur}` : "not set: required before generating" })));
  }));
}
function workflowInfo(meta) {
  if (!meta) return null;
  const miss = missingFor(meta);
  return h("div", { class: "wf-info" },
    meta.description ? h("p", { class: "hint", style: { margin: "0 0 4px" }, text: meta.description }) : null,
    h("div", { class: "chips" }, [meta.family && `family: ${meta.family}`, meta.mode, ...(meta.tags || []), meta.placeholders?.length && `placeholders: ${meta.placeholders.join(" ")}`].filter(Boolean).map((t) => h("span", { class: "chip", text: t }))),
    miss.length ? h("div", { class: "warn", text: `Not installed in ComfyUI: ${miss.join(", ")}. See workflows/README.md for download links.` }) : null);
}

// ---- workflow assembly
function params(seedOverride) {
  const st = S(), o = C.getOut(), P = st.prompt, K = st.comfy;
  const [sm, sc] = V.MODELS[P.model]?.comfySampler || SAMPLER_MAP[P.sampler] || ["euler", "normal"];
  const seed = seedOverride ?? (P.seed === -1 ? Math.floor(Math.random() * 2 ** 32) : P.seed);
  return { positive: o.prompts.positive, negative: o.prompts.negative, seed, steps: P.steps, cfg: P.cfg, width: P.width, height: P.height, sampler: K.sampler || sm, scheduler: K.scheduler || sc, family: P.model === "flux" ? "flux" : P.model === "sd3" ? "sd3" : P.model === "zimage" ? "zimage" : "sd", description: o.desc.prose };
}
function builtinWorkflow(withPlaceholders = false, p = params(), initImage) {
  const K = S().comfy;
  if (withPlaceholders) p = { ...p, positive: "%POSITIVE%", negative: "%NEGATIVE%", seed: "%SEED%", steps: "%STEPS%", cfg: "%CFG%", width: "%WIDTH%", height: "%HEIGHT%", sampler: "%SAMPLER%", scheduler: "%SCHEDULER%" };
  const wf = buildWorkflow({ ...K, mode: initImage || withPlaceholders ? K.mode : "txt2img" }, { ...p, initImage: withPlaceholders ? "%INIT_IMAGE%" : initImage });
  if (withPlaceholders) {
    // buildWorkflow coerces numbers with +, so put the placeholder strings back
    for (const nd of Object.values(wf)) for (const k of ["seed", "steps", "cfg", "width", "height"]) if (k in nd.inputs && Number.isNaN(nd.inputs[k])) nd.inputs[k] = `%${k.toUpperCase()}%`;
  }
  return wf;
}
function assemble(p, initImage, { skipOverrides = false } = {}) {
  const r = assembleBase(p, initImage);
  if (!skipOverrides) {
    const n = applyOverrides(r.workflow, S().comfy.nodeOverrides?.[wfKey()], wfMode());
    if (n) r.note += ` + ${n} node overrides`;
  }
  return r;
}
function assembleBase(p, initImage) {
  const K = S().comfy;
  if (K.workflow === "custom") {
    const values = { POSITIVE: p.positive, NEGATIVE: p.negative, SEED: p.seed, STEPS: p.steps, CFG: p.cfg, WIDTH: p.width, HEIGHT: p.height, SAMPLER: p.sampler, SCHEDULER: p.scheduler, DENOISE: K.denoise, CHECKPOINT: K.ckpt, BATCH: K.batch, PREFIX: K.prefix, INIT_IMAGE: initImage || "", DESCRIPTION: p.description, POSE_IMAGE: K.images?.POSE_IMAGE || "", REF_IMAGE: K.images?.REF_IMAGE || "", END_IMAGE: K.images?.END_IMAGE || "" };
    const missingRefs = neededImages().filter((r) => !K.images?.[r.name]);
    if (missingRefs.length) throw new Error(`Set the ${missingRefs.map((r) => r.label.toLowerCase()).join(" and ")} first (ComfyUI tab → workflow source).`);
    if (!K.customWorkflow.trim()) throw new Error("Paste or load an API-format workflow first.");
    const r = fillWorkflow(K.customWorkflow, values, { overrideSampling: K.overrideSampling });
    return { workflow: r.workflow, note: `${r.mode}: ${r.patched} values` };
  }
  if (K.loader === "checkpoint" && !K.ckpt) throw new Error("Choose a checkpoint first (Connect to list them).");
  if (K.loader === "unet" && (!K.unet || !K.clip1 || !K.clip2 || !K.vae)) throw new Error("Flux loader needs a diffusion model, two CLIPs and a VAE.");
  if (K.loader === "zimage" && (!K.unet || !K.clip || !K.vae)) throw new Error("Z-Image loader needs a diffusion model, a text encoder and a VAE.");
  return { workflow: builtinWorkflow(false, p, initImage), note: "built-in" };
}
function exportWorkflow() {
  try {
    const { workflow } = assemble(params(), S().comfy.mode === "img2img" ? "heroloom_init.png" : undefined);
    download(`${slug(S().identity.name)}-comfy-api-workflow.json`, JSON.stringify(workflow, null, 2), "application/json");
  } catch (e) { toast(e.message, 3500); }
}

async function initImageBlob() {
  const st = S(), K = st.comfy, W = st.prompt.width, H = st.prompt.height;
  const big = document.createElement("canvas"); big.width = W; big.height = H;
  const g = big.getContext("2d"); g.fillStyle = K.initBg; g.fillRect(0, 0, W, H);
  const sz = Math.max(64, Math.floor((Math.min(W, H) * K.initScale) / 64) * 64);
  const sc = document.createElement("canvas"); sc.width = sz; sc.height = sz;
  await renderFrame(C.ix, st, sc.getContext("2d"), { anim: st.scene.animation, dir: st.scene.direction, frame: 0 });
  g.imageSmoothingEnabled = false;
  g.drawImage(sc, Math.round((W - sz) / 2), Math.round((H - sz) / 2));
  return new Promise((res) => big.toBlob(res, "image/png"));
}

// ---- queue + websocket
function ensureSocket() {
  if (ui.ws && ui.ws.readyState <= 1) return ui.ws;
  try { ui.ws = new WebSocket(comfySocketURL(S().comfy, ui.clientId)); } catch { ui.ws = null; return null; }
  ui.ws.binaryType = "arraybuffer";
  ui.ws.onmessage = (ev) => {
    if (typeof ev.data !== "string") {
      // binary preview: [u32 event=1][u32 format][image bytes]
      const dv = new DataView(ev.data);
      if (dv.getUint32(0) === 1) {
        const type = dv.getUint32(4) === 2 ? "image/png" : "image/jpeg";
        if (ui.preview) URL.revokeObjectURL(ui.preview);
        ui.preview = URL.createObjectURL(new Blob([ev.data.slice(8)], { type }));
        if (C.outTab() === "renders") { const im = $("#live-preview"); if (im) im.src = ui.preview; else C.renderAll(); }
      }
      return;
    }
    let m; try { m = JSON.parse(ev.data); } catch { return; }
    const d = m.data || {};
    const job = d.prompt_id && ui.jobs.get(d.prompt_id);
    if (m.type === "status") { const q = d.status?.exec_info?.queue_remaining; if (ui.progress && q !== undefined) { ui.progress.queue = q; } }
    if (!job) return;
    if (m.type === "execution_start") { ui.progress = { value: 0, max: 1, label: "Starting…" }; updateProgress(); }
    if (m.type === "execution_cached") { ui.progress = { value: 0, max: 1, label: `Cached ${d.nodes?.length || 0} nodes` }; updateProgress(); }
    if (m.type === "progress") { ui.progress = { value: d.value, max: d.max, label: `Sampling ${d.value}/${d.max}` }; updateProgress(); }
    if (m.type === "executing" && d.node) { const nd = job.workflow[d.node]; ui.progress = { ...(ui.progress || { value: 0, max: 1 }), label: `Running ${nd?._meta?.title || nd?.class_type || d.node}` }; updateProgress(); }
    if (m.type === "executed" && mediaOf(d.output).length) collect(job, mediaOf(d.output));
    if (m.type === "execution_error") { job.done = true; ui.progress = { value: 0, max: 1, label: `✕ ${d.exception_type}: ${d.exception_message}` }; updateProgress(); toast("ComfyUI error, see the Renders tab", 3000); }
    if (m.type === "execution_interrupted") { job.done = true; ui.progress = { value: 0, max: 1, label: "Interrupted" }; updateProgress(); }
    if ((m.type === "executing" && d.node === null) || m.type === "execution_success") finish(job);
  };
  ui.ws.onclose = () => { ui.ws = null; };
  return ui.ws;
}
const VIDEO_EXT = /\.(mp4|webm|mov|mkv)$/i, AUDIO_EXT = /\.(mp3|flac|wav|ogg|opus|m4a)$/i;
/** images and videos of one ComfyUI node output (SaveImage → images, SaveVideo → images + animated, VHS → gifs) */
function mediaOf(o) {
  if (!o) return [];
  return [...(o.images || []).map((x) => ({ ...x, video: VIDEO_EXT.test(x?.filename || ""), audio: AUDIO_EXT.test(x?.filename || "") })),
    ...(o.gifs || o.videos || o.video || []).map((x) => ({ ...x, video: VIDEO_EXT.test(x?.filename || "") })),
    ...(o.audio || []).map((x) => ({ ...x, audio: true }))]
    .filter((x) => x?.filename);
}
async function collect(job, images) {
  for (const im of images) {
    const key = `${im.subfolder}/${im.filename}`;
    if (job.seen.has(key)) continue;
    job.seen.add(key);
    try {
      const blob = await comfyImage(S().comfy, im);
      const r = { url: URL.createObjectURL(blob), blob, ...im, ...(job.tag || {}), video: im.video || /^video\//.test(blob.type) || VIDEO_EXT.test(im.filename), audio: im.audio || /^audio\//.test(blob.type) || AUDIO_EXT.test(im.filename), seed: job.seed, prompt: job.positive, time: new Date() };
      // training set: the saved images only (not a guide preview), unless the workflow saves nothing
      const saves = Object.values(job.workflow).some((n) => /^Save/.test(n.class_type));
      if (job.tag?.train && !r.video && !r.audio && (im.type !== "temp" || !saves)) ui.train.items.push({ url: r.url, blob, caption: job.tag.caption, use: true, kind: im.type });
      if (job.tag?.train) C.rerenderPane("comfy");
      ui.renders.unshift(r);
      if (ui.renders.length > 60) { const old = ui.renders.pop(); if (!ui.train.items.some((x) => x.url === old.url)) URL.revokeObjectURL(old.url); }
    } catch (e) { console.warn(e); }
  }
  C.showOutput("renders");
}
async function finish(job) {
  if (job.done) return;
  job.done = true;
  if (!job.seen.size) { // websocket missed the outputs: read history
    try { const hst = await comfyHistory(S().comfy, job.id); const outs = hst?.[job.id]?.outputs || {}; for (const o of Object.values(outs)) if (mediaOf(o).length) await collect(job, mediaOf(o)); } catch {}
  }
  ui.progress = { value: 1, max: 1, label: `✓ Done in ${((Date.now() - job.started) / 1000).toFixed(1)}s · seed ${job.seed}` };
  if (ui.preview) { URL.revokeObjectURL(ui.preview); ui.preview = null; }
  updateProgress();
}
async function poll(job) {
  // fallback when the websocket is unavailable
  for (let i = 0; i < 1800 && !job.done; i++) {
    await new Promise((r) => setTimeout(r, 1000));
    if (ui.ws?.readyState === 1) continue;
    try {
      const hst = await comfyHistory(S().comfy, job.id);
      const entry = hst?.[job.id];
      if (entry) {
        for (const o of Object.values(entry.outputs || {})) if (mediaOf(o).length) await collect(job, mediaOf(o));
        if (entry.status?.status_str === "error") { job.done = true; ui.progress = { value: 0, max: 1, label: "✕ ComfyUI reported an error (see its console)" }; updateProgress(); return; }
        return finish(job);
      }
      ui.progress = { value: 0, max: 1, label: `Queued… (${i + 1}s, no live progress without WebSocket)` }; updateProgress();
    } catch {}
  }
}

/**
 * Queue one render. opts (all optional): positive / negative / description replace the character's prompts,
 * width / height the size, and `tag` is copied onto every render of the job (panel index, training-set flag…).
 */
async function generate(opts = {}) {
  const st = S();
  if (opts instanceof Event) opts = {};
  try {
    let initName;
    ui.progress = { value: 0, max: 1, label: "Preparing…" }; updateProgress();
    if (st.comfy.mode === "img2img") {
      const blob = await initImageBlob();
      const up = await comfyUpload(st.comfy, blob, `heroloom_${slug(st.identity.name)}.png`);
      initName = up.subfolder ? `${up.subfolder}/${up.name}` : up.name;
    }
    const p = { ...params(), ...Object.fromEntries(["positive", "negative", "description", "width", "height"].filter((k) => opts[k] !== undefined).map((k) => [k, opts[k]])) };
    const { workflow, note } = assemble(p, initName);
    ui.lastWorkflow = workflow;
    ensureSocket();
    if (gpuShareOn(st.comfy, ui.comfyInfo)) { const n = await lmUnload(st.lm).catch(() => 0); if (n) toast("Unloaded LM Studio to free VRAM for the render (it reloads on the next task)"); }
    const r = await comfyQueue(st.comfy, workflow, ui.clientId);
    if (r.node_errors && Object.keys(r.node_errors).length) throw new Error(nodeErrors(r.node_errors));
    const job = { id: r.prompt_id, seed: p.seed, positive: p.positive, workflow, started: Date.now(), seen: new Set(), done: false, tag: opts.tag || null };
    ui.jobs.set(r.prompt_id, job);
    ui.progress = { value: 0, max: 1, label: `Queued #${r.number} (${note})` }; updateProgress();
    C.showOutput("renders");
    poll(job);
  } catch (e) {
    const detail = e.data?.node_errors ? nodeErrors(e.data.node_errors) : "";
    ui.progress = { value: 0, max: 1, label: `✕ ${friendly(e)}${detail ? ` · ${detail}` : ""}` };
    updateProgress(); toast("ComfyUI request failed", 2500);
  }
}
function nodeErrors(ne) {
  return Object.entries(ne).map(([id, v]) => `${v.class_type || id}: ${(v.errors || []).map((x) => `${x.message}${x.details ? ` (${x.details})` : ""}`).join("; ")}`).join(" | ");
}

export function renderRendersOutput(body) {
  const pr = ui.progress;
  if (pr) body.append(h("div", { class: "bar" }, h("i", { style: { width: `${Math.round((pr.value / Math.max(1, pr.max)) * 100)}%` } })), h("p", { class: "hint", style: { margin: "4px 0 10px" }, text: pr.label }));
  if (ui.preview) body.append(h("img", { id: "live-preview", class: "live", src: ui.preview, alt: "live preview" }));
  if (!ui.renders.length && !ui.preview) {
    body.append(h("p", { class: "legend", style: { marginTop: 0 }, text: "Images generated through the ComfyUI tab appear here." }));
    return { text: "", meta: "ComfyUI" };
  }
  body.append(h("div", { class: "gallery" }, ui.renders.map((r) => h("figure", { class: r.video ? "video" : r.audio ? "audio" : "" },
    r.audio
      ? h("div", { class: "audio-card" }, h("span", { class: "audio-icon", text: r.voice ? "🗣" : "🎵" }), h("audio", { src: r.url, controls: true, preload: "metadata", title: r.filename }))
      : r.video
      ? h("video", { src: r.url, controls: true, loop: true, muted: true, autoplay: true, playsinline: true, preload: "metadata", title: r.filename })
      : h("a", { href: r.url, target: "_blank", rel: "noopener" }, h("img", { src: r.url, alt: r.filename, loading: "lazy" })),
    h("figcaption", {}, h("span", { title: r.prompt || "", text: r.voice ? `🗣 ${r.voice}: “${r.prompt}”` : `${r.video ? "🎬 " : r.audio ? "🎵 " : ""}seed ${r.seed}` }),
      r.voice ? null : h("button", { class: "small ghost", title: "Reuse this seed", onclick: () => C.update((s) => { s.prompt.seed = r.seed; }, { structural: true }) }, "♻"),
      r.video || r.audio ? null : h("button", { class: "small ghost", title: "Use as character reference / start frame / image to edit (%REF_IMAGE%)", onclick: () => setRefImage("REF_IMAGE", r.blob, `render seed ${r.seed}`) }, "👤"),
      r.video || r.audio ? null : h("button", { class: "small ghost", title: "Use as pose reference (%POSE_IMAGE%)", onclick: () => setRefImage("POSE_IMAGE", r.blob, `render seed ${r.seed}`) }, "🕺"),
      r.video || r.audio ? null : h("button", { class: "small ghost", title: "Use as the end frame of a video (%END_IMAGE%)", onclick: () => setRefImage("END_IMAGE", r.blob, `render seed ${r.seed}`) }, "🏁"),
      h("button", { class: "small ghost", title: "Download", onclick: () => download(r.filename, r.blob) }, "⬇"))))));
  return { text: ui.lastWorkflow ? JSON.stringify(ui.lastWorkflow, null, 2) : "", meta: `${ui.renders.length} render${ui.renders.length === 1 ? "" : "s"}`, file: "comfy-api-workflow.json", label: "last workflow" };
}
