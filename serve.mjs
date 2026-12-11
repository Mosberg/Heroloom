#!/usr/bin/env node
// Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
// Zero-dependency static server + local proxy for LM Studio, ComfyUI and Voicebox.
//
//   node serve.mjs [--port 5173] [--host 127.0.0.1]
//
// Static files are served from this folder. Requests to
//   /proxy/<service>/<path>          (HTTP, incl. streaming / SSE)
//   ws://…/proxy/<service>/<path>    (WebSocket upgrade, e.g. ComfyUI /ws)
// are forwarded to the URL in the `x-heroloom-target` header (HTTP) or the `target` query
// parameter (WebSocket). The proxy removes CORS problems and ComfyUI's origin check,
// so neither service needs --enable-cors-header or a CORS toggle.
//
// Safety: the proxy only accepts same-origin requests (a custom header forces a CORS
// preflight that we never approve, and Origin must match), and only forwards to
// http(s) targets.
//
// /data/content.json is compiled on every request from content/** and workflows/** (scripts/build-content.mjs),
// so new or edited content files show up on page reload without a rebuild. Invalid entries are skipped and
// reported in the response's "errors" (the page shows them) and in this console.

import http from "node:http";
import net from "node:net";
import tls from "node:tls";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = path.dirname(fileURLToPath(import.meta.url));
const { compileContent } = await import("./scripts/build-content.mjs");

function serveContent(req, res) {
  let body;
  try {
    const { content, errors, warnings } = compileContent(ROOT);
    for (const e of errors) console.warn("content error:", e);
    body = JSON.stringify({ ...content, errors, warnings });
    if (!errors.length) fs.writeFile(path.join(ROOT, "data", "content.json"), JSON.stringify(content), () => {});
  } catch (e) {
    console.warn("content compile failed:", e.message);
    return serveStatic(req, res); // fall back to the last built file
  }
  res.writeHead(200, { "content-type": "application/json; charset=utf-8", "cache-control": "no-cache" });
  res.end(req.method === "HEAD" ? undefined : body);
}
const arg = (n, d) => { const i = process.argv.indexOf(`--${n}`); return i > 0 ? process.argv[i + 1] : process.env[n.toUpperCase()] || d; };
const PORT = +arg("port", 5173);
const HOST = arg("host", "127.0.0.1");

const TYPES = { ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".mjs": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".json": "application/json; charset=utf-8", ".png": "image/png", ".svg": "image/svg+xml", ".md": "text/markdown; charset=utf-8", ".txt": "text/plain; charset=utf-8", ".csv": "text/csv; charset=utf-8", ".ico": "image/x-icon", ".webmanifest": "application/manifest+json", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".ttf": "font/ttf", ".woff2": "font/woff2", ".wav": "audio/wav" };
const HOP = new Set(["connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailer", "transfer-encoding", "upgrade", "host", "origin", "referer", "x-heroloom-target", "cookie"]);

function sameOrigin(req) {
  const o = req.headers.origin;
  if (!o) return true; // same-origin GET without Origin header
  try { return new URL(o).host === req.headers.host; } catch { return false; }
}
function parseTarget(raw) {
  try { const u = new URL(raw); return /^https?:$/.test(u.protocol) ? u : null; } catch { return null; }
}

