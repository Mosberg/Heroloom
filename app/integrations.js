// Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
// LM Studio (OpenAI-compatible), ComfyUI and Voicebox clients + ComfyUI API-workflow builder.
// Works through serve.mjs' /proxy (default) or directly against the service (needs CORS enabled there).

// ------------------------------------------------------------------ transport
function endpoint(service, cfg, path) {
  const base = cfg.url.replace(/\/+$/, "");
  if (!cfg.proxy) return { url: base + path, headers: {} };
  return { url: `proxy/${service}${path}`, headers: { "x-heroloom-target": base } };
}
async function req(service, cfg, path, { method = "GET", body, headers = {}, signal, raw = false } = {}) {
  const e = endpoint(service, cfg, path);
  const isForm = typeof FormData !== "undefined" && body instanceof FormData;
  const r = await fetch(e.url, {
    method, signal,
    headers: { ...e.headers, ...(body && !isForm ? { "content-type": "application/json" } : {}), ...headers },
    body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
  });
  if (raw) return r;
  const text = await r.text();
  let data; try { data = text ? JSON.parse(text) : null; } catch { data = text; }
  if (!r.ok) {
    const msg = data?.error?.message || data?.error || data?.detail || (typeof data === "string" ? data : r.statusText);
    const err = new Error(`${service} ${r.status}: ${typeof msg === "string" ? msg : JSON.stringify(msg)}`);
    err.status = r.status; err.data = data; throw err;
  }
  return data;
}

// serve.mjs' proxy only exists when the app runs locally; on a static host (GitHub Pages) connect directly.
const LOCAL_PROXY = typeof location === "undefined" || /^(localhost|127\.0\.0\.1|\[::1\])$/.test(location.hostname);

// ================================================================== LM Studio
export const LM_DEFAULTS = {
  url: "http://localhost:1234", proxy: LOCAL_PROXY, model: "qwen3.5-9b-uncensored-hauhaucs-aggressive", temperature: 0.7, topP: 0.8, topK: 20, maxTokens: 2000, system: "", structured: true, reasoning: "none",
};

export const LM_SYSTEM = "You are an expert character artist and prompt engineer. You receive a structured JSON sheet describing a character built from layered 2D fantasy sprite parts, plus the art direction. Treat every listed item, colour, species and body trait as ground truth: never drop, contradict or replace them, and never add clothing, gear or features that are not listed (you may describe texture, material, wear, fit, lighting and posture). Never sexualize characters, and never describe a child or teen in a mature way.";

// Task prompts live in content/llm-tasks/*.md (see app/llm-tasks.js). LM_SYSTEM is the fallback system prompt.

export async function lmModels(cfg) {
  // LM Studio's native REST API (/api/v1, 0.4+) adds capabilities (vision); /api/v0 reports type & load state;
  // fall back to the OpenAI route.
  try {
    const d = await req("lmstudio", cfg, "/api/v1/models");
    if (Array.isArray(d?.models)) return d.models.filter((m) => m.type !== "embedding" && m.type !== "embeddings").map((m) => ({ id: m.key, loaded: (m.loaded_instances || []).length > 0, type: m.type, arch: m.architecture, ctx: m.max_context_length, vision: !!m.capabilities?.vision }));
  } catch {}
  try {
    const d = await req("lmstudio", cfg, "/api/v0/models");
    if (Array.isArray(d?.data)) return d.data.filter((m) => m.type !== "embeddings").map((m) => ({ id: m.id, loaded: m.state === "loaded", type: m.type, arch: m.arch, ctx: m.max_context_length }));
  } catch {}
  const d = await req("lmstudio", cfg, "/v1/models");
  return (d?.data || []).filter((m) => !/embed/i.test(m.id)).map((m) => ({ id: m.id, loaded: undefined }));
}

export const stripThink = (s) => s.replace(/<think>[\s\S]*?(<\/think>|$)/g, "").trim();
export function extractJSON(text) {
  const t = stripThink(text).replace(/^```(?:json)?\s*|\s*```$/g, "");
  try { return JSON.parse(t); } catch {}
  const m = t.match(/\{[\s\S]*\}/);
  if (m) { try { return JSON.parse(m[0]); } catch {} }
  return null;
}

