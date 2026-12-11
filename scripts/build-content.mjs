// Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
// Compiles every drop-in file under content/** and workflows/** into data/content.json, validates it against
// scripts/content-kinds.mjs and (re)generates the JSON Schemas in schema/content/ for editor autocompletion.
//
//   node scripts/build-content.mjs            build + write data/content.json + schemas
//   node scripts/build-content.mjs --check    validate only (exit 1 on errors)
//
// serve.mjs calls compileContent() on every request for /data/content.json, so while the dev server is running
// a new or edited content file shows up on page reload without rebuilding.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { KINDS, WORKFLOW_META, validate, fileSchema } from "./content-kinds.mjs";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

const rel = (p) => path.relative(ROOT, p).replace(/\\/g, "/");
const byOrder = (a, b) => (a[1].order ?? 1e9) - (b[1].order ?? 1e9);

/** "---\n{json}\n---\nbody" → { meta, body } */
export function parseFrontMatter(text) {
  const m = text.replace(/^﻿/, "").match(/^---\s*\r?\n([\s\S]*?)\r?\n---\s*\r?\n?([\s\S]*)$/);
  if (!m) return { meta: {}, body: text.trim() };
  return { meta: JSON.parse(m[1]), body: m[2].trim() };
}

// core.json first, then everything else alphabetically (so packs override core); _files and *.example skipped.
function listFiles(dir, exts) {
  if (!fs.existsSync(dir)) return [];
  const files = [];
  const walk = (d) => {
    for (const e of fs.readdirSync(d, { withFileTypes: true })) {
      const p = path.join(d, e.name);
      if (e.isDirectory()) walk(p);
      else if (exts.some((x) => e.name.endsWith(x))) files.push(p);
    }
  };
  walk(dir);
  const rank = (p) => (path.basename(p).startsWith("core.") ? 0 : 1);
  return files.sort((a, b) => rank(a) - rank(b) || a.localeCompare(b));
}

export function compileContent(root = ROOT) {
  const errors = [], warnings = [];
  const content = { kinds: {}, sources: {}, system: "", workflows: [] };

  for (const [kind, K] of Object.entries(KINDS)) {
    const dir = path.join(root, "content", kind);
    const merged = new Map();
    const sources = [];
    const add = (id, entry, file, extra = null) => {
      if (entry && typeof entry === "object" && entry.disabled) { merged.delete(id); return; }
      const errs = validate(K.entry, entry, `${file} → ${id}`);
      if (errs.length) { errors.push(...errs); return; }
      merged.set(id, extra ? { ...entry, ...extra } : entry);
    };
    if (K.markdown) {
      for (const f of listFiles(dir, [".md"])) {
        const r = rel(f);
        let parsed;
        try { parsed = parseFrontMatter(fs.readFileSync(f, "utf8")); } catch (e) { errors.push(`${r}: front-matter is not valid JSON (${e.message})`); continue; }
        sources.push(r);
        const base = path.basename(f, ".md");
        if (base === "_system") { content.system = parsed.body; continue; }
        if (base.startsWith("_")) continue;
        const { id = base, ...meta } = parsed.meta;
        add(id, meta, r, { template: parsed.body });
      }
      // template is not part of the schema'd front matter
      for (const [id, e] of merged) if (!e.template) warnings.push(`llm-tasks/${id}: empty prompt body`);
    } else {
      for (const f of listFiles(dir, [".json"])) {
        const r = rel(f);
        let data;
        try { data = JSON.parse(fs.readFileSync(f, "utf8")); } catch (e) { errors.push(`${r}: invalid JSON (${e.message})`); continue; }
        sources.push(data.author ? `${r} (${data.author})` : r);
        if (data.entries && typeof data.entries === "object") {
          for (const [id, entry] of Object.entries(data.entries)) add(id, entry, r);
        } else if (!K.map && data.id) {
          const { id, $schema, $comment, author, ...entry } = data;
          add(id, entry, r);
        } else errors.push(`${r}: expected { "entries": { … } }${K.map ? "" : " or a single entry with \"id\""}`);
      }
    }
    const list = K.map ? [...merged] : [...merged].sort(byOrder);
    content.kinds[kind] = Object.fromEntries(list);
    content.sources[kind] = sources;
  }

  // style previews: content/styles/previews/<id>.webp unless the entry names its own image
  for (const [id, s] of Object.entries(content.kinds.styles)) {
    const def = `content/styles/previews/${id}.webp`;
    if (!s.image && fs.existsSync(path.join(root, def))) s.image = def;
    else if (s.image && !/^https?:/.test(s.image) && !fs.existsSync(path.join(root, s.image))) warnings.push(`styles → ${id}: image "${s.image}" not found`);
  }

  // ---------------------------------------------------------------- workflows (+ optional .meta.json sidecars)
  const wfDir = path.join(root, "workflows");
  for (const f of listFiles(wfDir, [".json"]).filter((f) => !f.endsWith(".meta.json"))) {
    const r = rel(f);
    let wf;
    try { wf = JSON.parse(fs.readFileSync(f, "utf8")); } catch (e) { errors.push(`${r}: invalid JSON (${e.message})`); continue; }
    const isApi = wf && typeof wf === "object" && !Array.isArray(wf.nodes) && Object.values(wf).every((n) => n && typeof n === "object" && "class_type" in n);
    if (!isApi) { warnings.push(`${r}: not an API-format workflow (export with "Save (API)" in ComfyUI) — skipped`); continue; }
    const metaFile = f.replace(/\.json$/, ".meta.json");
    let meta = {};
    if (fs.existsSync(metaFile)) {
      try { meta = JSON.parse(fs.readFileSync(metaFile, "utf8")); } catch (e) { errors.push(`${rel(metaFile)}: invalid JSON (${e.message})`); }
      delete meta.$schema; delete meta.$comment;
      errors.push(...validate(WORKFLOW_META, meta, rel(metaFile)));
    }
    const text = JSON.stringify(wf);
    const placeholders = [...new Set([...text.matchAll(/%([A-Za-z_][A-Za-z0-9_]*)%/g)].map((m) => m[1].toUpperCase()))];
    const classes = Object.values(wf).map((n) => n.class_type);
    content.workflows.push({
      file: r,
      name: meta.name || path.basename(f, ".json").replace(/[_-]+/g, " "),
      nodes: classes.length,
      kind: "api",
      classes: [...new Set(classes)],
      placeholders,
      ...meta,
    });
  }
  content.workflows.sort((a, b) => (a.order ?? 1e9) - (b.order ?? 1e9) || a.file.localeCompare(b.file));

  // ---------------------------------------------------------------- cross-checks
  const k = content.kinds;
  for (const [id, s] of Object.entries(k.slots)) {
    if (s.group && !k.groups[s.group]) errors.push(`slots → ${id}: unknown group "${s.group}"`);
    if (s.parent && !k.slots[s.parent]) warnings.push(`slots → ${id}: parent "${s.parent}" is not a known slot`);
  }
  for (const [id, s] of Object.entries(k.styles)) for (const m of s.modifiers || []) {
    if (!k["style-modifiers"]?.[m]) errors.push(`styles → ${id}: unknown style modifier "${m}"`);
  }
  for (const [id, t] of Object.entries(k["llm-tasks"])) {
    if (t.output === "json" && !t.schema) errors.push(`llm-tasks → ${id}: output "json" needs a "schema"`);
    if (t.input && !/\{\{\s*input\s*\}\}/.test(t.template || "")) warnings.push(`llm-tasks → ${id}: has an input but the template never uses {{input}}`);
  }
  for (const [id, p] of Object.entries(k["comfy-presets"])) {
    if (p.prompt?.model && !k.models[p.prompt.model]) errors.push(`comfy-presets → ${id}: unknown model family "${p.prompt.model}"`);
    if (p.file && !content.workflows.some((w) => w.file === p.file)) errors.push(`comfy-presets → ${id}: workflow "${p.file}" not found`);
  }
  for (const w of content.workflows) if (w.family && !k.models[w.family]) errors.push(`${w.file}: meta family "${w.family}" is not in content/models`);
  for (const [id, p] of Object.entries(k["character-presets"])) for (const [t, v] of Object.entries(p.state.traits || {})) {
    if (!k.traits[t]) errors.push(`character-presets → ${id}: unknown trait "${t}"`);
    else if (v && !k.traits[t].options[v]) errors.push(`character-presets → ${id}: trait ${t} has no option "${v}"`);
  }

  content.stats = Object.fromEntries(Object.entries(k).map(([n, v]) => [n, Object.keys(v).length]));
  return { content, errors, warnings };
}

