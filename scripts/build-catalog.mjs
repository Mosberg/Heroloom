#!/usr/bin/env node
// Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
// Builds data/catalog.json (+ data/catalog.js for <script> loading) from everything in assets/.
//
//  - every spritesheet definition (assets/spritesheet_definitions/**/*.json) becomes a selectable item
//  - every meta_*.json contributes category priority / required body types / default animations
//  - every palette (assets/palette_definitions/**) becomes a recolor option
//  - every PNG under assets/spritesheets is matched against the item layer paths (coverage report)
//  - every other file in assets/ is counted in the inventory so nothing is silently ignored
//
// Usage: node scripts/build-catalog.mjs

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const ASSETS = path.join(ROOT, "assets");
const DEFS = path.join(ASSETS, "spritesheet_definitions");
const PALS = path.join(ASSETS, "palette_definitions");
const SHEETS = path.join(ASSETS, "spritesheets");
const OUT_DIR = path.join(ROOT, "data");

const BODY_TYPES = ["male", "female", "teen", "child", "muscular", "pregnant"];
const ANIMATION_DEFAULTS = ["spellcast", "thrust", "walk", "slash", "shoot", "hurt", "watering"];
const ANIMATIONS = {
  spellcast: { row: 0, num: 4, cycle: [0, 1, 2, 3, 4, 5, 6] },
  thrust: { row: 4, num: 4, cycle: [0, 1, 2, 3, 4, 5, 6, 7] },
  walk: { row: 8, num: 4, cycle: [1, 2, 3, 4, 5, 6, 7, 8] },
  slash: { row: 12, num: 4, cycle: [0, 1, 2, 3, 4, 5] },
  shoot: { row: 16, num: 4, cycle: [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12] },
  hurt: { row: 20, num: 1, cycle: [0, 1, 2, 3, 4, 5] },
  climb: { row: 21, num: 1, cycle: [0, 1, 2, 3, 4, 5] },
  idle: { row: 22, num: 4, cycle: [0, 0, 1] },
  jump: { row: 26, num: 4, cycle: [0, 1, 2, 3, 4, 1] },
  sit: { row: 30, num: 4, cycle: [0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 2, 2, 2, 2, 2] },
  emote: { row: 34, num: 4, cycle: [0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 2, 2, 2, 2, 2] },
  run: { row: 38, num: 4, cycle: [0, 1, 2, 3, 4, 5, 6, 7] },
  watering: { row: 4, num: 4, cycle: [0, 1, 4, 4, 4, 4, 5], folder: "thrust" },
  combat: { row: 42, num: 4, cycle: [0, 0, 1], folder: "combat_idle" },
  "1h_slash": { row: 46, num: 4, cycle: [0, 1, 2, 3, 4, 5, 6], folder: "backslash" },
  "1h_backslash": { row: 46, num: 4, cycle: [0, 1, 2, 3, 4, 5, 7, 8, 9, 10, 11, 12], folder: "backslash" },
  "1h_halfslash": { row: 50, num: 4, cycle: [0, 1, 2, 3, 4, 5], folder: "halfslash" },
};

const rel = (p) => path.relative(ROOT, p).split(path.sep).join("/");
const readJson = (p) => JSON.parse(fs.readFileSync(p, "utf8"));
const warnings = [];

function walk(dir, onFile) {
  for (const ent of fs.readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, ent.name);
    if (ent.isDirectory()) walk(p, onFile);
    else onFile(p);
  }
}

// ---------------------------------------------------------------- palettes
function buildPalettes() {
  const materials = {};
  let fileCount = 0;
  for (const mat of fs.readdirSync(PALS)) {
    const dir = path.join(PALS, mat);
    if (!fs.statSync(dir).isDirectory()) continue;
    const entry = { id: mat, label: mat, desc: "", default: null, base: null, versions: {} };
    for (const f of fs.readdirSync(dir)) {
      if (!f.endsWith(".json")) continue;
      fileCount++;
      const j = readJson(path.join(dir, f));
      if (f.startsWith("meta_")) {
        Object.assign(entry, { label: j.label, desc: j.desc, default: j.default, base: j.base });
      } else {
        // <material>_<version>.json
        const version = f.replace(/\.json$/, "").slice(mat.length + 1);
        entry.versions[version] = j;
      }
    }
    materials[mat] = entry;
  }
  return { materials, fileCount };
}

// ---------------------------------------------------------------- spritesheet file index
function indexSpritesheets() {
  const dirCounts = new Map(); // dir (relative to spritesheets, trailing slash) -> png count (recursive)
  let total = 0;
  walk(SHEETS, (p) => {
    if (!p.endsWith(".png")) return;
    total++;
    let d = path.relative(SHEETS, path.dirname(p)).split(path.sep).join("/");
    while (true) {
      const key = d ? d + "/" : "";
      dirCounts.set(key, (dirCounts.get(key) || 0) + 1);
      if (!d) break;
      const i = d.lastIndexOf("/");
      d = i < 0 ? "" : d.slice(0, i);
    }
  });
  return { dirCounts, total };
}