/** Streaming chat completion. onToken(fullTextSoFar, delta). Returns final text. */
export async function lmChat(cfg, { messages, schema, signal, onToken = () => {}, onReasoning = () => {} }) {
  const body = { model: cfg.model || undefined, messages, temperature: +cfg.temperature, max_tokens: +cfg.maxTokens || -1, stream: true };
  // reasoning models (Qwen3.x, gpt-oss, …) otherwise spend the whole budget in reasoning_content
  if (cfg.reasoning) body.reasoning_effort = cfg.reasoning;
  // Qwen3.x non-thinking sampling (top_p 0.8, top_k 20); other models take them as ordinary nucleus/top-k limits
  if (+cfg.topP > 0 && +cfg.topP < 1) body.top_p = +cfg.topP;
  if (+cfg.topK > 0) body.top_k = +cfg.topK;
  if (schema && cfg.structured) body.response_format = { type: "json_schema", json_schema: { name: "result", strict: true, schema } };
  let r = await req("lmstudio", cfg, "/v1/chat/completions", { method: "POST", body, signal, raw: true });
  if (!r.ok && body.response_format) { delete body.response_format; r = await req("lmstudio", cfg, "/v1/chat/completions", { method: "POST", body, signal, raw: true }); }
  if (!r.ok) { const t = await r.text(); let m = t; try { m = JSON.parse(t).error?.message || JSON.parse(t).error || t; } catch {} throw new Error(`LM Studio ${r.status}: ${m}`); }
  const reader = r.body.getReader();
  const dec = new TextDecoder();
  let buf = "", full = "", reasoning = 0, finish = null;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let i;
    while ((i = buf.indexOf("\n")) >= 0) {
      const line = buf.slice(0, i).trim(); buf = buf.slice(i + 1);
      if (!line.startsWith("data:")) continue;
      const data = line.slice(5).trim();
      if (data === "[DONE]") continue;
      let j; try { j = JSON.parse(data); } catch { continue; }
      if (j.error) throw new Error(`LM Studio: ${j.error.message || j.error}`);
      const d = j.choices?.[0]?.delta || {};
      if (j.choices?.[0]?.finish_reason) finish = j.choices[0].finish_reason;
      if (d.reasoning_content) { reasoning += d.reasoning_content.length; onReasoning(reasoning); continue; }
      if (d.content) { full += d.content; onToken(full, d.content); }
    }
  }
  if (!stripThink(full)) {
    if (reasoning) throw new Error(`The model spent all ${cfg.maxTokens} tokens reasoning (${reasoning} chars) and wrote no answer. Set Reasoning to “none”/“low” or raise Max tokens.`);
    throw new Error(`The model returned an empty answer${finish ? ` (finish_reason: ${finish})` : ""}.`);
  }
  return full;
}

/** Unload every model LM Studio has loaded (frees VRAM for a ComfyUI render). Returns how many were unloaded. */
export async function lmUnload(cfg) {
  const d = await req("lmstudio", cfg, "/api/v1/models");
  const ids = (d?.models || []).flatMap((m) => (m.loaded_instances || []).map((i) => i.id));
  for (const id of ids) await req("lmstudio", cfg, "/api/v1/models/unload", { method: "POST", body: { instance_id: id } });
  return ids.length;
}

// ================================================================== Voicebox (local voice studio, https://voicebox.sh)
// Its REST server refuses browser origins it doesn't know, so it is reached through serve.mjs' proxy (npm start).
export const VOICE_DEFAULTS = { url: "http://127.0.0.1:17493", proxy: LOCAL_PROXY, profile: "", language: "en", useDirection: true };
export const VOICE_LANGS = ["en", "da", "de", "es", "fr", "it", "ja", "ko", "nl", "no", "pl", "pt", "ru", "sv", "zh"];

