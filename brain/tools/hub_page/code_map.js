const HUES = {dark: ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef"], light: ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2"]};
const LENSES = [["area", "Parts"], ["used", "Most used"], ["changed", "Changed lately"]];
const MARK_EACH = 6000, LINES_SHOWN = 140, CLOSE = 24, FAR = 0.92;
const codeView = {data: null, mark: "", lens: kept.get("brain-lens") || "area", tests: kept.get("brain-tests") === "yes", tree: null, tiles: [], folders: [], at: new Map(), view: {x: 0, y: 0, k: 1}, size: [0, 0], chosen: -1, part: null, hover: -1, detail: null, tab: "parts", way: null, from: null, hits: [], hit: 0, fresh: new Map(), moving: 0, asked: 0};
const C = codeView;
const fileName = path => path.slice(path.lastIndexOf("/") + 1);
const shortPath = path => path.split("/").slice(-2).join("/");
const folderName = path => path.includes("/") ? path.slice(0, path.lastIndexOf("/")) : "";
const thousands = n => n.toLocaleString("en-GB");
const clampTo = (v, low, high) => Math.max(low, Math.min(high, v));

function folderTree(files) {
  const top = {name: "", path: "", kids: new Map(), files: [], area: 0, loc: 0, count: 0};
  for (const f of files) {
    let place = top;
    for (const part of folderName(f.path).split("/").filter(Boolean)) {
      if (!place.kids.has(part)) place.kids.set(part, {name: part, path: place.path ? `${place.path}/${part}` : part, kids: new Map(), files: [], area: 0, loc: 0, count: 0});
      place = place.kids.get(part);
    }
    place.files.push(f);
  }
  const settle = node => {
    let kids = [...node.kids.values()].map(settle);
    if (kids.length === 1 && !node.files.length) return {...kids[0], name: node.name ? `${node.name}/${kids[0].name}` : kids[0].name};
    const size = [...kids, ...node.files].reduce((t, k) => [t[0] + k.area, t[1] + k.loc, t[2] + (k.count || 1)], [0, 0, 0]);
    return {...node, kids, area: size[0], loc: size[1], count: size[2]};
  };
  return settle(top);
}
function squarify(list, box, place) {
  const total = list.reduce((t, n) => t + n.area, 0);
  if (!total || box.w <= 0 || box.h <= 0) return;
  const scale = box.w * box.h / total, rest = [...list].sort((a, b) => b.area - a.area);
  let {x, y, w, h} = box, row = [], sum = 0;
  const worst = (sum, big, small, side) => Math.max(side * side * big / (sum * sum), sum * sum / (side * side * small));
  const lay = () => {
    const wide = w >= h, side = wide ? h : w, deep = sum / side;
    let at = wide ? y : x;
    for (const n of row) { const long = n.area * scale / deep; place(n, wide ? {x, y: at, w: deep, h: long} : {x: at, y, w: long, h: deep}); at += long; }
    if (wide) { x += deep; w -= deep; } else { y += deep; h -= deep; }
    row = []; sum = 0;
  };
  for (const n of rest) {
    const one = n.area * scale, side = Math.min(w, h);
    if (row.length && worst(sum + one, row[0].area * scale, one, side) > worst(sum, row[0].area * scale, row[row.length - 1].area * scale, side)) lay();
    row.push(n); sum += one;
  }
  if (row.length) lay();
}
function districts(tree) {
  let found = [tree];
  while (found.length < 7) {
    const next = [...found].filter(n => n.kids.length && n.count > 3).sort((a, b) => b.area - a.area)[0];
    if (!next) break;
    found = found.filter(n => n !== next).concat(next.kids, next.files.length ? [{...next, kids: [], own: true, area: next.files.reduce((t, f) => t + f.area, 0), loc: next.files.reduce((t, f) => t + f.loc, 0), count: next.files.length}] : []);
  }
  return found.sort((a, b) => b.area - a.area);
}
function layOut() {
  const files = C.data.files.map(([path, area, loc, used, test, times, last, parts, all], n) => ({n, path, area: Math.pow(Math.max(loc, 20), 0.72), loc, used, test, times, last, parts, all, system: C.data.areas[area]})).filter(f => C.tests || !f.test);
  const [w, h] = C.size, tree = folderTree(files.length ? files : []);
  C.tree = tree; C.tiles = []; C.folders = []; C.at = new Map();
  C.districts = districts(tree);
  const hue = new Map(C.districts.map((d, n) => [`${d.path}${d.own ? "/." : ""}`, n < HUES.dark.length ? n : -1]));
  const put = (node, box, depth, colour) => {
    const mine = hue.get(node.path) ?? colour, own = hue.get(`${node.path}/.`) ?? mine, head = depth === 0 ? 0 : box.h > 34 && box.w > 30 ? Math.min(15, box.h * 0.16) : 0, pad = depth === 0 ? 0 : Math.min(2.4, box.w * 0.03, box.h * 0.03);
    C.folders.push({...node, ...box, depth, head, hue: mine});
    squarify([...node.kids, ...node.files], {x: box.x + pad, y: box.y + head + (head ? 0 : pad), w: box.w - pad * 2, h: box.h - head - pad - (head ? 0 : pad)}, (kid, spot) => {
      if (kid.files) return put(kid, spot, depth + 1, mine);
      const tile = {...kid, ...spot, hue: own};
      C.at.set(kid.n, tile); C.tiles.push(tile);
    });
  };
  put(tree, {x: 0, y: 0, w, h}, 0, -1);
  C.most = Math.max(1, ...C.tiles.map(t => t.used)); C.often = Math.max(1, ...C.tiles.map(t => t.times));
}

