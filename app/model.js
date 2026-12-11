// Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
// Catalog index, palette resolution, selection rules and the randomizer.
import { SLOTS, GROUPS, CHILD_OF, THEMES, slotInfo } from "./vocab.js";
import { LM_DEFAULTS, COMFY_DEFAULTS, VOICE_DEFAULTS } from "./integrations.js";

// Sub-parts (trims, visors, ammo, crystals …) only fit certain parents: same asset folder, plus
// shared model keywords in the name (e.g. "Frock coat buttons" only fits the Frock coat).
const GENERIC_DIRS = new Set(["accessories", "accessory", "visors", "cargo", "pattern", "revised_pattern"]);
const FIT_WORDS = ["frock", "bicorne", "athwart", "foreaft", "admiral", "commodore", "captain", "lieutenant", "tricorne", "bonnie", "cavalier", "leather cap", "celestial", "moon", "heater", "revised", "scutum", "engrailed", "jetpack", "wolf", "cat", "feather", "kimono", "monocle"];
export function fitsParent(child, parent) {
  if (!parent) return false;
  const c = child.category, p = parent.category;
  const need = c.length - (GENERIC_DIRS.has(c[c.length - 1]) ? 1 : 0);
  let common = 0;
  while (common < c.length && common < p.length && c[common] === p[common]) common++;
  if (common < Math.min(need, 3)) return false;
  const cn = child.name.toLowerCase(), pn = parent.name.toLowerCase();
  return FIT_WORDS.every((w) => !new RegExp("\\b" + w + "\\b").test(cn) || new RegExp("\\b" + w + "\\b").test(pn));
}

export function buildIndex(cat) {
  const byId = new Map();
  const bySlot = {};
  for (const it of cat.items) {
    byId.set(it.id, it);
    (bySlot[it.type_name] ||= []).push(it);
  }
  for (const list of Object.values(bySlot)) list.sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true }));
  const slots = Object.values(cat.slots).map((s) => ({ ...s, info: slotInfo(s.type_name, s.top) }));
  const groups = GROUPS.map((g) => ({
    ...g,
    slots: slots
      .filter((s) => s.info.group === g.id)
      .sort((a, b) => order(a.type_name) - order(b.type_name)),
  }));
  return { cat, byId, bySlot, slots, groups };
}
const SLOT_ORDER = Object.keys(SLOTS);
const order = (t) => { const i = SLOT_ORDER.indexOf(t); return i < 0 ? 999 : i; };

// ------------------------------------------------------------------ palettes
// colour keys are always fully qualified: "<material>.<version>.<name>"; "" = the item's own source colours
export function paletteFor(cat, material, version) {
  return cat.palettes[material]?.versions?.[version] || null;
}
export function keyColors(cat, key) {
  if (!key) return null;
  const [m, v, ...rest] = key.split(".");
  return paletteFor(cat, m, v)?.[rest.join(".")] || null;
}
export const keyName = (key) => (key ? key.split(".").slice(2).join(".") : "");

export function channelOptions(cat, ch) {
  const out = [];
  for (const p of ch.palettes) {
    const [mat, ver] = p.includes(".") ? p.split(".") : [ch.material, p];
    const pal = paletteFor(cat, mat, ver);
    if (!pal) continue;
    const label = `${cat.palettes[mat]?.label || mat} · ${ver.toUpperCase()}`;
    out.push({ group: label, options: Object.entries(pal).map(([name, colors]) => ({ key: `${mat}.${ver}.${name}`, name, colors })) });
  }
  return out;
}
export function channelDefaultKey(cat, ch) {
  const meta = cat.palettes[ch.material];
  if (!meta) return "";
  if (ch.base) {
    const parts = ch.base.split(".");
    return parts.length > 1 ? `${ch.material}.${parts[0]}.${parts.slice(1).join(".")}` : `${ch.material}.${meta.default}.${ch.base}`;
  }
  if (ch.source) return "";
  return `${ch.material}.${meta.default}.${meta.base}`;
}
/** the palette the PNG is actually painted in (what we recolor *from*) */
export function channelSourceColors(cat, ch) {
  if (ch.source) return ch.source;
  return keyColors(cat, channelDefaultKey(cat, ch)) || [];
}

/** resolved colour key per channel for an item, honouring "match body colour". */
export function itemChannelKeys(ix, state, item) {
  const { cat } = ix;
  return item.recolors.map((ch) => {
    let key = state.colors[ch.type_name];
    if (item.matchBodyColor && ch.material === "body" && state.matchBody && state.colors.body !== undefined) key = state.colors.body;
    if (key === undefined) key = channelDefaultKey(cat, ch);
    return { ch, key };
  });
}

