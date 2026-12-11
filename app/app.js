// Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
// UI controller.
import * as V from "./vocab.js";
import {
  buildIndex, defaultState, applyBodyType, randomize, channelOptions, channelDefaultKey, keyColors, keyName,
  availability, providedTags, itemChannelKeys, channelSourceColors, selectedItems,
} from "./model.js";
import { describe, buildPrompts, characterJSON, characterCard, credits, creditsText, describeItem, approxTokens } from "./generator.js";
import { renderFrame } from "./preview.js";

import { $, $$, h, esc, clone, toast, copy, download, slug, field, sel, opts, txt, area, chk, seg, fill } from "./dom.js";
import { initIntegrations, renderLMPane, renderComfyPane, renderAIOutput, renderRendersOutput, sizeControl, comicSource } from "./integrations-ui.js";
import { initComic, renderComicOutput } from "./comic.js";

// ------------------------------------------------------------------ state
let cat, ix, state;
const undoStack = [], redoStack = [];
const ui = { editorTab: "character", outTab: "desc", openGroups: new Set(["body", "head", "hair", "torso"]), search: "", onlySelected: false, playing: true, frame: 0, bg: "checker", assetQuery: "", assetSlot: "", batchText: "" };
const STORE = "heroloom:state", PRESETS = "heroloom:presets", UISTORE = "heroloom:ui";
// one-time migration from the project's former name (Character Forge)
try { for (const k of ["state", "presets", "ui", "comfy-presets"]) { const old = localStorage.getItem(`character-forge:${k}`); if (old !== null && localStorage.getItem(`heroloom:${k}`) === null) localStorage.setItem(`heroloom:${k}`, old); } } catch {}

function save() {
  try { localStorage.setItem(STORE, JSON.stringify(state)); localStorage.setItem(UISTORE, JSON.stringify({ editorTab: ui.editorTab, outTab: ui.outTab, open: [...ui.openGroups], bg: ui.bg })); } catch {}
}
function merge(base, over) {
  if (Array.isArray(base) || typeof base !== "object" || base === null) return over === undefined ? base : over;
  const out = { ...base };
  for (const k of Object.keys(over || {})) out[k] = k in base && typeof base[k] === "object" && base[k] !== null && !Array.isArray(base[k]) && !["slots", "colors", "locks"].includes(k) ? merge(base[k], over[k]) : over[k];
  return out;
}
function sanitize(s) {
  const d = defaultState(ix);
  const m = merge(d, s || {});
  for (const [slot, sel] of Object.entries(m.slots)) if (!sel || !ix.byId.has(sel.id)) delete m.slots[slot];
  if (!cat.bodyTypes.includes(m.bodyType)) m.bodyType = "male";
  for (const [t, o] of Object.entries(m.traits || {})) if (!V.TRAITS[t]?.options?.[o]) delete m.traits[t];
  return m;
}

/** mutate state; structural=true re-renders the editor panes as well */
function update(fn, { structural = false, history = true } = {}) {
  if (history) { undoStack.push(JSON.stringify(state)); if (undoStack.length > 80) undoStack.shift(); redoStack.length = 0; }
  fn(state);
  save();
  if (structural) renderEditor();
  else refreshAppearanceCounts();
  renderAll();
}
let typingTimer = null, typingSnapshot = null;
/** text-field updates: one undo step per burst of typing, no editor re-render (keeps focus) */
function updateText(fn) {
  if (!typingSnapshot) typingSnapshot = JSON.stringify(state);
  fn(state); save(); renderAll();
  clearTimeout(typingTimer);
  typingTimer = setTimeout(() => { undoStack.push(typingSnapshot); redoStack.length = 0; typingSnapshot = null; }, 700);
}
function undo() { if (!undoStack.length) return; redoStack.push(JSON.stringify(state)); state = JSON.parse(undoStack.pop()); save(); renderEditor(); renderAll(); }
function redo() { if (!redoStack.length) return; undoStack.push(JSON.stringify(state)); state = JSON.parse(redoStack.pop()); save(); renderEditor(); renderAll(); }