/** voice profiles: [{id, name, type: cloned|preset|designed, engine}] */
export async function vbProfiles(cfg) {
  const d = await req("voicebox", cfg, "/profiles");
  return (Array.isArray(d) ? d : d?.items || []).map((p) => ({ id: p.id, name: p.name, type: p.voice_type, engine: p.default_engine || p.preset_engine || "", language: p.language }));
}
/** create a "designed" voice (Qwen3-TTS VoiceDesign) from a plain-language description */
export const vbDesignVoice = (cfg, { name, prompt }) => req("voicebox", cfg, "/profiles", {
  method: "POST", body: { name: name.slice(0, 100), voice_type: "designed", design_prompt: prompt.slice(0, 2000), default_engine: "qwen_voice_design", language: cfg.language || "en" },
});
const wait = (ms, signal) => new Promise((res, rej) => { const t = setTimeout(res, ms); signal?.addEventListener("abort", () => { clearTimeout(t); rej(new DOMException("Aborted", "AbortError")); }, { once: true }); });
/** speak text with the chosen profile: generate → poll history → export WAV. Returns {blob, id, duration, engine}. */
export async function vbSpeak(cfg, { text, instruct, seed, profile = cfg.profile, signal, onStatus = () => {} }) {
  if (!profile) throw new Error("Choose a Voicebox voice first");
  const body = { profile_id: profile, text: String(text).trim(), language: cfg.language || "en" };
  if (instruct) body.instruct = String(instruct).slice(0, 500); // delivery hint; engines without instruct support ignore it
  if (Number.isInteger(seed) && seed >= 0) body.seed = seed;
  const g = await req("voicebox", cfg, "/generate", { method: "POST", body, signal });
  const t0 = Date.now();
  for (;;) {
    const hst = await req("voicebox", cfg, `/history/${encodeURIComponent(g.id)}`, { signal });
    onStatus(hst.status, (Date.now() - t0) / 1000);
    if (hst.status === "completed") {
      const r = await req("voicebox", cfg, `/history/${encodeURIComponent(g.id)}/export-audio`, { signal, raw: true });
      if (!r.ok) throw new Error(`voicebox ${r.status}: audio export failed`);
      return { blob: await r.blob(), id: g.id, duration: hst.duration, engine: hst.engine };
    }
    if (hst.error || /fail|error|cancel/i.test(hst.status)) throw new Error(`Voicebox: ${hst.error || hst.status}`);
    if (Date.now() - t0 > 10 * 60e3) throw new Error("Voicebox: no result after 10 minutes");
    await wait(800, signal);
  }
}

// ================================================================== ComfyUI
export const COMFY_DEFAULTS = {
  url: "http://127.0.0.1:8188", proxy: LOCAL_PROXY, loader: "checkpoint", ckpt: "", unet: "", clip1: "", clip2: "", clipType: "flux", vae: "",
  clip: "", clipSingleType: "lumina2", shift: 3, overrideSampling: false, workflowFile: "", nodeOverrides: {}, images: {},
  weightDtype: "default", loras: [], sampler: "", scheduler: "", clipSkip: 1, batch: 1, mode: "txt2img", denoise: 0.65,
  hires: false, hiresScale: 1.5, hiresDenoise: 0.45, faceDetail: false, faceDenoise: 0.4, greyscale: false, prefix: "Heroloom", save: true, gpuShare: "auto", workflow: "builtin", customWorkflow: "", initBg: "#808080", initScale: 0.85,
};

/** A1111 sampler label → [comfy sampler_name, scheduler] */
export const SAMPLER_MAP = {
  "Euler a": ["euler_ancestral", "normal"], Euler: ["euler", "normal"], "DPM++ 2M Karras": ["dpmpp_2m", "karras"],
  "DPM++ 2M SDE Karras": ["dpmpp_2m_sde", "karras"], "DPM++ SDE Karras": ["dpmpp_sde", "karras"], DDIM: ["ddim", "ddim_uniform"],
  UniPC: ["uni_pc", "normal"], LCM: ["lcm", "sgm_uniform"],
};

