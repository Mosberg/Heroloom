// Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
// Turns a character state into descriptions and Stable Diffusion prompts.
import {
  SLOTS, CHILD_OF, itemPhrase, hairPhrase, hairTags, speciesFromHead, BODY_TYPE_INFO, colorWord, skinPhrase, skinTag,
  nearestColorName, expressionFor, POSES, DIRECTIONS, ART_STYLES, FRAMINGS, BACKGROUNDS, LIGHTING, COLOR_MOODS,
  CAMERAS, MODELS, NEG_PRESETS, TRAITS, styleModifierTags, article, listJoin, cap, cleanName,
} from "./vocab.js";
import { selectedItems, itemChannelKeys, keyName, keyColors, channelSourceColors, availability, providedTags } from "./model.js";

// ------------------------------------------------------------------ item colour words
function channelColorWord(ix, ch, key, detail) {
  const name = keyName(key);
  let word;
  if (name) word = ch.material === "body" && ["body", "head"].includes(ch.type_name) ? skinPhrase(name).replace(/ skin$/, "") : colorWord(name);
  else {
    const src = channelSourceColors(ix.cat, ch);
    word = src.length ? nearestColorName(src[Math.min(src.length - 1, Math.floor(src.length / 2))]) : "";
  }
  if (ch.material === "wood" && word && !/wood/.test(word)) word = `${word}-wood`;
  if (detail === "detailed" && word) {
    const cols = (name ? keyColors(ix.cat, key) : channelSourceColors(ix.cat, ch)) || [];
    const mid = cols[Math.min(cols.length - 1, 3)];
    if (mid) word = `${word} (${mid.toLowerCase()})`;
  }
  return word;
}

/** {phrase, tag, color, extras[]} for one selected item */
export function describeItem(ix, state, item, sel, opts = {}) {
  const includeColors = opts.includeColors ?? state.prompt.includeColors;
  const detail = opts.detail || "standard";
  const isHair = ["hair", "hairextl", "hairextr", "ponytail", "updo"].includes(item.type_name);
  let base = isHair ? hairPhrase(item) : itemPhrase(item);
  let color = "";
  let tagColor = "";
  const extras = [];
  const extraTags = [];
  const vname = (sel.variant || "").toLowerCase().replace(/_/g, " ");
  const ownName = item.name.toLowerCase() + " " + item.id.toLowerCase().replace(/_/g, " ");
  if (item.variants.length && vname && !ownName.includes(vname.split(" ")[0]) && !/^\d/.test(vname)) {
    const v = sel.variant;
    color = /^fur_/.test(v) ? `${colorWord(v)}-furred` : colorWord(v);
    tagColor = color;
  }
  const keys = itemChannelKeys(ix, state, item);
  keys.forEach(({ ch, key }, i) => {
    if (i === 0) {
      if (item.matchBodyColor && ch.material === "body") return; // skin-coloured parts are covered by the skin sentence
      color = channelColorWord(ix, ch, key, detail);
      tagColor = channelColorWord(ix, ch, key, "standard");
    } else if (ch.material !== "eye" && ch.material !== "body") {
      const label = (ch.label || ch.type_name.replace(/_/g, " ")).toLowerCase().replace(/ color$/, "");
      const w = channelColorWord(ix, ch, key, detail);
      const wt = channelColorWord(ix, ch, key, "standard");
      if (w) { extras.push(`${w} ${label}`); extraTags.push(`${wt} ${label}`); }
    }
  });
  if (!includeColors) { color = ""; tagColor = ""; extras.length = 0; extraTags.length = 0; }
  const phrase = [color, base].filter(Boolean).join(" ") + (extras.length ? ` with ${listJoin(extras)}` : "");
  const tag = [tagColor, base].filter(Boolean).join(" ");
  return { phrase: phrase.trim(), tag: tag.trim(), extraTags, extras, base, color };
}

// ------------------------------------------------------------------ weights
export function weightTag(tag, w, syntax) {
  if (!tag) return "";
  if (!w || Math.abs(w - 1) < 0.001 || syntax === "none") return tag;
  if (syntax === "nai") {
    const n = Math.round(Math.log(w) / Math.log(1.05));
    return n > 0 ? "{".repeat(n) + tag + "}".repeat(n) : "[".repeat(-n) + tag + "]".repeat(-n);
  }
  return `(${tag}:${(+w).toFixed(2).replace(/0$/, "")})`;
}

export function approxTokens(text) {
  return (text.match(/[a-z]+|\d+|[^\s\w]/gi) || []).reduce((n, w) => n + (w.length > 8 ? 2 : 1), 0);
}