// ------------------------------------------------------------------ boot
async function boot() {
  try {
    const get = (u) => fetch(u, { cache: "no-cache" }).then((r) => { if (!r.ok) throw new Error(`${u}: HTTP ${r.status}`); return r.json(); });
    const [c, content] = await Promise.all([get("data/catalog.json"), get("data/content.json")]);
    cat = c;
    V.applyContent(content);
    if (content.errors?.length) { console.warn("content errors:\n" + content.errors.join("\n")); setTimeout(() => toast(`${content.errors.length} content error(s) — invalid entries skipped (see console / npm run validate)`, 6000), 300); }
  } catch (e) {
    document.querySelector(".layout").innerHTML = `<div class="panel" style="padding:20px;grid-column:1/-1"><h2>Catalog not found</h2><p>Run <code>npm start</code> (or <code>node scripts/build-catalog.mjs</code> then <code>node serve.mjs</code>) and open <code>http://localhost:5173/app/</code>. The page has to be served over HTTP, not opened as a file.</p><p class="hint">${esc(e.message)}</p></div>`;
    return;
  }
  ix = buildIndex(cat);
  $("#stat-items").textContent = cat.stats.definitions.toLocaleString();
  let s = null;
  const m = location.hash.match(/^#s=(.+)$/);
  if (m) { try { s = JSON.parse(decodeURIComponent(escape(atob(m[1].replace(/-/g, "+").replace(/_/g, "/"))))); } catch { toast("Could not read shared link"); } history.replaceState(null, "", location.pathname); }
  if (!s) try { s = JSON.parse(localStorage.getItem(STORE)); } catch {}
  state = sanitize(s);
  try { const u = JSON.parse(localStorage.getItem(UISTORE)); if (u) { ui.editorTab = u.editorTab || ui.editorTab; ui.outTab = u.outTab || ui.outTab; if (u.open) ui.openGroups = new Set(u.open); ui.bg = u.bg || ui.bg; } } catch {}

  // header
  const theme = $("#theme");
  for (const [k, t] of Object.entries(V.THEMES)) theme.append(h("option", { value: k, text: t.label }));
  theme.value = state.random.theme;
  theme.onchange = () => update((s) => { s.random.theme = theme.value; }, { history: false });
  $("#btn-random").onclick = doRandom;
  $("#btn-colors").onclick = doColors;
  $("#btn-undo").onclick = undo;
  $("#btn-redo").onclick = redo;
  $("#btn-reset").onclick = () => { if (confirm("Reset to the default character? (You can undo.)")) update((s) => { const keep = { lm: s.lm, comfy: s.comfy, voice: s.voice }; Object.assign(s, defaultState(ix), keep); }, { structural: true }); };
  $("#btn-share").onclick = share;
  $("#btn-import").onclick = () => $("#import-file").click();
  $("#import-file").onchange = importFile;
  $("#btn-presets").onclick = (e) => { e.stopPropagation(); togglePresets(); };

  // tabs
  for (const nav of $$("[data-tabs]")) {
    nav.addEventListener("click", (e) => {
      const b = e.target.closest("[data-tab]"); if (!b) return;
      if (nav.dataset.tabs === "editor") { ui.editorTab = b.dataset.tab; showEditorTab(); }
      else { ui.outTab = b.dataset.tab; renderOutputs(); }
      save();
    });
  }
  // appearance tools
  $("#slot-search").oninput = (e) => { ui.search = e.target.value.trim().toLowerCase(); renderAppearance(); };
  $("#only-selected").onchange = (e) => { ui.onlySelected = e.target.checked; renderAppearance(); };
  $("#btn-expand").onclick = () => { const all = ui.openGroups.size < V.GROUPS.length; ui.openGroups = new Set(all ? V.GROUPS.map((g) => g.id) : []); $("#btn-expand").textContent = all ? "Collapse all" : "Expand all"; renderAppearance(); save(); };
  $("#btn-clear").onclick = () => update((s) => { for (const k of Object.keys(s.slots)) if (!["body", "head"].includes(k) && !s.locks[k]) delete s.slots[k]; }, { structural: true });

  // stage
  const anim = $("#anim");
  for (const [k] of Object.entries(cat.animations)) anim.append(h("option", { value: k, text: `Pose: ${V.POSES[k]?.[1].split(",")[0] || k}` }));
  anim.onchange = () => update((s) => { s.scene.animation = anim.value; }, { structural: ui.editorTab === "scene" });
  $(".dirpad").onclick = (e) => { const b = e.target.closest("[data-dir]"); if (b) update((s) => { s.scene.direction = b.dataset.dir; }, { structural: ui.editorTab === "scene" }); };
  $("#btn-play").onclick = () => { ui.playing = !ui.playing; $("#btn-play").textContent = ui.playing ? "❚❚" : "▶"; };
  $("#bg").value = ui.bg;
  $("#bg").onchange = (e) => { ui.bg = e.target.value; $("#canvas-wrap").dataset.bg = ui.bg; save(); };
  $("#canvas-wrap").dataset.bg = ui.bg;
  $("#btn-png").onclick = savePng;

  // output
  $("#btn-copy").onclick = () => { const o = currentOutput(); copy(o.text, `Copied ${o.label}`); };
  $("#btn-dl").onclick = () => { const o = currentOutput(); download(o.file, o.text, o.type); };
  $$("[data-copy]").forEach((b) => (b.onclick = () => copy(b.dataset.copy === "pos" ? out.prompts.positive : out.prompts.negative, `Copied ${b.dataset.copy === "pos" ? "positive" : "negative"} prompt`)));

  // keyboard
  document.addEventListener("keydown", (e) => {
    const typing = /INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName);
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z" && !typing) { e.preventDefault(); e.shiftKey ? redo() : undo(); }
    else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "y" && !typing) { e.preventDefault(); redo(); }
    else if (!typing && !e.ctrlKey && !e.metaKey && !e.altKey) {
      if (e.key === "r") doRandom();
      else if (e.key === "c") doColors();
    }
    if (e.key === "Escape") { closePopover(); $("#presets-pop").hidden = true; }
  });
  document.addEventListener("click", (e) => {
    if (!e.target.closest("#popover") && !e.target.closest(".swatch-btn")) closePopover();
    if (!e.target.closest(".menu")) $("#presets-pop").hidden = true;
  });

  initIntegrations({
    ix, getState: () => state, update, updateText, getOut: () => out, renderAll,
    showOutput: (t) => { ui.outTab = t; renderOutputs(); }, outTab: () => ui.outTab,
    rerenderPane: (name) => (name === "lmstudio" ? renderLMPane($("#pane-lmstudio")) : renderComfyPane($("#pane-comfy"))),
  });
  initComic({ getState: () => state, renderAll }, comicSource);
  renderEditor();
  renderAll();
  loop();
}

function doRandom() { update((s) => randomize(ix, s), { structural: true }); }
function doColors() {
  update((s) => {
    // re-roll colours only: lock every item slot temporarily
    const saved = s.locks; const locks = { ...saved, __bodyType: true, __scene: true };
    for (const k of Object.keys(s.slots)) locks[k] = true;
    for (const t of ix.slots) locks[t.type_name] = true;
    s.locks = locks; randomize(ix, s); s.locks = saved;
  }, { structural: true });
}

// ------------------------------------------------------------------ editor
function showEditorTab() {
  for (const b of $$('[data-tabs="editor"] [data-tab]')) b.setAttribute("aria-selected", b.dataset.tab === ui.editorTab);
  for (const p of $$(".editor [data-pane]")) p.hidden = p.dataset.pane !== ui.editorTab;
  if (ui.editorTab === "assets" && !$("#pane-assets").childElementCount) renderAssets();
}
function renderEditor() {
  showEditorTab();
  renderCharacter();
  renderAppearance();
  renderScene();
  renderPrompt();
  renderBatch();
  renderLMPane($("#pane-lmstudio"));
  renderComfyPane($("#pane-comfy"));
  $("#theme").value = state.random.theme;
}


function renderCharacter() {
  const p = $("#pane-character"); p.replaceChildren();
  const I = state.identity;
  const it = (k) => (v) => updateText((s) => { s.identity[k] = v; });
  fill(p, 
    h("h3", { class: "section-title", text: "Identity" }),
    h("div", { class: "row" },
      field("Name", txt(I.name, it("name"), { placeholder: "optional" })),
      field("Role / class", h("div", {}, txt(I.role, it("role"), { list: "roles", placeholder: "e.g. wandering knight" }), h("datalist", { id: "roles" }, V.ROLES.map((r) => h("option", { value: r })))))),
    field("Body type (sprite base)", seg(cat.bodyTypes.map((b) => ({ value: b, label: V.cap(b) })), state.bodyType, (b) => update((s) => applyBodyType(ix, s, b), { structural: true }))),
    h("div", { class: "row" },
      field("Presentation", sel([{ value: "auto", label: "Auto (from body)" }, { value: "masculine", label: "Masculine" }, { value: "feminine", label: "Feminine" }, { value: "androgynous", label: "Androgynous" }], I.gender, (v) => update((s) => { s.identity.gender = v; }))),
      field("Age", sel(["auto", "child", "teen", "young adult", "adult", "middle-aged", "elderly", "ancient"].map((a) => ({ value: a, label: a === "auto" ? "Auto (from body/head)" : V.cap(a) })), I.age, (v) => update((s) => { s.identity.age = v; })))),
    h("div", { class: "row" },
      field("Height", sel(["", "short", "petite", "average-height", "tall", "towering"].map((a) => ({ value: a, label: a ? V.cap(a) : "Unspecified" })), I.height, (v) => update((s) => { s.identity.height = v; }))),
      field("Build", sel(["", "slender", "lean", "wiry", "athletic", "stocky", "muscular", "heavyset", "plump", "lanky", "curvy"].map((a) => ({ value: a, label: a ? V.cap(a) : "Auto (from body)" })), I.build, (v) => update((s) => { s.identity.build = v; })))),
    h("h3", { class: "section-title", text: "Core colors" }),
    h("div", { class: "row3" },
      field("Skin / fur", swatchButton({ type_name: "body", material: "body", palettes: ["ulpc", "lpcr", "all.lpcr"] }, "body")),
      field("Eyes", swatchButton({ type_name: "eyes", material: "eye", palettes: ["ulpc", "lpcr"] }, "eyes")),
      field("Hair", swatchButton({ type_name: "hair", material: "hair", palettes: ["ulpc", "lpcr", "all.lpcr"] }, "hair"))),
    h("div", { class: "checks" },
      chk("Skin-coloured parts (head, ears, nose…) match the body", state.matchBody, (v) => update((s) => { s.matchBody = v; }))),
    Object.keys(V.TRAITS).length ? [
      h("h3", { class: "section-title", text: "Extra traits" }),
      h("p", { class: "hint", style: { margin: "0 0 6px" }, text: "Appearance details that have no sprite layer. Add more in content/traits/." }),
      h("div", { class: "row" }, Object.entries(V.TRAITS).map(([id, t]) => field(t.label, sel([{ value: "", label: "—" }, ...Object.entries(t.options).map(([o, x]) => ({ value: o, label: x.label }))], state.traits?.[id] || "", (v) => update((s) => { s.traits ||= {}; if (v) s.traits[id] = v; else delete s.traits[id]; }))))),
    ] : null,
    h("h3", { class: "section-title", text: "Personality & story" }),
    field("Personality / demeanor", txt(I.personality, it("personality"), { placeholder: "e.g. stern but kind, quietly confident" }), "Shapes the description's opening, not the image prompt."),
    field("Distinguishing marks", txt(I.marks, it("marks"), { placeholder: "e.g. a jagged scar across the left cheek" }), "Added to both the description and the prompt."),
    field("Backstory / notes", area(I.backstory, it("backstory"), { rows: 3, placeholder: "Appended as a closing paragraph of the description." })),
    field("Extra prompt tags", txt(I.extraTags, it("extraTags"), { placeholder: "comma-separated, e.g. freckles, glowing runes" })),
  );
}