function comboOptions(spec) {
  // object_info input spec: [["a","b"], {...}]  or  ["COMBO", {options:[...]}]
  if (!spec) return [];
  if (Array.isArray(spec[0])) return spec[0];
  if (spec[0] === "COMBO" && spec[1]?.options) return spec[1].options;
  return [];
}
export async function comfyDiscover(cfg) {
  const info = await req("comfy", cfg, "/object_info");
  const inp = (node, name) => comboOptions(info?.[node]?.input?.required?.[name] || info?.[node]?.input?.optional?.[name]);
  const stats = await req("comfy", cfg, "/system_stats").catch(() => null);
  return {
    checkpoints: inp("CheckpointLoaderSimple", "ckpt_name"),
    unets: [...inp("UNETLoader", "unet_name"), ...inp("UnetLoaderGGUF", "unet_name")],
    latentUpscalers: inp("LatentUpscaleModelLoader", "model_name"),
    clips: inp("DualCLIPLoader", "clip_name1"),
    singleClips: inp("CLIPLoader", "clip_name"),
    singleClipTypes: inp("CLIPLoader", "type"),
    auraSampling: inp("ModelSamplingAuraFlow", "sampling"),
    hasAuraFlow: !!info?.ModelSamplingAuraFlow,
    clipTypes: inp("DualCLIPLoader", "type"),
    weightDtypes: inp("UNETLoader", "weight_dtype"),
    vaes: inp("VAELoader", "vae_name"),
    loras: inp("LoraLoader", "lora_name"),
    samplers: inp("KSampler", "sampler_name"),
    schedulers: inp("KSampler", "scheduler"),
    upscaleMethods: inp("LatentUpscaleBy", "upscale_method"),
    upscalers: inp("UpscaleModelLoader", "model_name"),
    bgRemoval: inp("LoadBackgroundRemovalModel", "bg_removal_name"),
    controlnets: inp("ControlNetLoader", "control_net_name"),
    modelPatches: inp("ModelPatchLoader", "name"),
    clipVisions: inp("CLIPVisionLoader", "clip_name"),
    ipadapters: inp("IPAdapterModelLoader", "ipadapter_file"),
    hasFluxGuidance: !!info?.FluxGuidance,
    hasSD3Latent: !!info?.EmptySD3LatentImage,
    nodeCount: Object.keys(info || {}).length,
    raw: info || {},
    system: stats?.system || null,
    devices: stats?.devices || [],
  };
}

// extra_data.preview_method asks ComfyUI for per-step live previews even when it was launched without --preview-method
// (the desktop app's default); older builds ignore the key.
/** On cards up to ~10 GB, LM Studio and ComfyUI cannot both stay resident: unload one before using the other. */
export const gpuShareOn = (cfg, info) => cfg.gpuShare === true || (cfg.gpuShare === "auto" && (info?.devices?.[0]?.vram_total || Infinity) <= 10.5 * 2 ** 30);
export const comfyQueue = (cfg, workflow, clientId, { preview = "auto" } = {}) =>
  req("comfy", cfg, "/prompt", { method: "POST", body: { prompt: workflow, client_id: clientId, ...(preview ? { extra_data: { preview_method: preview } } : {}) } });
export const comfyHistory = (cfg, id) => req("comfy", cfg, `/history/${encodeURIComponent(id)}`);
export const comfyInterrupt = (cfg) => req("comfy", cfg, "/interrupt", { method: "POST", body: {} });
export const comfyQueueState = (cfg) => req("comfy", cfg, "/queue");
export const comfyFree = (cfg) => req("comfy", cfg, "/free", { method: "POST", body: { unload_models: true, free_memory: true } });
export async function comfyUpload(cfg, blob, name) {
  const fd = new FormData();
  fd.append("image", blob, name);
  fd.append("type", "input");
  fd.append("overwrite", "true");
  return req("comfy", cfg, "/upload/image", { method: "POST", body: fd });
}
export async function comfyImage(cfg, { filename, subfolder = "", type = "output" }) {
  const q = new URLSearchParams({ filename, subfolder, type });
  const r = await req("comfy", cfg, `/view?${q}`, { raw: true });
  if (!r.ok) throw new Error(`ComfyUI /view ${r.status}`);
  return r.blob();
}
export function comfySocketURL(cfg, clientId) {
  const base = cfg.url.replace(/\/+$/, "");
  if (!cfg.proxy) return base.replace(/^http/, "ws") + `/ws?clientId=${clientId}`;
  const loc = typeof location !== "undefined" ? location : { protocol: "http:", host: "localhost" };
  const here = new URL(`proxy/comfy/ws`, loc.href);
  here.protocol = loc.protocol === "https:" ? "wss:" : "ws:";
  here.searchParams.set("clientId", clientId);
  here.searchParams.set("target", base);
  return here.toString();
}

