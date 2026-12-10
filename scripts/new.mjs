// Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
// Scaffold a new content file from the kind's example (see scripts/content-kinds.mjs).
//
//   npm run new -- <kind> <id> [--label "Nice name"] [--from <existing workflow file>] [--author "Name (url)"]
//   npm run new -- list                      list every kind with its folder and description
//
// Examples
//   npm run new -- styles art-nouveau --label "Art nouveau"
//   npm run new -- backgrounds haunted-manor
//   npm run new -- llm-tasks tavern-rumour --label "Tavern rumour"
//   npm run new -- workflow my_flux_txt2img --from workflows/z_image_turbo_api.json
//   npm run new -- pack my-pack              a folder of empty packs for several kinds (content/*/my-pack.json)
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { KINDS } from "./content-kinds.mjs";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const argv = process.argv.slice(2);
const flag = (n) => { const i = argv.indexOf(`--${n}`); return i >= 0 ? argv.splice(i, 2)[1] : undefined; };
const label = flag("label"), from = flag("from");
// author stamped into new files: --author "Name (url)", else package.json "author"
const pkgAuthor = (() => { try { const a = JSON.parse(fs.readFileSync(path.join(ROOT, "package.json"), "utf8")).author; return typeof a === "string" ? a : a?.url ? `${a.name} (${a.url})` : a?.name; } catch { return undefined; } })();
const author = flag("author") || pkgAuthor;
const [kind, id] = argv;
const die = (m) => { console.error(m); process.exit(1); };
const rel = (p) => path.relative(ROOT, p).replace(/\\/g, "/");
const writeNew = (file, text) => {
  if (fs.existsSync(file)) die(`${rel(file)} already exists`);
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, text);
  console.log(`created ${rel(file)}`);
};

if (!kind || kind === "list" || kind === "--help") {
  console.log("kinds (content/<kind>/):");
  for (const [k, K] of Object.entries(KINDS)) console.log(`  ${k.padEnd(18)} ${K.doc}`);
  console.log(`  ${"workflow".padEnd(18)} ComfyUI API workflow + .meta.json in workflows/`);
  console.log(`  ${"pack".padEnd(18)} one empty pack file per scene/style kind, named <id>.json`);
  process.exit(0);
}
if (!id || !/^[a-z0-9][a-z0-9_.-]*$/i.test(id)) die("usage: npm run new -- <kind> <id>   (id: letters, digits, - _ .)");

if (kind === "workflow") {
  const src = from ? path.resolve(ROOT, from) : path.join(ROOT, "workflows", "z_image_turbo_hires.json");
  if (!fs.existsSync(src)) die(`${from} not found`);
  writeNew(path.join(ROOT, "workflows", `${id}.json`), fs.readFileSync(src, "utf8"));
  const srcMeta = src.replace(/\.json$/, ".meta.json");
  const base = fs.existsSync(srcMeta) ? JSON.parse(fs.readFileSync(srcMeta, "utf8")) : {};
  writeNew(path.join(ROOT, "workflows", `${id}.meta.json`), JSON.stringify({
    $schema: "../schema/workflow-meta.schema.json", ...base, author,
    name: label || id.replace(/[_-]+/g, " "), description: "TODO: what this workflow does and when to use it.", order: 500,
  }, null, 2) + "\n");
  console.log("next: edit the graph (or replace it with ComfyUI → Export (API)), keep the %POSITIVE% / %NEGATIVE% / %SEED% / %WIDTH% / %HEIGHT% placeholders, then run: npm run validate");
  process.exit(0);
}

if (kind === "pack") {
  for (const k of ["styles", "backgrounds", "lighting", "framings", "themes", "traits"]) {
    writeNew(path.join(ROOT, "content", k, `${id}.json`), JSON.stringify({ $schema: `../../schema/content/${k}.schema.json`, $comment: `${id} pack: add entries keyed by id. Delete this file if unused.`, author, entries: {} }, null, 2) + "\n");
  }
  process.exit(0);
}

const K = KINDS[kind];
if (!K) die(`unknown kind "${kind}". Run: npm run new -- list`);

if (K.markdown) {
  const front = { author, id, label: label || id.replace(/[-_]+/g, " ").replace(/^./, (c) => c.toUpperCase()), hint: "TODO: one-line description shown on the button.", order: 100, output: "text", apply: "none" };
  writeNew(path.join(ROOT, "content", kind, `${id}.md`), `---\n${JSON.stringify(front, null, 2)}\n---\nTODO: write the instruction for the model. Variables: {{sheet}} {{description}} {{positive}} {{negative}} {{model}} {{name}} {{role}} {{input}} …
(see content/README.md). Conditionals: {{#if minor}}…{{else}}…{{/if}}.

CHARACTER SHEET:
{{sheet}}
`);
  process.exit(0);
}

const schema = `../../schema/content/${kind}.schema.json`;
const ex = K.example || {};
let doc;
if (K.map) doc = { $schema: schema, author, entries: ex };
else {
  const entry = { ...ex };
  if (label && "label" in entry) entry.label = label;
  if (label && "name" in entry) entry.name = label;
  doc = { $schema: schema, author, id, ...entry, order: entry.order ?? 500 };
}
writeNew(path.join(ROOT, "content", kind, `${id}.json`), JSON.stringify(doc, null, 2) + "\n");
console.log(`next: edit it (your editor autocompletes from ${schema.replace("../../", "")}), then reload the page or run: npm run validate`);