function proxyHttp(req, res, rest) {
  if (!sameOrigin(req)) { res.writeHead(403).end("cross-origin proxy use refused"); return; }
  const target = parseTarget(req.headers["x-heroloom-target"]);
  if (!target) { res.writeHead(400).end("missing or invalid x-heroloom-target header"); return; }
  const url = new URL(rest, target);
  const headers = {};
  for (const [k, v] of Object.entries(req.headers)) if (!HOP.has(k)) headers[k] = v;
  headers.host = url.host;
  const mod = url.protocol === "https:" ? import("node:https") : Promise.resolve(http);
  mod.then((m) => {
    const up = (m.default || m).request(url, { method: req.method, headers }, (r) => {
      const h = {};
      for (const [k, v] of Object.entries(r.headers)) if (!HOP.has(k) && !k.startsWith("access-control-")) h[k] = v;
      h["cache-control"] = "no-store";
      res.writeHead(r.statusCode, h);
      r.pipe(res);
    });
    up.on("error", (e) => { if (!res.headersSent) res.writeHead(502, { "content-type": "application/json" }); res.end(JSON.stringify({ error: `proxy: ${e.code || e.message}`, target: url.origin })); });
    req.on("aborted", () => up.destroy());
    res.on("close", () => up.destroy());
    req.pipe(up);
  });
}

function proxyUpgrade(req, socket, head) {
  const u = new URL(req.url, `http://${req.headers.host}`);
  const m = u.pathname.match(/^\/proxy\/[a-z0-9_-]+(\/.*)$/i);
  const target = parseTarget(u.searchParams.get("target") || "");
  if (!m || !target || !sameOrigin(req)) { socket.end("HTTP/1.1 403 Forbidden\r\n\r\n"); return; }
  u.searchParams.delete("target");
  const pathQ = m[1] + (u.searchParams.toString() ? `?${u.searchParams}` : "");
  const port = +target.port || (target.protocol === "https:" ? 443 : 80);
  const up = target.protocol === "https:" ? tls.connect(port, target.hostname, { servername: target.hostname }) : net.connect(port, target.hostname);
  up.on(target.protocol === "https:" ? "secureConnect" : "connect", () => {
    const lines = [`GET ${pathQ} HTTP/1.1`, `Host: ${target.host}`];
    for (const [k, v] of Object.entries(req.headers)) if (!["host", "origin", "cookie", "referer"].includes(k)) lines.push(`${k}: ${v}`);
    up.write(lines.join("\r\n") + "\r\n\r\n");
    if (head?.length) up.write(head);
    up.pipe(socket); socket.pipe(up);
  });
  const kill = () => { up.destroy(); socket.destroy(); };
  up.on("error", kill); socket.on("error", kill); up.on("close", kill); socket.on("close", kill);
}

function serveStatic(req, res) {
  let p = decodeURIComponent(new URL(req.url, "http://x").pathname);
  if (p.endsWith("/")) p += "index.html";
  const file = path.normalize(path.join(ROOT, p));
  if (!file.startsWith(ROOT) || /[\\/]\.(git|env)/.test(file)) { res.writeHead(403).end(); return; }
  fs.stat(file, (err, st) => {
    if (err || !st.isFile()) { res.writeHead(404, { "content-type": "text/plain" }).end("not found"); return; }
    const type = TYPES[path.extname(file).toLowerCase()] || "application/octet-stream";
    const cache = /assets[\\/]spritesheets/.test(file) ? "public, max-age=86400" : "no-cache";
    res.writeHead(200, { "content-type": type, "content-length": st.size, "cache-control": cache });
    if (req.method === "HEAD") return res.end();
    fs.createReadStream(file).pipe(res);
  });
}

const server = http.createServer((req, res) => {
  const m = req.url.match(/^\/proxy\/[a-z0-9_-]+(\/.*)?$/i);
  if (m) return proxyHttp(req, res, m[1] || "/");
  if (req.method !== "GET" && req.method !== "HEAD") { res.writeHead(405).end(); return; }
  if (req.url.split("?")[0] === "/data/content.json") return serveContent(req, res);
  serveStatic(req, res);
});
server.on("upgrade", proxyUpgrade);
server.listen(PORT, HOST, () => {
  console.log(`Heroloom → http://${HOST === "0.0.0.0" ? "localhost" : HOST}:${PORT}/app/  (homepage: /)`);
  console.log("  LM Studio, ComfyUI & Voicebox are reached through /proxy (no CORS setup needed).");
});