// ------------------------------------------------------------------ analysis
function analyze(ix, state) {
  const tags0 = providedTags(ix, state);
  const sel = selectedItems(ix, state).filter((s) => availability(ix, state, s.item, tags0).kind !== "parent");
  const by = Object.fromEntries(sel.map((s) => [s.slot, s]));
  const tags = providedTags(ix, state);
  const unavailable = sel.filter((s) => !availability(ix, state, s.item, tags).ok).map((s) => s.slot);
  const head = by.head?.item;
  const sp = speciesFromHead(head);
  const bt = BODY_TYPE_INFO[state.bodyType];
  const id = state.identity;
  const bodyItem = by.body?.item;
  if (bodyItem && /skeleton/i.test(bodyItem.name)) Object.assign(sp, { species: "skeleton", tag: "skeleton, bones", anthro: false });
  if (bodyItem && /zombie/i.test(bodyItem.name) && sp.species === "human") Object.assign(sp, { species: "zombie", tag: "zombie, undead" });

  const gender = id.gender !== "auto" ? id.gender : bt.gender;
  let age = id.age !== "auto" ? id.age : (sp.mods || []).includes("elderly") ? "elderly" : bt.age;
  const skinKey = state.colors.body ?? "";
  const skinName = keyName(skinKey) || (bodyItem?.variants.length ? state.slots.body?.variant : "");
  const eyesKey = (() => {
    for (const s of sel) for (const { ch, key } of itemChannelKeys(ix, state, s.item)) if (ch.material === "eye") return key;
    return null;
  })();
  return { sel, by, unavailable, head, sp, bt, id, gender, age, skinName, eyesKey };
}

function subjectNoun(a) {
  const { age, gender, sp, bt } = a;
  const g = gender === "feminine" ? "female" : gender === "masculine" ? "male" : gender === "androgynous" ? "androgynous" : "";
  const human = sp.species === "human";
  const kid = age === "child" ? "child" : age === "teen" ? "teenager" : "";
  if (human) {
    if (kid) return [g === "female" ? "girl" : g === "male" ? "boy" : kid, kid];
    if (gender === "androgynous") return ["person", "androgynous person"];
    return [gender === "feminine" ? "woman" : gender === "masculine" ? "man" : bt.noun, ""];
  }
  return [sp.species, [g, kid].filter(Boolean).join(" ")];
}

const AGE_WORD = { child: "young", teen: "teenage", "young adult": "young", adult: "", "middle-aged": "middle-aged", elderly: "elderly", ancient: "ancient" };

// ------------------------------------------------------------------ prose
/** Selected extra traits (content/traits) → [{ id, trait, option, opt }] */
export function selectedTraits(state) {
  return Object.entries(state.traits || {}).filter(([id, o]) => o && TRAITS[id]?.options?.[o])
    .map(([id, o]) => ({ id, trait: TRAITS[id], option: o, opt: TRAITS[id].options[o] }));
}