let paints = {};
function colours() {
  const now = document.documentElement.dataset.theme;
  if (paints.now === now) return paints;
  const style = getComputedStyle(document.documentElement), pick = name => style.getPropertyValue(`--${name}`).trim();
  paints = {now, hues: HUES[now], ...Object.fromEntries(["bg", "panel", "sunk", "ink", "muted", "line", "accent", "warn"].map(n => [n, pick(n)]))};
  return paints;
}
function fillOf(t, p) {
  if (C.lens === "area") return [t.hue < 0 ? p.muted : p.hues[t.hue], p.now === "dark" ? 0.5 : 0.42];
  const share = C.lens === "used" ? Math.sqrt(t.used / C.most) : Math.sqrt(t.times / C.often);
  return [C.lens === "used" ? p.accent : p.hues[1], 0.07 + 0.88 * share];
}
function neighbours() {
  if (C.way) return null;
  if (C.chosen < 0) return null;
  const uses = new Set(), used = new Set();
  for (const [a, b] of C.data.links) { if (a === C.chosen) uses.add(b); if (b === C.chosen) used.add(a); }
  return {uses, used};
}
function requestDraw() { if (!C.moving) C.moving = requestAnimationFrame(() => { C.moving = 0; drawCode(); }); }
const fitted = (g, text, room) => {
  if (g.measureText(text).width <= room) return text;
  let cut = Math.max(1, Math.floor(text.length * room / g.measureText(text).width) - 1);
  while (cut > 1 && g.measureText(`${text.slice(0, cut)}…`).width > room) cut--;
  return cut < 3 ? "" : `${text.slice(0, cut)}…`;
};
function drawCode() {
  const canvas = byId("sky");
  if (!canvas || !C.tree) return;
  const g = canvas.getContext("2d"), p = colours(), [w, h] = C.size, {x, y, k} = C.view, dot = devicePixelRatio || 1, near = neighbours(), now = Date.now();
  const X = v => (v - x) * k, Y = v => (v - y) * k, seen = b => X(b.x + b.w) > 0 && X(b.x) < w && Y(b.y + b.h) > 0 && Y(b.y) < h;
  const onWay = C.way ? new Set(C.way.steps.map(s => C.numbers.get(s.file))) : null;
  g.setTransform(dot, 0, 0, dot, 0, 0); g.fillStyle = p.bg; g.fillRect(0, 0, w, h); g.textBaseline = "middle";
  for (const f of C.folders) {
    if (!f.depth || !seen(f) || f.w * k < 3) continue;
    g.fillStyle = f.depth % 2 ? p.panel : p.sunk; g.strokeStyle = p.line; g.lineWidth = 1;
    g.beginPath(); g.roundRect(X(f.x) + 0.5, Y(f.y) + 0.5, Math.max(1, f.w * k - 1), Math.max(1, f.h * k - 1), Math.min(6, f.w * k / 8)); g.fill(); g.stroke();
  }
  const names = [];
  for (const t of C.tiles) {
    if (!seen(t)) continue;
    const gap = Math.min(1, t.w * k * 0.06), bx = X(t.x) + gap, by = Y(t.y) + gap, bw = t.w * k - gap * 2, bh = t.h * k - gap * 2;
    if (bw < 0.5 || bh < 0.5) continue;
    const [fill, strong] = fillOf(t, p), lit = !near && !onWay || t.n === C.chosen || near?.uses.has(t.n) || near?.used.has(t.n) || onWay?.has(t.n);
    g.globalAlpha = lit ? strong : strong * 0.22; g.fillStyle = fill;
    g.beginPath(); if (bw > 8 && bh > 8) g.roundRect(bx, by, bw, bh, 3); else g.rect(bx, by, bw, bh); g.fill(); g.globalAlpha = 1;
    const age = now - (C.fresh.get(t.path) || 0);
    if (age < 6000) { g.strokeStyle = p.accent; g.lineWidth = 2; g.globalAlpha = 1 - age / 6000; g.stroke(); g.globalAlpha = 1; requestDraw(); }
    if (t.n === C.chosen || t.n === C.hover) { g.strokeStyle = p.ink; g.lineWidth = t.n === C.chosen ? 2.5 : 1.5; g.stroke(); }
    if (bw > 44 && bh > 15) names.push([t, bx, by, bw, bh, lit]);
  }
  if (near || C.way) drawLinks(g, p, near, X, Y);
  for (const [t, bx, by, bw, bh, lit] of names) {
    g.globalAlpha = lit ? 1 : 0.45; g.fillStyle = p.ink; g.font = `${bw > 120 && bh > 40 ? "600 13px" : "12px"} "Segoe UI",system-ui,sans-serif`;
    const many = bh > 58 && bw > 110 && t.parts.length > 0, title = fitted(g, fileName(t.path).replace(/\.\w+$/, ""), bw - 10);
    g.fillText(title, bx + 6, many ? by + 13 : by + Math.min(bh / 2, 14));
    if (many) {
      g.font = '12px "Segoe UI",system-ui,sans-serif'; g.fillStyle = p.now === "dark" ? p.ink : p.ink; g.globalAlpha = lit ? 0.78 : 0.3;
      t.parts.slice(0, Math.floor((bh - 26) / 16)).forEach(([name, , , users], n) => g.fillText(fitted(g, `${name}${users ? `  ${users}` : ""}`, bw - 14), bx + 8, by + 33 + n * 16));
    }
  }
  g.globalAlpha = 1;
  for (const f of C.folders) {
    const room = f.w * k, tall = f.h * k;
    if (!f.depth || !seen(f) || room < 50 || tall < 24) continue;
    const head = f.head * k, left = Math.max(X(f.x), 0), top = Math.max(Y(f.y), 0), wide = Math.min(X(f.x + f.w), w) - left;
    if (wide < 40 || head < 9 && room < 90) continue;
    g.font = `600 ${f.depth === 1 ? 13 : 12}px "Segoe UI",system-ui,sans-serif`;
    const text = fitted(g, f.name, wide - 18);
    if (!text || head < 12 && f.depth > 1) continue;
    const high = Math.max(17, Math.min(head, 24)), size = g.measureText(text).width;
    g.globalAlpha = 0.9; g.fillStyle = f.depth % 2 ? p.panel : p.sunk; g.beginPath(); g.roundRect(left + 2, top + 1.5, size + (f.hue >= 0 && C.lens === "area" ? 22 : 10), high - 2, 4); g.fill(); g.globalAlpha = 1;
    if (f.hue >= 0 && C.lens === "area") { g.fillStyle = p.hues[f.hue]; g.beginPath(); g.arc(left + 11, top + high / 2, 4, 0, 7); g.fill(); }
    g.fillStyle = p.ink; g.fillText(text, left + (f.hue >= 0 && C.lens === "area" ? 19 : 7), top + high / 2 + 0.5);
  }
  for (const [n, who] of busyTiles()) {
    const t = C.at.get(n);
    if (!t || !seen(t)) continue;
    const cx = X(t.x + t.w / 2), cy = Y(t.y + t.h / 2), beat = matchMedia("(prefers-reduced-motion: reduce)").matches ? 0.5 : (now % 1800) / 1800;
    g.strokeStyle = p.warn; g.lineWidth = 2; g.globalAlpha = 1 - beat; g.beginPath(); g.arc(cx, cy, 11 + beat * 12, 0, 7); g.stroke(); g.globalAlpha = 1;
    g.fillStyle = p.warn; g.beginPath(); g.arc(cx, cy, 11, 0, 7); g.fill(); g.fillStyle = p.bg; g.font = '700 12px "Segoe UI",system-ui,sans-serif'; g.textAlign = "center"; g.fillText(nameOf(who).charAt(0).toUpperCase(), cx, cy + 0.5); g.textAlign = "left";
  }
}
function drawLinks(g, p, near, X, Y) {
  const middle = n => { const t = C.at.get(n); return t && [X(t.x + t.w / 2), Y(t.y + t.h / 2)]; };
  const arc = (a, b, colour, strong) => {
    if (!a || !b) return;
    const dx = b[0] - a[0], dy = b[1] - a[1], bend = Math.min(70, Math.hypot(dx, dy) * 0.18), long = Math.hypot(dx, dy) || 1;
    const mx = (a[0] + b[0]) / 2 - dy / long * bend, my = (a[1] + b[1]) / 2 + dx / long * bend;
    g.strokeStyle = colour; g.lineWidth = strong ? 3 : 1.6; g.globalAlpha = strong ? 1 : 0.75; g.beginPath(); g.moveTo(...a); g.quadraticCurveTo(mx, my, ...b); g.stroke();
    const turn = Math.atan2(b[1] - my, b[0] - mx), s = strong ? 9 : 6;
    g.fillStyle = colour; g.beginPath(); g.moveTo(...b); g.lineTo(b[0] - s * Math.cos(turn - 0.45), b[1] - s * Math.sin(turn - 0.45)); g.lineTo(b[0] - s * Math.cos(turn + 0.45), b[1] - s * Math.sin(turn + 0.45)); g.fill(); g.globalAlpha = 1;
  };
  if (C.way) {
    const stops = C.way.steps.map(s => C.numbers.get(s.file)).filter((n, i, all) => n !== all[i - 1]).map(middle), back = C.way.kind.endsWith("by");
    stops.forEach((spot, i) => { if (i) arc(...(back ? [spot, stops[i - 1]] : [stops[i - 1], spot]), p.warn, true); });
    stops.forEach((spot, i) => { if (!spot) return; g.fillStyle = p.warn; g.beginPath(); g.arc(...spot, 10, 0, 7); g.fill(); g.fillStyle = p.bg; g.font = '700 12px "Segoe UI",system-ui,sans-serif'; g.textAlign = "center"; g.fillText(i + 1, spot[0], spot[1] + 0.5); g.textAlign = "left"; });
    return;
  }
  const own = middle(C.chosen);
  [...near.used].slice(0, LINES_SHOWN).forEach(n => arc(middle(n), own, p.warn));
  [...near.uses].slice(0, LINES_SHOWN).forEach(n => arc(own, middle(n), p.accent));
}
function busyTiles() {
  const found = new Map();
  for (const a of crew.agents) {
    if (!["working", "needs"].includes(a.state)) continue;
    const last = a.doing && ["edit", "read"].includes(a.doing[1]) ? C.numbers?.get(a.doing[2]) : undefined, n = last ?? a.files.map(f => C.numbers?.get(f)).find(v => v !== undefined);
    if (n !== undefined) found.set(n, a);
  }
  return found;
}