// ---- colour swatches & popover
function ramp(colors) { return h("span", { class: "ramp" }, (colors || []).map((c) => h("i", { style: { background: c } }))); }
function currentKeyFor(ch, item) {
  if (item) { const r = itemChannelKeys(ix, state, item).find((x) => x.ch.type_name === ch.type_name); if (r) return r.key; }
  return state.colors[ch.type_name] ?? channelDefaultKey(cat, ch);
}
function swatchButton(ch, label, item) {
  const key = currentKeyFor(ch, item);
  const colors = key ? keyColors(cat, key) : channelSourceColors(cat, ch);
  const name = key ? V.colorWord(keyName(key)) || keyName(key) : "original";
  return h("button", {
    class: "swatch-btn", type: "button", title: `${label}: ${name}`,
    onclick: (e) => { e.stopPropagation(); openPalette(e.currentTarget, ch, key); },
  }, ramp(colors), h("span", { text: name }));
}
function openPalette(anchor, ch, current) {
  const pop = $("#popover");
  pop.replaceChildren();
  const groups = channelOptions(cat, ch);
  const search = h("input", { type: "search", class: "pop-search", placeholder: "Filter colours…" });
  const body = h("div");
  const pick = (key) => { update((s) => { s.colors[ch.type_name] = key; if (ch.type_name === "body" && s.slots.body) s.slots.body.variant = s.slots.body.variant; }, { structural: true }); closePopover(); };
  const draw = () => {
    body.replaceChildren();
    const q = search.value.trim().toLowerCase();
    if (ch.source || !q) {
      const src = channelSourceColors(cat, ch);
      if (ch.source && !q) body.append(h("h4", { text: "Original" }), h("div", { class: "sw-grid" }, h("button", { class: "sw", title: "original", "aria-pressed": String(!current), onclick: () => pick("") }, src.map((c) => h("i", { style: { background: c } })))));
    }
    for (const g of groups) {
      const list = g.options.filter((o) => !q || o.name.includes(q) || V.colorWord(o.name).includes(q));
      if (!list.length) continue;
      body.append(h("h4", { text: g.group }), h("div", { class: "sw-grid" }, list.map((o) => h("button", { class: "sw", title: V.colorWord(o.name) || o.name, "aria-pressed": String(o.key === current), onclick: () => pick(o.key) }, o.colors.slice(1, 5).map((c) => h("i", { style: { background: c } }))))));
    }
  };
  search.oninput = draw;
  pop.append(search, body);
  draw();
  pop.hidden = false;
  const r = anchor.getBoundingClientRect();
  const W = 340, H = Math.min(420, pop.scrollHeight);
  pop.style.left = Math.max(8, Math.min(window.innerWidth - W - 8, r.left)) + "px";
  pop.style.top = (r.bottom + H + 8 < window.innerHeight ? r.bottom + 6 : Math.max(8, r.top - H - 6)) + "px";
  search.focus();
}
function closePopover() { const p = $("#popover"); if (!p.hidden) p.hidden = true; }

