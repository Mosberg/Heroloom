// Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
// "Design from concept": an LLM picks real catalog items & palette colours through a JSON schema whose
// enums ARE the catalog, so every answer maps 1:1 onto equippable sprite parts.
//   core   – required slots (object, one item + colour each)
//   extras – optional slots as an array of {slot, item, color}; anyOf ties each item enum to its slot,
//            so the model only adds what the concept calls for.
import { channelOptions, applyBodyType, availability, providedTags } from "./model.js";
import { SLOTS, LLM_TASKS, renderTemplate } from "./vocab.js";

export const CORE_SLOTS = ["head", "expression", "hair", "clothes", "legs", "shoes"];
export const EXTRA_SLOTS = [
  "beard", "mustache", "ears", "horns", "eyebrows", "hat", "facial_eyes", "facial_mask", "bandana", "earrings", "neck", "necklace",
  "vest", "jacket", "dress", "armour", "chainmail", "cape", "shoulders", "bracers", "gloves", "belt", "sash", "apron", "socks",
  "weapon", "shield", "backpack", "quiver", "wings", "tail", "prosthesis_hand", "prosthesis_leg",
];
export const DESIGN_SLOTS = [...CORE_SLOTS, ...EXTRA_SLOTS];
const NO_COLOR = new Set(["head", "expression", "ears", "horns", "eyebrows"]);
const uniq = (a) => [...new Set(a)];

/** unambiguous display label for an item (enum value) */
export function labelFor(item) {
  const last = item.category[item.category.length - 1];
  if (item.type_name === "weapon" && last === "bow") return `${item.name} bow`;
  if (/^(Armour)$/.test(item.name)) return `${item.name} (${SLOTS[item.type_name]?.label || item.type_name})`;
  return item.name;
}
const labels = (ix, slot) => uniq((ix.bySlot[slot] || []).map(labelFor));
function palettes(cat) {
  const pal = (m, vs) => uniq(vs.flatMap((v) => Object.keys(cat.palettes[m]?.versions?.[v] || {})));
  return {
    skin: pal("body", ["ulpc", "lpcr"]), eyes: pal("eye", ["ulpc"]), hair: pal("hair", ["ulpc"]),
    fabric: uniq([...pal("cloth", ["ulpc"]), ...pal("metal", ["ulpc"]), ...pal("wood", ["ulpc"])]),
  };
}
const colorEnum = (P, slot) => (["hair", "beard", "mustache"].includes(slot) ? P.hair : P.fabric);

export function designSchema(ix) {
  const P = palettes(ix.cat);
  const core = {};
  for (const s of CORE_SLOTS) {
    if (!ix.bySlot[s]?.length) continue;
    core[s] = NO_COLOR.has(s)
      ? { type: "string", enum: labels(ix, s) }
      : { type: "object", properties: { item: { type: "string", enum: labels(ix, s) }, color: { type: "string", enum: colorEnum(P, s) } }, required: ["item", "color"], additionalProperties: false };
  }
  const extra = EXTRA_SLOTS.filter((s) => ix.bySlot[s]?.length).map((s) => ({
    type: "object",
    properties: {
      slot: { type: "string", const: s },
      item: { type: "string", enum: labels(ix, s) },
      ...(NO_COLOR.has(s) ? {} : { color: { type: "string", enum: colorEnum(P, s) } }),
    },
    required: NO_COLOR.has(s) ? ["slot", "item"] : ["slot", "item", "color"],
    additionalProperties: false,
  }));
  return {
    type: "object",
    properties: {
      name: { type: "string" }, role: { type: "string" }, personality: { type: "string" },
      bodyType: { type: "string", enum: ix.cat.bodyTypes },
      skin: { type: "string", enum: P.skin },
      eyes: { type: "string", enum: P.eyes },
      core: { type: "object", properties: core, required: Object.keys(core), additionalProperties: false },
      extras: { type: "array", items: { anyOf: extra }, maxItems: 12 },
    },
    required: ["name", "role", "personality", "bodyType", "skin", "eyes", "core", "extras"],
    additionalProperties: false,
  };
}

/** the model cannot see schema enums, so the options are listed in the prompt as well */
/** "only for female: Robe, Bodice…" lines, so the model doesn't put a female-only robe on a male body */
function bodyTypeLimits(ix) {
  const by = new Map(); // label → Set(bodyTypes), over designable slots (heads already name their species/age)
  for (const slot of DESIGN_SLOTS) if (slot !== "head") for (const it of ix.bySlot[slot] || []) {
    const l = labelFor(it); if (!by.has(l)) by.set(l, new Set()); it.bodyTypes.forEach((b) => by.get(l).add(b));
  }
  const groups = new Map();
  for (const [l, bts] of by) if (!(bts.has("male") && bts.has("female"))) { const k = [...bts].sort().join(", "); if (!groups.has(k)) groups.set(k, []); groups.get(k).push(l); }
  return [...groups].map(([k, ls]) => `only for ${k}: ${ls.join("|")}`).join("\n");
}