function flyTo(box, room = FAR) {
  const [w, h] = C.size, from = {...C.view}, k = clampTo(Math.min(w * room / box.w, h * room / box.h), 1, CLOSE);
  const to = held({k, x: box.x + box.w / 2 - w / k / 2, y: box.y + box.h / 2 - h / k / 2}), begin = performance.now(), long = matchMedia("(prefers-reduced-motion: reduce)").matches ? 1 : 340, turn = ++C.asked;
  const step = now => {
    if (turn !== C.asked) return;
    const t = clampTo((now - begin) / long, 0, 1), e = 1 - Math.pow(1 - t, 3), k = from.k * Math.pow(to.k / from.k, e), share = to.k === from.k ? e : (1 / from.k - 1 / k) / (1 / from.k - 1 / to.k);
    C.view = t === 1 ? to : {k, x: from.x + (to.x - from.x) * share, y: from.y + (to.y - from.y) * share};
    drawCode(); if (t < 1) requestAnimationFrame(step); else crumbs();
  };
  requestAnimationFrame(step);
}
const held = ({x, y, k}) => ({k, x: clampTo(x, 0, C.size[0] - C.size[0] / k), y: clampTo(y, 0, C.size[1] - C.size[1] / k)});
function zoomAt(px, py, factor) {
  const {x, y, k} = C.view, next = clampTo(k * factor, 1, CLOSE);
  C.asked++; C.view = held({k: next, x: x + px / k - px / next, y: y + py / k - py / next});
  requestDraw(); clearTimeout(C.later); C.later = setTimeout(crumbs, 120);
}
const spotOf = event => { const r = byId("sky").getBoundingClientRect(); return [event.clientX - r.left, event.clientY - r.top]; };
const worldOf = ([px, py]) => [C.view.x + px / C.view.k, C.view.y + py / C.view.k];
const within = (b, [x, y]) => x >= b.x && x < b.x + b.w && y >= b.y && y < b.y + b.h;
const tileAt = spot => { const at = worldOf(spot); return C.tiles.find(t => within(t, at)); };
const folderAt = spot => { const at = worldOf(spot); return C.folders.filter(f => within(f, at)); };
function crumbs() {
  const [w, h] = C.size, {x, y, k} = C.view, middle = [w / 2, h / 2], chain = k < 1.15 ? [] : folderAt(middle).filter(f => f.depth && f.w * k > w * 0.55 && f.h * k > h * 0.55);
  const spot = byId("crumbs");
  if (spot) spot.innerHTML = [`<button class="link" data-fly="">${safe(C.data.name)}</button>`, ...chain.map(f => `<button class="link" data-fly="${safe(f.path)}">${safe(f.name)}</button>`)].join("<span>/</span>");
}