// ---- appearance
function slotMatches(slot) {
  const q = ui.search;
  if (ui.onlySelected && !state.slots[slot.type_name]) return false;
  if (!q) return true;
  if (slot.info.label.toLowerCase().includes(q) || slot.type_name.includes(q)) return true;
  return (ix.bySlot[slot.type_name] || []).some((i) => i.name.toLowerCase().includes(q));
}
function refreshAppearanceCounts() {
  for (const g of ix.groups) {
    const el = $(`#grp-${g.id} .group-count`);
    if (el) el.innerHTML = groupCount(g);
  }
}
function groupCount(g) {
  const n = g.slots.filter((s) => state.slots[s.type_name]).length;
  const items = g.slots.reduce((a, s) => a + s.count, 0);
  return `<b>${n}</b> equipped · ${g.slots.length} slots · ${items} items`;
}
function renderAppearance() {
  const root = $("#groups"); root.replaceChildren();
  const tags = providedTags(ix, state);
  for (const g of ix.groups) {
    const slots = g.slots.filter(slotMatches);
    if (!slots.length) continue;
    const open = ui.openGroups.has(g.id) || !!ui.search || ui.onlySelected;
    const det = h("details", { class: "group", id: `grp-${g.id}`, open },
      h("summary", {}, h("span", { text: g.icon }), h("b", { text: g.label }), h("span", { class: "group-count", html: groupCount(g) })));
    const body = h("div", { class: "group-body" });
    det.append(body);
    const fill = () => { body.replaceChildren(...slots.map((s) => slotRow(s, tags))); };
    if (open) fill();
    det.addEventListener("toggle", () => {
      if (det.open) { ui.openGroups.add(g.id); if (!body.childElementCount) fill(); } else ui.openGroups.delete(g.id);
      save();
    });
    root.append(det);
  }
  if (!root.childElementCount) root.append(h("p", { class: "empty", text: "No slots or items match." }));
}
function slotRow(slot, tags) {
  const t = slot.type_name;
  const cur = state.slots[t];
  const item = cur && ix.byId.get(cur.id);
  const list = ix.bySlot[t] || [];
  const q = ui.search;
  const options = [{ value: "", label: "— none —" }];
  for (const it of list) {
    if (q && !it.name.toLowerCase().includes(q) && !slot.info.label.toLowerCase().includes(q) && it !== item) continue;
    const av = availability(ix, state, it, tags);
    options.push({ value: it.id, label: av.ok ? it.name : `${it.name}  ✕ ${av.why}`, disabled: !av.ok && it !== item });
  }
  const locked = !!state.locks[t];
  const row = h("div", { class: `slot${item ? " equipped" : ""}${V.CHILD_OF[t] ? " child" : ""}`, "data-slot": t },
    h("button", { class: "lock", "aria-pressed": String(locked), title: locked ? "Locked: randomize keeps this slot" : "Unlocked: randomize may change this slot", onclick: () => update((s) => { s.locks[t] = !locked; }, { structural: true, history: false }) }, locked ? "🔒" : "🔓"),
    h("div", { class: "slot-head" },
      h("span", { class: "slot-label", text: slot.info.label }),
      sel(options, cur?.id || "", (id) => update((s) => {
        if (!id) delete s.slots[t];
        else { const it = ix.byId.get(id); s.slots[t] = { id, variant: it.variants.includes(s.slots[t]?.variant) ? s.slots[t].variant : it.variants[0] || "", weight: s.slots[t]?.weight || 1 }; }
      }, { structural: true }), { class: "item", "aria-label": slot.info.label }),
      item ? h("input", { type: "number", class: "weight", min: 0.1, max: 2, step: 0.05, value: cur.weight ?? 1, title: "Prompt weight for this item", "aria-label": "Prompt weight", onchange: (e) => update((s) => { s.slots[t].weight = Math.max(0.1, Math.min(2, +e.target.value || 1)); }) }) : null,
    ),
  );
  if (item) {
    const colors = h("div", { class: "slot-colors" });
    if (item.variants.length) {
      colors.append(sel(item.variants.map((v) => ({ value: v, label: V.cap(V.colorWord(v) || v) })), cur.variant, (v) => update((s) => { s.slots[t].variant = v; }), { class: "variant-select", "aria-label": "Variant" }));
    }
    for (const ch of item.recolors) {
      const label = ch.label || (ch.type_name === t ? "Color" : V.cap(ch.type_name.replace(/_/g, " ")));
      if (item.matchBodyColor && ch.material === "body" && state.matchBody) { colors.append(h("span", { class: "slot-meta", text: "matches skin" })); continue; }
      colors.append(h("span", { class: "slot-meta", text: label }), swatchButton(ch, label, item));
    }
    colors.append(h("span", { class: "slot-meta", text: `${item.pngCount} sprites · ${item.animations.length} poses` }));
    row.append(colors);
    const av = availability(ix, state, item, tags);
    if (!av.ok) row.append(h("div", { class: "slot-warn", text: `⚠ ${av.why}` + (av.kind === "body" ? ", so it is described but not drawn" : ", so it is hidden") }));
  }
  return row;
}

// ---- scene
/** Art styles as select options: ungrouped first, then one optgroup per `group`, in style order. */
function styleOptions() {
  const flat = [], groups = new Map();
  for (const [value, st] of Object.entries(V.ART_STYLES)) {
    if (!st.group) { flat.push({ value, label: st.label }); continue; }
    if (!groups.has(st.group)) groups.set(st.group, []);
    groups.get(st.group).push({ value, label: st.label });
  }
  return [...flat, ...[...groups].map(([group, options]) => ({ group, options }))];
}
let styleBrowseOpen = false;
/** Preview of the chosen style, and a gallery of every style that has one (click to pick). */
function stylePreviews(S, pick) {
  const cur = V.ART_STYLES[S.style];
  const withImg = Object.entries(V.ART_STYLES).filter(([, st]) => st.image);
  if (!withImg.length) return [];
  const thumb = cur?.image ? h("img", { class: "style-preview", src: cur.image, alt: `${cur.label} preview`, title: cur.label }) : null;
  const sections = new Map();
  for (const [id, st] of withImg) {
    const g = st.group || "General";
    if (!sections.has(g)) sections.set(g, []);
    sections.get(g).push(h("button", { type: "button", class: "style-card" + (id === S.style ? " on" : ""), title: st.prose || st.label, onclick: () => pick(id) },
      h("img", { src: st.image, alt: "", loading: "lazy" }), h("span", { text: st.label })));
  }
  const det = h("details", { class: "style-browser", open: styleBrowseOpen, ontoggle: (e) => { styleBrowseOpen = e.target.open; } },
    h("summary", { text: `🖼 Browse ${withImg.length} styles` }),
    ...[...sections].map(([g, cards]) => [h("h4", { text: g }), h("div", { class: "style-grid" }, cards)]));
  return [thumb, det];
}

function renderScene() {
  const p = $("#pane-scene"); p.replaceChildren();
  const S = state.scene;
  const set = (k) => (v) => update((s) => { s.scene[k] = v; }, { structural: k === "background" || k === "style" });
  fill(p, 
    h("h3", { class: "section-title", text: "Art direction" }),
    field("Art style", sel(styleOptions(), S.style, set("style"))),
    ...stylePreviews(S, set("style")),
    ...(() => {
      const groups = V.styleModifierGroups(S);
      if (!groups.length) return [];
      const one = (g) => field(g.label, sel([{ value: "", label: "—" }, ...Object.entries(g.options).map(([value, o]) => ({ value, label: o.label }))],
        S.styleMods?.[g.id] || "", (v) => update((s) => { s.scene.styleMods = { ...(s.scene.styleMods || {}) }; if (v) s.scene.styleMods[g.id] = v; else delete s.scene.styleMods[g.id]; })));
      const rows = [];
      for (let i = 0; i < groups.length; i += 2) rows.push(h("div", { class: "row" }, ...groups.slice(i, i + 2).map(one)));
      return rows;
    })(),
    h("div", { class: "row" },
      field("Framing", sel(opts(V.FRAMINGS), S.framing, set("framing"))),
      field("Camera angle", sel(opts(V.CAMERAS), S.camera, set("camera")))),
    h("div", { class: "row" },
      field("Lighting", sel(opts(V.LIGHTING), S.lighting, set("lighting"))),
      field("Color mood", sel(opts(V.COLOR_MOODS), S.colorMood, set("colorMood")))),
    field("Background", sel(opts(V.BACKGROUNDS), S.background, set("background"))),
    S.background === "custom" ? field("Custom background", txt(S.bgCustom, (v) => updateText((s) => { s.scene.bgCustom = v; }), { placeholder: "e.g. ruined elven temple at dusk" })) : null,
    h("h3", { class: "section-title", text: "Pose" }),
    field("Pose (sprite animation)", sel(Object.keys(cat.animations).map((k) => ({ value: k, label: `${V.cap(V.POSES[k]?.[0] || k)}` })), S.animation, (v) => update((s) => { s.scene.animation = v; }, { structural: true }))),
    field("Facing", seg([{ value: "down", label: "Front" }, { value: "left", label: "Left" }, { value: "right", label: "Right" }, { value: "up", label: "Back" }], S.direction, (v) => update((s) => { s.scene.direction = v; }, { structural: true }))),
    field("Mood / extra expression", txt(S.mood, (v) => updateText((s) => { s.scene.mood = v; }), { placeholder: "e.g. determined, smirking" })),
  );
}

