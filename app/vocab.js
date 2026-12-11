// Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
// Descriptive vocabulary: maps the raw LPC catalog (slot type_names, item names, palette keys, animations) to
// natural-language phrases and Stable Diffusion tags.
//
// All DATA lives in content/<kind>/*.json (+ content/llm-tasks/*.md) and is compiled to data/content.json by
// scripts/build-content.mjs. The exports below are live containers that applyContent() fills in place, so modules
// can import them once and always see the current content. Only logic (and BODY_TYPE_INFO, which the generator's
// safety rules depend on) stays in code.

// ------------------------------------------------------------------ containers (filled by applyContent)
export const GROUPS = [];            // [{ id, label, icon }]
export const SLOTS = {};             // type_name → { label, group, noun, prob, nounWords, parent }
export const CHILD_OF = {};          // child slot → parent slot
export const EXPRESSIONS = {};       // id → [prose, tags]
export const POSES = {};             // animation id → [prose, tags]
export const DIRECTIONS = {};        // up/down/left/right → [prose, tags]
export const ART_STYLES = {};        // id → { label, tags, prose, neg }
export const FRAMINGS = {};
export const BACKGROUNDS = {};
export const LIGHTING = {};
export const COLOR_MOODS = {};
export const CAMERAS = {};
export const STYLE_MODIFIERS = {};   // id → { label, options: { id: { label, tags } } }
export const MODELS = {};
export const NEG_PRESETS = {};
export const EMBEDDINGS = [];         // names
export const THEMES = {};            // id → { label, slots: { slot: RegExp } }
export const SIZE_PRESETS = [];       // [{ group, sizes: [[w, h]] }]
export const TRAITS = {};            // id → { label, section, options: { id: { label, prose, tags, neg } } }
export const ROLES = [];              // role strings
export const CHARACTER_PRESETS = {}; // id → { name, description, state }
export const COMFY_PRESETS = {};     // id → { name, desc, match: { k: RegExp }, loras: [{ re, model, clip }], file, comfy, prompt }
export const LLM_TASKS = {};         // id → { label, hint, output, schema, join, apply, input, system, template, … }
export const WORKFLOWS = [];          // [{ file, name, description, family, mode, recommended, requires, classes, placeholders, … }]
export const CONTENT = { system: "", sources: {}, stats: {}, loaded: false };

const ITEM_PHRASE = {};
const HAIR_PHRASE = {};
const HAIR_RULES = [];               // [[RegExp, tag]]
const SPECIES = [];                  // [[RegExp, species, tag, anthro]]
const COLOR_WORDS = {};
const SKIN_WORDS = {};
const SKIN_TAGS = {};
const NAMED = {};

const reset = (o) => { if (Array.isArray(o)) o.length = 0; else for (const k of Object.keys(o)) delete o[k]; return o; };
const re = (src) => new RegExp(src, "i");

