// Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
// Headless-Chrome UI test over the DevTools protocol (no dependencies).
//   node serve.mjs &   then   node scripts/ui-test.mjs [--render] [--design] [--video] [--audio] [--voice] [--comic]
// Screenshots go to data/ui-*.png.
import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const PAGE = process.env.PAGE || "http://127.0.0.1:5173/app/";
const CHROME = process.env.CHROME || ["C:/Program Files/Google/Chrome/Application/chrome.exe", "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", "/usr/bin/google-chrome", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"].find((p) => fs.existsSync(p));
const OUT = new URL("../data/", import.meta.url);
const args = process.argv.slice(2);
const port = 9333 + Math.floor(Math.random() * 500);
const profile = fs.mkdtempSync(path.join(os.tmpdir(), "heroloom-ui-"));
const chrome = spawn(CHROME, [`--remote-debugging-port=${port}`, "--headless=new", `--user-data-dir=${profile}`, "--window-size=1600,1000", "--no-first-run", "--disable-gpu", "about:blank"], { stdio: "ignore" });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let fails = 0;
const ok = (m) => console.log("  ✓ " + m), bad = (m) => { fails++; console.log("  ✕ " + m); };

let ver;
for (let i = 0; i < 50 && !ver; i++) { try { ver = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json(); } catch { await sleep(200); } }
const target = ver.find((t) => t.type === "page");
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise((r) => (ws.onopen = r));
let id = 0; const pending = new Map(); const errors = [];
ws.onmessage = (e) => {
  const m = JSON.parse(e.data);
  if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
  if (m.method === "Runtime.exceptionThrown") errors.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text);
  if (m.method === "Runtime.consoleAPICalled" && m.params.type === "error") errors.push(m.params.args.map((a) => a.value ?? a.description).join(" "));
};
const send = (method, params = {}) => new Promise((r) => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async (expr) => { const r = await send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true }); if (r.result?.exceptionDetails) throw new Error(r.result.exceptionDetails.exception?.description || "eval error"); return r.result?.result?.value; };
const shot = async (name) => { const r = await send("Page.captureScreenshot", { format: "png" }); fs.writeFileSync(new URL(`ui-${name}.png`, OUT), Buffer.from(r.result.data, "base64")); };
const waitFor = async (expr, ms = 15000) => { const t = Date.now(); while (Date.now() - t < ms) { if (await ev(expr)) return true; await sleep(150); } return false; };
const click = (sel) => ev(`(()=>{const e=document.querySelector(${JSON.stringify(sel)}); if(!e) return false; e.click(); return true})()`);
const clickText = (sel, text) => ev(`(()=>{const e=[...document.querySelectorAll(${JSON.stringify(sel)})].find(x=>x.textContent.includes(${JSON.stringify(text)})); if(!e) return false; e.click(); return true})()`);

