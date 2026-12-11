// Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
// Story features adapted from Manga Studio: comic-script panels → character state, voice delivery per bubble type,
// and the varied shots of a character-LoRA training set. Pure (no DOM), so the UI and the Node tests share it.
import * as V from "./vocab.js";
import { describe, buildPrompts } from "./generator.js";

const clone = (o) => JSON.parse(JSON.stringify(o));

// ------------------------------------------------------------------ comic script → panels
/** shot sizes the comic-page task may use → framing ids (content/framings) */
export const SHOTS = {
  "extreme close-up": "extreme-closeup", "close-up": "portrait", "medium close-up": "medium-closeup", "medium shot": "upper",
  "cowboy shot": "cowboy", "full body": "full", "wide shot": "wide", "establishing shot": "establishing",
};
/** camera angles → camera ids (content/cameras) */
export const ANGLES = {
  "eye level": "eye", "low angle": "low", "high angle": "high", "bird's eye": "birds-eye", "worm's eye": "worms-eye",
  "dutch angle": "dutch", "over the shoulder": "over-shoulder", "from behind": "behind", "profile": "profile",
};
export const BUBBLE_TYPES = ["speech", "thought", "shout", "whisper", "narration"];

/** first id that exists in the table, so a pack that disables an entry never breaks a panel */
const pick = (table, id, fallback) => (table[id] ? id : fallback);

/**
 * The character state for one panel: framing from the shot, camera from the angle, the expression as the mood,
 * action + visual description as extra prompt text, and the location as a custom background.
 */
export function panelState(state, panel = {}) {
  const s = clone(state);
  const shot = SHOTS[String(panel.shot || "").toLowerCase()], angle = ANGLES[String(panel.angle || "").toLowerCase()];
  if (shot) s.scene.framing = pick(V.FRAMINGS, shot, s.scene.framing);
  if (angle) s.scene.camera = pick(V.CAMERAS, angle, s.scene.camera);
  if (panel.expression) s.scene.mood = String(panel.expression).trim();
  if (panel.location) { s.scene.background = "custom"; s.scene.bgCustom = String(panel.location).trim(); }
  const extra = [panel.action, panel.desc].map((x) => String(x || "").trim()).filter(Boolean).join(", ");
  if (extra) s.prompt.posExtra = [extra, s.prompt.posExtra].filter((x) => x && x.trim()).join(", ");
  return s;
}

/** prompts for one panel (ignores stored AI prompts: a panel is always built from the sheet) */
export function panelPrompts(ix, state, panel) {
  const s = panelState(state, panel);
  const desc = describe(ix, s);
  return { state: s, desc, prompts: buildPrompts(ix, s, desc) };
}

/** Tidy a model's script: keep panels with something to draw, drop empty bubbles and SFX (small models emit them). */
export function cleanScript(d) {
  if (!d || !Array.isArray(d.panels)) return null;
  const panels = d.panels.filter((p) => p && typeof p === "object").map((p) => ({
    ...p,
    bubbles: (Array.isArray(p.bubbles) ? p.bubbles : []).filter((b) => b && String(b.text || "").trim())
      .map((b) => ({ speaker: String(b.speaker || ""), type: BUBBLE_TYPES.includes(b.type) ? b.type : "speech", text: String(b.text).trim() })),
    sfx: (Array.isArray(p.sfx) ? p.sfx : []).map((x) => String(x || "").trim()).filter(Boolean),
  }));
  return panels.length ? { ...d, panels } : null;
}

// ------------------------------------------------------------------ voice delivery (Manga Studio's VoiceBox hints)
export const DELIVERY = {
  speech: "", thought: "quiet inner monologue, reflective, close to the microphone",
  shout: "shouting, loud and intense", whisper: "whispering, soft and breathy", narration: "calm storyteller narration, even pace",
};
/** Voicebox instruct for a bubble: the character's voice direction plus the bubble type's delivery */
export const deliveryFor = (type, direction = "") => [direction, DELIVERY[type] || ""].map((x) => x.trim()).filter(Boolean).join(". ");