/** Fill every container from a compiled data/content.json object. Safe to call again (hot reload). */
export function applyContent(content) {
  const K = content?.kinds || {};
  const kind = (name) => K[name] || {};
  const pair = (target, src) => { reset(target); for (const [id, e] of Object.entries(src)) target[id] = [e.prose, e.tags]; };
  const copy = (target, src) => { reset(target); for (const [id, { order, ...e }] of Object.entries(src)) target[id] = e; };

  reset(GROUPS).push(...Object.entries(kind("groups")).map(([id, g]) => ({ id, label: g.label, icon: g.icon || "" })));
  reset(SLOTS); reset(CHILD_OF);
  for (const [id, s] of Object.entries(kind("slots"))) {
    SLOTS[id] = { label: s.label, group: s.group, noun: s.noun || "", prob: s.prob ?? 0.3, nounWords: s.nounWords || null, parent: s.parent || null };
    if (s.parent) CHILD_OF[id] = s.parent;
  }
  pair(EXPRESSIONS, kind("expressions"));
  pair(POSES, kind("poses"));
  pair(DIRECTIONS, kind("directions"));
  copy(ART_STYLES, kind("styles"));
  copy(FRAMINGS, kind("framings"));
  copy(BACKGROUNDS, kind("backgrounds"));
  copy(LIGHTING, kind("lighting"));
  copy(COLOR_MOODS, kind("color-moods"));
  copy(CAMERAS, kind("cameras"));
  copy(STYLE_MODIFIERS, kind("style-modifiers"));
  copy(MODELS, kind("models"));
  copy(NEG_PRESETS, kind("negative-presets"));
  reset(EMBEDDINGS).push(...Object.keys(kind("embeddings")));
  reset(THEMES);
  for (const [id, t] of Object.entries(kind("themes"))) THEMES[id] = { label: t.label, slots: Object.fromEntries(Object.entries(t.slots).map(([s, r]) => [s, re(r)])) };
  reset(SIZE_PRESETS).push(...Object.values(kind("sizes")).map((s) => ({ group: s.group, sizes: s.sizes })));
  copy(TRAITS, kind("traits"));
  reset(ROLES).push(...Object.values(kind("roles")).map((r) => r.label));
  copy(CHARACTER_PRESETS, kind("character-presets"));
  reset(COMFY_PRESETS);
  for (const [id, p] of Object.entries(kind("comfy-presets"))) {
    COMFY_PRESETS[id] = { ...p, match: Object.fromEntries(Object.entries(p.match || {}).map(([k, r]) => [k, re(r)])), loras: p.loras?.map((l) => ({ re: re(l.match), model: l.model ?? 1, clip: l.clip ?? 1 })) };
  }
  copy(LLM_TASKS, kind("llm-tasks"));
  reset(WORKFLOWS).push(...(content?.workflows || []));

  Object.assign(reset(ITEM_PHRASE), kind("item-phrases"));
  Object.assign(reset(HAIR_PHRASE), kind("hair-phrases"));
  reset(HAIR_RULES).push(...Object.values(kind("hair-tags")).map((r) => [re(r.match), r.tags]));
  reset(SPECIES).push(...Object.values(kind("species")).map((s) => [re(s.match), s.species, s.tag, !!s.anthro]));
  Object.assign(reset(COLOR_WORDS), kind("color-words"));
  Object.assign(reset(SKIN_WORDS), kind("skin-words"));
  Object.assign(reset(SKIN_TAGS), kind("skin-tags"));
  Object.assign(reset(NAMED), kind("named-colors"));

  CONTENT.system = content?.system || "";
  CONTENT.sources = content?.sources || {};
  CONTENT.stats = content?.stats || {};
  CONTENT.loaded = true;
}

// ------------------------------------------------------------------ slots
export function slotInfo(typeName, fallbackTop) {
  if (SLOTS[typeName]) return SLOTS[typeName];
  const top = { arms: "arms", body: "body", feet: "feet", hair: "hair", head: "head", headwear: "headwear", legs: "legs", tools: "gear", torso: "torso", weapons: "gear" }[fallbackTop] || "extras";
  return { label: titleCase(typeName.replace(/_/g, " ")), group: top, noun: "", prob: 0.1, nounWords: null, parent: null };
}

// ------------------------------------------------------------------ helpers
export const titleCase = (s) => s.replace(/\b\w/g, (c) => c.toUpperCase());
export const cap = (s) => (s ? s[0].toUpperCase() + s.slice(1) : s);

export function article(phrase) {
  if (!phrase) return "";
  // plural / mass nouns take no article
  if (/(glasses|shades|pants|leggings|boots|shoes|gloves|bracers|cuffs|earrings|horns|fins|ears|hooves|sandals|slippers|socks|suspenders|overalls|bandages|sleeves|straps|buckles|ghillies|shorts|pantaloons|hose|wings|pauldrons|epaulets|tears|wrinkles|eyebrows|greaves|sabatons|toes|arrows|ammunition|chainmail|armour|pockets|lapels|spots|edging|texture|trim)$/i.test(phrase)) return phrase;
  return (/^[aeiou]/i.test(phrase) && !/^(one|uni|eu|u[bcfhjkqrst][aeiou])/i.test(phrase) ? "an " : "a ") + phrase;
}

export function listJoin(arr, conj = "and") {
  const a = arr.filter(Boolean);
  if (a.length <= 1) return a[0] || "";
  if (a.length === 2) return `${a[0]} ${conj} ${a[1]}`;
  return `${a.slice(0, -1).join(", ")}, ${conj} ${a[a.length - 1]}`;
}

