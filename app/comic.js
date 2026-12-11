// Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
// 📖 Comic tab: lays renders out on a manga / comic page with speech bubbles, thought clouds, shouts, whispers,
// narration boxes and sound effects from the comic-page script, then exports a PNG. A compact take on Manga Studio's
// page editor: panel layouts, reading direction, lettering fonts per style, true-greyscale B&W.
import { h, toast, download, slug, field, sel, chk, seg } from "./dom.js";
import * as V from "./vocab.js";
import { makeZip } from "./zip.js";

let C, source; // C = app context, source() → { script, renders, name }
export function initComic(ctx, src) { C = ctx; source = src; }

const PAGES = { "B5 manga (1600×2263)": [1600, 2263], "A4 (1654×2339)": [1654, 2339], "US comic (1650×2550)": [1650, 2550], "Square (2000×2000)": [2000, 2000], "Webtoon strip (1200×3000)": [1200, 3000] };
// panel rectangles in page fractions, laid out left → right; right-to-left pages are mirrored
const LAYOUTS = {
  1: [[0, 0, 1, 1]],
  2: [[0, 0, 1, 0.5], [0, 0.5, 1, 0.5]],
  3: [[0, 0, 1, 0.45], [0, 0.45, 0.5, 0.55], [0.5, 0.45, 0.5, 0.55]],
  "3-tier": [[0, 0, 1, 0.34], [0, 0.34, 1, 0.33], [0, 0.67, 1, 0.33]],
  4: [[0, 0, 0.5, 0.5], [0.5, 0, 0.5, 0.5], [0, 0.5, 0.5, 0.5], [0.5, 0.5, 0.5, 0.5]],
  "4-manga": [[0, 0, 1, 0.3], [0, 0.3, 0.58, 0.36], [0.58, 0.3, 0.42, 0.36], [0, 0.66, 1, 0.34]],
  5: [[0, 0, 1, 0.3], [0, 0.3, 0.5, 0.35], [0.5, 0.3, 0.5, 0.35], [0, 0.65, 0.42, 0.35], [0.42, 0.65, 0.58, 0.35]],
  6: [[0, 0, 0.5, 0.333], [0.5, 0, 0.5, 0.333], [0, 0.333, 0.5, 0.334], [0.5, 0.333, 0.5, 0.334], [0, 0.667, 0.5, 0.333], [0.5, 0.667, 0.5, 0.333]],
};
const LAYOUT_LABELS = { 1: "1 · splash", 2: "2 · rows", 3: "3 · wide + two", "3-tier": "3 · tiers", 4: "4 · grid", "4-manga": "4 · manga", 5: "5 · manga", 6: "6 · grid" };
const FONTS = {
  comic: { label: "Comic Neue (manga, comics)", font: '"Comic Neue", "Comic Sans MS", sans-serif', upper: true },
  hand: { label: "Patrick Hand (cartoons, storybook)", font: '"Patrick Hand", "Comic Neue", sans-serif', upper: false },
  type: { label: "Special Elite (noir typewriter)", font: '"Special Elite", "Courier New", monospace', upper: true },
};
const SFX_FONTS = { bangers: { label: "Bangers", font: 'Bangers, Impact, sans-serif' }, marker: { label: "Permanent Marker", font: '"Permanent Marker", Impact, sans-serif' } };

const ui = { layout: "auto", page: "B5 manga (1600×2263)", dir: "auto", font: "auto", sfxFont: "auto", bw: "auto", gutter: 24, slots: {}, lettering: true, url: null };