/**
 * Build a ComfyUI API-format workflow.
 * p = { positive, negative, seed, steps, cfg, width, height, sampler, scheduler, family, initImage? }
 */
export function buildWorkflow(c, p) {
  const wf = {};
  let n = 1;
  const node = (class_type, inputs, title) => { const id = String(n++); wf[id] = { class_type, inputs, _meta: { title: title || class_type } }; return id; };
  const flux = p.family === "flux";
  const sd3 = p.family === "sd3";
  let model, clip, vae;
  const single = c.loader === "zimage";
  if (single) {
    const u = node("UNETLoader", { unet_name: c.unet, weight_dtype: c.weightDtype || "default" }, "Load Diffusion Model");
    const cl = node("CLIPLoader", { clip_name: c.clip, type: c.clipSingleType || "lumina2", device: "default" }, "Load CLIP");
    vae = [node("VAELoader", { vae_name: c.vae }, "Load VAE"), 0];
    const ms = { model: [u, 0], shift: +c.shift || 3 };
    if (c.auraSampling) ms.sampling = c.auraSampling;
    model = [node("ModelSamplingAuraFlow", ms, "ModelSamplingAuraFlow"), 0];
    clip = [cl, 0];
  } else if (c.loader === "unet") {
    const u = node("UNETLoader", { unet_name: c.unet, weight_dtype: c.weightDtype || "default" }, "Load Diffusion Model");
    const cl = node("DualCLIPLoader", { clip_name1: c.clip1, clip_name2: c.clip2, type: c.clipType || "flux" }, "Load CLIPs");
    model = [u, 0]; clip = [cl, 0];
    vae = [node("VAELoader", { vae_name: c.vae }, "Load VAE"), 0];
  } else {
    const ck = node("CheckpointLoaderSimple", { ckpt_name: c.ckpt }, "Load Checkpoint");
    model = [ck, 0]; clip = [ck, 1]; vae = [ck, 2];
    if (c.vae) vae = [node("VAELoader", { vae_name: c.vae }, "Load VAE"), 0];
  }
  for (const l of c.loras || []) {
    if (!l.name || l.enabled === false) continue;
    const id = node("LoraLoader", { model, clip, lora_name: l.name, strength_model: +l.model, strength_clip: +l.clip }, `LoRA ${l.name}`);
    model = [id, 0]; clip = [id, 1];
  }
  if (+c.clipSkip > 1 && c.loader === "checkpoint") clip = [node("CLIPSetLastLayer", { clip, stop_at_clip_layer: -Math.round(+c.clipSkip) }, "CLIP Skip"), 0];
  let pos = [node("CLIPTextEncode", { text: p.positive, clip }, "Positive"), 0];
  // Z-Image Turbo is CFG-distilled: negative = zeroed-out positive (as in the reference workflow)
  const neg = single ? [node("ConditioningZeroOut", { conditioning: pos }, "Conditioning Zero Out"), 0] : [node("CLIPTextEncode", { text: flux ? "" : p.negative, clip }, "Negative"), 0];
  let cfgScale = +p.cfg;
  if (flux) { pos = [node("FluxGuidance", { conditioning: pos, guidance: +p.cfg }, "Flux Guidance"), 0]; cfgScale = 1; }

  let latent, denoise = 1;
  if (c.mode === "img2img" && p.initImage) {
    const li = node("LoadImage", { image: p.initImage }, "Init image (sprite)");
    const sc = node("ImageScale", { image: [li, 0], upscale_method: "nearest-exact", width: +p.width, height: +p.height, crop: "center" }, "Scale init");
    latent = [node("VAEEncode", { pixels: [sc, 0], vae }, "Encode init"), 0];
    if (+c.batch > 1) latent = [node("RepeatLatentBatch", { samples: latent, amount: +c.batch }, "Batch"), 0];
    denoise = +c.denoise;
  } else {
    latent = [node(flux || sd3 || single ? "EmptySD3LatentImage" : "EmptyLatentImage", { width: +p.width, height: +p.height, batch_size: +c.batch || 1 }, "Empty Latent"), 0];
  }
  let samples = [node("KSampler", { model, positive: pos, negative: neg, latent_image: latent, seed: +p.seed, steps: +p.steps, cfg: cfgScale, sampler_name: p.sampler, scheduler: p.scheduler, denoise }, "KSampler"), 0];
  if (c.hires) {
    const up = node("LatentUpscaleBy", { samples, upscale_method: "nearest-exact", scale_by: +c.hiresScale }, "Hires upscale");
    samples = [node("KSampler", { model, positive: pos, negative: neg, latent_image: [up, 0], seed: +p.seed, steps: Math.max(8, Math.round(+p.steps / 2)), cfg: cfgScale, sampler_name: p.sampler, scheduler: p.scheduler, denoise: +c.hiresDenoise }, "Hires KSampler"), 0];
  }
  let img = [node("VAEDecode", { samples, vae }, "VAE Decode"), 0];
  // Manga Studio's face-detail pass: every detected face re-drawn in a 768 px crop (Impact Pack + Subpack, face_yolov8m.pt)
  if (c.faceDetail) {
    const det = node("UltralyticsDetectorProvider", { model_name: "bbox/face_yolov8m.pt" }, "Face detector");
    img = [node("FaceDetailer", {
      image: img, model, clip, vae, guide_size: 768, guide_size_for: true, max_size: 1024, seed: +p.seed, steps: Math.max(8, Math.round(+p.steps * 0.7)), cfg: cfgScale,
      sampler_name: p.sampler, scheduler: p.scheduler, positive: pos, negative: neg, denoise: +c.faceDenoise || 0.4, feather: 5, noise_mask: true, force_inpaint: true,
      bbox_threshold: 0.5, bbox_dilation: 10, bbox_crop_factor: 3, sam_detection_hint: "center-1", sam_dilation: 0, sam_threshold: 0.93, sam_bbox_expansion: 0,
      sam_mask_hint_threshold: 0.7, sam_mask_hint_use_negative: "False", drop_size: 24, bbox_detector: [det, 0], wildcard: "", cycle: 1,
    }, "Face detail"), 0];
  }
  // true greyscale (luma) from core nodes, for black & white manga styles
  if (c.greyscale) {
    const ch = Object.fromEntries(["red", "green", "blue"].map((k) => [k, [node("MaskToImage", { mask: [node("ImageToMask", { image: img, channel: k }, `${k} channel`), 0] }, `${k} channel`), 0]]));
    const rg = node("ImageBlend", { image1: ch.red, image2: ch.green, blend_factor: 0.6625, blend_mode: "normal" }, "R·0.299 + G·0.587");
    img = [node("ImageBlend", { image1: [rg, 0], image2: ch.blue, blend_factor: 0.114, blend_mode: "normal" }, "+ B·0.114 → greyscale"), 0];
  }
  node(c.save ? "SaveImage" : "PreviewImage", c.save ? { images: img, filename_prefix: c.prefix || "Heroloom" } : { images: img }, c.save ? "Save Image" : "Preview Image");
  return wf;
}