export function describe(ix, state) {
  const a = analyze(ix, state);
  const P = state.prompt;
  const detail = P.detail;
  const d = (slot) => (a.by[slot] ? describeItem(ix, state, a.by[slot].item, a.by[slot].sel, { detail }) : null);
  const has = (slot) => !!a.by[slot];
  const name = a.id.name.trim();
  const [noun, qual] = subjectNoun(a);
  const they = a.gender === "feminine" ? "She" : a.gender === "masculine" ? "He" : "They";
  const their = they === "She" ? "her" : they === "He" ? "his" : "their";
  const is = they === "They" ? "are" : "is";
  const has_ = they === "They" ? "have" : "has";
  const wears = they === "They" ? "wear" : "wears";
  const carries = they === "They" ? "carry" : "carries";

  // ---- opening
  const adjs = [];
  if (AGE_WORD[a.age]) adjs.push(AGE_WORD[a.age]);
  if (a.id.height) adjs.push(a.id.height);
  if (a.id.build) adjs.push(a.id.build);
  else if (a.bt.build && !["teen", "child"].includes(state.bodyType)) adjs.push(a.bt.build);
  for (const m of a.sp.mods || []) if (!["elderly", "young"].includes(m) && !adjs.includes(m)) adjs.push(m);
  if (qual && !/teen|child/.test(qual)) adjs.push(qual);
  const role = a.id.role.trim();
  const subject = `${[...adjs].join(", ")} ${noun}`.replace(/^,?\s*/, "").trim();
  let opening = name
    ? `${name} is ${article(subject)}${role ? `, ${roleClause(role)}` : ""}`
    : `${cap(article(subject))}${role ? `, ${roleClause(role)}` : ""}`;
  if (!name) opening = opening.replace(/^./, (c) => c.toUpperCase());

  const paras = [];
  const intro = [];
  // skin
  const skin = a.skinName ? skinPhrase(a.skinName, a.sp.anthro) : "";
  intro.push(`${opening}${skin ? ` with ${skin}` : ""}.`);
  if (a.sp.species !== "human" && a.head) {
    const headWord = itemPhrase(a.head) || a.sp.species;
    if (a.sp.anthro) intro.push(`${they} ${has_} the head of ${article(headWord.replace(/ (male|female|child)$/, ""))}, with a pronounced muzzle and animal features.`);
  }
  if (has("body") && /skeleton|zombie/i.test(a.by.body.item.name)) intro.push(`${their[0].toUpperCase() + their.slice(1)} body is ${d("body").base}.`);
  if (a.id.personality.trim()) intro.push(`${they} come${they === "They" ? "" : "s"} across as ${a.id.personality.trim().replace(/\.$/, "")}.`);
  paras.push(intro.join(" "));

  // ---- face & head
  const face = [];
  const eyeWord = a.eyesKey !== null && a.eyesKey !== undefined ? channelColorWord(ix, { material: "eye", source: null, base: null }, a.eyesKey, detail) : "";
  if (has("eyes")) face.push(`${their[0].toUpperCase() + their.slice(1)} face is dominated by ${article(d("eyes").phrase)}.`);
  else if (eyeWord) face.push(`${cap(their)} eyes are ${eyeWord}.`);
  const exprItem = a.by.expression?.item;
  const expr = expressionFor(exprItem);
  const feats = [];
  if (has("eyebrows")) feats.push(d("eyebrows").base);
  if (has("nose")) feats.push(article(d("nose").base));
  if (has("ears")) feats.push(d("ears").phrase);
  if (has("furry_ears")) feats.push(d("furry_ears").phrase);
  if (has("horns")) feats.push(d("horns").phrase);
  if (has("fins")) feats.push(article(d("fins").phrase));
  if (has("wrinkles")) feats.push("deeply lined, wrinkled skin");
  if (feats.length) face.push(`${they} ${has_} ${listJoin(feats)}.`);
  const exprText = [expr?.[0], has("expression_crying") ? "tears streaming down the cheeks" : ""].filter(Boolean);
  if (state.scene.mood.trim()) exprText.push(state.scene.mood.trim());
  if (exprText.length) face.push(`${cap(their)} face shows ${listJoin(exprText)}.`);
  const traits = selectedTraits(state);
  const tr = (section) => traits.filter((t) => (t.trait.section || "body") === section).map((t) => t.opt.prose).filter(Boolean);
  if (tr("face").length) face.push(`${they} ${has_} ${listJoin(tr("face"))}.`);
  if (face.length) paras.push(face.join(" "));

  // ---- hair
  const hair = [];
  if (has("hair")) {
    const h = d("hair");
    const bald = /balding|buzz/i.test(a.by.hair.item.name);
    hair.push(bald ? `${cap(their)} ${h.color ? h.color + " " : ""}hair is ${/buzz/i.test(a.by.hair.item.name) ? "buzzed close to the scalp" : "thinning to a balding crown"}.` : `${cap(their)} ${h.color ? h.color + " " : ""}hair is worn in ${article(h.base)}${h.extras.length ? ` with ${listJoin(h.extras)}` : ""}.`);
  } else if (!has("hat") && a.sp.species === "human") hair.push(`${they} ${is} bald.`);
  const ext = ["hairextl", "hairextr", "ponytail", "updo", "hairtie"].filter(has).map((s) => article(d(s).phrase));
  if (ext.length) hair.push(`${cap(their)} hair is accented with ${listJoin(ext)}.`);
  const fh = ["beard", "mustache"].filter(has).map((s) => article(d(s).phrase.replace(/ beard$/, " beard")));
  if (fh.length) hair.push(`${they} ${has_} ${listJoin(fh)}.`);
  if (hair.length) paras.push(hair.join(" "));

  // ---- outfit
  const outfit = [];
  const head = [];
  for (const s of ["hat", "bandana", "headcover"]) if (has(s)) {
    const sub = Object.entries(CHILD_OF).filter(([c, p]) => p === s && has(c)).map(([c]) => d(c).phrase);
    head.push(article(d(s).phrase) + (sub.length ? ` adorned with ${listJoin(sub.map((x) => article(x)))}` : ""));
  }
  if (head.length) outfit.push(`On ${their} head ${they === "They" ? "they wear" : they.toLowerCase() + " wears"} ${listJoin(head)}.`);
  const faceAcc = ["facial_eyes", "facial_mask", "facial_left", "facial_right"].filter(has).map((s) => article(d(s).phrase));
  if (faceAcc.length) outfit.push(`${they} ${wears} ${listJoin(faceAcc)}.`);

  const torso = [];
  for (const s of ["dress", "clothes", "vest", "overalls", "chainmail", "armour", "jacket", "sleeves", "bandages"]) if (has(s)) {
    const sub = Object.entries(CHILD_OF).filter(([c, p]) => p === s && has(c)).map(([c]) => d(c).phrase);
    torso.push(article(d(s).phrase) + (sub.length ? ` with ${listJoin(sub)}` : ""));
  }
  if (torso.length) outfit.push(`${they} ${wears} ${listJoin(torso)}.`);
  const arms = ["arms", "bauldron", "shoulders", "bracers", "wrists", "gloves", "ring"].filter(has).map((s) => article(d(s).phrase));
  if (arms.length) outfit.push(`${cap(their)} arms are fitted with ${listJoin(arms)}.`);
  const waist = ["belt", "sash", "buckles", "apron"].filter(has).map((s) => {
    const sub = Object.entries(CHILD_OF).filter(([c, p]) => p === s && has(c)).map(([c]) => d(c).phrase);
    return article(d(s).phrase) + (sub.length ? ` tied with ${listJoin(sub.map(article))}` : "");
  });
  if (waist.length) outfit.push(`At the waist ${they === "They" ? "they wear" : they.toLowerCase() + " wears"} ${listJoin(waist)}.`);
  const lower = [];
  if (has("legs")) lower.push(article(d("legs").phrase));
  if (has("socks")) lower.push(d("socks").phrase);
  if (has("shoes")) lower.push(d("shoes").phrase + (has("shoes_toe") ? ` with ${d("shoes_toe").phrase}` : ""));
  if (lower.length) outfit.push(`Below, ${they === "They" ? "they wear" : they.toLowerCase() + " wears"} ${listJoin(lower)}.`);
  const neck = ["neck", "necklace", "charm", "earrings", "earring_left", "earring_right"].filter(has).map((s) => article(d(s).phrase));
  if (neck.length) outfit.push(`${cap(their)} jewelry and neckwear include ${listJoin(neck)}.`);
  if (has("cape")) outfit.push(`${cap(article(d("cape").phrase))}${has("cape_trim") ? ` with ${d("cape_trim").phrase}` : ""} hangs from ${their} shoulders.`);
  if (outfit.length) paras.push(outfit.join(" "));

  // ---- gear & body extras
  const gear = [];
  if (has("weapon")) {
    const sub = ["weapon_magic_crystal", "ammo"].filter(has).map((s) => article(d(s).phrase));
    gear.push(`${they} ${carries} ${article(d("weapon").phrase)}${sub.length ? ` set with ${listJoin(sub)}` : ""}`);
  }
  if (has("shield")) {
    const sub = ["shield_trim", "shield_pattern", "shield_paint"].filter(has).map((s) => d(s).phrase);
    gear.push(`${has("weapon") ? "and" : `${they} ${carries}`} ${article(d("shield").phrase)}${sub.length ? ` bearing ${listJoin(sub.map(article))}` : ""}`);
  }
  if (gear.length) paras.push(gear.join(" ") + ".");
  const back = ["backpack", "quiver"].filter(has).map((s) => {
    const sub = ["backpack_straps", "cargo"].filter((c) => s === "backpack" && has(c)).map((c) => d(c).phrase);
    return article(d(s).phrase) + (sub.length ? ` loaded with ${listJoin(sub.map(article))}` : "");
  });
  const body = [];
  if (has("wings")) body.push(`${article(d("wings").phrase)}${["wings_dots", "wings_edge"].filter(has).length ? ` marked with ${listJoin(["wings_dots", "wings_edge"].filter(has).map((s) => d(s).phrase))}` : ""}`);
  if (has("tail")) body.push(article(d("tail").phrase));
  const bodyText = [];
  if (back.length) bodyText.push(`On ${their} back ${they === "They" ? "they carry" : they.toLowerCase() + " carries"} ${listJoin(back)}.`);
  if (body.length) bodyText.push(`${they} ${has_} ${listJoin(body)}.`);
  const marks = [];
  for (const s of ["wound_arm", "wound_brain", "wound_eye_left", "wound_eye_right", "wound_mouth", "wound_ribs"]) if (has(s)) marks.push(woundPhrase(s));
  if (has("prosthesis_hand")) marks.push(article(d("prosthesis_hand").phrase));
  if (has("prosthesis_leg")) marks.push(article(d("prosthesis_leg").phrase));
  if (marks.length) bodyText.push(`${they} ${has_} ${listJoin(marks)}.`);
  if (has("wheelchair")) bodyText.push(`${they} ${is} seated in ${article(d("wheelchair").phrase)}.`);
  if (tr("body").length) bodyText.push(`${they} ${has_} ${listJoin(tr("body"))}.`);
  if (tr("aura").length) bodyText.push(`${they} ${is} surrounded by ${listJoin(tr("aura"))}.`);
  for (const p of tr("style")) bodyText.push(p.replace(/^Their\b/, cap(their)).replace(/^They are\b/, `${they} ${is}`).replace(/^They\b/, they));
  if (a.id.marks.trim()) bodyText.push(cap(a.id.marks.trim().replace(/\.?$/, ".")));
  if (bodyText.length) paras.push(bodyText.join(" "));

  // ---- pose & scene
  const sc = state.scene;
  const scene = [];
  const pose = POSES[sc.animation]?.[0];
  const dir = DIRECTIONS[sc.direction]?.[0];
  const fr = FRAMINGS[sc.framing];
  if (sc.framing === "pose" || sc.framing === "full" || sc.framing === "cowboy")
    scene.push(`${they} ${is} ${[pose, dir].filter(Boolean).join(", ")}${fr?.prose && sc.framing !== "pose" ? `, ${fr.prose}` : ""}`);
  else if (fr?.prose) scene.push(`${they} ${is} ${fr.prose}`);
  const bg = sc.background === "custom" ? sc.bgCustom.trim() : BACKGROUNDS[sc.background]?.prose;
  const light = LIGHTING[sc.lighting]?.prose;
  const st = ART_STYLES[sc.style]?.prose;
  let sceneLine = scene.join(" ");
  if (bg) sceneLine += ` ${bg.startsWith("in ") || bg.startsWith("on ") || bg.startsWith("against") || bg.startsWith("inside") || bg.startsWith("among") || bg.startsWith("beneath") || bg.startsWith("amid") || bg.startsWith("deep") ? bg : "with a backdrop of " + bg}`;
  if (light) sceneLine += `, lit by ${light}`;
  sceneLine = sceneLine.trim();
  if (sceneLine) paras.push(cap(sceneLine) + "." + (st ? ` The image is ${st}.` : ""));

  if (a.id.backstory.trim()) paras.push(a.id.backstory.trim());

  // detail level shaping
  let prose = paras.filter(Boolean).join(detail === "brief" ? " " : "\n\n");
  if (detail === "brief") {
    const sentences = prose.match(/[^.!?]+[.!?]+/g) || [prose];
    prose = sentences.slice(0, 4).join(" ").trim();
  }
  const summary = summaryLine(ix, state, a);
  return { prose, summary, analysis: a };
}