/** defaults that follow the art style (Manga Studio sets lettering and reading direction per style) */
function styleDefaults() {
  const st = C.getState().scene.style || "";
  const manga = /manga|shonen|shoujo|seinen|chibi|anime|jrpg/.test(st);
  const cartoon = /cartoon|storybook|watercolor|indie|chibi/.test(st);
  return {
    dir: manga ? "rtl" : "ltr",
    font: /noir/.test(st) ? "type" : cartoon ? "hand" : "comic",
    sfxFont: /ligne|indie|storybook|watercolor/.test(st) ? "marker" : "bangers",
    bw: /-bw$/.test(st) || /monochrome|greyscale/.test(V.ART_STYLES[st]?.tags || ""),
  };
}
const eff = () => { const d = styleDefaults(); return { dir: ui.dir === "auto" ? d.dir : ui.dir, font: FONTS[ui.font === "auto" ? d.font : ui.font], sfxFont: SFX_FONTS[ui.sfxFont === "auto" ? d.sfxFont : ui.sfxFont], bw: ui.bw === "auto" ? d.bw : ui.bw === "on" }; };

/** which render goes into panel slot i: a manual pick, else the newest render of that script panel, else the newest renders in order */
function slotRenders(n) {
  const { script, renders } = source();
  const used = new Set(), out = [];
  for (let i = 0; i < n; i++) {
    let r = renders.find((x) => x.url === ui.slots[i]);
    if (!r && script) r = renders.find((x) => x.script === script && x.panel === i && x.type !== "temp") || renders.find((x) => x.script === script && x.panel === i);
    if (r) used.add(r.url);
    out.push(r || null);
  }
  const free = renders.filter((x) => !used.has(x.url) && !(x.script && x.type === "temp"));
  return out.map((r) => r || free.shift() || null);
}
function layoutFor(n) {
  if (ui.layout !== "auto") return LAYOUTS[ui.layout];
  return LAYOUTS[Math.max(1, Math.min(6, n))];
}

// ------------------------------------------------------------------ drawing
const loadImg = (url) => new Promise((res) => { const im = new Image(); im.onload = () => res(im); im.onerror = () => res(null); im.src = url; });

function wrap(g, text, maxW) {
  const words = text.split(/\s+/).filter(Boolean), lines = [];
  let cur = "";
  for (const w of words) {
    const t = cur ? `${cur} ${w}` : w;
    if (g.measureText(t).width > maxW && cur) { lines.push(cur); cur = w; } else cur = t;
  }
  if (cur) lines.push(cur);
  return lines;
}

function bubbleShape(g, type, cx, cy, rx, ry) {
  g.beginPath();
  if (type === "shout") { // spiky burst
    const n = 18;
    for (let i = 0; i <= n * 2; i++) {
      const a = (i / (n * 2)) * Math.PI * 2, k = i % 2 ? 1.18 : 0.94;
      const x = cx + Math.cos(a) * rx * k, y = cy + Math.sin(a) * ry * k;
      i ? g.lineTo(x, y) : g.moveTo(x, y);
    }
    g.closePath();
  } else if (type === "thought") { // cloud: scalloped edge
    const n = 12;
    for (let i = 0; i < n; i++) {
      const a = (i / n) * Math.PI * 2, x = cx + Math.cos(a) * rx * 0.92, y = cy + Math.sin(a) * ry * 0.92;
      g.moveTo(x + rx * 0.26, y); g.ellipse(x, y, rx * 0.26, ry * 0.3, 0, 0, Math.PI * 2);
    }
    g.moveTo(cx + rx, cy); g.ellipse(cx, cy, rx, ry, 0, 0, Math.PI * 2);
  } else g.ellipse(cx, cy, rx, ry, 0, 0, Math.PI * 2);
}