export const PLACEHOLDERS = ["POSITIVE", "NEGATIVE", "SEED", "STEPS", "CFG", "WIDTH", "HEIGHT", "SAMPLER", "SCHEDULER", "DENOISE", "CHECKPOINT", "BATCH", "PREFIX", "INIT_IMAGE", "POSE_IMAGE", "REF_IMAGE", "END_IMAGE", "DESCRIPTION"];
/** Reference-image placeholders a workflow can ask for (besides %INIT_IMAGE%, which is always the sprite preview). */
export const IMAGE_SLOTS = {
  POSE_IMAGE: { label: "Pose reference", hint: "Any image of a person in the pose you want (photo, drawing, mannequin). A pose skeleton is extracted from it." },
  REF_IMAGE: { label: "Character / face reference", hint: "An earlier render of this character (gallery → 👤) or any portrait: its face and look are carried over." },
  END_IMAGE: { label: "End frame", hint: "The last frame of a video (first + last frame workflows): e.g. the same character in another pose." },
};
const ALIASES = { PROMPT: "POSITIVE", POSITIVE_PROMPT: "POSITIVE", POS: "POSITIVE", TEXT: "POSITIVE", NEGATIVE_PROMPT: "NEGATIVE", NEG: "NEGATIVE", SAMPLER_NAME: "SAMPLER", FILENAME_PREFIX: "PREFIX", IMAGE: "INIT_IMAGE", POSE: "POSE_IMAGE", CONTROL_IMAGE: "POSE_IMAGE", FACE_IMAGE: "REF_IMAGE", REFERENCE_IMAGE: "REF_IMAGE", START_IMAGE: "REF_IMAGE", LAST_IMAGE: "END_IMAGE", END_FRAME: "END_IMAGE", CKPT: "CHECKPOINT", BATCH_SIZE: "BATCH", GUIDANCE: "CFG", NOISE_SEED: "SEED" };