// ---------------------------------------------------------------- definitions
function normalizeRecolors(j) {
  const r = j.recolors;
  if (!r) return [];
  if (r.material) {
    return [{ type_name: j.type_name, label: null, material: r.material, base: r.base ?? null, source: r.source ?? null, palettes: r.palettes || [] }];
  }
  return Object.keys(r)
    .filter((k) => /^color_\d+$/.test(k))
    .sort()
    .map((k) => {
      const c = r[k];
      return {
        type_name: c.type_name || j.type_name,
        label: c.label || null,
        material: c.material,
        base: c.base ?? null,
        source: c.source ?? null,
        palettes: c.palettes || [],
      };
    });
}

function buildItems(dirCounts) {
  const metas = {}; // dir -> meta
  const items = [];
  let metaFiles = 0;
  walk(DEFS, (p) => {
    if (!p.endsWith(".json")) return;
    const d = path.relative(DEFS, path.dirname(p)).split(path.sep).join("/");
    if (path.basename(p).startsWith("meta_")) {
      metaFiles++;
      metas[d] = readJson(p);
    }
  });

  const metaChain = (dir) => {
    const chain = [];
    let d = dir;
    while (true) {
      if (metas[d]) chain.push(metas[d]);
      if (!d) break;
      const i = d.lastIndexOf("/");
      d = i < 0 ? "" : d.slice(0, i);
    }
    return chain; // nearest first
  };

  walk(DEFS, (p) => {
    if (!p.endsWith(".json") || path.basename(p).startsWith("meta_")) return;
    let j;
    try {
      j = readJson(p);
    } catch (e) {
      warnings.push(`Unparseable definition ${rel(p)}: ${e.message}`);
      return;
    }
    const id = path.relative(DEFS, p).split(path.sep).join("/").replace(/\.json$/, "");
    const dir = path.dirname(id) === "." ? "" : path.dirname(id);
    const chain = metaChain(dir);
    const layers = [];
    for (let n = 1; j[`layer_${n}`]; n++) {
      const L = j[`layer_${n}`];
      const paths = {};
      for (const bt of BODY_TYPES) if (typeof L[bt] === "string") paths[bt] = L[bt];
      const extra = {};
      for (const [k, v] of Object.entries(L)) if (k !== "zPos" && !BODY_TYPES.includes(k)) extra[k] = v;
      layers.push({ zPos: L.zPos ?? 0, paths, ...extra });
    }
    if (!layers.length) warnings.push(`Definition without layers: ${id}`);

    // coverage: count PNGs that live under each layer directory
    const prefixes = new Set();
    for (const L of layers) {
      for (const pth of Object.values(L.paths)) {
        const cut = pth.indexOf("${");
        let pre = cut >= 0 ? pth.slice(0, cut) : pth;
        if (pre && !pre.endsWith("/")) pre = pre.slice(0, pre.lastIndexOf("/") + 1);
        prefixes.add(pre);
      }
    }
    let files = 0;
    for (const pre of prefixes) files += dirCounts.get(pre) || 0;
    if (!files) warnings.push(`No PNGs found for ${id} (${[...prefixes].join(", ")})`);

    const animations = j.animations || chain.find((m) => m.animations)?.animations || ANIMATION_DEFAULTS;
    const credits = (j.credits || []).map((c) => ({ file: c.file, authors: c.authors || [], licenses: c.licenses || [], urls: c.urls || [], notes: c.notes || "" }));

    items.push({
      id,
      name: j.name,
      type_name: j.type_name,
      category: dir.split("/").filter(Boolean),
      priority: j.priority ?? chain.find((m) => m.priority != null)?.priority ?? null,
      bodyTypes: Object.keys(layers[0]?.paths || {}),
      layers,
      animations,
      variants: j.variants || [],
      recolors: normalizeRecolors(j),
      matchBodyColor: !!j.match_body_color,
      tags: j.tags || [],
      requiredTags: j.required_tags || [],
      replaceInPath: j.replace_in_path || null,
      aliases: j.aliases || null,
      preview: { row: j.preview_row ?? null, column: j.preview_column ?? null, x: j.preview_x_offset ?? 0, y: j.preview_y_offset ?? 0 },
      credits,
      pngCount: files,
      _prefixes: [...prefixes],
    });
  });
  items.sort((a, b) => a.id.localeCompare(b.id));
  return { items, metas, metaFiles };
}