function drawBubble(g, b, box, side, top, L, scale) {
  const fs = Math.round(30 * scale), lh = fs * 1.18, pad = fs * 0.9;
  g.font = `${b.type === "shout" ? "bold " : ""}${fs}px ${L.font.font}`;
  const text = L.font.upper ? b.text.toUpperCase() : b.text;
  const lines = wrap(g, text, box.w * (b.type === "narration" ? 0.6 : 0.42));
  const tw = Math.max(...lines.map((l) => g.measureText(l).width)), th = lines.length * lh;
  g.lineWidth = Math.max(2, 3 * scale); g.strokeStyle = "#111"; g.fillStyle = "#fff";
  let cx, cy, w, hh;
  if (b.type === "narration") {
    w = tw + pad * 1.6; hh = th + pad * 1.1;
    const x = side === "left" ? box.x + 14 * scale : box.x + box.w - w - 14 * scale, y = top;
    g.fillStyle = "#fffbe8"; g.fillRect(x, y, w, hh); g.strokeRect(x, y, w, hh);
    cx = x + w / 2; cy = y + hh / 2;
  } else {
    const rx = tw / 2 + pad * 1.1, ry = th / 2 + pad * 0.85;
    w = rx * 2; hh = ry * 2;
    cx = side === "left" ? box.x + rx + 18 * scale : box.x + box.w - rx - 18 * scale;
    cy = top + ry;
    // tail toward the panel centre (thought: trailing circles; narration has none)
    const tx = box.x + box.w / 2 + (side === "left" ? -box.w * 0.08 : box.w * 0.08), ty = Math.min(box.y + box.h * 0.62, cy + ry + 90 * scale);
    if (b.type === "thought") {
      for (const [k, r] of [[0.45, 12], [0.75, 8]]) { g.beginPath(); g.ellipse(cx + (tx - cx) * k, cy + ry + (ty - cy - ry) * k, r * scale, r * scale * 0.8, 0, 0, Math.PI * 2); g.fill(); g.stroke(); }
    } else {
      const bw = rx * 0.22;
      g.beginPath(); g.moveTo(cx - bw, cy + ry * 0.7); g.lineTo(tx, ty); g.lineTo(cx + bw, cy + ry * 0.7); g.closePath(); g.fill(); g.stroke();
    }
    if (b.type === "whisper") g.setLineDash([10 * scale, 8 * scale]);
    bubbleShape(g, b.type, cx, cy, rx, ry);
    g.fill(); g.stroke(); g.setLineDash([]);
    if (b.type !== "thought" && b.type !== "shout") { // cover the tail's base so the outline reads as one shape
      g.beginPath(); g.ellipse(cx, cy, rx - g.lineWidth, ry - g.lineWidth, 0, 0, Math.PI * 2); g.fill();
    }
  }
  g.fillStyle = "#111"; g.textAlign = "center"; g.textBaseline = "middle";
  lines.forEach((l, i) => g.fillText(l, cx, cy - th / 2 + lh * (i + 0.5)));
  return hh;
}

function drawSfx(g, text, box, i, L, scale) {
  const fs = Math.round(Math.min(box.w, box.h) * 0.13);
  g.save();
  g.translate(box.x + box.w * (i % 2 ? 0.28 : 0.7), box.y + box.h * (0.78 - (i % 3) * 0.1));
  g.rotate((i % 2 ? -1 : 1) * 0.16);
  g.font = `${fs}px ${L.sfxFont.font}`; g.textAlign = "center"; g.textBaseline = "middle";
  g.lineJoin = "round"; g.lineWidth = Math.max(4, fs * 0.16); g.strokeStyle = "#fff"; g.strokeText(text.toUpperCase(), 0, 0);
  g.fillStyle = L.bw ? "#111" : "#d22"; g.fillText(text.toUpperCase(), 0, 0);
  g.lineWidth = Math.max(1.5, fs * 0.03); g.strokeStyle = "#111"; g.strokeText(text.toUpperCase(), 0, 0);
  g.restore();
}