/**
 * Fill a user-supplied API-format workflow. Supports %PLACEHOLDER% strings anywhere; when the
 * workflow has none, falls back to patching the usual nodes (KSampler*, the CLIPTextEncode nodes
 * wired to its positive/negative inputs, Empty*LatentImage, SaveImage, CheckpointLoaderSimple).
 */
export function fillWorkflow(json, values, { overrideSampling = false } = {}) {
  const wf = typeof json === "string" ? JSON.parse(json) : JSON.parse(JSON.stringify(json));
  if (wf.nodes && wf.links) throw new Error("This is a UI-format workflow. In ComfyUI use Workflow → Export (API) and paste that instead.");
  const numeric = new Set(["SEED", "STEPS", "CFG", "WIDTH", "HEIGHT", "DENOISE", "BATCH"]);
  const canon = (name) => { const u = name.toUpperCase(); return ALIASES[u] || u; };
  const used = new Set();
  const handled = new Set(); // "nodeId.input" set by a placeholder
  for (const [id, nd] of Object.entries(wf)) {
    const walk = (o, top) => {
      for (const k of Object.keys(o)) {
        const v = o[k];
        if (typeof v === "string") {
          const whole = v.match(/^%([A-Za-z_]+)%$/);
          if (whole && canon(whole[1]) in values) { const c = canon(whole[1]); o[k] = numeric.has(c) ? +values[c] : values[c]; used.add(c); if (top) handled.add(`${id}.${k}`); }
          else if (/%[A-Za-z_]+%/.test(v)) o[k] = v.replace(/%([A-Za-z_]+)%/g, (m, name) => { const c = canon(name); if (!(c in values)) return m; used.add(c); if (top) handled.add(`${id}.${k}`); return String(values[c]); });
        } else if (v && typeof v === "object" && !Array.isArray(v)) walk(v, false);
      }
    };
    if (nd?.inputs) walk(nd.inputs, true);
  }

  // auto-patch whatever placeholders did not cover
  let patched = 0;
  const set = (id, key, val) => {
    if (val === undefined || val === "" || (typeof val === "number" && Number.isNaN(val))) return;
    if (handled.has(`${id}.${key}`)) return;
    if (wf[id]?.inputs && key in wf[id].inputs && !Array.isArray(wf[id].inputs[key])) { wf[id].inputs[key] = val; patched++; }
  };
  const textNode = (ref) => {
    let cur = ref;
    for (let i = 0; i < 6 && Array.isArray(cur); i++) {
      const x = wf[cur[0]]; if (!x) return null;
      if ("text" in (x.inputs || {}) && !Array.isArray(x.inputs.text)) return cur[0];
      cur = x.inputs?.conditioning || x.inputs?.conditioning_1 || x.inputs?.positive;
    }
    return null;
  };
  for (const [id, nd] of Object.entries(wf)) {
    const t = nd.class_type || "";
    if (/^KSampler/.test(t) || t === "SamplerCustom" || t === "RandomNoise") {
      if (!used.has("SEED")) { set(id, "seed", +values.SEED); set(id, "noise_seed", +values.SEED); }
      if (overrideSampling) {
        set(id, "steps", +values.STEPS); set(id, "cfg", +values.CFG);
        set(id, "sampler_name", values.SAMPLER); set(id, "scheduler", values.SCHEDULER);
      }
      if (!used.has("POSITIVE") && nd.inputs) {
        const pid = textNode(nd.inputs.positive), nid = textNode(nd.inputs.negative);
        if (pid) set(pid, "text", values.POSITIVE);
        if (nid && nid !== pid && !used.has("NEGATIVE")) set(nid, "text", values.NEGATIVE);
      }
    }
    if (/^Empty.*LatentImage$/.test(t) && !used.has("WIDTH")) { set(id, "width", +values.WIDTH); set(id, "height", +values.HEIGHT); set(id, "batch_size", +values.BATCH); }
    if (t === "LoadImage" && values.INIT_IMAGE && !used.has("INIT_IMAGE")) set(id, "image", values.INIT_IMAGE);
  }
  if (!used.size && !patched) throw new Error("No %placeholders% and no recognizable KSampler / CLIPTextEncode nodes found in the workflow.");
  return { workflow: wf, mode: used.size ? (patched ? "placeholders + auto-patch" : "placeholders") : "auto-patch", patched: used.size + patched, used: [...used] };
}