// ------------------------------------------------------------------ availability
export function providedTags(ix, state) {
  const tags = new Set();
  for (const sel of Object.values(state.slots)) {
    const it = sel && ix.byId.get(sel.id);
    if (it) for (const t of it.tags) tags.add(t);
  }
  return tags;
}
export function availability(ix, state, item, tags = providedTags(ix, state)) {
  const parentSlot = CHILD_OF[item.type_name];
  if (parentSlot) {
    const parent = state.slots[parentSlot]?.id && ix.byId.get(state.slots[parentSlot].id);
    if (!parent) return { ok: false, kind: "parent", why: `needs a ${slotInfo(parentSlot).label.toLowerCase()} first` };
    if (!fitsParent(item, parent)) return { ok: false, kind: "parent", why: `does not fit the ${parent.name}` };
  }
  const missing = item.requiredTags.filter((t) => !tags.has(t));
  if (missing.length) return { ok: false, kind: "tags", why: `requires: ${missing.join(" + ")}` };
  if (!item.bodyTypes.includes(state.bodyType)) return { ok: false, kind: "body", why: `not drawn for the ${state.bodyType} body type` };
  return { ok: true };
}

export function selectedItems(ix, state) {
  const out = [];
  for (const [slot, sel] of Object.entries(state.slots)) {
    const it = sel?.id && ix.byId.get(sel.id);
    if (it) out.push({ slot, sel, item: it });
  }
  return out;
}

// ------------------------------------------------------------------ defaults
const byName = (ix, slot, re, bt) => (ix.bySlot[slot] || []).find((i) => re.test(i.name) && (!bt || i.bodyTypes.includes(bt)));

export function defaultHeadFor(ix, bt) {
  const re = { female: /^Human Female$/, pregnant: /^Human Female$/, child: /^Human Child$/ }[bt] || /^Human Male$/;
  return byName(ix, "head", re, bt) || (ix.bySlot.head || []).find((i) => i.bodyTypes.includes(bt));
}

export function defaultState(ix) {
  const bt = "male";
  const st = {
    v: 1,
    bodyType: bt,
    matchBody: true,
    identity: { name: "", gender: "auto", age: "auto", height: "", build: "", role: "", personality: "", backstory: "", marks: "", extraTags: "" },
    slots: {},
    traits: {},
    colors: { body: "body.ulpc.light", eyes: "eye.ulpc.brown", hair: "hair.ulpc.dark_brown" },
    scene: { style: "fantasy", framing: "full", background: "plain", bgCustom: "", lighting: "soft", camera: "eye", colorMood: "none", animation: "idle", direction: "down", mood: "", styleMods: {} },
    prompt: {
      model: "sdxl", weightSyntax: "a1111", detail: "standard", quality: true, includeColors: true, emphasizeKey: true,
      autoNeg: true, negPresets: ["quality", "anatomy", "composition", "style", "sfw"], embeddings: [],
      posExtra: "", negExtra: "", steps: 30, cfg: 6, sampler: "DPM++ 2M Karras", width: 832, height: 1216, seed: -1, batch: 10,
    },
    random: { theme: "any", density: 1, fantasySkin: false },
    locks: {},
    lm: { ...LM_DEFAULTS },
    comfy: { ...COMFY_DEFAULTS, loras: [] },
    voice: { ...VOICE_DEFAULTS },
    ai: { description: "", positive: "", negative: "", useDescription: false, usePrompts: false },
  };
  const pick = (slot, re) => { const it = byName(ix, slot, re, bt); if (it) st.slots[slot] = { id: it.id, variant: it.variants[0] || "", weight: 1 }; };
  st.slots.body = { id: "body/body", variant: "", weight: 1 };
  const head = defaultHeadFor(ix, bt);
  if (head) st.slots.head = { id: head.id, variant: "", weight: 1 };
  pick("expression", /^Neutral$/);
  pick("hair", /^Parted$/);
  pick("clothes", /^Longsleeve$/);
  pick("legs", /^Pants$/);
  pick("shoes", /^Basic Boots$/);
  pick("belt", /^Leather Belt$/);
  st.colors.clothes = "cloth.ulpc.forest";
  st.colors.legs = "cloth.ulpc.brown";
  st.colors.shoes = "cloth.ulpc.leather";
  st.colors.belt = "cloth.ulpc.walnut";
  return st;
}

/** When the body type changes, swap the head to a compatible one and drop nothing else (UI flags the rest). */
export function applyBodyType(ix, state, bt) {
  state.bodyType = bt;
  const cur = state.slots.head && ix.byId.get(state.slots.head.id);
  if (!cur || !cur.bodyTypes.includes(bt) || (/^Human (Male|Female|Child)$/.test(cur.name))) {
    const h = /^Human/.test(cur?.name || "Human") ? defaultHeadFor(ix, bt) : (ix.bySlot.head || []).find((i) => i.bodyTypes.includes(bt) && i.category.join() === cur.category.join()) || defaultHeadFor(ix, bt);
    if (h) state.slots.head = { ...(state.slots.head || {}), id: h.id, variant: "", weight: state.slots.head?.weight || 1 };
  }
}

// ------------------------------------------------------------------ randomizer
const rnd = (n) => Math.floor(Math.random() * n);
const pickOne = (a) => a[rnd(a.length)];

const FANTASY_SKIN = /blue|green|lavender|zombie|fur_/;
const ANTHRO_HEAD = /boar|minotaur|wartotaur|wolf|mouse|rat|pig|rabbit|sheep|lizard/i;

