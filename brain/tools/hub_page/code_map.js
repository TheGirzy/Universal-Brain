function startCodeMap(D) {
const ROLE_COLORS = {Class:"#6fb3ff",Function:"#f0b35a",Script:"#c9ced8",Constant:"#b58cff",Test:"#7fd18b",Enum:"#e58f8f",Interface:"#5fd0c8",Struct:"#d7c36b"};
const T = new Map(D.types.map(t => [t.id, t]));
const F = new Map(D.files.map(f => [f.path, f]));
const S = new Map(D.systems.map(s => [s.name, s]));
const outE = new Map(), inE = new Map();
for (const e of D.edges) {
  if (!outE.has(e.from)) outE.set(e.from, []);
  if (!inE.has(e.to)) inE.set(e.to, []);
  outE.get(e.from).push(e); inE.get(e.to).push(e);
}
const filesBySys = new Map();
for (const f of D.files) { if (!filesBySys.has(f.system)) filesBySys.set(f.system, []); filesBySys.get(f.system).push(f); }
const state = {system: null, selected: null, open: new Set(), dev: false};
const PALETTE = ["#f0b35a","#6fb3ff","#ff7a7a","#b58cff","#5fd0c8","#7fd18b","#e58fd0","#d7c36b"];
const AREA_COLORS = {};
const areaCount = {};
for (const sy of D.systems) { const a = sy.name.split("/")[0]; areaCount[a] = (areaCount[a] || 0) + 1; }
Object.keys(areaCount).sort((a, b) => areaCount[b] - areaCount[a]).slice(0, PALETTE.length).forEach((a, i) => { AREA_COLORS[a] = a === "Editor" ? "#8a93a3" : PALETTE[i]; });
const areaOf = name => { const a = name.split("/")[0]; return a === "Editor" || AREA_COLORS[a] || areaCount[a] > 1 ? a : "Other"; };
const areaColor = name => AREA_COLORS[areaOf(name)] || "#d7c36b";
const isDev = name => areaOf(name) === "Editor" || /(^|\/)tests?(\/|$)/i.test(name);
const visibleSystems = () => D.systems.filter(s => state.dev || !isDev(s.name));
const el = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const NS = "http://www.w3.org/2000/svg";
let view = {x: 0, y: 0, k: 1};

function layout(nodes, links, w, h) {
  const n = nodes.length;
  if (!n) return;
  const area = w * h, k = Math.sqrt(area / n) * 0.75;
  const groups = [...new Set(nodes.map(d => d.group || ""))];
  const anchor = new Map(groups.map((g, i) => { const a = 2 * Math.PI * i / groups.length; return [g, groups.length > 1 ? {x: w / 2 + w * 0.3 * Math.cos(a), y: h / 2 + h * 0.3 * Math.sin(a)} : {x: w / 2, y: h / 2}]; }));
  nodes.forEach((d, i) => { const c = anchor.get(d.group || ""), a = 2 * Math.PI * i / n; d.x = c.x + 40 * Math.cos(a); d.y = c.y + 40 * Math.sin(a); });
  const idx = new Map(nodes.map((d, i) => [d.id, i]));
  let t = w / 8;
  for (let it = 0; it < 350; it++) {
    const dx = new Float64Array(n), dy = new Float64Array(n);
    for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) {
      let vx = nodes[i].x - nodes[j].x, vy = nodes[i].y - nodes[j].y;
      let d2 = vx * vx + vy * vy || 0.01, d = Math.sqrt(d2);
      if (d > 3 * k) continue;
      const min = nodes[i].r + nodes[j].r + 24;
      const f = k * k / d + (d < min ? (min - d) * 4 : 0);
      dx[i] += vx / d * f; dy[i] += vy / d * f; dx[j] -= vx / d * f; dy[j] -= vy / d * f;
    }
    for (const l of links) {
      const a = idx.get(l.a), b = idx.get(l.b);
      const vx = nodes[a].x - nodes[b].x, vy = nodes[a].y - nodes[b].y, d = Math.sqrt(vx * vx + vy * vy) || 0.01;
      const f = d * d / k * Math.min(2, 0.4 + Math.log2(1 + l.w) * 0.25);
      dx[a] -= vx / d * f; dy[a] -= vy / d * f; dx[b] += vx / d * f; dy[b] += vy / d * f;
    }
    for (let i = 0; i < n; i++) {
      const c = anchor.get(nodes[i].group || "");
      dx[i] += (c.x - nodes[i].x) * 0.03 * k / 10; dy[i] += (c.y - nodes[i].y) * 0.03 * k / 10;
      const d = Math.sqrt(dx[i] * dx[i] + dy[i] * dy[i]) || 0.01, m = Math.min(d, t);
      nodes[i].x += dx[i] / d * m; nodes[i].y += dy[i] / d * m;
    }
    t *= 0.985;
  }
}