// ---- prompt settings
function renderPrompt() {
  const p = $("#pane-prompt"); p.replaceChildren();
  const P = state.prompt;
  const set = (k, structural = false) => (v) => update((s) => { s.prompt[k] = v; }, { structural });
  const num = (k, attrs) => h("input", { type: "number", value: P[k], ...attrs, onchange: (e) => update((s) => { s.prompt[k] = +e.target.value; }) });
  fill(p, 
    h("h3", { class: "section-title", text: "Target model" }),
    field("Model family", sel(opts(V.MODELS), P.model, (v) => update((s) => {
      const m = V.MODELS[v]; s.prompt.model = v; s.prompt.width = m.size[0]; s.prompt.height = m.size[1]; s.prompt.cfg = m.cfg; s.prompt.steps = m.steps; s.prompt.sampler = m.sampler;
    }, { structural: true })), V.MODELS[P.model]?.natural ? "This model reads natural language, so the positive prompt is written as prose." : "Tag-style prompt; quality tags follow this model's conventions."),
    h("div", { class: "row" },
      field("Weight syntax", sel([{ value: "a1111", label: "(tag:1.2): A1111 / Comfy / Forge" }, { value: "nai", label: "{tag}: NovelAI" }, { value: "none", label: "No weights" }], P.weightSyntax, set("weightSyntax"))),
      field("Description detail", sel([{ value: "brief", label: "Brief" }, { value: "standard", label: "Standard" }, { value: "detailed", label: "Detailed (with hex colors)" }], P.detail, set("detail")))),
    h("div", { class: "checks" },
      chk("Quality tags", P.quality, set("quality")),
      chk("Include colors", P.includeColors, set("includeColors")),
      chk("Emphasize key traits", P.emphasizeKey, set("emphasizeKey"), "Adds 1.1 weight to hair colour, eye colour, species and role"),
      chk("Auto-negate absent gear", P.autoNeg, set("autoNeg"), "e.g. no hat equipped → 'hat, helmet' goes to the negative prompt")),
    h("h3", { class: "section-title", text: "Negative prompt" }),
    h("div", { class: "checks" }, Object.entries(V.NEG_PRESETS).map(([k, n]) => chk(n.label, P.negPresets.includes(k), (on) => update((s) => { s.prompt.negPresets = on ? [...new Set([...s.prompt.negPresets, k])] : s.prompt.negPresets.filter((x) => x !== k); }), n.tags || "Removes tags that fight the chosen art style"))),
    ["child", "teen"].includes(state.bodyType) || ["child", "teen"].includes(state.identity.age) ? h("p", { class: "hint", text: "Safe-for-work negatives are always on for child and teen characters." }) : null,
    field("Negative embeddings", h("div", { class: "checks" }, V.EMBEDDINGS.map((e) => chk(e, P.embeddings.includes(e), (on) => update((s) => { s.prompt.embeddings = on ? [...s.prompt.embeddings, e] : s.prompt.embeddings.filter((x) => x !== e); })))), "Only tick embeddings you have installed."),
    field("Extra positive", area(P.posExtra, (v) => updateText((s) => { s.prompt.posExtra = v; }), { rows: 2, placeholder: "appended to the positive prompt, e.g. <lora:myStyle:0.8>" })),
    field("Extra negative", area(P.negExtra, (v) => updateText((s) => { s.prompt.negExtra = v; }), { rows: 2, placeholder: "appended to the negative prompt" })),
    h("h3", { class: "section-title", text: "Generation parameters" }),
    h("div", { class: "row3" },
      field("Steps", num("steps", { min: 1, max: 150 })),
      field("CFG", num("cfg", { min: 1, max: 30, step: 0.5 })),
      field("Seed", h("div", { style: { display: "flex", gap: "4px" } }, num("seed", { style: { width: "100%" } }), h("button", { class: "small", title: "Random seed", onclick: () => update((s) => { s.prompt.seed = Math.floor(Math.random() * 2 ** 32); }, { structural: true }) }, "🎲")))),
    h("div", { class: "row3" },
      field("Width", num("width", { min: 64, step: 8 })),
      field("Height", num("height", { min: 64, step: 8 })),
      field("Sampler", sel(["Euler a", "Euler", "DPM++ 2M Karras", "DPM++ 2M SDE Karras", "DPM++ SDE Karras", "DDIM", "UniPC", "LCM"].map((x) => ({ value: x, label: x })), P.sampler, set("sampler")))),
    field("Size presets", sizeControl()),
  );
}

// ---- batch
function renderBatch() {
  const p = $("#pane-batch"); p.replaceChildren();
  const R = state.random;
  const out = h("textarea", { rows: 14, readonly: true, class: "code", placeholder: "Generated batch appears here." }, ui.batchText);
  const fmt = sel([{ value: "txt", label: "Prompts (.txt)" }, { value: "jsonl", label: "JSON lines (.jsonl)" }, { value: "csv", label: "CSV (.csv)" }, { value: "md", label: "Character cards (.md)" }], ui.batchFmt || "txt", (v) => { ui.batchFmt = v; });
  const run = () => {
    const n = Math.max(1, Math.min(500, state.prompt.batch | 0));
    const rows = [];
    for (let i = 0; i < n; i++) {
      const s = clone(state);
      if (!ui.batchLocks) s.locks = {};
      randomize(ix, s);
      if (s.prompt.seed === -1 || ui.batchSeeds) s.prompt.seed = Math.floor(Math.random() * 2 ** 32);
      const d = describe(ix, s), pr = buildPrompts(ix, s, d);
      rows.push({ s, d, pr });
    }
    const f = ui.batchFmt || "txt";
    if (f === "txt") ui.batchText = rows.map((r, i) => `# ${i + 1}: ${r.d.summary}\n${r.pr.positive}\nNegative prompt: ${r.pr.negative}`).join("\n\n");
    else if (f === "jsonl") ui.batchText = rows.map((r) => JSON.stringify({ summary: r.d.summary, description: r.d.prose, positive: r.pr.positive, negative: r.pr.negative, seed: r.s.prompt.seed, width: r.s.prompt.width, height: r.s.prompt.height })).join("\n");
    else if (f === "csv") { const q = (x) => `"${String(x).replace(/"/g, '""')}"`; ui.batchText = ["summary,positive,negative,seed", ...rows.map((r) => [r.d.summary, r.pr.positive, r.pr.negative, r.s.prompt.seed].map(q).join(","))].join("\n"); }
    else ui.batchText = rows.map((r) => characterCard(ix, r.s, r.d, r.pr)).join("\n\n---\n\n");
    out.value = ui.batchText;
    toast(`Generated ${n} characters`);
  };
  fill(p, 
    h("p", { class: "hint", style: { margin: "0 0 12px" }, text: "Roll many random characters with the current theme, scene and prompt settings, then export them for batch generation (e.g. the A1111 “Prompts from file” script)." }),
    h("div", { class: "row" },
      field("How many", h("input", { type: "number", min: 1, max: 500, value: state.prompt.batch, onchange: (e) => update((s) => { s.prompt.batch = +e.target.value; }, { history: false }) })),
      field("Theme", sel(opts(V.THEMES), R.theme, (v) => update((s) => { s.random.theme = v; }, { structural: true, history: false })))),
    field("Accessory density", h("input", { type: "range", min: 0.3, max: 2.5, step: 0.1, value: R.density, onchange: (e) => update((s) => { s.random.density = +e.target.value; }, { history: false }) }), "Left: minimal outfits. Right: lots of gear and accessories. Also applies to 🎲 Randomize."),
    h("div", { class: "checks" },
      chk("Allow fantasy skin tones", R.fantasySkin, (v) => update((s) => { s.random.fantasySkin = v; }, { history: false })),
      chk("Respect slot locks", !!ui.batchLocks, (v) => { ui.batchLocks = v; }),
      chk("Random seed per character", ui.batchSeeds ?? true, (v) => { ui.batchSeeds = v; }),
      chk("Lock body type on 🎲", !!state.locks.__bodyType, (v) => update((s) => { s.locks.__bodyType = v; }, { history: false })),
      chk("Lock pose on 🎲", !!state.locks.__scene, (v) => update((s) => { s.locks.__scene = v; }, { history: false }))),
    h("div", { style: { display: "flex", gap: "8px", marginBottom: "10px" } }, fmt, h("button", { class: "primary", onclick: run }, "Generate batch"),
      h("button", { onclick: () => ui.batchText && download(`character-batch.${ui.batchFmt || "txt"}`, ui.batchText) }, "Download"),
      h("button", { onclick: () => ui.batchText && copy(ui.batchText, "Copied batch") }, "Copy")),
    out,
  );
}

