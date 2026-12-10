// Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
// Shared bootstrap for Node scripts: loads data/catalog.json + compiles content/ (fresh, no build needed),
// applies the content to app/vocab.js and returns the catalog index.
import fs from "node:fs";
import { applyContent } from "../app/vocab.js";
import { buildIndex } from "../app/model.js";
import { compileContent } from "./build-content.mjs";

export function loadAll() {
  const cat = JSON.parse(fs.readFileSync(new URL("../data/catalog.json", import.meta.url)));
  const { content, errors } = compileContent();
  if (errors.length) throw new Error(`content errors:\n${errors.join("\n")}`);
  applyContent(content);
  return { cat, content, ix: buildIndex(cat) };
}