function ringOutside(nodes, w, h) {
  const inner = nodes.filter(n => !n.dim), outer = nodes.filter(n => n.dim);
  if (!inner.length || !outer.length) return;
  const cx = inner.reduce((t, n) => t + n.x, 0) / inner.length, cy = inner.reduce((t, n) => t + n.y, 0) / inner.length;
  const R = Math.max(...inner.map(n => Math.hypot(n.x - cx, n.y - cy) + n.r)) + 140;
  outer.sort((a, b) => Math.atan2(a.y - cy, a.x - cx) - Math.atan2(b.y - cy, b.x - cx));
  outer.forEach((n, i) => { const a = 2 * Math.PI * i / outer.length; n.x = cx + R * Math.cos(a); n.y = cy + R * Math.sin(a); });
}

function clusterLayout(nodes, w, h) {
  const byGroup = new Map();
  for (const n of nodes) { if (!byGroup.has(n.group)) byGroup.set(n.group, []); byGroup.get(n.group).push(n); }
  const clusters = [...byGroup.entries()].map(([name, items]) => {
    items.sort((a, b) => b.r - a.r || a.id.localeCompare(b.id));
    const gap = 26 + Math.max(...items.map(i => i.r));
    items.forEach((n, i) => { const a = i * 2.39996, r = gap * Math.sqrt(i) * 0.95; n.x = r * Math.cos(a); n.y = r * Math.sin(a); });
    const R = Math.max(...items.map(n => Math.hypot(n.x, n.y) + n.r)) + 30;
    return {name, items, R};
  }).sort((a, b) => b.items.length - a.items.length || a.name.localeCompare(b.name));
  clusters.sort((a, b) => b.R - a.R || a.name.localeCompare(b.name));
  const pad = 70, total = clusters.reduce((t, c) => t + (2 * c.R + pad) ** 2, 0);
  const rowWidth = Math.max(2 * clusters[0].R + pad, Math.sqrt(total * w / h));
  const labels = [];
  let x = 0, y = 0, rowH = 0;
  for (const c of clusters) {
    const size = 2 * c.R + pad;
    if (x > 0 && x + size > rowWidth) { x = 0; y += rowH; rowH = 0; }
    const cx = x + size / 2, cy = y + size / 2;
    for (const n of c.items) { n.x += cx; n.y += cy; }
    labels.push({name: c.name, y: cy - c.R - 8, R: c.R, cx, cy});
    x += size; rowH = Math.max(rowH, size);
  }
  return labels;
}