function roleClause(role) {
  return /^(a|an|the)\s/i.test(role) ? role : article(role.toLowerCase());
}
function woundPhrase(s) {
  return { wound_arm: "a gashed, wounded arm", wound_brain: "a grisly head wound", wound_eye_left: "a wounded left eye", wound_eye_right: "a wounded right eye", wound_mouth: "a bloodied mouth", wound_ribs: "a wound exposing the ribs" }[s];
}

function summaryLine(ix, state, a) {
  const d = (slot) => (a.by[slot] ? describeItem(ix, state, a.by[slot].item, a.by[slot].sel, { detail: "standard" }) : null);
  const [noun] = subjectNoun(a);
  const bits = [];
  if (a.by.hair) bits.push(`${d("hair").color ? d("hair").color + "-haired" : ""}`.trim());
  const role = a.id.role.trim();
  // "a chestnut-haired hedge knight", not "…man hedge knight": the role names an adult human; species and kids keep their noun
  const keepNoun = !role || a.sp.species !== "human" || ["child", "teen"].includes(a.age);
  const subject = [AGE_WORD[a.age], ...bits, keepNoun ? noun : ""].filter(Boolean).join(" ");
  const parts = [];
  const top = ["armour", "dress", "jacket", "clothes"].find((s) => a.by[s]);
  if (top) parts.push(`in ${article(d(top).tag)}`);
  if (a.by.hat) parts.push(`wearing ${article(d("hat").tag)}`);
  if (a.by.weapon) parts.push(`wielding ${article(d("weapon").tag)}`);
  const nm = a.id.name.trim();
  return `${nm ? nm + ", " : ""}${article(subject)}${role ? ` ${role.toLowerCase()}` : ""}${parts.length ? " " + listJoin(parts) : ""}.`.replace(/^./, (c) => c.toUpperCase());
}