// ---- assets
function renderAssets() {
  const p = $("#pane-assets"); p.replaceChildren();
  const st = cat.stats;
  const pct = ((st.pngCovered / st.pngTotal) * 100).toFixed(1);
  const stat = (n, l) => h("div", { class: "stat" }, h("b", { text: n.toLocaleString() }), h("span", { text: l }));
  fill(p, 
    h("h3", { class: "section-title", text: "What's in assets/" }),
    h("div", { class: "stat-grid" },
      stat(st.definitions, "item definitions"), stat(st.slots, "equipment slots"), stat(st.metaFiles, "category meta files"),
      stat(st.paletteFiles, "palette files"), stat(Object.values(cat.palettes).reduce((a, m) => a + Object.values(m.versions).reduce((b, v) => b + Object.keys(v).length, 0), 0), "named colours"),
      stat(st.pngTotal, "sprite PNGs"), stat(st.assetFiles, "files in total")),
    h("div", { class: "field" }, h("span", { text: `Sprite coverage: ${st.pngCovered.toLocaleString()} of ${st.pngTotal.toLocaleString()} PNGs referenced by a definition (${pct}%)` }), h("div", { class: "bar" }, h("i", { style: { width: pct + "%" } }))),
    st.orphanDirs.length ? h("details", {}, h("summary", { class: "hint", style: { cursor: "pointer", margin: "0 0 10px" }, text: `${st.orphanDirs.length} sprite folders no definition references (alternate/original sources, so not selectable)` }),
      h("table", { class: "tbl" }, h("tbody", {}, st.orphanDirs.map((o) => h("tr", {}, h("td", {}, h("code", { text: o.dir })), h("td", { class: "num", text: o.pngs })))))) : null,
    st.warnings.length ? h("div", { class: "warn", text: `${st.warnings.length} build warnings: ${st.warnings.slice(0, 5).join(" · ")}` }) : null,
    h("details", {}, h("summary", { class: "hint", style: { cursor: "pointer", margin: "0 0 10px" }, text: "Files by top-level folder" }),
      h("table", { class: "tbl" }, h("thead", {}, h("tr", {}, h("th", { text: "Folder" }), h("th", { text: "Files" }), h("th", { text: "Types" }))),
        h("tbody", {}, Object.entries(st.byTop).sort((a, b) => b[1].files - a[1].files).map(([k, v]) => h("tr", {}, h("td", {}, h("code", { text: k })), h("td", { class: "num", text: v.files.toLocaleString() }), h("td", { text: Object.entries(v.ext).sort((a, b) => b[1] - a[1]).map(([e, n]) => `${e} ${n}`).join(", ") })))))),
    h("h3", { class: "section-title", text: "Item browser" }),
  );
  const q = h("input", { type: "search", placeholder: "Search all items by name, id, author or license…", value: ui.assetQuery, style: { flex: 1 } });
  const slotSel = sel([{ value: "", label: "All slots" }, ...ix.slots.map((s) => ({ value: s.type_name, label: `${s.info.label} (${s.count})` })).sort((a, b) => a.label.localeCompare(b.label))], ui.assetSlot, (v) => { ui.assetSlot = v; draw(); });
  const box = h("div", { class: "browser" });
  const info = h("p", { class: "hint", style: { margin: "6px 0 0" } });
  const draw = () => {
    const query = ui.assetQuery.toLowerCase();
    const tags = providedTags(ix, state);
    const hits = cat.items.filter((i) => (!ui.assetSlot || i.type_name === ui.assetSlot) && (!query || `${i.name} ${i.id} ${i.credits.flatMap((c) => [...c.authors, ...c.licenses]).join(" ")}`.toLowerCase().includes(query)));
    const shown = hits.slice(0, 250);
    box.replaceChildren(h("table", { class: "tbl" },
      h("thead", {}, h("tr", {}, ["Item", "Slot", "Bodies", "Poses", "PNGs", "License", ""].map((t) => h("th", { text: t })))),
      h("tbody", {}, shown.map((i) => {
        const av = availability(ix, state, i, tags);
        const on = state.slots[i.type_name]?.id === i.id;
        return h("tr", {},
          h("td", {}, h("b", { text: i.name }), h("br"), h("code", { text: i.id })),
          h("td", { text: V.slotInfo(i.type_name, i.category[0]).label }),
          h("td", { text: i.bodyTypes.map((b) => b[0].toUpperCase()).join("") , title: i.bodyTypes.join(", ") }),
          h("td", { class: "num", text: i.animations.length }),
          h("td", { class: "num", text: i.pngCount }),
          h("td", { text: [...new Set(i.credits.flatMap((c) => c.licenses))].join(", ") }),
          h("td", {}, h("button", { class: "small" + (on ? " primary" : ""), disabled: !av.ok && !on, title: av.ok ? "Equip" : av.why, onclick: () => update((s) => { s.slots[i.type_name] = { id: i.id, variant: i.variants[0] || "", weight: 1 }; }, { structural: true }) }, on ? "Equipped" : "Equip")));
      }))));
    info.textContent = `${hits.length} items${hits.length > shown.length ? `, showing the first ${shown.length}` : ""}. Bodies: M=male F=female T=teen C=child M=muscular P=pregnant.`;
  };
  q.oninput = () => { ui.assetQuery = q.value; draw(); };
  fill(p, h("div", { style: { display: "flex", gap: "8px", marginBottom: "8px" } }, q, slotSel), box, info);
  draw();
}