// ------------------------------------------------------------------ item phrases (content/item-phrases)
export function cleanName(name) {
  let s = name.toLowerCase();
  s = s.replace(/\(alt colors\)/g, "").replace(/\balt\b/g, "").replace(/\brevised\b/g, "").replace(/\boriginal\b/g, "");
  s = s.replace(/w\//g, "with ").replace(/\bxlong\b/g, "extra-long").replace(/\btshirt\b/g, "t-shirt");
  s = s.replace(/\blongsleeves?\b/g, "long-sleeved").replace(/\bshortsleeves?\b/g, "short-sleeved");
  s = s.replace(/\bvneck\b/g, "v-neck");
  s = s.replace(/\b\d+\b/g, "").replace(/\s+/g, " ").trim();
  return s;
}

/** noun phrase for an item (no color, no article). */
export function itemPhrase(item) {
  const key = `${item.type_name}:${item.name}`;
  if (key in ITEM_PHRASE) return ITEM_PHRASE[key];
  if (item.name in ITEM_PHRASE) return ITEM_PHRASE[item.name];
  const slot = SLOTS[item.type_name] || {};
  let p = cleanName(item.name);
  if (item.type_name === "shield_pattern") return `heraldic ${p.replace(/^revised_/, "").replace(/_/g, " ")} design`;
  if (/^(long-sleeved|short-sleeved|sleeveless)( |$)/.test(p) && item.type_name === "clothes") {
    const rest = p.replace(/^(long-sleeved|short-sleeved|sleeveless)\s*/, "");
    return `${rest ? rest + " " : ""}${p.match(/^(long-sleeved|short-sleeved|sleeveless)/)[0]} shirt`.trim();
  }
  if (/^(mustache)$/.test(p)) return "mustache";
  if (item.type_name === "clothes") p = p.replace(/^(t-shirt|polo) (.+)$/, "$2 $1");
  const words = slot.nounWords || (slot.noun ? [slot.noun] : []);
  if (slot.noun && !words.some((w) => p.includes(w))) p = `${p} ${slot.noun}`;
  return p.trim();
}

// ------------------------------------------------------------------ hair (content/hair-tags, content/hair-phrases)
export function hairTags(item) {
  const n = item.name.toLowerCase();
  const tags = [];
  for (const [rx, t] of HAIR_RULES) if (rx.test(n) && !tags.includes(t)) tags.push(t);
  if (!tags.some((t) => /long|short|bob|cut|afro|balding|shoulder/.test(t))) {
    if (/\/?long|xlong/.test(item.category.join("/"))) tags.push("long hair");
    else if (/short/.test(item.category.join("/"))) tags.push("short hair");
  }
  return tags;
}
export function hairPhrase(item) {
  let n = cleanName(item.name);
  const side = n.match(/^(left|right) /);
  if (side) return `${n.slice(side[0].length).replace(/\bbang\b/, "fringe")} lock falling on the ${side[1]}`;
  if (/ extra-long$/.test(n)) n = "extra-long " + n.replace(/ extra-long$/, "");
  if (HAIR_PHRASE[n]) return HAIR_PHRASE[n];
  return /hair|cut|style|braid|bun|knot|tail|locks|afro|mohawk|fade|curls|bangs|twists|cornrows/.test(n) ? n : `${n} hairstyle`;
}

// ------------------------------------------------------------------ species from head (content/species)
export function speciesFromHead(item) {
  if (!item) return { species: "human", tag: "human", anthro: false, mods: [] };
  const n = item.name.toLowerCase();
  for (const [rx, species, tag, anthro] of SPECIES) if (rx.test(n)) {
    const mods = [];
    if (/elderly/.test(n)) mods.push("elderly");
    if (/plump/.test(n)) mods.push("plump-faced");
    if (/gaunt/.test(n)) mods.push("gaunt");
    if (/small/.test(n)) mods.push("small-featured");
    if (/child/.test(n)) mods.push("young");
    return { species, tag, anthro, mods };
  }
  return { species: cleanName(item.name), tag: cleanName(item.name), anthro: false, mods: [] };
}

// Kept in code: the generator's age/safety rules (forced SFW negatives for child/teen) depend on these.
export const BODY_TYPE_INFO = {
  male: { noun: "man", gender: "masculine", sdSubject: "1boy", age: "adult", build: "" },
  female: { noun: "woman", gender: "feminine", sdSubject: "1girl", age: "adult", build: "" },
  muscular: { noun: "man", gender: "masculine", sdSubject: "1boy", age: "adult", build: "muscular, broad-shouldered" },
  pregnant: { noun: "woman", gender: "feminine", sdSubject: "1girl", age: "adult", build: "visibly pregnant" },
  teen: { noun: "teenager", gender: "", sdSubject: "", age: "teen", build: "slim, youthful" },
  child: { noun: "child", gender: "", sdSubject: "", age: "child", build: "small, child-sized" },
};

// ------------------------------------------------------------------ colours (content/color-words, skin-words, skin-tags, named-colors)
export function colorWord(name) {
  if (!name) return "";
  if (COLOR_WORDS[name] !== undefined) return COLOR_WORDS[name];
  return name.replace(/^(fur|base)_/, "").replace(/_/g, " ").replace(/^(light|dark|pale|deep|bright)(?=[a-z])/, "$1 ");
}
/** "fair skin", "brown fur", "blue skin" … */
export function skinPhrase(name, anthro) {
  if (!name) return "";
  if (name.startsWith("fur_")) return `${colorWord(name)} fur`;
  const w = SKIN_WORDS[name] || colorWord(name);
  return `${w} ${anthro ? "skin and hide" : "skin"}`;
}
export function skinTag(name) {
  if (!name) return "";
  if (name.startsWith("fur_")) return `${colorWord(name)} fur`;
  return SKIN_TAGS[name] || `${SKIN_WORDS[name] || colorWord(name)} skin`;
}

const hexRgb = (h) => { const n = parseInt(h.replace("#", ""), 16); return [(n >> 16) & 255, (n >> 8) & 255, n & 255]; };
export function nearestColorName(hex) {
  const [r, g, b] = hexRgb(hex);
  let best = "", bd = Infinity;
  for (const [name, h] of Object.entries(NAMED)) {
    const [R, G, B] = hexRgb(h);
    const d = (r - R) ** 2 * 0.3 + (g - G) ** 2 * 0.59 + (b - B) ** 2 * 0.11;
    if (d < bd) { bd = d; best = name; }
  }
  return best;
}

// ------------------------------------------------------------------ expressions (content/expressions)
export function expressionFor(item) {
  if (!item) return null;
  const k = item.name.toLowerCase().replace(/ alt$/, "");
  return EXPRESSIONS[k] || [cleanName(item.name), cleanName(item.name)];
}

// ------------------------------------------------------------------ sizes
export function sizeLabel(w, h) {
  const g = (a, b) => (b ? g(b, a % b) : a), d = g(w, h);
  return `${w}×${h} · ${w / d}:${h / d} · ${((w * h) / 1e6).toFixed(2)} MP`;
}

// ------------------------------------------------------------------ prompt templates (content/llm-tasks/*.md)
/**
 * Tiny Mustache-like renderer used for LLM task prompts.
 *   {{name}}                         value (objects are JSON-stringified)
 *   {{#if name}}…{{else}}…{{/if}}    conditional (nestable); {{#unless name}}…{{/unless}} is the inverse
 *   {{a.b}}                          dotted paths
 */
/** The style-modifier selects the scene's art style offers: [{ id, label, options }]. */
export function styleModifierGroups(scene) {
  return (ART_STYLES[scene.style]?.modifiers || []).filter((m) => STYLE_MODIFIERS[m]).map((m) => ({ id: m, ...STYLE_MODIFIERS[m] }));
}

/** Tags of the chosen style-modifier options, in the order the style lists them. */
export function styleModifierTags(scene) {
  return styleModifierGroups(scene).map((g) => g.options[scene.styleMods?.[g.id]]?.tags).filter(Boolean);
}

export function renderTemplate(tpl, vars) {
  const get = (path) => path.split(".").reduce((o, k) => (o == null ? undefined : o[k]), vars);
  const truthy = (v) => (Array.isArray(v) ? v.length > 0 : !!v);
  let s = tpl, prev;
  const block = /\{\{#(if|unless)\s+([\w.]+)\s*\}\}((?:(?!\{\{#(?:if|unless)\s)[\s\S])*?)\{\{\/\1\}\}/g;
  do {
    prev = s;
    s = s.replace(block, (_, kind, name, body) => {
      const [yes, no = ""] = body.split(/\{\{else\}\}/);
      const ok = truthy(get(name)) === (kind === "if");
      return ok ? yes : no;
    });
  } while (s !== prev);
  return s.replace(/\{\{\s*([\w.]+)\s*\}\}/g, (_, name) => {
    const v = get(name);
    return v == null ? "" : typeof v === "object" ? JSON.stringify(v, null, 2) : String(v);
  }).replace(/\n{3,}/g, "\n\n").trim();
}