async function chooseFile(n, {fly, part = null, tab: wanted} = {}) {
  if (n === undefined || n < 0) { C.chosen = -1; C.detail = null; C.part = null; C.way = null; drawCode(); return sidePanel(); }
  const path = C.data.files[n][0];
  if (!C.at.has(n)) { C.tests = true; kept.set("brain-tests", "yes"); byId("tests").checked = true; layOut(); }
  if (C.chosen !== n) C.detail = null;
  C.chosen = n; C.part = null; C.way = null; C.tab = wanted || "parts";
  const t = C.at.get(n);
  if (fly && t) { const up = C.folders.filter(f => f.depth && within(f, [t.x + t.w / 2, t.y + t.h / 2])).pop(); flyTo(up && up.w < C.size[0] * 0.8 ? up : {x: t.x - t.w, y: t.y - t.h, w: t.w * 3, h: t.h * 3}); } else drawCode();
  sidePanel();
  try {
    const found = await call(`/api/code/part?path=${encodeURIComponent(path)}`);
    if (C.chosen !== n) return;
    C.detail = found;
    if (part !== null) return choosePart(part);
    sidePanel();
  } catch (error) { toast(fault(error), {bad: true}); }
}
async function choosePart(n) {
  if (n < 0) { C.part = null; return sidePanel(); }
  const path = C.data.files[C.chosen][0];
  try { C.part = {n, ...await call(`/api/code/part?path=${encodeURIComponent(path)}&n=${n}`)}; sidePanel(); } catch (error) { toast(fault(error), {bad: true}); }
}
const KIND_SIGNS = {class: "C", struct: "S", interface: "I", enum: "E", record: "R", constant: "=", type: "T", trait: "T", script: "·"};
const sign = kind => `<i class="sort" title="${safe(kind)}">${KIND_SIGNS[kind] || "ƒ"}</i>`;
const jumpTo = (file, n, label, note, kind, sure = true) => `<button class="hop" data-file="${safe(file)}" data-part="${n}">${kind ? sign(kind) : ""}<span><b>${safe(label)}</b><small>${safe(note)}${sure ? "" : ' <em title="Found by name only">likely</em>'}</small></span></button>`;
const group = (title, n, body, empty) => `<section><h3>${title}${n === null ? "" : ` <i>${n}</i>`}</h3>${body || `<p class="meta">${empty}</p>`}</section>`;
const partAt = (file, line) => `line:${line}`;
function sidePanel() {
  const box = byId("about");
  if (!box) return;
  const d = C.detail, files = C.data.files, top = `<header><div class="grow">`;
  if (C.way) {
    const word = {calls: "calls", "called by": "is called by", uses: "uses", "used by": "is used by", linked: "is linked to"}[C.way.kind];
    box.innerHTML = `${top}<h2>From ${safe(C.way.steps[0]?.title || C.way.one)} to ${safe(C.way.steps.at(-1)?.title || C.way.two)}</h2><p class="meta">${C.way.steps.length ? count(C.way.steps.length - 1, "step", "steps") : "The map sees no way. A link through configuration, events or an engine is outside it."}</p></div><button class="btn bare" data-nofile aria-label="Close">${icon("close")}</button></header><ol class="way">${C.way.steps.map((s, i) => `<li>${jumpTo(s.file, partAt(s.file, s.line), s.title, `${shortPath(s.file)}:${s.line}`)}${i < C.way.steps.length - 1 ? `<small>${word}</small>` : ""}</li>`).join("")}</ol>`;
    return;
  }
  if (C.chosen < 0) {
    const sorted = key => C.tiles.filter(t => t[key]).sort((a, b) => b[key] - a[key]).slice(0, 6), p = colours();
    const row = (t, note) => jumpTo(t.path, -1, fileName(t.path), note);
    box.innerHTML = `${top}<h2>${safe(C.data.name)}</h2><p class="meta">${thousands(files.length)} files, ${thousands(files.reduce((t, f) => t + f[2], 0))} lines, ${thousands(C.data.definitions)} parts, ${thousands(C.data.links.length)} links</p></div></header>
    ${group("Parts of the project", null, `<div class="areas">${C.districts.slice(0, 9).map((a, n) => `<button data-fly="${safe(a.path)}"><i style="background:${n < p.hues.length ? p.hues[n] : p.muted}"></i><span>${safe(a.path.split("/").slice(-2).join("/") || "Top folder")}${a.own ? " (own files)" : ""}</span><small>${count(a.count, "file", "files")}</small></button>`).join("")}</div>`)}
    ${group("Called from most places", null, C.data.most.map(([title, n, line, users]) => jumpTo(files[n][0], partAt("", line), title, `from ${count(users, "place", "places")}`)).join(""), "No calls found.")}
    ${group("Changed most in 90 days", null, sorted("times").map(t => row(t, count(t.times, "commit", "commits"))).join(""), "No commits in the last 90 days.")}
    ${group("Largest files", null, sorted("loc").map(t => row(t, `${thousands(t.loc)} lines`)).join(""))}`;
    return;
  }
  const [path, , loc, used, , times, last] = files[C.chosen], busy = [...busyTiles()].find(([n]) => n === C.chosen)?.[1];
  const tools = name => `<div class="tools"><button class="btn small" data-copycode="${safe(name)}">${icon("copy")}Copy for an agent</button><button class="btn small" data-wayfrom aria-pressed="${!!C.from}">Find the way to…</button>${isLive ? `<button class="btn small" data-itemhere="${safe(path)}">${icon("plus")}Item</button>` : ""}</div>`;
  const head = `${top}<h2>${safe(C.part ? C.part.title : fileName(path))}</h2><button class="link path" data-copypath="${safe(C.part ? `${path}:${C.part.line}` : path)}" title="Copy the path">${safe(C.part ? `${path}:${C.part.line}` : path)}</button></div><button class="btn bare" data-nofile aria-label="Close">${icon("close")}</button></header>`;
  if (C.part) {
    const q = C.part, line = (list, note) => list.map(c => jumpTo(c.file, partAt(c.file, c.start), c.title, `${shortPath(c.file)}:${c.line}${note}`, "", c.sure)).join("");
    box.innerHTML = `${head}<button class="link" data-wholefile>All parts of ${safe(fileName(path))}</button>${tools(`${q.title} (${path}:${q.line}-${q.end})`)}
    ${group("Called by", q.called.length, line(q.called, ""), "The map sees no caller. An engine, an event or a name in a text can still use it.")}${group("Calls", q.calls.length, line(q.calls, ""), "It calls nothing that is made in this project.")}
    <section><h3>Code <i>${q.end - q.line + 1} lines</i></h3><pre tabindex="0" style="counter-reset:at ${q.line - 1}">${q.code.split("\n").map(l => `<span>${safe(l) || " "}</span>`).join("")}</pre>${q.cut ? `<p class="meta">and ${q.cut} more lines</p>` : ""}</section>`;
    return;
  }
  const lists = d ? {parts: [d.parts.length, d.parts.map(s => `<div class="${s.nested ? "in" : ""}">${jumpTo(path, s.n, s.name, `${s.line}-${s.end}${s.users ? `, called from ${count(s.users, "place", "places")}` : ""}`, s.kind)}</div>`).join(""), "No named parts."],
    used: [d.used.length, d.used.map(u => jumpTo(u.file, -1, fileName(u.file), u.words.join(", "))).join(""), "No other file names it."], uses: [d.uses.length, d.uses.map(u => jumpTo(u.file, -1, fileName(u.file), u.words.join(", "))).join(""), "It needs no other file of this project."]} : null;
  box.innerHTML = `${head}<p class="meta">${thousands(loc)} lines${times ? `, ${count(times, "commit", "commits")} in 90 days, last ${ago(last)}` : ""}</p>${busy ? `<button class="box line" data-agent="${safe(busy.id)}">${face(busy, "tiny")}<span class="grow">${safe(nameOf(busy))} works here</span></button>` : ""}${tools(path)}
  ${lists ? `${segments([["parts", "Parts", lists.parts[0]], ["used", "Used by", lists.used[0]], ["uses", "Uses", lists.uses[0]]], C.tab, "codetab", "What to show")}<div class="hops">${lists[C.tab][1] || `<p class="meta">${lists[C.tab][2]}</p>`}</div>${d.assets.length ? group("In assets", d.assets.length, d.assets.map(a => `<p class="meta">${safe(a)}</p>`).join("")) : ""}` : `<p class="meta">${SPIN}Reading the file</p>`}`;
}
async function hopTo(file, part) {
  const n = C.numbers.get(file);
  if (n === undefined) return;
  let number = Number(part);
  if (part.startsWith("line:")) {
    try { const d = n === C.chosen && C.detail || await call(`/api/code/part?path=${encodeURIComponent(file)}`), line = Number(part.slice(5)); number = d.parts.find(s => s.line === line)?.n ?? -1; } catch { number = -1; }
  }
  if (C.from) { const from = C.from; C.from = null; const d = C.data.files[n][0]; return findWay(from, number >= 0 ? `${d}:${part.startsWith("line:") ? part.slice(5) : C.detail?.parts.find(s => s.n === number)?.line || 1}` : d); }
  const t = C.at.get(n), {x, y, k} = C.view, out = !t || (t.x - x) * k < 0 || (t.y - y) * k < 0 || (t.x + t.w - x) * k > C.size[0] || (t.y + t.h - y) * k > C.size[1] || t.w * k < 16;
  return n === C.chosen && number >= 0 ? choosePart(number) : chooseFile(n, {fly: out, part: number >= 0 ? number : null});
}
async function findWay(one, two) {
  byId("choosing").hidden = false; byId("choosing").innerHTML = `${SPIN}Looking for the way`;
  try { C.way = {one, two, ...await call(`/api/code/way?a=${encodeURIComponent(one)}&b=${encodeURIComponent(two)}`)}; C.view = {x: 0, y: 0, k: 1}; crumbs(); drawCode(); sidePanel(); } catch (error) { toast(fault(error), {bad: true}); }
  hintOf();
}
function hintOf() {
  const box = byId("seek");
  if (!box) return;
  box.placeholder = C.from ? "To where? Search, or click a tile" : "Find a part, or ask: where is the score saved?";
  byId("choosing").textContent = "Choose where the way must go";
  byId("choosing").hidden = !C.from;
}