export function designCatalogText(ix) {
  const P = palettes(ix.cat);
  const line = (s) => `${s}: ${labels(ix, s).join("|")}`;
  const limits = bodyTypeLimits(ix);
  return `CORE SLOTS (all required):\n${CORE_SLOTS.filter((s) => ix.bySlot[s]).map(line).join("\n")}\n\nOPTIONAL EXTRA SLOTS (add only what fits):\n${EXTRA_SLOTS.filter((s) => ix.bySlot[s]).map(line).join("\n")}${limits ? `\n\nBODY-TYPE LIMITS (these are not drawn on other body types; pick something else for them)\n${limits}` : ""}\n\nCOLOURS\nskin: ${P.skin.join("|")}\neyes: ${P.eyes.join("|")}\nhair/beard/mustache: ${P.hair.join("|")}\nclothing & gear (cloth|metal|wood): ${P.fabric.join("|")}`;
}

/** uses content/llm-tasks/design.md when loaded, else the built-in wording below */
export function designPrompt(concept, ix) {
  const t = Object.values(LLM_TASKS).find((x) => x.schema === "$design");
  if (t?.template) return renderTemplate(t.template, { input: concept, catalog: designCatalogText(ix) });
  return `Design a 2D fantasy RPG sprite character for this concept: "${concept}".

${designCatalogText(ix)}

Rules:
- Copy item and colour names exactly from the lists.
- "core" fills every core slot. "head" picks species/face (e.g. Human Male, Human Female Elderly, Orc male, Skeleton); "expression" the face.
- "extras" lists ONLY optional pieces the concept implies: usually 3–8 (headwear, outerwear, belt, weapon…). Never add wings, tails, horns, masks, prostheses or shields unless the concept mentions or clearly implies them.
- Colours should form a coherent palette that suits the concept.
- bodyType is one of: male, female, muscular, pregnant, teen, child.
- Keep name, role and personality short.`;
}

/** apply an LLM design onto a state. Returns { applied: [], skipped: [] } */
export function applyDesign(ix, state, d) {
  const { cat } = ix;
  const applied = [], skipped = [];
  if (!d || typeof d !== "object") return { applied, skipped: ["no design"] };
  if (cat.bodyTypes.includes(d.bodyType)) applyBodyType(ix, state, d.bodyType);
  if (d.name) state.identity.name = d.name;
  if (d.role) state.identity.role = d.role;
  if (d.personality) state.identity.personality = d.personality;
  const keyFor = (ch, name) => { for (const g of channelOptions(cat, ch)) { const o = g.options.find((x) => x.name === name); if (o) return o.key; } return null; };
  if (d.skin) { const k = keyFor({ material: "body", palettes: ["ulpc", "lpcr"] }, d.skin); if (k) state.colors.body = k; }
  if (d.eyes) { const k = keyFor({ material: "eye", palettes: ["ulpc"] }, d.eyes); if (k) state.colors.eyes = k; }

  // a design replaces the outfit: clear all designable slots first
  for (const s of DESIGN_SLOTS) if (s !== "head" && !state.locks?.[s]) delete state.slots[s];
  const picks = [];
  for (const [slot, v] of Object.entries(d.core || {})) picks.push(typeof v === "string" ? { slot, item: v } : { slot, ...v });
  for (const e of d.extras || []) if (e?.slot) picks.push(e);
  picks.sort((a, b) => (b.slot === "head") - (a.slot === "head")); // head first: faces need its tags

  for (const { slot, item: label, color } of picks) {
    if (!DESIGN_SLOTS.includes(slot) || state.locks?.[slot]) continue;
    const cands = (ix.bySlot[slot] || []).filter((i) => labelFor(i) === label || i.name === label);
    const tags = providedTags(ix, state);
    const it = cands.find((i) => availability(ix, state, i, tags).ok) || cands[0];
    if (!it) { skipped.push(`${slot}: ${label}`); continue; }
    state.slots[slot] = { id: it.id, variant: it.variants[0] || "", weight: 1 };
    if (color) {
      if (it.variants.length) { const v = it.variants.find((x) => x.replace(/ /g, "_") === color || x === color); if (v) state.slots[slot].variant = v; }
      const ch = it.recolors[0];
      if (ch && !(it.matchBodyColor && ch.material === "body")) { const k = keyFor(ch, color); if (k) state.colors[ch.type_name] = k; }
    }
    applied.push(`${SLOTS[slot]?.label || slot}: ${label}${color ? ` (${color})` : ""}`);
  }
  return { applied, skipped };
}