/** every spoken line of a script in reading order: [{ panel, bubble, type, text, narrator }] */
export function scriptLines(script, name = "") {
  const me = name.trim().toLowerCase();
  const out = [];
  (script?.panels || []).forEach((p, pi) => (p.bubbles || []).forEach((b, bi) => {
    const sp = String(b.speaker || "").trim().toLowerCase();
    const narrator = b.type === "narration" || !!(sp && me && sp !== me && !/^(me|self|character|hero)$/.test(sp));
    out.push({ panel: pi, bubble: bi, type: b.type, text: b.text, speaker: b.speaker || "", narrator });
  }));
  return out;
}

// ------------------------------------------------------------------ character-LoRA training set
// The character is drawn in varied shots, angles, expressions, poses and backgrounds. Captions name only what should
// stay changeable; the trigger word absorbs the identity (Manga Studio's recipe).
const TRAIN_SHOTS = [["portrait", 1024, 1024], ["upper", 896, 1152], ["cowboy", 832, 1216], ["full", 832, 1216]];
const TRAIN_ANGLES = ["front view, looking at viewer", "three-quarter view", "from side, profile", "looking to the side", "from above", "from below", "looking back"];
const TRAIN_EXPR = ["neutral expression", "smiling", "angry", "surprised", "sad", "determined", "laughing", "embarrassed, blush", "serious", "worried"];
const TRAIN_BG = ["simple background, white background", "simple background, grey background", "outdoors", "indoors"];
const TRAIN_POSE = ["standing", "arms crossed", "hand on hip", "sitting", "walking", "pointing", "hands at sides"];

/** a LoRA trigger word from the name: lower-case letters/digits, ≤ 12 chars, + "_hl" */
export const autoTrigger = (name) => `${(name || "char").toLowerCase().replace(/[^a-z0-9]/g, "").slice(0, 12) || "char"}_hl`;
export const cleanTrigger = (t) => String(t || "").toLowerCase().replace(/[^a-z0-9_]/g, "");

/** n variations → [{ state, width, height, caption, vary }] */
export function trainVariants(ix, state, n, trigger) {
  const out = [];
  const a = describe(ix, state).analysis;
  const g = ["child", "teen"].includes(a.age) ? "" : a.gender === "feminine" ? "1girl" : a.gender === "masculine" ? "1boy" : "";
  for (let i = 0; i < n; i++) {
    const [framing, width, height] = TRAIN_SHOTS[i % 4];
    const angle = TRAIN_ANGLES[(i * 3 + Math.floor(i / 4)) % TRAIN_ANGLES.length];
    const expr = TRAIN_EXPR[(i * 7) % TRAIN_EXPR.length];
    const bg = TRAIN_BG[(i + Math.floor(i / 4)) % TRAIN_BG.length];
    const pose = i % 4 === 0 ? "" : TRAIN_POSE[(i * 5) % TRAIN_POSE.length];
    const s = clone(state);
    s.scene.framing = pick(V.FRAMINGS, framing, s.scene.framing);
    s.scene.camera = pick(V.CAMERAS, "eye", s.scene.camera);
    s.scene.mood = expr;
    s.scene.background = "custom"; s.scene.bgCustom = bg;
    s.prompt.posExtra = [angle, pose, "solo", s.prompt.posExtra].filter((x) => x && x.trim()).join(", ");
    s.prompt.width = width; s.prompt.height = height;
    const shotTag = V.FRAMINGS[s.scene.framing]?.tags || framing;
    const vary = [shotTag, angle, expr, pose, bg].filter(Boolean).join(", ");
    out.push({ state: s, width, height, vary, caption: [cleanTrigger(trigger), g, "solo", vary].filter(Boolean).join(", ") });
  }
  return out;
}

/** kohya sd-scripts dataset config for img/ (read by scripts/lora_train.py; paths are filled in there) */
export function datasetToml({ resolution = 1024, repeats = 10 } = {}) {
  return ["[general]", "shuffle_caption = false", "caption_extension = '.txt'", "keep_tokens = 1", "",
    "[[datasets]]", `resolution = ${resolution}`, "batch_size = 1", "enable_bucket = true", "min_bucket_reso = 512", "max_bucket_reso = 1536", "bucket_no_upscale = true", "",
    "  [[datasets.subsets]]", "  image_dir = 'img'", `  num_repeats = ${repeats}`, ""].join("\n");
}
/** default steps for n images (Manga Studio: 60 per image, 600–2000) */
export const trainSteps = (n) => Math.max(600, Math.min(2000, n * 60));