// ------------------------------------------------------------------ SD prompts
const SLOT_TAG_ORDER = [
  "hair", "hairextl", "hairextr", "ponytail", "updo", "hairtie", "beard", "mustache", "ears", "furry_ears", "horns", "fins", "eyebrows", "nose", "wrinkles", "eyes",
  "hat", "hat_trim", "hat_accessory", "hat_overlay", "hat_buckle", "accessory", "visor", "bandana", "bandana_overlay", "headcover", "headcover_rune",
  "facial_eyes", "facial_mask", "facial_left", "facial_right", "earrings", "earring_left", "earring_right", "neck", "necklace", "charm",
  "dress", "dress_sleeves", "dress_trim", "clothes", "sleeves", "vest", "overalls", "chainmail", "armour", "jacket", "jacket_trim", "jacket_collar", "jacket_pockets", "bandages",
  "cape", "cape_trim", "arms", "bauldron", "shoulders", "bracers", "wrists", "gloves", "ring", "belt", "sash", "sash_tie", "buckles", "apron",
  "legs", "socks", "shoes", "shoes_toe", "weapon", "weapon_magic_crystal", "ammo", "shield", "shield_trim", "shield_pattern", "shield_paint",
  "backpack", "backpack_straps", "cargo", "quiver", "wings", "wings_dots", "wings_edge", "tail",
  "wound_arm", "wound_brain", "wound_eye_left", "wound_eye_right", "wound_mouth", "wound_ribs", "prosthesis_hand", "prosthesis_leg", "wheelchair",
];