let seekLater = 0, seekTurn = 0;
function seek() {
  const box = byId("seek"), list = byId("finds"), text = box.value.trim(), turn = ++seekTurn;
  clearTimeout(seekLater);
  if (text.length < 2) { C.hits = []; list.hidden = true; return box.setAttribute("aria-expanded", "false"); }
  seekLater = setTimeout(async () => {
    const slow = setTimeout(() => { if (turn === seekTurn) { C.hits = []; list.hidden = false; list.innerHTML = `<li class="void">${SPIN}Searching</li>`; } }, 250);
    try { const found = await call(`/api/code/find?q=${encodeURIComponent(text)}`); if (turn !== seekTurn) return; C.hits = found.hits; C.hit = 0; drawFinds(); } catch (error) { if (turn === seekTurn) list.hidden = true; toast(fault(error), {bad: true}); } finally { clearTimeout(slow); }
  }, 180);
}
function drawFinds() {
  const list = byId("finds");
  list.hidden = false; byId("seek").setAttribute("aria-expanded", "true"); byId("seek").setAttribute("aria-activedescendant", `find-${C.hit}`);
  list.innerHTML = C.hits.map((h, n) => `<li id="find-${n}" role="option" data-find="${n}" aria-selected="${n === C.hit}">${sign(h.kind)}<span><b>${safe(h.title)}</b><small>${safe(h.file)}:${h.line}</small></span>${h.users ? `<small>${h.users}</small>` : ""}</li>`).join("") || `<li class="void">Nothing found. Names inside texts and configuration are outside the map.</li>`;
  list.querySelector("[aria-selected=true]")?.scrollIntoView({block: "nearest"});
}
function takeFind(n) {
  const hit = C.hits[n];
  if (!hit) return;
  byId("finds").hidden = true; byId("seek").value = ""; byId("seek").blur();
  if (C.from) { const from = C.from; C.from = null; return findWay(from, `${hit.file}:${hit.line}`); }
  chooseFile(C.numbers.get(hit.file), {fly: true, part: hit.n >= 0 ? hit.n : null});
}