// ------------------------------------------------------------------ outputs
let out = { desc: null, prompts: null };
function renderAll() {
  // generated output, optionally overridden by stored LM Studio results
  const base = describe(ix, state);
  out.baseDesc = base;
  out.desc = state.ai.useDescription && state.ai.description ? { ...base, prose: state.ai.description } : base;
  out.baseprompts = buildPrompts(ix, state, out.desc);
  out.prompts = out.baseprompts;
  if (state.ai.usePrompts && state.ai.positive) {
    const P = state.prompt, pos = state.ai.positive, neg = state.ai.negative;
    out.prompts = { ...out.baseprompts, positive: pos, negative: neg, tokens: { pos: approxTokens(pos), neg: approxTokens(neg) },
      params: `${pos}\nNegative prompt: ${neg}\nSteps: ${P.steps}, Sampler: ${P.sampler}, CFG scale: ${P.cfg}, Seed: ${P.seed}, Size: ${P.width}x${P.height}` };
  }
  renderOutputs();
  renderStageInfo();
  needsFrame = true;
  $("#btn-undo").disabled = !undoStack.length;
  $("#btn-redo").disabled = !redoStack.length;
}
function tokenInfo(n) { const chunks = Math.ceil(n / 75) || 1; return `~${n} tokens${chunks > 1 ? ` · ${chunks} chunks of 75` : ""}`; }
function highlightWeights(text) { return esc(text).replace(/(\([^()]+:\d(?:\.\d+)?\)|\{+[^{}]+\}+|\[+[^\[\]]+\]+)/g, '<span class="w">$1</span>'); }
function currentOutput() {
  const { desc, prompts } = out;
  const name = slug(state.identity.name || desc.summary.split(" ").slice(0, 5).join(" "));
  switch (ui.outTab) {
    case "pos": return { label: "positive prompt", text: prompts.positive, file: `${name}-positive.txt` };
    case "neg": return { label: "negative prompt", text: prompts.negative, file: `${name}-negative.txt` };
    case "params": return { label: "A1111 parameters", text: prompts.params, file: `${name}-parameters.txt` };
    case "tags": return { label: "tags", text: prompts.tags.map((t) => t.tag).join(", "), file: `${name}-tags.txt` };
    case "card": return { label: "character card", text: characterCard(ix, state, desc, prompts), file: `${name}.md`, type: "text/markdown" };
    case "json": return { label: "JSON", text: JSON.stringify(characterJSON(ix, state, desc, prompts), null, 2), file: `${name}.json`, type: "application/json" };
    case "credits": return { label: "credits", text: creditsText(credits(ix, state)), file: `${name}-CREDITS.txt` };
    case "ai": { const r = renderAIOutput(document.createElement("div")); return { label: "AI result", text: r.text, file: `${name}-ai.txt` }; }
    case "renders": { const r = renderRendersOutput(document.createElement("div")); return { label: r.label || "workflow", text: r.text, file: `${name}-${r.file || "workflow.json"}`, type: "application/json" }; }
    case "comic": { const sc = comicSource().script; return { label: "comic script", text: sc ? JSON.stringify(sc, (k, v) => (k === "render" ? undefined : v), 2) : "", file: `${name}-comic-script.json`, type: "application/json" }; }
    default: return { label: "description", text: `${desc.summary}\n\n${desc.prose}`, file: `${name}-description.txt` };
  }
}
function renderOutputs() {
  for (const b of $$('[data-tabs="output"] [data-tab]')) b.setAttribute("aria-selected", b.dataset.tab === ui.outTab);
  const body = $("#out-body");
  const { desc, prompts } = out;
  const o = ["ai", "renders", "comic"].includes(ui.outTab) ? { text: "" } : currentOutput();
  let meta = "";
  body.replaceChildren();
  if (ui.outTab === "desc") {
    if (state.ai.useDescription && state.ai.description) body.append(h("p", { class: "legend", style: { marginTop: 0 }, text: "✦ Showing the LM Studio-enhanced description (toggle in the LM Studio tab)." }));
    body.append(h("div", { class: "prose", text: desc.prose }));
    meta = `${desc.prose.split(/\s+/).length} words · ${state.prompt.detail} detail`;
  } else if (ui.outTab === "pos" || ui.outTab === "neg" || ui.outTab === "params") {
    const t = ui.outTab === "pos" ? prompts.positive : ui.outTab === "neg" ? prompts.negative : prompts.params;
    body.append(h("pre", { class: "code", html: highlightWeights(t) }));
    if ((ui.outTab === "pos" || ui.outTab === "neg") && state.ai.usePrompts && state.ai.positive) body.prepend(h("p", { class: "legend", style: { marginTop: 0 }, text: "✦ Using LM Studio-written prompts (toggle in the LM Studio tab)." }));
    if (ui.outTab === "pos" && prompts.natural) body.append(h("p", { class: "legend", text: "Natural-language model: the prompt is prose. Weights are not used." }));
    if (ui.outTab === "neg" && V.MODELS[state.prompt.model]?.label.startsWith("Flux")) body.append(h("p", { class: "legend", text: "Flux ignores negative prompts at CFG 1. Use this only with CFG-based workflows." }));
    meta = tokenInfo(approxTokens(t));
  } else if (ui.outTab === "tags") {
    body.append(h("div", { class: "tag-cloud" }, prompts.tags.map((t) => h("span", { class: "tag", "data-g": t.group, title: t.group }, t.tag, t.w !== 1 ? h("small", { text: `×${t.w}` }) : null))),
      h("p", { class: "legend", text: "Colour key: teal = quality/style · amber = subject · violet = hair/face · blue = pose/scene · grey = outfit & gear." }));
    meta = `${prompts.tags.length} tags`;
  } else if (ui.outTab === "ai") {
    meta = renderAIOutput(body).meta;
  } else if (ui.outTab === "renders") {
    meta = renderRendersOutput(body).meta;
  } else if (ui.outTab === "comic") {
    meta = renderComicOutput(body).meta;
  } else if (ui.outTab === "credits") {
    const list = credits(ix, state);
    body.append(h("p", { class: "legend", style: { marginTop: 0 }, text: "Attribution for the sprite assets this character uses (required by CC-BY / CC-BY-SA / OGA-BY / GPL if you redistribute the sprites)." }),
      h("div", { class: "credits-list" }, list.map((c) => h("div", { class: "credit" },
        h("b", { text: c.items.join(", ") }), h("div", { text: `by ${c.authors.join(", ")}` }), h("div", { class: "lic", text: c.licenses.join(" / ") }),
        c.urls.map((u) => h("div", {}, h("a", { href: u, target: "_blank", rel: "noopener", text: u }))), c.notes ? h("div", { class: "slot-meta", text: c.notes }) : null))));
    meta = `${list.length} sources`;
  } else {
    body.append(h("pre", { class: "code", text: o.text }));
    meta = `${o.text.length.toLocaleString()} chars`;
  }
  $("#out-meta").textContent = meta;
  const tp = $("#tok-pos"), tn = $("#tok-neg");
  tp.textContent = tokenInfo(prompts.tokens.pos); tp.classList.toggle("over", prompts.tokens.pos > 225);
  tn.textContent = tokenInfo(prompts.tokens.neg); tn.classList.toggle("over", prompts.tokens.neg > 225);
}