/** draw the page into a new canvas → canvas */
export async function drawPage() {
  const { script } = source();
  const n = script ? script.panels.length : Math.min(4, Math.max(1, source().renders.length));
  const rects = layoutFor(n), [W, H] = PAGES[ui.page] || PAGES["B5 manga (1600×2263)"], L = eff();
  const margin = Math.round(W * 0.05), gut = ui.gutter, scale = W / 1600;
  const c = document.createElement("canvas"); c.width = W; c.height = H;
  const g = c.getContext("2d");
  await Promise.all(["Comic Neue", "Bangers", "Patrick Hand", "Permanent Marker", "Special Elite"].map((f) => document.fonts.load(`32px "${f}"`).catch(() => {})));
  g.fillStyle = "#fff"; g.fillRect(0, 0, W, H);
  const iw = W - margin * 2, ih = H - margin * 2;
  const renders = slotRenders(rects.length);
  const imgs = await Promise.all(renders.map((r) => (r ? loadImg(r.url) : null)));
  rects.forEach(([fx, fy, fw, fh], i) => {
    const x0 = L.dir === "rtl" ? 1 - fx - fw : fx;
    const box = { x: margin + x0 * iw + gut / 2, y: margin + fy * ih + gut / 2, w: fw * iw - gut, h: fh * ih - gut };
    g.save(); g.beginPath(); g.rect(box.x, box.y, box.w, box.h); g.clip();
    const im = imgs[i];
    if (im) {
      const k = Math.max(box.w / im.width, box.h / im.height), dw = im.width * k, dh = im.height * k;
      // cover-fit, biased to the top so faces stay in frame
      g.filter = L.bw ? "grayscale(1) contrast(1.08)" : "none";
      g.drawImage(im, box.x + (box.w - dw) / 2, box.y + Math.min(0, (box.h - dh) * 0.25), dw, dh);
      g.filter = "none";
    } else {
      g.fillStyle = "#eee"; g.fillRect(box.x, box.y, box.w, box.h);
      g.fillStyle = "#999"; g.font = `${Math.round(40 * scale)}px ${L.font.font}`; g.textAlign = "center"; g.textBaseline = "middle";
      g.fillText(script ? `Panel ${i + 1}: render it` : `Panel ${i + 1}`, box.x + box.w / 2, box.y + box.h / 2);
    }
    const p = script?.panels[i];
    if (p && ui.lettering) {
      let top = box.y + 16 * scale;
      // reading order starts at the right on right-to-left pages
      const first = L.dir === "rtl" ? "right" : "left", second = first === "left" ? "right" : "left";
      p.bubbles.forEach((b, k) => { top += drawBubble(g, b, box, k % 2 ? second : first, top, L, scale) + 14 * scale; });
      (p.sfx || []).slice(0, 2).forEach((s, k) => drawSfx(g, s, box, k, L, scale));
    }
    g.restore();
    g.lineWidth = Math.max(3, 5 * scale); g.strokeStyle = "#111"; g.strokeRect(box.x, box.y, box.w, box.h);
  });
  if (script?.title) {
    g.fillStyle = "#555"; g.font = `${Math.round(22 * scale)}px ${L.font.font}`; g.textAlign = L.dir === "rtl" ? "left" : "right"; g.textBaseline = "alphabetic";
    g.fillText(script.title, L.dir === "rtl" ? margin : W - margin, H - margin * 0.35);
  }
  return c;
}