const SPIN = `<i class="spin" aria-hidden="true"></i>`;
function loadingCode() {
  byId("code").innerHTML = `<div class="loading" role="status">${SPIN}<p class="lead">The code map is loading</p><p class="meta">The first time in a large project takes longest.</p></div>`;
}
function handleSky() {
  const sky = byId("sky"), tip = byId("tip"), points = new Map();
  let begin = null, moved = false, apart = 0;
  sky.addEventListener("wheel", event => { event.preventDefault(); zoomAt(...spotOf(event), Math.exp(-event.deltaY * (event.deltaMode ? 0.05 : 0.0016))); }, {passive: false});
  sky.addEventListener("pointerdown", event => { sky.setPointerCapture(event.pointerId); points.set(event.pointerId, spotOf(event)); begin = {spot: spotOf(event), view: {...C.view}}; if (points.size === 1) moved = false; C.asked++; });
  sky.addEventListener("pointermove", event => {
    const spot = spotOf(event);
    if (points.has(event.pointerId)) {
      points.set(event.pointerId, spot); tip.hidden = true;
      if (points.size === 2) { const [a, b] = [...points.values()], far = Math.hypot(a[0] - b[0], a[1] - b[1]); if (apart) zoomAt((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, far / apart); apart = far; moved = true; return; }
      if (!moved && Math.hypot(spot[0] - begin.spot[0], spot[1] - begin.spot[1]) < 5) return;
      moved = true; sky.classList.add("grab"); C.view = held({...C.view, x: begin.view.x - (spot[0] - begin.spot[0]) / C.view.k, y: begin.view.y - (spot[1] - begin.spot[1]) / C.view.k});
      return requestDraw();
    }
    const t = tileAt(spot);
    if ((t?.n ?? -1) !== C.hover) { C.hover = t?.n ?? -1; requestDraw(); }
    tip.hidden = !t;
    if (t) { tip.innerHTML = `<b>${safe(fileName(t.path))}</b><small>${safe(folderName(t.path))}</small><span>${thousands(t.loc)} lines, used by ${count(t.used, "file", "files")}${t.times ? `, ${count(t.times, "commit", "commits")} in 90 days` : ""}</span>`; tip.style.left = `${clampTo(spot[0] + 14, 0, C.size[0] - tip.offsetWidth - 6)}px`; tip.style.top = `${spot[1] + 18 + tip.offsetHeight > C.size[1] ? spot[1] - tip.offsetHeight - 10 : spot[1] + 18}px`; }
  });
  const lift = event => {
    points.delete(event.pointerId); apart = 0; sky.classList.remove("grab");
    if (points.size) { begin = {spot: [...points.values()][0], view: {...C.view}}; return; }
    if (moved || event.type !== "pointerup") return crumbs();
    const t = tileAt(spotOf(event));
    if (C.from && t) return hopTo(t.path, "-1");
    if (t) return chooseFile(t.n === C.chosen && !C.way ? -1 : t.n);
    const f = folderAt(spotOf(event)).pop();
    if (f?.depth) flyTo(f);
  };
  sky.addEventListener("pointerup", lift); sky.addEventListener("pointercancel", lift);
  sky.addEventListener("pointerleave", () => { tip.hidden = true; if (C.hover >= 0) { C.hover = -1; requestDraw(); } });
  sky.addEventListener("dblclick", event => { const t = tileAt(spotOf(event)); if (t) { chooseFile(t.n); flyTo({x: t.x - t.w * 0.4, y: t.y - t.h * 0.4, w: t.w * 1.8, h: t.h * 1.8}); } });
  sky.addEventListener("keydown", event => {
    const {k} = C.view, step = 60 / k, move = {ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step]}[event.key], [w, h] = C.size;
    if (move) C.view = held({...C.view, x: C.view.x + move[0], y: C.view.y + move[1]});
    else if (event.key === "+" || event.key === "=") zoomAt(w / 2, h / 2, 1.4); else if (event.key === "-") zoomAt(w / 2, h / 2, 1 / 1.4); else if (event.key === "0") flyTo({x: 0, y: 0, w, h}, 1); else if (event.key === "Escape") { C.from = null; hintOf(); chooseFile(-1); } else return;
    event.preventDefault(); requestDraw();
  });
  const box = byId("seek");
  box.addEventListener("input", seek);
  box.addEventListener("keydown", event => {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") { event.preventDefault(); C.hit = (C.hit + (event.key === "ArrowDown" ? 1 : -1) + C.hits.length) % (C.hits.length || 1); drawFinds(); }
    if (event.key === "Enter") { event.preventDefault(); takeFind(C.hit); }
    if (event.key === "Escape") { box.value = ""; byId("finds").hidden = true; C.from = null; hintOf(); }
  });
  box.addEventListener("blur", () => setTimeout(() => { byId("finds").hidden = true; }, 180));
  byId("finds").addEventListener("mousedown", event => { event.preventDefault(); const hit = event.target.closest("[data-find]"); if (hit) takeFind(Number(hit.dataset.find)); });
  byId("tests").onchange = event => { C.tests = event.target.checked; kept.set("brain-tests", C.tests ? "yes" : "no"); layOut(); if (C.chosen >= 0 && !C.at.has(C.chosen)) chooseFile(-1); else sidePanel(); drawCode(); };
  new ResizeObserver(measure).observe(byId("stage"));
}
function measure() {
  const stage = byId("stage"), w = stage.clientWidth, h = stage.clientHeight, sky = byId("sky"), dot = devicePixelRatio || 1;
  if (!w || !h || w === C.size[0] && h === C.size[1]) return;
  const was = C.size; C.size = [w, h]; sky.width = w * dot; sky.height = h * dot; sky.style.width = `${w}px`; sky.style.height = `${h}px`;
  C.view = was[0] ? held({k: C.view.k, x: C.view.x * w / was[0], y: C.view.y * h / was[1]}) : {x: 0, y: 0, k: 1};
  layOut(); drawCode(); crumbs(); if (!was[0]) sidePanel();
}
function clickCode(d, b) {
  if (d.lens) { C.lens = d.lens; kept.set("brain-lens", d.lens); lensBar(); drawCode(); return true; }
  if ("fly" in d) { const f = C.folders.find(v => v.path === d.fly); flyTo(d.fly && f ? f : {x: 0, y: 0, w: C.size[0], h: C.size[1]}, d.fly ? FAR : 1); return true; }
  if (d.file) { hopTo(d.file, d.part); return true; }
  if (d.codetab) { C.tab = d.codetab; sidePanel(); return true; }
  if ("nofile" in d) { chooseFile(-1); return true; }
  if ("wholefile" in d) { C.part = null; sidePanel(); return true; }
  if (d.zoom) { zoomAt(C.size[0] / 2, C.size[1] / 2, Number(d.zoom)); return true; }
  if ("wayfrom" in d) { const path = C.data.files[C.chosen][0]; C.from = C.from ? null : C.part ? `${path}:${C.part.line}` : path; hintOf(); sidePanel(); if (C.from) byId("seek").focus(); return true; }
  if (d.copypath || d.copycode) { navigator.clipboard.writeText(d.copypath || `Look at ${d.copycode}. What uses it: python Brain/tools/brain.py map ${C.part ? C.part.title.split(".").pop() : d.copycode}`).then(() => toast(d.copypath ? "Path copied" : "Copied. Paste it in the chat of any agent."), () => toast("The browser did not allow copying", {bad: true})); return true; }
  if (d.itemhere) { draft = {...blank(), where: C.part ? `${d.itemhere}:${C.part.line}` : d.itemhere}; newItem(); return true; }
  return false;
}
function lensBar() {
  const p = colours(), ramp = C.lens === "used" ? p.accent : p.hues[1];
  byId("lens").innerHTML = segments(LENSES, C.lens, "lens", "Colour by");
  byId("key").innerHTML = C.chosen < 0 && C.lens !== "area" ? `<span>${C.lens === "used" ? "Used by few files" : "Few commits"}</span><i style="background:linear-gradient(90deg,transparent,${ramp})"></i><span>${C.lens === "used" ? "by many" : "many, in 90 days"}</span>` : "";
}
function takeCode(fresh) {
  const before = C.data && new Map(C.data.files.map(f => [f[0], f])), chosen = C.chosen >= 0 ? C.data.files[C.chosen][0] : null, now = Date.now();
  C.data = fresh.map; C.mark = fresh.mark; C.numbers = new Map(fresh.map.files.map((f, n) => [f[0], n]));
  if (!before) return;
  const changed = fresh.map.files.filter(f => { const old = before.get(f[0]); return !old || old[2] !== f[2] || old[8] !== f[8] || JSON.stringify(old[7]) !== JSON.stringify(f[7]); });
  changed.forEach(f => C.fresh.set(f[0], now));
  C.chosen = chosen ? C.numbers.get(chosen) ?? -1 : -1;
  layOut(); drawCode(); crumbs();
  if (changed.length) byId("news").textContent = `${count(changed.length, "file", "files")} renewed at ${clock(now / 1000)}`;
  if (C.chosen < 0) { C.detail = null; C.part = null; sidePanel(); } else if (changed.some(f => f[0] === chosen) && !C.way) chooseFile(C.chosen, {part: C.part?.n ?? null, tab: C.tab});
}
async function watchCode() {
  if (tab === "code" && !document.hidden && C.data && !lost && !aside) {
    try { const now = await call("/api/code/mark"); if (now.mark !== C.mark) { byId("news").innerHTML = `${SPIN}Renewing the map`; try { takeCode(await call("/api/code")); } finally { byId("news").querySelector(".spin") && (byId("news").textContent = ""); } } } catch { return void setTimeout(watchCode, MARK_EACH * 3); }
  }
  setTimeout(watchCode, MARK_EACH);
}
function beatCode() { if (tab === "code" && !document.hidden && C.data && busyTiles().size && !matchMedia("(prefers-reduced-motion: reduce)").matches) drawCode(); setTimeout(beatCode, 70); }
function startCode(fresh) {
  byId("code").innerHTML = `<div class="codebar"><div id="seekbox"><input class="field" id="seek" type="search" role="combobox" aria-expanded="false" aria-controls="finds" aria-label="Find a part of the code, or ask a question" autocomplete="off"><ul id="finds" role="listbox" hidden></ul></div><div id="lens"></div><label class="check"><input type="checkbox" id="tests" ${C.tests ? "checked" : ""}> Tests and editor tools</label><span id="news" role="status"></span></div>
  <div class="codemap"><section id="stage"><canvas id="sky" tabindex="0" role="application" aria-label="Map of the code. Arrow keys move, plus and minus zoom, 0 shows everything. The search finds each part by name."></canvas><nav id="crumbs" aria-label="Place on the map"></nav><div id="choosing" hidden>Choose where the way must go</div><div id="tip" hidden></div><div id="key"></div><div id="zoom"><button class="btn" data-zoom="1.5" aria-label="Closer">${icon("plus")}</button><button class="btn" data-zoom="0.667" aria-label="Further">${icon("minus")}</button><button class="btn" data-fly="" aria-label="Show everything">${icon("whole")}</button></div></section><aside id="about" aria-label="About the chosen part"></aside></div>`;
  C.size = [0, 0]; takeCode(fresh); lensBar(); hintOf(); handleSky(); measure(); sidePanel(); setTimeout(watchCode, MARK_EACH); beatCode();
}