export function writeSchemas(root = ROOT) {
  const dir = path.join(root, "schema", "content");
  fs.mkdirSync(dir, { recursive: true });
  for (const kind of Object.keys(KINDS)) {
    if (KINDS[kind].markdown) {
      const s = { $schema: "https://json-schema.org/draft/2020-12/schema", title: `content/${kind} front matter`, description: KINDS[kind].doc, ...KINDS[kind].entry };
      fs.writeFileSync(path.join(dir, `${kind}.schema.json`), JSON.stringify(s, null, 2) + "\n");
    } else fs.writeFileSync(path.join(dir, `${kind}.schema.json`), JSON.stringify(fileSchema(kind), null, 2) + "\n");
  }
  const wm = { $schema: "https://json-schema.org/draft/2020-12/schema", title: "workflows/*.meta.json", ...WORKFLOW_META, properties: { $schema: { type: "string" }, $comment: { type: "string" }, ...WORKFLOW_META.properties } };
  fs.writeFileSync(path.join(root, "schema", "workflow-meta.schema.json"), JSON.stringify(wm, null, 2) + "\n");
  // the whole KINDS table, in order, for the Python port (heroloom/build.py compiles content/ from it)
  const kinds = { $comment: "Generated from scripts/content-kinds.mjs by build-content.mjs. Do not edit.", kinds: Object.entries(KINDS).map(([id, K]) => ({ id, ...K })), workflowMeta: WORKFLOW_META };
  fs.writeFileSync(path.join(dir, "kinds.json"), JSON.stringify(kinds, null, 2) + "\n");
}

export function buildContent(root = ROOT) {
  const res = compileContent(root);
  if (!res.errors.length) {
    fs.mkdirSync(path.join(root, "data"), { recursive: true });
    fs.writeFileSync(path.join(root, "data", "content.json"), JSON.stringify(res.content));
  }
  return res;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const check = process.argv.includes("--check");
  const t0 = Date.now();
  const res = check ? compileContent() : buildContent();
  if (!check) writeSchemas();
  for (const w of res.warnings) console.warn("warn:", w);
  for (const e of res.errors) console.error("error:", e);
  const s = res.content.stats;
  console.log(`content: ${Object.entries(s).map(([k, v]) => `${v} ${k}`).join(", ")}; ${res.content.workflows.length} workflows; ${res.errors.length} errors, ${res.warnings.length} warnings (${Date.now() - t0} ms)${check ? " [check only]" : ""}`);
  if (res.errors.length) process.exit(1);
}