// ------------------------------------------------------------------ tab
let drawSeq = 0;
export function renderComicOutput(body) {
  const { script, renders } = source(), d = styleDefaults();
  const n = script ? script.panels.length : Math.min(4, Math.max(1, renders.length));
  const rects = layoutFor(n), slots = slotRenders(rects.length);
  const rerender = () => C.renderAll();
  const set = (k) => (v) => { ui[k] = v; rerender(); };
  if (!script && !renders.length) {
    body.append(h("p", { class: "legend", style: { marginTop: 0 }, text: "Lay out a manga or comic page: run the “Comic page script” task in the LM Studio tab (or just render a few images in the ComfyUI tab), render the panels, and they appear here with their speech bubbles. Export the page as a PNG." }));
    return { meta: "Comic" };
  }
  const preview = h("img", { class: "comic-page", alt: "comic page" });
  const seq = ++drawSeq;
  drawPage().then((c) => { if (seq !== drawSeq) return; c.toBlob((b) => { if (ui.url) URL.revokeObjectURL(ui.url); ui.url = URL.createObjectURL(b); preview.src = ui.url; ui.blob = b; }); });
  body.append(
    h("div", { class: "comic-controls" },
      h("div", { class: "row3" },
        field("Layout", sel([{ value: "auto", label: `Auto (${LAYOUT_LABELS[Math.max(1, Math.min(6, n))]})` }, ...Object.entries(LAYOUT_LABELS).map(([value, label]) => ({ value, label }))], ui.layout, set("layout"))),
        field("Page", sel(Object.keys(PAGES).map((p) => ({ value: p, label: p })), ui.page, set("page"))),
        field("Reading", seg([{ value: "auto", label: `Auto (${d.dir === "rtl" ? "R→L" : "L→R"})` }, { value: "rtl", label: "R→L" }, { value: "ltr", label: "L→R" }], ui.dir, set("dir")))),
      h("div", { class: "row3" },
        field("Lettering", sel([{ value: "auto", label: `Auto (${FONTS[d.font].label.split(" (")[0]})` }, ...Object.entries(FONTS).map(([value, f]) => ({ value, label: f.label }))], ui.font, set("font"))),
        field("Sound effects", sel([{ value: "auto", label: `Auto (${SFX_FONTS[d.sfxFont].label})` }, ...Object.entries(SFX_FONTS).map(([value, f]) => ({ value, label: f.label }))], ui.sfxFont, set("sfxFont"))),
        field("Black & white", seg([{ value: "auto", label: `Auto (${d.bw ? "on" : "off"})` }, { value: "on", label: "On" }, { value: "off", label: "Off" }], ui.bw, set("bw")))),
      h("div", { class: "checks" }, chk("Letter the page (bubbles + SFX from the script)", ui.lettering, set("lettering")),
        h("label", { class: "chk" }, "Gutter", h("input", { type: "range", min: 0, max: 60, value: ui.gutter, onchange: (e) => set("gutter")(+e.target.value) })))),
    h("div", { class: "comic-slots" }, rects.map((_, i) => h("label", { class: "comic-slot" },
      slots[i] ? h("img", { src: slots[i].url, alt: "" }) : h("span", { class: "panel-thumb empty", text: String(i + 1) }),
      sel([{ value: "", label: `Panel ${i + 1}: auto` }, ...renders.map((r, k) => ({ value: r.url, label: `#${renders.length - k}${r.panel !== undefined && r.script === script ? ` · panel ${r.panel + 1}` : ""} · seed ${r.seed}` }))], ui.slots[i] || "", (v) => { if (v) ui.slots[i] = v; else delete ui.slots[i]; rerender(); })))),
    h("div", { style: { display: "flex", gap: "6px", margin: "8px 0" } },
      h("button", { class: "small primary", onclick: () => ui.blob ? download(`${slug(script?.title || source().name || "comic")}-page.png`, ui.blob) : toast("Still drawing…") }, "⬇ PNG"),
      h("button", { class: "small", title: "A one-page comic book archive (.cbz) for comic readers", onclick: async () => {
        if (!ui.blob) return toast("Still drawing…");
        const data = new Uint8Array(await ui.blob.arrayBuffer());
        const info = `<?xml version="1.0"?>\n<ComicInfo><Title>${(script?.title || "Heroloom page").replace(/[<&]/g, "")}</Title><Manga>${eff().dir === "rtl" ? "YesAndRightToLeft" : "No"}</Manga><PageCount>1</PageCount></ComicInfo>\n`;
        download(`${slug(script?.title || "comic")}.cbz`, new Blob([makeZip([{ name: "001.png", data }, { name: "ComicInfo.xml", data: info }])], { type: "application/vnd.comicbook+zip" }));
      } }, "⬇ CBZ"),
      script ? h("button", { class: "small", disabled: !source().comfyReady, title: source().comfyReady ? "Queue one ComfyUI render per script panel" : "Connect ComfyUI in the ComfyUI tab first", onclick: () => source().renderPanels() }, "▶ Render the panels") : null,
      h("button", { class: "small ghost", onclick: () => { ui.slots = {}; rerender(); } }, "Reset panel picks")),
    preview,
  );
  return { meta: `${rects.length} panels · ${eff().dir === "rtl" ? "right to left" : "left to right"}` };
}