export function randomize(ix, state, { all = false } = {}) {
  const { cat } = ix;
  const theme = THEMES[state.random.theme] || THEMES.any;
  const density = state.random.density;
  const locked = (s) => !all && state.locks[s];

  if (!locked("__bodyType")) state.bodyType = pickOne(["male", "female", "male", "female", "muscular", "teen", "pregnant", "child"].filter((b) => b !== "pregnant" || Math.random() < 0.3));
  const bt = state.bodyType;

  const slotOrder = ix.slots.map((s) => s.type_name).sort((a, b) => (CHILD_OF[a] ? 1 : 0) - (CHILD_OF[b] ? 1 : 0));
  // head first so required tags resolve
  slotOrder.sort((a, b) => (b === "head") - (a === "head") || (b === "body") - (a === "body"));

  for (const slot of slotOrder) {
    if (locked(slot)) continue;
    const info = slotInfo(slot);
    let pool = (ix.bySlot[slot] || []).filter((i) => availability(ix, state, i).ok);
    const re = theme.slots[slot];
    if (re) {
      const themed = pool.filter((i) => re.test(i.name));
      if (themed.length) pool = themed;
    }
    const parent = CHILD_OF[slot];
    let p = info.prob;
    if (slot === "body") p = 1;
    if (re) p = Math.max(p, 0.85);
    else if (p < 1) p = Math.min(0.97, p * density);
    if (parent && !state.slots[parent]?.id) p = 0;
    if (slot === "head") p = 1;
    if (slot === "head" && !re && Math.random() < 0.8) {
      const humans = pool.filter((i) => /human/i.test(i.name));
      if (humans.length) pool = humans;
    }
    if (slot === "body") pool = pool.filter((i) => i.id === "body/body").concat(Math.random() < 0.04 ? (ix.bySlot.body || []).filter((i) => i.bodyTypes.includes(bt)) : []);
    if (slot === "shadow") p = 0;
    if ((slot === "beard" || slot === "mustache") && !["male", "muscular"].includes(bt)) p = 0;
    if (!pool.length || Math.random() > p) { delete state.slots[slot]; continue; }
    const it = pickOne(pool);
    state.slots[slot] = { id: it.id, variant: it.variants.length ? pickOne(it.variants) : "", weight: state.slots[slot]?.weight || 1 };
  }

  // colours: a small harmonious cloth palette, natural skin unless monster/fantasy
  const head = state.slots.head && ix.byId.get(state.slots.head.id);
  const fantasy = state.random.fantasySkin || (head && ANTHRO_HEAD.test(head.name)) || theme === THEMES.monster;
  const clothOpts = Object.keys(cat.palettes.cloth.versions.ulpc);
  const scheme = [pickOne(clothOpts), pickOne(clothOpts), pickOne(clothOpts)];
  const metalOpts = Object.keys(cat.palettes.metal.versions.ulpc);
  const metal = pickOne(metalOpts);
  const seen = new Set();
  for (const { item } of selectedItems(ix, state)) {
    for (const ch of item.recolors) {
      if (seen.has(ch.type_name) || locked("color:" + ch.type_name)) continue;
      seen.add(ch.type_name);
      let key;
      if (ch.material === "body") {
        if (ch.type_name !== "body" && state.matchBody) continue;
        let opts = Object.keys(cat.palettes.body.versions.ulpc).concat(Object.keys(cat.palettes.body.versions.lpcr || {}).map((n) => "lpcr:" + n));
        if (!fantasy) opts = opts.filter((n) => !FANTASY_SKIN.test(n));
        else if (head && ANTHRO_HEAD.test(head.name) && Math.random() < 0.6) opts = opts.filter((n) => /fur_/.test(n));
        const n = pickOne(opts);
        key = n.startsWith("lpcr:") ? `body.lpcr.${n.slice(5)}` : `body.ulpc.${n}`;
      } else if (ch.material === "cloth") key = `cloth.ulpc.${Math.random() < 0.8 ? pickOne(scheme) : pickOne(clothOpts)}`;
      else if (ch.material === "metal") key = `metal.ulpc.${Math.random() < 0.75 ? metal : pickOne(metalOpts)}`;
      else {
        const groups = channelOptions(cat, ch).filter((g) => !/ANY/i.test(g.group));
        const opts = groups.flatMap((g) => g.options);
        if (!opts.length) continue;
        let o = pickOne(opts);
        if (ch.material === "hair" && !fantasy) {
          const natural = opts.filter((x) => /black|brown|blonde|chestnut|gray|white|platinum|ginger|auburn|redhead|sandy|ash|carrot|strawberry|raven|charcoal|silver/.test(x.name));
          if (natural.length && Math.random() < 0.85) o = pickOne(natural);
        }
        key = o.key;
      }
      state.colors[ch.type_name] = key;
    }
  }
  if (!locked("__scene")) {
    const anims = ["idle", "walk", "combat", "idle", "spellcast", "slash", "shoot", "run"];
    state.scene.animation = pickOne(anims);
    state.scene.direction = pickOne(["down", "down", "down", "left", "right"]);
  }
  return state;
}
