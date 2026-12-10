// Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
// Small DOM + form helpers shared by the UI modules.
export const $ = (s, r = document) => r.querySelector(s);
export const $$ = (s, r = document) => [...r.querySelectorAll(s)];

export function h(tag, props = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "text") el.textContent = v;
    else if (k === "html") el.innerHTML = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "style" && typeof v === "object") Object.assign(el.style, v);
    else if (["value", "checked", "selected", "disabled", "hidden", "open", "indeterminate"].includes(k)) el[k] = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of kids.flat(Infinity)) if (c !== null && c !== undefined && c !== false) el.append(c.nodeType ? c : document.createTextNode(String(c)));
  return el;
}
export const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
export const clone = (o) => JSON.parse(JSON.stringify(o));
export function toast(msg, ms = 1800) {
  const t = $("#toast"); t.textContent = msg; t.classList.add("show");
  clearTimeout(toast.t); toast.t = setTimeout(() => t.classList.remove("show"), ms);
}
export async function copy(text, what = "Copied") {
  try { await navigator.clipboard.writeText(text); }
  catch { const ta = h("textarea", { value: text }); document.body.append(ta); ta.select(); document.execCommand("copy"); ta.remove(); }
  toast(what);
}
export function download(name, data, type = "text/plain") {
  const blob = data instanceof Blob ? data : new Blob([data], { type });
  const a = h("a", { href: URL.createObjectURL(blob), download: name });
  a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
export const slug = (s) => (s || "character").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "character";

// ---- form controls
export const field = (label, control, hint) => h("div", { class: "field" }, h("span", { text: label }), control, hint ? h("p", { class: "hint", text: hint }) : null);
export function sel(options, value, onchange, attrs = {}) {
  const s = h("select", { ...attrs, onchange: (e) => onchange(e.target.value) });
  for (const o of options) {
    if (o.group) { const g = h("optgroup", { label: o.group }); for (const x of o.options) g.append(h("option", { value: x.value, text: x.label, disabled: x.disabled })); s.append(g); }
    else s.append(h("option", { value: o.value, text: o.label, disabled: o.disabled }));
  }
  s.value = value ?? "";
  return s;
}
export const opts = (obj) => Object.entries(obj).map(([value, o]) => ({ value, label: o.label ?? o }));
export const txt = (value, oninput, attrs = {}) => h("input", { type: "text", value: value || "", oninput: (e) => oninput(e.target.value), ...attrs });
export const area = (value, oninput, attrs = {}) => h("textarea", { oninput: (e) => oninput(e.target.value), ...attrs }, value || "");
export const chk = (label, checked, onchange, title) => h("label", { class: "chk", title }, h("input", { type: "checkbox", checked, onchange: (e) => onchange(e.target.checked) }), label);
export function seg(options, value, onpick) {
  return h("div", { class: "seg", role: "group" }, options.map((o) => h("button", { type: "button", "aria-pressed": String(o.value === value), onclick: () => onpick(o.value), title: o.title }, o.label)));
}

/** append children, flattening arrays and skipping null/false (Element.append would stringify them) */
export function fill(el, ...kids) {
  for (const c of kids.flat(Infinity)) if (c !== null && c !== undefined && c !== false) el.append(c.nodeType ? c : document.createTextNode(String(c)));
  return el;
}
