// Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
// Composites the selected LPC layers into an animated, recoloured sprite preview.
import { selectedItems, availability, providedTags, itemChannelKeys, channelSourceColors, channelDefaultKey, keyColors } from "./model.js";

const imageCache = new Map(); // url -> Promise<HTMLImageElement|null>
const recolorCache = new Map(); // url|mapping -> HTMLCanvasElement
let taintWarned = false;

const fetchImage = (url) => new Promise((resolve) => {
  const img = new Image();
  img.onload = () => resolve(img);
  img.onerror = () => resolve(null);
  img.src = url;
});
/** assets/ first; sheets the LPC art lacks may exist in generated/ (scripts/derive_sprites.py). Marked .derived. */
function loadImage(url) {
  if (!imageCache.has(url)) {
    imageCache.set(url, fetchImage(url).then((img) => {
      if (img || !url.startsWith("assets/spritesheets/")) return img;
      return fetchImage(url.replace(/^assets\//, "generated/")).then((g) => { if (g) g.derived = true; return g; });
    }));
  }
  return imageCache.get(url);
}

const hexToRgb = (h) => { const n = parseInt(String(h).replace("#", ""), 16); return [(n >> 16) & 255, (n >> 8) & 255, n & 255]; };

function recolor(img, mappings, cacheKey) {
  if (recolorCache.has(cacheKey)) return recolorCache.get(cacheKey);
  const c = document.createElement("canvas");
  c.width = img.width; c.height = img.height;
  const ctx = c.getContext("2d", { willReadFrequently: true });
  ctx.drawImage(img, 0, 0);
  let data;
  try { data = ctx.getImageData(0, 0, c.width, c.height); }
  catch {
    if (!taintWarned) { taintWarned = true; console.warn("Canvas is tainted (opened via file://?) — recolouring disabled. Run `npm start`."); }
    recolorCache.set(cacheKey, img);
    return img;
  }
  const pairs = [];
  for (const { source, target } of mappings) {
    for (let i = 0; i < Math.min(source.length, target.length); i++) pairs.push([hexToRgb(source[i]), hexToRgb(target[i])]);
  }
  const d = data.data;
  for (let p = 0; p < d.length; p += 4) {
    if (!d[p + 3]) continue;
    const r = d[p], g = d[p + 1], b = d[p + 2];
    for (const [s, t] of pairs) {
      if (Math.abs(r - s[0]) <= 1 && Math.abs(g - s[1]) <= 1 && Math.abs(b - s[2]) <= 1) { d[p] = t[0]; d[p + 1] = t[1]; d[p + 2] = t[2]; break; }
    }
  }
  ctx.putImageData(data, 0, 0);
  if (recolorCache.size > 400) recolorCache.delete(recolorCache.keys().next().value);
  recolorCache.set(cacheKey, c);
  return c;
}

function resolvePath(ix, state, item, path) {
  if (!path.includes("${")) return path;
  return path.replace(/\$\{(.*?)\}/g, (_, slot) => {
    const sel = state.slots[slot];
    const it = sel?.id && ix.byId.get(sel.id);
    const key = it ? it.name.replace(/ /g, "_") : "";
    return item.replaceInPath?.[slot]?.[key] ?? "__missing__";
  });
}

/** the drawable layer list for the current state + animation */
export function layerPlan(ix, state, anim) {
  const cat = ix.cat;
  const A = cat.animations[anim];
  const folder = A?.folder || anim;
  const tags = providedTags(ix, state);
  const plan = [];
  for (const { slot, sel, item } of selectedItems(ix, state)) {
    if (!availability(ix, state, item, tags).ok) continue;
    if (!item.animations.includes(anim)) continue;
    const keys = item.recolors.length ? itemChannelKeys(ix, state, item) : [];
    const mappings = [];
    for (const { ch, key } of keys) {
      if (!key || key === channelDefaultKey(cat, ch)) continue;
      const target = keyColors(cat, key);
      const source = channelSourceColors(cat, ch);
      if (target && source.length) mappings.push({ source, target });
    }
    item.layers.forEach((L) => {
      if (L.custom_animation || L.is_mask) return;
      const raw = L.paths[state.bodyType];
      if (!raw) return;
      const path = resolvePath(ix, state, item, raw);
      if (path.includes("__missing__")) return;
      const file = item.recolors.length || !item.variants.length ? `${folder}.png` : `${folder}/${(sel.variant || item.variants[0]).replace(/ /g, "_")}.png`;
      plan.push({ z: L.zPos, url: `assets/spritesheets/${path}${file}`, mappings, slot, name: item.name });
    });
  }
  plan.sort((a, b) => a.z - b.z);
  return plan;
}

export async function renderFrame(ix, state, ctx, { anim, dir, frame, scale = 4 }) {
  const cat = ix.cat;
  const A = cat.animations[anim] || cat.animations.idle;
  const F = cat.frameSize;
  const plan = layerPlan(ix, state, anim);
  const imgs = await Promise.all(plan.map((p) => loadImage(p.url)));
  const off = document.createElement("canvas");
  off.width = F; off.height = F;
  const o = off.getContext("2d");
  const row = A.num === 4 ? cat.directions.indexOf(dir) : 0;
  const col = A.cycle[frame % A.cycle.length];
  let missing = 0, derived = 0;
  plan.forEach((p, i) => {
    let img = imgs[i];
    if (!img) { missing++; return; }
    if (img.derived) derived++;
    if (p.mappings.length) img = recolor(img, p.mappings, p.url + JSON.stringify(p.mappings));
    o.drawImage(img, col * F, row * F, F, F, 0, 0, F, F);
  });
  const c = ctx.canvas;
  ctx.clearRect(0, 0, c.width, c.height);
  ctx.imageSmoothingEnabled = false;
  const s = Math.min(Math.floor(c.width / F), Math.floor(c.height / F)) || scale;
  ctx.drawImage(off, (c.width - F * s) / 2, (c.height - F * s) / 2, F * s, F * s);
  return { layers: plan.length, missing, derived, frames: A.cycle.length };
}