export function buildPrompts(ix, state, desc = describe(ix, state)) {
  const a = desc.analysis;
  const P = state.prompt;
  const sc = state.scene;
  const model = MODELS[P.model] || MODELS.sdxl;
  const style = ART_STYLES[sc.style] || ART_STYLES.none;
  const W = (t, w) => weightTag(t, w, P.weightSyntax);
  const tags = []; // [{tag, w, group}]
  const add = (t, w = 1, group = "") => { if (t) for (const x of String(t).split(/\s*,\s*/)) if (x && !tags.some((e) => e.tag === x)) tags.push({ tag: x, w, group }); };
  const kids = ["child", "teen"].includes(a.age);
  const keyBoost = P.emphasizeKey ? 1.1 : 1;

  if (P.quality && model.quality) add(model.quality, 1, "quality");
  add(style.tags, 1, "style");
  const modTags = styleModifierTags(sc);
  for (const t of modTags) add(t, 1, "style");

  // subject
  const [noun, qual] = subjectNoun(a);
  const subj = [];
  if (!kids) subj.push(a.gender === "feminine" ? "1girl" : a.gender === "masculine" ? "1boy" : "1other");
  subj.push("solo");
  if (a.age === "child") subj.push("child");
  if (a.age === "teen") subj.push("teenager");
  if (a.age === "elderly" || a.age === "ancient") subj.push("old");
  if (a.age === "middle-aged") subj.push("middle-aged");
  if (a.age === "adult") subj.push("adult"); // without it, anime checkpoints drift young for 1boy/1girl
  if (a.sp.species === "human") { if (a.gender === "feminine" && !kids) subj.push("woman"); else if (a.gender === "masculine" && !kids) subj.push("man"); }
  for (const t of subj) add(t, 1, "subject");
  if (a.sp.species !== "human") add(a.sp.tag, keyBoost, "subject");
  if (a.id.role.trim()) add(a.id.role.trim().toLowerCase(), keyBoost, "subject");
  if (a.id.build) add(`${a.id.build} build`, 1, "subject");
  else if (a.bt.build && !kids) add(a.bt.build.split(",")[0], 1, "subject");
  if (a.id.height) add(a.id.height, 1, "subject");
  if (a.skinName && P.includeColors) add(skinTag(a.skinName), 1, "subject");

  // eyes & expression
  if (a.eyesKey && P.includeColors && !a.by.eyes) add(`${colorWord(keyName(a.eyesKey)) || nearestColorName((keyColors(ix.cat, a.eyesKey) || ["#888"])[1])} eyes`, keyBoost, "face");
  const expr = expressionFor(a.by.expression?.item);
  if (expr) add(expr[1], a.by.expression.sel.weight || 1, "face");
  if (a.by.expression_crying) add("crying, tears", 1, "face");
  if (sc.mood.trim()) add(sc.mood.trim(), 1, "face");

  // items
  for (const slot of SLOT_TAG_ORDER) {
    const s = a.by[slot];
    if (!s) continue;
    const w = s.sel.weight || 1;
    const di = describeItem(ix, state, s.item, s.sel);
    if (slot === "hair") {
      const ht = hairTags(s.item);
      if (di.color) add(`${di.color} hair`, Math.max(w, keyBoost), "hair");
      for (const t of ht) add(t, w, "hair");
      for (const e of di.extraTags) add(e, w, "hair");
      continue;
    }
    if (slot === "eyes") { add(s.item.name.toLowerCase().includes("cyclops") ? "cyclops, one eye" : di.tag, w, "face"); continue; }
    if (slot.startsWith("wound_")) { add(woundPhrase(slot).replace(/^a /, ""), w, "body"); continue; }
    add(di.tag, w, SLOTS[slot]?.group || "item");
    for (const e of di.extraTags) add(e, w, SLOTS[slot]?.group || "item");
  }
  if (a.by.weapon) add(a.by.weapon.item.category.includes("ranged") ? "holding bow" : "holding weapon", 1, "gear");
  if (a.id.marks.trim()) add(a.id.marks.trim(), 1, "body");
  for (const t of selectedTraits(state)) add(t.opt.tags, 1, "traits");

  // pose / framing / scene
  const fr = FRAMINGS[sc.framing];
  if (fr?.tags) add(fr.tags, 1, "framing");
  if (sc.framing !== "turnaround" && sc.framing !== "sprite") {
    add(POSES[sc.animation]?.[1], 1, "pose");
    add(DIRECTIONS[sc.direction]?.[1], 1, "pose");
  }
  add(CAMERAS[sc.camera]?.tags, 1, "framing");
  const bgTags = sc.background === "custom" ? sc.bgCustom.trim() : BACKGROUNDS[sc.background]?.tags;
  add(bgTags, 1, "scene");
  add(LIGHTING[sc.lighting]?.tags, 1, "scene");
  add(COLOR_MOODS[sc.colorMood]?.tags, 1, "scene");
  add(state.identity.extraTags, 1, "custom");
  add(P.posExtra, 1, "custom");

  // positive
  let positive;
  if (model.natural) {
    const lead = [style.prose ? cap(style.prose.replace(/^rendered as |^painted as |^drawn as |^drawn in |^presented as |^illustrated like |^depicted in |^styled like |^captured as |^built as |^inked with |^painted in /, "")) : "", ].filter(Boolean);
    const styleTags = [style.tags?.trim(), ...modTags].filter(Boolean).join(", ");
    if (styleTags) lead[0] = lead.length ? `${lead[0]}: ${styleTags}` : cap(styleTags);
    positive = `${lead.length ? lead[0] + ". " : ""}${desc.prose.replace(/\n+/g, " ")}${P.posExtra.trim() ? " " + P.posExtra.trim() : ""}`;
    // the style's own keywords close the prompt, so a long description does not drown the look
    if (style.tags?.trim()) positive += ` Art style: ${style.tags.trim()}.`;
    if (P.quality && model.quality) positive += ` ${cap(model.quality)}.`;
  } else positive = tags.map((t) => W(t.tag, t.w)).join(", ");

  // negative
  const neg = [];
  const nadd = (t) => { if (t) for (const x of String(t).split(/\s*,\s*/)) if (x && !neg.includes(x) && !tags.some((e) => e.tag === x)) neg.push(x); };
  if (P.quality && model.negQuality) nadd(model.negQuality);
  const presets = new Set(P.negPresets);
  if (kids) presets.add("sfw"); // always enforced for minors
  const hasWounds = Object.keys(a.by).some((s) => s.startsWith("wound_"));
  for (const k of presets) {
    if (k === "style") { nadd(style.neg); continue; }
    if (k === "gore" && hasWounds) continue;
    let t = NEG_PRESETS[k]?.tags || "";
    if (k === "composition" && ["turnaround", "sprite"].includes(sc.framing)) t = t.replace(/multiple views, |duplicate, /g, "");
    nadd(t);
  }
  if (kids) nadd("mature, sexualized, revealing clothes, cleavage");
  if (P.autoNeg) {
    if (!a.by.hat && !a.by.bandana && !a.by.headcover) nadd("hat, helmet, headwear");
    if (!a.by.weapon) nadd("weapon");
    if (!a.by.shield) nadd("shield");
    if (!a.by.facial_eyes) nadd("glasses");
    if (!a.by.beard && !a.by.mustache && a.gender === "masculine") nadd("facial hair");
    if (!a.by.wings) nadd("wings");
    if (!a.by.tail && a.sp.species === "human") nadd("tail, animal ears");
    if (a.sp.species === "human" && !a.sp.anthro) nadd("furry, anthro");
    if (!a.by.horns && !/minotaur|sheep|wartotaur/i.test(a.head?.name || "") && !(a.by.hat && /horn|viking/i.test(a.by.hat.item.name))) nadd("horns");
  }
  if (P.model === "pony" && !a.sp.anthro) nadd("source_furry, source_pony");
  for (const t of selectedTraits(state)) nadd(t.opt.neg);
  nadd(P.negExtra);
  const negative = [...P.embeddings, ...neg].join(", ");

  const params = `${positive}\nNegative prompt: ${negative}\nSteps: ${P.steps}, Sampler: ${P.sampler}, CFG scale: ${P.cfg}, Seed: ${P.seed}, Size: ${P.width}x${P.height}`;
  return { positive, negative, params, tags, tokens: { pos: approxTokens(positive), neg: approxTokens(negative) }, natural: !!model.natural };
}

