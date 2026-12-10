// Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
// node scripts/design-test.mjs "concept"  (LM Studio must be running; talks to it directly)
import fs from "node:fs";
import { defaultState } from "../app/model.js";
import { loadAll } from "./lib.mjs";
import { describe, buildPrompts } from "../app/generator.js";
import { LM_DEFAULTS, LM_SYSTEM, lmChat, extractJSON } from "../app/integrations.js";
import { designSchema, designPrompt, applyDesign } from "../app/llm-design.js";
const { cat, ix } = loadAll();
const concept = process.argv[2] || "a grizzled old pirate captain with a hook hand and a red coat";
const schema = designSchema(ix);
console.log("schema bytes:", JSON.stringify(schema).length);
const t0 = Date.now();
const text = await lmChat({ ...LM_DEFAULTS, proxy: false, maxTokens: 1500, temperature: 0.7 }, { messages: [{ role: "system", content: LM_SYSTEM }, { role: "user", content: designPrompt(concept, ix) }], schema });
const d = extractJSON(text);
console.log(`${((Date.now() - t0) / 1000).toFixed(1)}s`, d ? "JSON ok" : "NO JSON: " + text.slice(0, 300));
const st = defaultState(ix);
const r = applyDesign(ix, st, d);
console.log("applied:", r.applied.join(" | "));
if (r.skipped.length) console.log("skipped:", r.skipped);
const ds = describe(ix, st);
console.log("\n" + ds.prose + "\n\nPOS: " + buildPrompts(ix, st, ds).positive);