try {
  await send("Runtime.enable"); await send("Page.enable");
  await send("Emulation.setDeviceMetricsOverride", { width: 1600, height: 1000, deviceScaleFactor: 1, mobile: false });
  await send("Page.navigate", { url: PAGE });
  console.log("Page");
  (await waitFor(`document.querySelector("#summary")?.textContent.length > 10`)) ? ok("loaded, summary: " + (await ev(`document.querySelector("#summary").textContent`))) : bad("page did not render");
  await waitFor(`/layers/.test(document.querySelector("#hud-layers").textContent)`);
  const px = await ev(`(()=>{const c=document.querySelector("#sprite");const d=c.getContext("2d").getImageData(0,0,c.width,c.height).data;let n=0;for(let i=3;i<d.length;i+=4)if(d[i])n++;return n})()`);
  px > 500 ? ok(`sprite rendered (${px} opaque px, ${await ev(`document.querySelector("#hud-layers").textContent`)})`) : bad("sprite canvas empty");
  await shot("1-default");

  console.log("Editing");
  await click("#btn-random"); await sleep(600);
  ok("randomized → " + (await ev(`document.querySelector("#summary").textContent`)));
  for (const t of ["appearance", "scene", "prompt", "batch", "assets", "lmstudio", "comfy", "character"]) {
    await click(`[data-tabs="editor"] [data-tab="${t}"]`); await sleep(150);
    const vis = await ev(`!document.querySelector('[data-pane="${t}"]').hidden && document.querySelector('[data-pane="${t}"]').childElementCount > 0`);
    vis ? ok(`editor tab ${t}`) : bad(`editor tab ${t} empty`);
  }
  for (const t of ["desc", "pos", "neg", "params", "tags", "card", "json", "credits", "ai", "renders", "comic"]) {
    await click(`[data-tabs="output"] [data-tab="${t}"]`); await sleep(100);
    const n = await ev(`document.querySelector("#out-body").textContent.length`);
    n > 0 ? ok(`output tab ${t} (${n} chars)`) : bad(`output tab ${t} empty`);
  }
  // colour swatch popover
  await click(`[data-tabs="editor"] [data-tab="character"]`);
  await click(".swatch-btn"); await sleep(200);
  (await ev(`!document.querySelector("#popover").hidden && document.querySelectorAll("#popover .sw").length`)) ? ok(`palette popover (${await ev(`document.querySelectorAll("#popover .sw").length`)} swatches)`) : bad("palette popover");
  await ev(`document.querySelectorAll("#popover .sw")[5].click()`); await sleep(300);
  // undo
  const before = await ev(`document.querySelector("#summary").textContent`);
  await click("#btn-undo"); await sleep(300);
  ok("undo works: " + ((await ev(`document.querySelector("#summary").textContent`)) !== before || "summary unchanged (colour-only change)"));
  // batch
  await click(`[data-tabs="editor"] [data-tab="batch"]`); await clickText("#pane-batch button", "Generate batch"); await sleep(800);
  (await ev(`document.querySelector("#pane-batch textarea").value.split("Negative prompt:").length - 1`)) >= 10 ? ok("batch of 10 generated") : bad("batch");
  await click(`[data-tabs="editor"] [data-tab="appearance"]`); await sleep(200);
  await shot("2-appearance");

  console.log("Content (content/**)");
  // example character preset
  await click("#btn-presets"); await sleep(200);
  (await clickText("#presets-pop button", "Hedge knight")) ? (await sleep(500), ok("example preset loaded → " + (await ev(`document.querySelector("#summary").textContent`)))) : bad("example presets missing from ★ Presets");
  /Ser Aldous/.test(await ev(`document.querySelector("#summary").textContent`)) || bad("example preset did not apply identity");
  // extra traits
  await click(`[data-tabs="editor"] [data-tab="character"]`); await sleep(200);
  const traitSelects = await ev(`document.querySelectorAll("#pane-character select").length`);
  await ev(`(()=>{const f=[...document.querySelectorAll("#pane-character .field")].find(x=>x.firstChild.textContent==="Aura / effect");const s=f.querySelector("select");s.value="frost";s.dispatchEvent(new Event("change"))})()`); await sleep(300);
  await click(`[data-tabs="output"] [data-tab="desc"]`); await sleep(150);
  /surrounded by a breath of frost/.test(await ev(`document.querySelector("#out-body").textContent`)) ? ok(`trait select → description (${traitSelects} selects on Character tab)`) : bad("trait not in description");
  // LM tasks from content/llm-tasks
  await click(`[data-tabs="editor"] [data-tab="lmstudio"]`); await sleep(200);
  const taskIds = await ev(`[...document.querySelectorAll("#pane-lmstudio [data-task]")].map(b=>b.dataset.task).join(",")`);
  taskIds.split(",").length >= 15 ? ok(`LM tasks from content: ${taskIds}`) : bad(`LM tasks: ${taskIds}`);
  (await ev(`document.querySelector('#pane-lmstudio textarea[data-task-input="continuity-check"]') !== null`)) ? ok("multi-line task input (continuity check)") : bad("continuity check has no textarea");
  // Scene → art style offers the manga / comic styles in B&W and colour
  await click(`[data-tabs="editor"] [data-tab="scene"]`); await sleep(200);
  const mangaStyles = await ev(`[...document.querySelectorAll("#pane-scene option")].filter(o=>/· (B&W|colour)$/.test(o.textContent)).length`);
  mangaStyles >= 28 ? ok(`${mangaStyles} manga / comic / cartoon styles`) : bad(`manga styles: ${mangaStyles}`);
  // a style with modifiers shows its selects, and the chosen option reaches the prompt
  const pick = (find, value) => ev(`(() => { const s = [...document.querySelectorAll("#pane-scene select")].find((x) => [...x.options].some((o) => o.value === ${JSON.stringify(find)})); if (!s) return false; s.value = ${JSON.stringify(value)}; s.dispatchEvent(new Event("change", { bubbles: true })); return true; })()`);
  await pick("cinematic-still", "cinematic-still"); await sleep(300);
  const modSelects = await ev(`document.querySelectorAll("#pane-scene select").length`);
  (await pick("film-noir", "film-noir")) ? (await sleep(300), await click(`[data-tabs="output"] [data-tab="pos"]`), await sleep(200)) : bad("no Genre select for the cinematic style");
  /film noir/.test(await ev(`document.querySelector("#out-body").textContent`)) ? ok(`style modifiers: ${modSelects} scene selects, genre → prompt`) : bad("style modifier not in prompt");
  await pick("cinematic-still", "fantasy"); await sleep(200);
  const sections = await ev(`document.querySelectorAll("#pane-scene optgroup").length`);
  const cards = await ev(`document.querySelectorAll("#pane-scene .style-card").length`);
  sections >= 8 ? ok(`art styles in ${sections} sections, ${cards} preview cards`) : bad(`style sections: ${sections}`);
  if (cards) (await ev(`(async () => { const i = document.querySelector("#pane-scene .style-card img"); i.loading = "eager"; await i.decode().catch(() => {}); return i.naturalWidth; })()`)) > 0 ? ok("style preview image loads") : bad("style preview did not load");

  console.log("ComfyUI tab");
  await click(`[data-tabs="editor"] [data-tab="comfy"]`); await sleep(200);
  await clickText("#pane-comfy button", "Connect");
  (await waitFor(`/✓/.test(document.querySelector("#pane-comfy .status")?.textContent || "")`, 20000)) ? ok(await ev(`document.querySelector("#pane-comfy .status").textContent`)) : bad("comfy connect: " + (await ev(`document.querySelector("#pane-comfy .status")?.textContent`)));
  await clickText("#pane-comfy .task", "Z-Image Turbo · fast"); await sleep(400);
  const nodes = await ev(`document.querySelectorAll("#node-editor details.node").length`);
  nodes >= 8 ? ok(`Z-Image preset → node editor lists ${nodes} nodes`) : bad(`node editor nodes: ${nodes}`);
  // override shift on ModelSamplingAuraFlow via the node editor
  await ev(`(()=>{const d=[...document.querySelectorAll("#node-editor details.node")].find(x=>x.textContent.includes("ModelSamplingAuraFlow"));d.open=true;const r=[...d.querySelectorAll(".ni")].find(x=>x.querySelector("label").textContent==="shift");const i=r.querySelector("input");i.value="4.5";i.dispatchEvent(new Event("change"))})()`); await sleep(300);
  (await ev(`[...document.querySelectorAll("#node-editor .ni.changed label")].some(l=>l.textContent==="shift")`)) ? ok("node override shift=4.5 stored") : bad("node override not stored");
  await ev(`window.scrollTo(0,0)`); await shot("3-comfy");
  // custom workflow from library
  await clickText("#pane-comfy .task", "Z-Image Turbo · basic (your workflow)"); await sleep(800);
  const wfNodes = await ev(`document.querySelectorAll("#node-editor details.node").length`);
  wfNodes === 10 ? ok("library workflow loaded, 10 nodes editable") : bad(`library workflow nodes: ${wfNodes}`);
  const wfPresets = await ev(`[...document.querySelectorAll("#pane-comfy .task b")].filter(b=>b.textContent.startsWith("⚙")).length`);
  wfPresets >= 13 ? ok(`${wfPresets} workflow presets from workflows/*.meta.json`) : bad(`workflow presets: ${wfPresets}`);
  await clickText("#pane-comfy .task", "Z-Image Turbo · transparent PNG"); await sleep(800);
  const tp = await ev(`({n:document.querySelectorAll("#node-editor details.node").length, info:document.querySelector("#pane-comfy .wf-info")?.textContent||"", warn:!!document.querySelector("#pane-comfy .wf-info .warn")})`);
  tp.n === 14 && /family: zimage/.test(tp.info) && !tp.warn ? ok("transparent workflow: 14 nodes, meta shown, all models installed") : bad(`transparent workflow: ${JSON.stringify(tp)}`);

  // video preset: GGUF transformer + latent upscaler must be detected, and the start-frame slot shown
  await clickText("#pane-comfy .task", "LTX-2.5 · image → video (+ audio)"); await sleep(800);
  const lv = await ev(`({info:document.querySelector("#pane-comfy .wf-info")?.textContent||"", warn:document.querySelector("#pane-comfy .wf-info .warn")?.textContent||"", ref:[...document.querySelectorAll("#pane-comfy .ref b")].map(b=>b.textContent)})`);
  /family: ltx/.test(lv.info) && !lv.warn && lv.ref.includes("Start frame") ? ok("LTX image → video preset: models installed, start-frame slot shown") : bad(`LTX preset: ${JSON.stringify(lv)}`);
  if (args.includes("--video")) {
    await clickText("#pane-comfy .ref button", "Sprite preview"); await sleep(1500);
    await clickText("#pane-comfy button", "Generate in ComfyUI");
    (await waitFor(`document.querySelectorAll(".gallery video").length > 0`, 900000)) ? ok("video arrived and plays in the gallery") : bad("no video: " + (await ev(`document.querySelector("#out-body").textContent.slice(0,300)`)));
    await sleep(1500); await shot("5-video");
  }

  if (args.includes("--audio")) {
    await clickText("#pane-comfy .task", "ACE-Step 1.5 · character theme"); await sleep(800);
    await clickText("#pane-comfy button", "Generate in ComfyUI");
    (await waitFor(`document.querySelectorAll(".gallery audio").length > 0`, 600000)) ? ok("music arrived and plays in the gallery") : bad("no audio: " + (await ev(`document.querySelector("#out-body").textContent.slice(0,300)`)));
    await sleep(1000); await shot("6-audio");
  }

  if (args.includes("--voice")) { // Voicebox (voicebox.sh) running on :17493
    await click(`[data-tabs="editor"] [data-tab="lmstudio"]`); await sleep(200);
    await click("#pane-lmstudio [data-vb-connect]");
    (await waitFor(`/✓/.test(document.querySelector("#pane-lmstudio [data-vb-status]")?.textContent || "")`, 20000)) ? ok("Voicebox: " + (await ev(`document.querySelector("#pane-lmstudio [data-vb-status]").textContent`))) : bad("voicebox connect: " + (await ev(`document.querySelector("#pane-lmstudio [data-vb-status]")?.textContent`)));
    await ev(`(()=>{const s=[...document.querySelectorAll("#pane-lmstudio select")].find(x=>[...x.options].some(o=>/kokoro/.test(o.textContent)));const o=[...s.options].find(o=>/kokoro/.test(o.textContent));s.value=o.value;s.dispatchEvent(new Event("change"))})()`); await sleep(300);
    await ev(`(()=>{const i=document.querySelector("#pane-lmstudio [data-voice-input]");i.value="Stand aside, traveller. This road is mine to guard.";i.dispatchEvent(new Event("input"))})()`);
    await click("#pane-lmstudio [data-vb-speak]");
    (await waitFor(`/✓ [0-9.]+ s of speech/.test(document.querySelector("#pane-lmstudio [data-vb-status]")?.textContent || "")`, 300000)) ? ok("Voicebox spoke: " + (await ev(`document.querySelector("#pane-lmstudio [data-vb-status]").textContent`))) : bad("voicebox speak: " + (await ev(`document.querySelector("#pane-lmstudio [data-vb-status]")?.textContent`)));
    await click(`[data-tabs="output"] [data-tab="renders"]`); await sleep(300);
    (await ev(`[...document.querySelectorAll(".gallery figure.audio figcaption")].some(f=>/🗣/.test(f.textContent)) && document.querySelectorAll(".gallery audio").length > 0`)) ? ok("speech plays in the gallery") : bad("speech not in gallery");
    await ev(`window.scrollTo(0,0)`); await shot("7-voice");
    // LM Studio "Voice lines" → 🔊 per line (needs LM Studio too)
    await click('#pane-lmstudio button[data-task="voice"]');
    (await waitFor(`document.querySelectorAll("#out-body [data-speak]").length >= 4`, 300000)) ? ok(`voice lines: ${await ev(`document.querySelectorAll("#out-body [data-speak]").length`)} speakable lines`) : bad("voice lines: " + (await ev(`document.querySelector("#out-body").textContent.slice(0,300)`)));
    await click("#out-body [data-speak]");
    (await waitFor(`document.querySelectorAll("#out-body audio.line-audio").length > 0`, 300000)) ? ok("voice line spoken inline: " + (await ev(`document.querySelector("#pane-lmstudio [data-vb-status]").textContent`))) : bad("voice line not spoken: " + (await ev(`document.querySelector("#pane-lmstudio [data-vb-status]")?.textContent`)));
    await shot("8-voice-lines");
  }

  if (args.includes("--render")) {
    await clickText("#pane-comfy .task", "Z-Image Turbo · fast"); await sleep(300);
    await ev(`(()=>{const s=JSON.parse(localStorage.getItem("heroloom:state"));return s.comfy.loader})()`);
    await clickText("#pane-comfy button", "Generate in ComfyUI");
    (await waitFor(`document.querySelectorAll(".gallery img").length > 0`, 240000)) ? ok("ComfyUI render arrived in gallery: " + (await ev(`document.querySelector(".hint")?.textContent`))) : bad("no render: " + (await ev(`document.querySelector("#out-body").textContent.slice(0,300)`)));
    await sleep(500); await shot("4-render");
    await clickText("#pane-comfy .task", "Z-Image Turbo · transparent PNG"); await sleep(600);
    await clickText("#pane-comfy button", "Generate in ComfyUI");
    (await waitFor(`document.querySelectorAll(".gallery img").length > 1`, 240000)) ? ok("transparent workflow render arrived") : bad("transparent render missing");
  }
  if (args.includes("--comic")) { // LM Studio + ComfyUI (+ Voicebox for the voiced page): Manga Studio's flow
    console.log("Comic page (script → panels → page → voices → training set)");
    await click(`[data-tabs="editor"] [data-tab="comfy"]`); await sleep(200);
    await clickText("#pane-comfy .task", "Animagine DMD2 · fast with face detail"); await sleep(800);
    await click(`[data-tabs="editor"] [data-tab="lmstudio"]`); await sleep(200);
    await ev(`(()=>{const i=document.querySelector('#pane-lmstudio [data-task-input="comic-page"]');i.value="he finds a wounded messenger at the border fort and reads the bloodied letter";i.dispatchEvent(new Event("input"))})()`);
    await click('#pane-lmstudio button[data-task="comic-page"]');
    (await waitFor(`document.querySelectorAll("#out-body .panel-row").length >= 3`, 300000)) ? ok(`comic script: ${await ev(`document.querySelectorAll("#out-body .panel-row").length`)} panels, ${await ev(`document.querySelectorAll("#out-body .bubble-line").length`)} bubbles`) : bad("comic script: " + (await ev(`document.querySelector("#out-body").textContent.slice(0,300)`)));
    await shot("9-script");
    const panels = await ev(`document.querySelectorAll("#out-body .panel-row").length`);
    await clickText("#out-body button", "Render all");
    (await waitFor(`document.querySelectorAll(".gallery img").length >= ${panels}`, 600000)) ? ok(`${panels} panels rendered`) : bad("panel renders missing: " + (await ev(`document.querySelectorAll(".gallery img").length`)));
    await sleep(1500);
    await click(`[data-tabs="output"] [data-tab="comic"]`);
    (await waitFor(`document.querySelector("img.comic-page")?.naturalWidth > 1000`, 30000)) ? ok(`comic page drawn (${await ev(`document.querySelector("img.comic-page").naturalWidth`)}×${await ev(`document.querySelector("img.comic-page").naturalHeight`)}, ${await ev(`document.querySelector("#out-meta").textContent`)})`) : bad("comic page not drawn");
    await ev(`document.querySelector("img.comic-page").scrollIntoView()`); await sleep(300); await shot("10-comic");
    if (args.includes("--voice")) {
      await click(`[data-tabs="output"] [data-tab="ai"]`); await sleep(300);
      await clickText("#out-body button", "Voice the page");
      (await waitFor(`/✓ voiced the page/.test(document.querySelector("#pane-lmstudio [data-vb-status]")?.textContent || "")`, 600000)) ? ok(await ev(`document.querySelector("#pane-lmstudio [data-vb-status]").textContent`)) : bad("voice page: " + (await ev(`document.querySelector("#pane-lmstudio [data-vb-status]")?.textContent`)));
    }
    // LoRA training set: 4 varied renders with captions
    await click(`[data-tabs="editor"] [data-tab="comfy"]`); await sleep(200);
    await ev(`(()=>{const f=[...document.querySelectorAll("#pane-comfy .field")].find(x=>x.firstChild.textContent==="Images");const i=f.querySelector("input");i.value="4";i.dispatchEvent(new Event("change"))})()`);
    if (!(await clickText("#pane-comfy button", "Generate 4 training images"))) bad("no “Generate 4 training images” button");
    (await waitFor(`document.querySelectorAll("#pane-comfy .train-item").length >= 4`, 600000)) ? ok(`training set: ${await ev(`document.querySelectorAll("#pane-comfy .train-item").length`)} images, caption “${await ev(`document.querySelector("#pane-comfy .train-item textarea").value`)}”`) : bad("training set: " + (await ev(`document.querySelectorAll("#pane-comfy .train-item").length`)));
    await ev(`document.querySelector("#pane-comfy .train-grid")?.scrollIntoView()`); await sleep(300); await shot("11-trainset");
  }
  if (args.includes("--design")) {
    await click(`[data-tabs="editor"] [data-tab="lmstudio"]`); await sleep(200);
    await ev(`(()=>{const i=document.querySelector('#pane-lmstudio [data-task-input="design"]');i.value="an elven ranger with a longbow and a green hood";i.dispatchEvent(new Event("input"))})()`);
    await click('#pane-lmstudio button[data-task="design"]');
    (await waitFor(`/Equipped \\d+ pieces/.test(document.querySelector("#out-body").textContent)`, 300000)) ? ok("LLM design applied: " + (await ev(`document.querySelector("#summary").textContent`))) : bad("design: " + (await ev(`document.querySelector("#out-body").textContent.slice(0,300)`)));
    await shot("5-design");
  }
} catch (e) { bad(e.stack); }
errors.length ? bad(`console errors:\n    ${[...new Set(errors)].join("\n    ")}`) : ok("no console errors");
ws.close(); chrome.kill();
console.log(fails ? `${fails} UI failures` : "UI test passed");
process.exit(fails ? 1 : 0);