// ---------------------------------------------------------------- inventory of everything else in assets/
function inventory(referencedPrefixes, dirCounts) {
  const byTop = {};
  let total = 0;
  walk(ASSETS, (p) => {
    total++;
    const r = path.relative(ASSETS, p).split(path.sep);
    const top = r.length > 1 ? r[0] : "(root)";
    const ext = path.extname(p).toLowerCase() || "(none)";
    const t = (byTop[top] ||= { files: 0, ext: {} });
    t.files++;
    t.ext[ext] = (t.ext[ext] || 0) + 1;
  });

  // spritesheet directories (2 levels deep) that no definition references
  const prefixes = [...referencedPrefixes];
  const isCovered = (dir) => prefixes.some((p) => p.startsWith(dir) || dir.startsWith(p));
  const orphanDirs = [];
  let coveredPngs = 0;
  for (const [dir, count] of dirCounts) {
    const depth = dir.split("/").length - 1;
    if (depth === 0) continue;
    if (!isCovered(dir)) {
      // only report the shallowest orphan directory
      const parent = dir.slice(0, dir.slice(0, -1).lastIndexOf("/") + 1);
      if (parent && !isCovered(parent)) continue;
      orphanDirs.push({ dir, pngs: count });
    }
  }
  // covered pngs = pngs under any referenced prefix (dedupe nested prefixes)
  const roots = prefixes.filter((p) => !prefixes.some((q) => q !== p && p.startsWith(q))).sort();
  for (const r of new Set(roots)) coveredPngs += dirCounts.get(r) || 0;
  orphanDirs.sort((a, b) => b.pngs - a.pngs);
  return { total, byTop, orphanDirs, coveredPngs };
}

// ---------------------------------------------------------------- main
const t0 = Date.now();
const palettes = buildPalettes();
const sheets = indexSpritesheets();
const { items, metas, metaFiles } = buildItems(sheets.dirCounts);
const allPrefixes = new Set(items.flatMap((i) => i._prefixes));
const inv = inventory(allPrefixes, sheets.dirCounts);
for (const i of items) delete i._prefixes;

// slot (type_name) index: where it lives in the tree and how many options it has
const slots = {};
for (const it of items) {
  const s = (slots[it.type_name] ||= { type_name: it.type_name, tops: {}, count: 0, priority: it.priority });
  s.count++;
  const top = it.category[0] || "misc";
  s.tops[top] = (s.tops[top] || 0) + 1;
}
for (const s of Object.values(slots)) {
  s.top = Object.entries(s.tops).sort((a, b) => b[1] - a[1])[0][0];
  delete s.tops;
}

// ComfyUI API workflows shipped in workflows/
const WF_DIR = path.join(ROOT, "workflows");
const workflows = fs.existsSync(WF_DIR)
  ? fs.readdirSync(WF_DIR).filter((f) => f.endsWith(".json")).map((f) => {
      let nodes = 0, kind = "api";
      try { const j = readJson(path.join(WF_DIR, f)); if (j.nodes && j.links) kind = "ui"; else nodes = Object.keys(j).length; } catch { kind = "invalid"; }
      return { file: `workflows/${f}`, name: f.replace(/\.json$/, "").replace(/[_-]+/g, " "), nodes, kind };
    })
  : [];

const catalog = {
  generatedAt: new Date().toISOString(),
  workflows,
  bodyTypes: BODY_TYPES,
  animations: ANIMATIONS,
  directions: ["up", "left", "down", "right"],
  frameSize: 64,
  palettes: palettes.materials,
  categoryMeta: metas,
  slots,
  items,
  stats: {
    definitions: items.length,
    metaFiles,
    paletteFiles: palettes.fileCount,
    slots: Object.keys(slots).length,
    pngTotal: sheets.total,
    pngCovered: inv.coveredPngs,
    assetFiles: inv.total,
    byTop: inv.byTop,
    orphanDirs: inv.orphanDirs,
    warnings,
  },
};

fs.mkdirSync(OUT_DIR, { recursive: true });
const json = JSON.stringify(catalog);
fs.writeFileSync(path.join(OUT_DIR, "catalog.json"), json);
fs.writeFileSync(path.join(OUT_DIR, "catalog.js"), `window.CATALOG=${json};\n`);

console.log(
  `catalog: ${items.length} items in ${Object.keys(slots).length} slots, ${Object.keys(palettes.materials).length} palette materials, ` +
    `${sheets.total} PNGs (${inv.coveredPngs} referenced), ${inv.total} asset files, ${workflows.length} ComfyUI workflows, ${warnings.length} warnings, ${Date.now() - t0} ms`,
);
if (warnings.length) console.log(warnings.slice(0, 15).map((w) => "  ! " + w).join("\n"));
if (inv.orphanDirs.length) console.log("unreferenced spritesheet dirs:", inv.orphanDirs.slice(0, 10).map((o) => `${o.dir} (${o.pngs})`).join(", "));