// ------------------------------------------------------------------ per-node overrides
/** stable key per node: ids for user workflows, titles for the generated built-in graph (ids shift with LoRAs) */
export function nodeKeys(wf, mode) {
  const keys = {}, seen = {};
  for (const [id, nd] of Object.entries(wf)) {
    if (mode !== "builtin") { keys[id] = id; continue; }
    const base = nd._meta?.title || nd.class_type;
    seen[base] = (seen[base] || 0) + 1;
    keys[id] = seen[base] > 1 ? `${base} #${seen[base]}` : base;
  }
  return keys;
}
export const isLink = (v) => Array.isArray(v) && v.length === 2 && typeof v[0] === "string" && Number.isInteger(v[1]);
/** apply {nodeKey: {input: value}} overrides; returns count applied */
export function applyOverrides(wf, overrides, mode) {
  if (!overrides) return 0;
  const keys = nodeKeys(wf, mode);
  let n = 0;
  for (const [id, nd] of Object.entries(wf)) {
    const o = overrides[keys[id]];
    if (!o || !nd.inputs) continue;
    for (const [k, v] of Object.entries(o)) if (!isLink(nd.inputs[k])) { nd.inputs[k] = v; n++; }
  }
  return n;
}
/** input spec from object_info → {kind, options?, min?, max?, step?, multiline?} */
export function inputSpec(raw, classType, input) {
  const def = raw?.[classType]?.input;
  const spec = def?.required?.[input] || def?.optional?.[input];
  if (!spec) return null;
  const [t, o = {}] = spec;
  if (Array.isArray(t)) return { kind: "combo", options: t };
  if (t === "COMBO") return { kind: "combo", options: o.options || [] };
  if (t === "INT" || t === "FLOAT") return { kind: "number", int: t === "INT", min: o.min, max: o.max, step: o.step ?? (t === "INT" ? 1 : o.round || 0.01) };
  if (t === "BOOLEAN") return { kind: "bool" };
  if (t === "STRING") return { kind: "string", multiline: !!o.multiline };
  return { kind: "other", type: t };
}