function svgEl(tag, attrs, parent) {
  const e = document.createElementNS(NS, tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  if (parent) parent.appendChild(e);
  return e;
}

function graphOverview() {
  const shown = visibleSystems(), names = new Set(shown.map(s => s.name));
  const nodes = shown.map(s => ({id: s.name, label: `${s.name.includes("/") ? s.name.slice(s.name.indexOf("/") + 1) : s.name} (${s.files})`, r: 8 + Math.sqrt(s.files) * 4, color: areaColor(s.name), kind: "system", group: areaOf(s.name)}));
  const links = [], seen = new Set();
  for (const s of shown) {
    const deps = s.depends.filter(([to]) => names.has(to));
    const keep = state.selected && state.selected.id === s.name ? deps : deps.slice(0, 3);
    for (const [to, w] of keep) { const key = s.name + ">" + to; if (!seen.has(key)) { seen.add(key); links.push({a: s.name, b: to, w, kind: "uses"}); } }
  }
  if (state.selected && names.has(state.selected.id)) {
    for (const s of shown) for (const [to, w] of s.depends) if (to === state.selected.id && !seen.has(s.name + ">" + to)) { seen.add(s.name + ">" + to); links.push({a: s.name, b: to, w, kind: "uses"}); }
  }
  return {nodes, links};
}

function graphSystem(name) {
  const own = D.types.filter(t => t.system === name);
  const ownIds = new Set(own.map(t => t.id));
  const ext = new Map();
  const links = [];
  for (const t of own) {
    for (const e of (outE.get(t.id) || []).concat(inE.get(t.id) || [])) {
      const other = e.from === t.id ? e.to : e.from;
      if (!ownIds.has(other)) ext.set(other, (ext.get(other) || 0) + e.weight);
    }
  }
  const keepExt = new Set([...ext.entries()].sort((a, b) => b[1] - a[1]).slice(0, 30).map(x => x[0]));
  const ids = new Set([...ownIds, ...keepExt]);
  for (const e of D.edges) if (ids.has(e.from) && ids.has(e.to) && (ownIds.has(e.from) || ownIds.has(e.to))) links.push({a: e.from, b: e.to, w: e.weight, kind: e.kind});
  const deg = new Map();
  for (const l of links) { deg.set(l.a, (deg.get(l.a) || 0) + 1); deg.set(l.b, (deg.get(l.b) || 0) + 1); }
  const nodes = [...ids].map(id => {
    const t = T.get(id), inside = ownIds.has(id);
    return {id, label: inside ? t.name : `${t.name} · ${t.system}`, r: (inside ? 9 : 6) + Math.sqrt(deg.get(id) || 0) * 2.2, color: ROLE_COLORS[t.role] || "#c9ced8", kind: "type", dim: !inside};
  });
  return {nodes, links};
}

let cache = {key: null, g: null};
function draw() {
  const svg = el("svg"), vp = el("vp");
  vp.innerHTML = "";
  const box = svg.getBoundingClientRect();
  const w = Math.max(600, box.width), h = Math.max(400, box.height);
  const key = (state.system || "*") + "|" + state.dev + "|" + w + "x" + h;
  const fresh = state.system ? graphSystem(state.system) : graphOverview();
  let g = fresh;
  if (cache.key === key) {
    const old = new Map(cache.g.nodes.map(n => [n.id, n]));
    fresh.nodes.forEach(n => { const o = old.get(n.id); if (o) { n.x = o.x; n.y = o.y; } });
  } else {
    fresh.areas = state.system ? null : clusterLayout(fresh.nodes, w, h);
    if (state.system) { layout(fresh.nodes, fresh.links, w, h); ringOutside(fresh.nodes, w, h); }
    cache = {key, g: fresh};
    fitView(fresh.nodes, w, h, fresh.areas);
  }
  const pos = new Map(g.nodes.map(n => [n.id, n]));
  for (const a of (cache.g.areas || [])) {
    svgEl("circle", {cx: a.cx, cy: a.cy, r: a.R, fill: areaColor(a.name), "fill-opacity": 0.06, stroke: areaColor(a.name), "stroke-opacity": 0.35}, vp);
    const t = svgEl("text", {x: a.cx, y: a.y, "text-anchor": "middle", style: `font-size:22px;font-weight:600;fill:${areaColor(a.name)}`}, vp);
    t.textContent = a.name;
  }
  const maxW = Math.max(1, ...g.links.map(l => l.w));
  const hot = state.selected ? state.selected.id : null;
  for (const l of g.links) {
    const a = pos.get(l.a), b = pos.get(l.b);
    const cls = "e" + (l.kind === "inherits" ? " inh" : "") + (hot && (l.a === hot || l.b === hot) ? " hot" : "");
    svgEl("line", {x1: a.x, y1: a.y, x2: b.x, y2: b.y, class: cls, "stroke-width": 1 + 4 * Math.log1p(l.w) / Math.log1p(maxW), "stroke-opacity": hot && !(l.a === hot || l.b === hot) ? 0.25 : 0.8}, vp);
  }
  for (const n of g.nodes) {
    const gr = svgEl("g", {class: "node" + (n.dim ? " dim" : "") + (hot === n.id ? " sel" : ""), transform: `translate(${n.x},${n.y})`}, vp);
    svgEl("circle", {r: n.r, fill: n.color}, gr);
    const tx = svgEl("text", {x: n.r + 6, y: 5}, gr);
    tx.textContent = n.label;
    gr.addEventListener("click", ev => { ev.stopPropagation(); n.kind === "system" ? selectSystem(n.id) : selectType(n.id); });
    gr.addEventListener("dblclick", ev => { ev.stopPropagation(); if (n.kind === "system") openSystem(n.id); else openSystem(T.get(n.id).system, n.id); });
  }
  applyView();
  renderLegend();
}

function fitView(nodes, w, h, areas) {
  if (!nodes.length) return;
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const n of nodes) { x0 = Math.min(x0, n.x - n.r); y0 = Math.min(y0, n.y - n.r - 40); x1 = Math.max(x1, n.x + n.r + 7 * n.label.length); y1 = Math.max(y1, n.y + n.r); }
  for (const a of areas || []) { x0 = Math.min(x0, a.cx - a.R); x1 = Math.max(x1, a.cx + a.R); y0 = Math.min(y0, a.y - 30); y1 = Math.max(y1, a.cy + a.R); }
  const k = Math.min(1.6, Math.max(0.2, Math.min((w - 40) / (x1 - x0), (h - 130) / (y1 - y0))));
  view = {k, x: (w - (x1 - x0) * k) / 2 - x0 * k, y: 20 + (h - 130 - (y1 - y0) * k) / 2 - y0 * k};
}