function renderStageInfo() {
  $("#summary").textContent = out.desc.summary;
  $("#anim").value = state.scene.animation;
  for (const b of $$(".dirpad [data-dir]")) b.setAttribute("aria-pressed", b.dataset.dir === state.scene.direction);
  const tags = providedTags(ix, state);
  const issues = selectedItems(ix, state).map((s) => ({ ...s, av: availability(ix, state, s.item, tags) })).filter((s) => !s.av.ok);
  $("#warnings").replaceChildren(...(issues.length ? [h("div", { class: "warn" }, h("b", { text: "Not drawn: " }), issues.map((s) => `${s.item.name} (${s.av.why})`).join(" · "))] : []));
  const chips = selectedItems(ix, state).filter((s) => !["body", "shadow"].includes(s.slot)).map(({ slot, item, sel: s }) => {
    const key = item.recolors.length ? itemChannelKeys(ix, state, item)[0].key : "";
    const c = item.recolors.length ? (key ? keyColors(cat, key) : channelSourceColors(cat, item.recolors[0])) : null;
    return h("span", { class: "chip", title: `${V.slotInfo(slot).label}: ${describeItem(ix, state, item, s).phrase}`, onclick: () => focusSlot(slot) },
      h("span", { class: "dot", style: { background: c ? c[3] || c[1] : "#666" } }), item.name);
  });
  $("#chips").replaceChildren(...chips);
}
function focusSlot(slot) {
  ui.editorTab = "appearance"; ui.search = ""; $("#slot-search").value = "";
  const g = V.slotInfo(slot, cat.slots[slot]?.top).group; ui.openGroups.add(g);
  showEditorTab(); renderAppearance();
  const el = $(`.slot[data-slot="${slot}"]`);
  if (el) { el.scrollIntoView({ block: "center", behavior: "smooth" }); el.querySelector("select")?.focus({ preventScroll: true }); }
}

// ------------------------------------------------------------------ preview loop
let needsFrame = true, rendering = false, last = 0;
const ctx = () => $("#sprite").getContext("2d");
function loop(t = 0) {
  requestAnimationFrame(loop);
  const A = cat.animations[state.scene.animation] || cat.animations.idle;
  const fps = state.scene.animation === "idle" || state.scene.animation === "combat" ? 3 : 9;
  if (ui.playing && t - last > 1000 / fps) { ui.frame = (ui.frame + 1) % A.cycle.length; last = t; needsFrame = true; }
  if (!needsFrame || rendering) return;
  needsFrame = false; rendering = true;
  renderFrame(ix, state, ctx(), { anim: state.scene.animation, dir: state.scene.direction, frame: ui.frame })
    .then((r) => { $("#hud-layers").textContent = `${r.layers} layers${r.derived ? ` · ${r.derived} derived` : ""}${r.missing ? ` · ${r.missing} missing` : ""} · frame ${(ui.frame % r.frames) + 1}/${r.frames}`; })
    .catch((e) => console.error(e))
    .finally(() => { rendering = false; });
}
function savePng() {
  const c = $("#sprite");
  c.toBlob((b) => { const a = h("a", { href: URL.createObjectURL(b), download: `${slug(state.identity.name)}-${state.scene.animation}-${state.scene.direction}.png` }); a.click(); });
}

// ------------------------------------------------------------------ presets / share / import
function presets() { try { return JSON.parse(localStorage.getItem(PRESETS)) || {}; } catch { return {}; } }
function togglePresets() {
  const pop = $("#presets-pop");
  pop.hidden = !pop.hidden;
  if (pop.hidden) return;
  const all = presets();
  const name = h("input", { type: "text", placeholder: "Preset name", value: state.identity.name || "" });
  pop.replaceChildren();
  fill(pop,
    ...(Object.keys(all).length ? Object.entries(all).map(([k, v]) => h("div", { class: "preset" },
      h("button", { class: "small", title: `Load “${k}”`, onclick: () => { update((s) => { const keep = { lm: s.lm, comfy: s.comfy, voice: s.voice }; Object.assign(s, sanitize(v), keep); }, { structural: true }); pop.hidden = true; toast(`Loaded ${k}`); } }, k),
      h("button", { class: "small ghost", title: "Delete", onclick: (e) => { e.stopPropagation(); const p = presets(); delete p[k]; localStorage.setItem(PRESETS, JSON.stringify(p)); pop.hidden = true; togglePresets(); } }, "✕")))
      : [h("p", { class: "empty", text: "No saved presets yet." })]),
    Object.keys(V.CHARACTER_PRESETS).length ? h("div", { class: "lbl", text: "Examples" }) : null,
    ...Object.entries(V.CHARACTER_PRESETS).map(([id, p]) => h("div", { class: "preset" },
      h("button", { class: "small", title: p.description || p.name, onclick: () => { loadExample(p); pop.hidden = true; toast(`Loaded ${p.name}`); } }, p.name))),
    h("div", { class: "save" }, name, h("button", { class: "small primary", onclick: () => { const n = name.value.trim() || `Character ${Object.keys(all).length + 1}`; const p = presets(); p[n] = clone(state); localStorage.setItem(PRESETS, JSON.stringify(p)); toast(`Saved ${n}`); pop.hidden = true; } }, "Save current")),
    h("div", { class: "save" }, h("button", { class: "small", onclick: () => download("heroloom-presets.json", JSON.stringify(presets(), null, 2), "application/json") }, "Export all"), h("button", { class: "small", onclick: () => { const o = currentOutput(); ui.outTab = "json"; download(`${slug(state.identity.name)}.json`, JSON.stringify(characterJSON(ix, state, out.desc, out.prompts), null, 2), "application/json"); ui.outTab = o.label === "JSON" ? "json" : ui.outTab; } }, "Export current")),
  );
  name.focus();
}
/** content/character-presets entry → state (its slots/colors are layered over the default character) */
function loadExample(p) {
  const d = defaultState(ix), ps = clone(p.state);
  if (ps.bodyType && ps.bodyType !== d.bodyType) applyBodyType(ix, d, ps.bodyType);
  const merged = { ...ps, slots: { ...d.slots, ...(ps.slots || {}) }, colors: { ...d.colors, ...(ps.colors || {}) } };
  update((s) => { const keep = { lm: s.lm, comfy: s.comfy, voice: s.voice }; Object.assign(s, sanitize(merged), keep); }, { structural: true });
}
function share() {
  const data = btoa(unescape(encodeURIComponent(JSON.stringify(state)))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  const url = `${location.origin}${location.pathname}#s=${data}`;
  copy(url, "Share link copied");
}
async function importFile(e) {
  const f = e.target.files[0]; e.target.value = "";
  if (!f) return;
  try {
    const j = JSON.parse(await f.text());
    if (j.state) update((s) => Object.assign(s, sanitize(j.state)), { structural: true });
    else if (j.slots || j.bodyType) update((s) => Object.assign(s, sanitize(j)), { structural: true });
    else if (typeof j === "object") { const p = { ...presets(), ...j }; localStorage.setItem(PRESETS, JSON.stringify(p)); toast(`Imported ${Object.keys(j).length} presets`); return; }
    toast("Character imported");
  } catch (err) { toast("Could not import: " + err.message); }
}

boot();