// ------------------------------------------------------------------ extras: card, JSON, credits
export function characterJSON(ix, state, desc, prompts) {
  const a = desc.analysis;
  return {
    $schema: "../schema/character.schema.json",
    generator: "heroloom",
    version: 1,
    state,
    resolved: {
      bodyType: state.bodyType,
      species: a.sp.species,
      gender: a.gender,
      age: a.age,
      items: a.sel.map(({ slot, sel, item }) => ({
        slot, id: item.id, name: item.name, variant: sel.variant || undefined, weight: sel.weight,
        colors: Object.fromEntries(itemChannelKeys(ix, state, item).map(({ ch, key }) => [ch.type_name, key || "source"])),
        description: describeItem(ix, state, item, sel).phrase,
        available: availability(ix, state, item).ok,
      })),
    },
    description: desc.prose,
    summary: desc.summary,
    prompt: { positive: prompts.positive, negative: prompts.negative, model: state.prompt.model, steps: state.prompt.steps, cfg: state.prompt.cfg, sampler: state.prompt.sampler, seed: state.prompt.seed, width: state.prompt.width, height: state.prompt.height },
  };
}

export function characterCard(ix, state, desc, prompts) {
  const a = desc.analysis;
  const title = state.identity.name.trim() || cap(desc.summary.replace(/\.$/, "").split(",")[0]);
  const lines = [`# ${title}`, "", `> ${desc.summary}`, ""];
  lines.push("| Trait | Value |", "|---|---|");
  lines.push(`| Species | ${cap(a.sp.species)} |`, `| Body type | ${state.bodyType} |`, `| Presentation | ${a.gender || "unspecified"} |`, `| Age | ${a.age} |`);
  if (a.skinName) lines.push(`| Skin | ${skinPhrase(a.skinName, a.sp.anthro)} |`);
  if (state.identity.role) lines.push(`| Role | ${state.identity.role} |`);
  if (state.identity.personality) lines.push(`| Personality | ${state.identity.personality} |`);
  lines.push("", "## Appearance", "", desc.prose, "", "## Equipment & features", "");
  for (const { slot, sel, item } of a.sel) {
    if (slot === "body" || slot === "shadow") continue;
    lines.push(`- **${SLOTS[slot]?.label || slot}:** ${describeItem(ix, state, item, sel).phrase || cleanName(item.name)}`);
  }
  lines.push("", "## Stable Diffusion", "", "**Positive**", "", "```", prompts.positive, "```", "", "**Negative**", "", "```", prompts.negative, "```", "");
  lines.push("", "---", "*Made with [Heroloom](https://github.com/Mosberg/heroloom) by Mosberg. Sprite art: LPC contributors (see credits).*");
  return lines.join("\n");
}

export function credits(ix, state) {
  const seen = new Map();
  for (const { item } of selectedItems(ix, state)) {
    for (const c of item.credits) {
      const k = c.file;
      if (!seen.has(k)) seen.set(k, { ...c, items: new Set() });
      seen.get(k).items.add(item.name);
    }
  }
  return [...seen.values()].map((c) => ({ ...c, items: [...c.items] }));
}

export function creditsText(list) {
  return "Sprite art credits for this character (Liberated Pixel Cup / Universal LPC Spritesheet contributors).\nCharacter assembled with Heroloom (https://github.com/Mosberg/heroloom) by Mosberg.\n\n" + list
    .map((c) => `${c.items.join(", ")} (${c.file})\n  by ${c.authors.join(", ")}\n  license: ${c.licenses.join(" / ")}\n${c.urls.map((u) => "  " + u).join("\n")}${c.notes ? "\n  note: " + c.notes : ""}`)
    .join("\n\n");
}