function applyView() { el("vp").setAttribute("transform", `translate(${view.x},${view.y}) scale(${view.k})`); }

function renderLegend() {
  el("legend").innerHTML = state.system
    ? Object.entries(ROLE_COLORS).filter(([k]) => k !== "StateMachineBehaviour").map(([k, c]) => `<span><i style="background:${c}"></i>${k}</span>`).join("") + "<span>dashed = inherits · faded = other system</span>"
    : Object.entries(AREA_COLORS).filter(([k]) => state.dev || k !== "Editor").map(([k, c]) => `<span><i style="background:${c}"></i>${k}</span>`).join("") + "<span><i style=\"background:#d7c36b\"></i>Other</span><span>size = files · line = strongest code links (click a system for all)</span>";
}

function crumbs() {
  el("crumbs").innerHTML = `<a data-home>All systems</a>` + (state.system ? ` › ${esc(state.system)}` : "");
  el("crumbs").querySelector("[data-home]").onclick = () => { state.system = null; state.selected = null; refresh(); infoOverview(); };
}

function sidebar() {
  const side = el("side");
  side.innerHTML = `<h3>Systems (${D.systems.length})</h3>`;
  el("side").querySelector("h3").textContent = `Systems (${visibleSystems().length})`;
  for (const s of visibleSystems()) {
    const row = document.createElement("div");
    row.className = "sys" + (state.system === s.name ? " on" : "");
    row.innerHTML = `<span>${state.open.has(s.name) ? "▾" : "▸"} ${esc(s.name)}</span><small>${s.files}</small>`;
    row.onclick = () => { state.open.has(s.name) ? state.open.delete(s.name) : state.open.add(s.name); openSystem(s.name); };
    side.appendChild(row);
    if (state.open.has(s.name)) {
      const box = document.createElement("div");
      box.className = "files";
      for (const f of filesBySys.get(s.name) || []) {
        const file = f.path.split("/").pop();
        const names = f.types.map(id => T.get(id).name).join(", ");
        const d = document.createElement("div");
        d.innerHTML = `<b>${esc(file)}</b>${names && names + ".cs" !== file ? " · " + esc(names) : ""}`;
        d.onclick = ev => { ev.stopPropagation(); f.types.length ? openSystem(s.name, f.types[0]) : infoFile(f); };
        box.appendChild(d);
      }
      side.appendChild(box);
    }
  }
}

function list(items, render) { return `<div class="list">${items.map(render).join("") || "<small>none</small>"}</div>`; }

function pathBlock(p) { return `<div class="path"><span>${esc(p)}</span><button data-copy="${esc(p)}">Copy</button></div>`; }

function wire() {
  for (const b of el("info").querySelectorAll("[data-copy]")) b.onclick = () => navigator.clipboard && navigator.clipboard.writeText(b.dataset.copy);
  for (const d of el("info").querySelectorAll("[data-type]")) d.onclick = () => { const t = T.get(d.dataset.type); openSystem(t.system, t.id); };
  for (const d of el("info").querySelectorAll("[data-sys]")) d.onclick = () => openSystem(d.dataset.sys);
}

function assetsBlock(paths) {
  const groups = {Scenes: [], Prefabs: [], "ScriptableObject assets": []};
  for (const p of paths) (p.endsWith(".unity") ? groups.Scenes : p.endsWith(".prefab") ? groups.Prefabs : groups["ScriptableObject assets"]).push(p);
  return Object.entries(groups).filter(([, v]) => v.length).map(([k, v]) => `<h3>${k} (${v.length})</h3>` + list(v.slice(0, 60), p => `<div title="${esc(p)}"><span>${esc(p.split("/").pop())}</span><small>${esc(p.split("/").slice(1, -1).join("/"))}</small></div>`) + (v.length > 60 ? `<small>+ ${v.length - 60} more</small>` : "")).join("") || "";
}

function infoOverview() {
  const roles = {};
  for (const t of D.types) roles[t.role] = (roles[t.role] || 0) + 1;
  el("info").innerHTML = `<h2>Project overview</h2><div class="kv"><b>${D.systems.length}</b> systems · <b>${D.files.length}</b> files · <b>${D.types.length}</b> types · <b>${D.edges.length}</b> links</div>
  <h3>Types by role</h3>${list(Object.entries(roles).sort((a, b) => b[1] - a[1]), ([k, v]) => `<div><span><span class="tag" style="background:${ROLE_COLORS[k] || "#ccc"}">${k}</span></span><small>${v}</small></div>`)}
  <h3>Largest systems</h3>${list([...visibleSystems()].sort((a, b) => b.files - a.files).slice(0, 12), s => `<div data-sys="${esc(s.name)}"><span>${esc(s.name)}</span><small>${s.files} files</small></div>`)}
  <h3>How to read</h3><div class="kv">Each circle is a system (a code folder). A line means code in one system names types of the other. Click a system to see its links, double-click to open it and see its classes.</div>`;
  wire();
}

function selectSystem(name) {
  state.selected = {id: name, kind: "system"};
  const s = S.get(name);
  const assets = new Set();
  for (const f of filesBySys.get(name) || []) f.assets.forEach(a => assets.add(a));
  el("info").innerHTML = `<h2>${esc(name)}</h2><div class="kv"><b>${s.files}</b> files · <b>${s.types}</b> types · <b>${s.loc}</b> lines${s.assets ? ` · <b>${s.assets}</b> Unity assets` : ""}</div>
  <p><button data-open>Open system</button></p>
  <h3>Main types</h3>${list(s.top, id => `<div data-type="${esc(id)}"><span>${esc(T.get(id).name)}</span><small>${T.get(id).role}</small></div>`)}
  <h3>Depends on</h3>${list(s.depends.slice(0, 15), ([k, w]) => `<div data-sys="${esc(k)}"><span>${esc(k)}</span><small>${w}</small></div>`)}
  <h3>Used by</h3>${list(s.usedBy.slice(0, 15), ([k, w]) => `<div data-sys="${esc(k)}"><span>${esc(k)}</span><small>${w}</small></div>`)}
  ${assetsBlock([...assets].sort())}`;
  el("info").querySelector("[data-open]").onclick = () => openSystem(name);
  wire();
  draw();
}

function selectType(id) {
  state.selected = {id, kind: "type"};
  const t = T.get(id), f = F.get(t.file);
  const uses = (outE.get(id) || []).slice().sort((a, b) => b.weight - a.weight);
  const used = (inE.get(id) || []).slice().sort((a, b) => b.weight - a.weight);
  el("info").innerHTML = `<h2>${esc(t.name)}</h2>
  <div><span class="tag" style="background:${ROLE_COLORS[t.role] || "#ccc"}">${t.role}</span> <span class="kv">${t.kind}${t.ns ? " in <b>" + esc(t.ns) + "</b>" : ""}</span></div>
  ${pathBlock(t.file + ":" + t.line)}
  <div class="kv">System: <a style="color:var(--accent);cursor:pointer" data-sys="${esc(t.system)}">${esc(t.system)}</a> · ${f.loc} lines${t.bases.length ? " · based on <b>" + esc(t.bases.join(", ")) + "</b>" : ""}</div>
  <h3>Uses (${uses.length})</h3>${list(uses, e => `<div data-type="${esc(e.to)}"><span>${esc(T.get(e.to).name)}</span><small>${e.kind === "inherits" ? "inherits" : e.weight + "×"} · ${esc(T.get(e.to).system)}</small></div>`)}
  <h3>Used by (${used.length})</h3>${list(used, e => `<div data-type="${esc(e.from)}"><span>${esc(T.get(e.from).name)}</span><small>${e.kind === "inherits" ? "inherits" : e.weight + "×"} · ${esc(T.get(e.from).system)}</small></div>`)}
  ${assetsBlock(f.assets)}`;
  wire();
  draw();
}

function infoFile(f) {
  el("info").innerHTML = `<h2>${esc(f.path.split("/").pop())}</h2>${pathBlock(f.path)}<div class="kv">No types found in this file.</div>${assetsBlock(f.assets)}`;
  wire();
}

function openSystem(name, typeId) {
  if (isDev(name) && !state.dev) { state.dev = true; el("showdev").checked = true; }
  state.system = name;
  state.open.add(name);
  refresh();
  if (typeId) selectType(typeId); else selectSystem(name);
}

function refresh() { crumbs(); sidebar(); draw(); }

function search(q) {
  const box = el("results");
  q = q.trim().toLowerCase();
  if (q.length < 2) { box.style.display = "none"; return; }
  const hits = [];
  for (const s of D.systems) if (s.name.toLowerCase().includes(q)) hits.push({label: s.name, sub: `system · ${s.files} files`, go: () => openSystem(s.name)});
  for (const t of D.types) if (t.name.toLowerCase().includes(q)) hits.push({label: t.name, sub: `${t.role} · ${t.file}`, go: () => openSystem(t.system, t.id), score: t.name.toLowerCase() === q ? 0 : t.name.toLowerCase().startsWith(q) ? 1 : 2});
  for (const f of D.files) if (!f.types.length && f.path.toLowerCase().includes(q)) hits.push({label: f.path.split("/").pop(), sub: f.path, go: () => infoFile(f)});
  hits.sort((a, b) => (a.score ?? 0) - (b.score ?? 0));
  box.innerHTML = "";
  for (const h of hits.slice(0, 25)) {
    const d = document.createElement("div");
    d.innerHTML = `${esc(h.label)}<small>${esc(h.sub)}</small>`;
    d.onclick = () => { box.style.display = "none"; el("search").value = ""; h.go(); };
    box.appendChild(d);
  }
  box.style.display = hits.length ? "block" : "none";
}

(function interactions() {
  const svg = el("svg");
  let drag = null, moved = false;
  svg.addEventListener("mousedown", e => { drag = {x: e.clientX - view.x, y: e.clientY - view.y}; moved = false; svg.classList.add("drag"); });
  window.addEventListener("mousemove", e => { if (!drag) return; moved = true; view.x = e.clientX - drag.x; view.y = e.clientY - drag.y; applyView(); });
  window.addEventListener("mouseup", () => { drag = null; svg.classList.remove("drag"); });
  svg.addEventListener("wheel", e => {
    e.preventDefault();
    const r = svg.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top;
    const k = Math.min(4, Math.max(0.25, view.k * (e.deltaY < 0 ? 1.12 : 1 / 1.12)));
    view.x = mx - (mx - view.x) * k / view.k; view.y = my - (my - view.y) * k / view.k; view.k = k; applyView();
  }, {passive: false});
  el("search").addEventListener("input", e => search(e.target.value));
  el("showdev").addEventListener("change", e => { state.dev = e.target.checked; if (state.system && isDev(state.system) && !state.dev) state.system = null; state.selected = null; refresh(); infoOverview(); });
  svg.addEventListener("click", () => { if (!moved && state.selected) { state.selected = null; state.system ? selectSystem(state.system) : (infoOverview(), draw()); } });
  el("search").addEventListener("keydown", e => { if (e.key === "Enter") { const first = el("results").firstChild; if (first) first.click(); } if (e.key === "Escape") el("results").style.display = "none"; });
  window.addEventListener("resize", () => draw());
})();

refresh();
infoOverview();
}
