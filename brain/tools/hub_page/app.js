const byId = id => document.getElementById(id);
const safe = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const count = (n, one, many) => `${n} ${n === 1 ? one : many}`;
const upper = s => s ? s.charAt(0).toUpperCase() + s.slice(1) : "";
const isLive = !!START.key;
const kept = {get: k => { try { return localStorage.getItem(k); } catch { return null; } }, set: (k, v) => { try { localStorage.setItem(k, v); } catch { return; } }};
let data = START.state, crew = {agents: [], feed: [], on: true, ...START.agents}, tab = "home", stale = false, lost = false, aside = false;
const look = {layout: kept.get("brain-layout") === "list" ? "list" : "board", dropped: false, type: "all", priority: "all", who: "all", text: "", stage: "all", knowledge: "lessons", learned: "", settings: 0, wish: ""};
const waiting = new Map();

const ICONS = {home: "M2.5 7.5 8 2.8l5.5 4.7V13a.8.8 0 0 1-.8.8H3.3a.8.8 0 0 1-.8-.8zM6.3 13.5V9.6h3.4v3.9", board: "M2.5 2.8h3v10.4h-3zM6.6 2.8h3v6.6h-3zM10.6 2.8h3v8.6h-3z", agents: "M8 7.2a2.4 2.4 0 1 0 0-4.8 2.4 2.4 0 0 0 0 4.8M3 13.6c.3-2.6 2.3-4.2 5-4.2s4.700 1.600 5 4.200",
  code: "M5.400 4.600 2 8l3.400 3.400M10.600 4.600 14 8l-3.400 3.400M9 3 7 13", knowledge: "M3 3.200h4A1.500 1.500 0 0 1 8 4.700v8.600a1.800 1.800 0 0 0-1.500-.9H3zM13 3.200H9A1.500 1.500 0 0 0 8 4.700v8.600a1.800 1.800 0 0 1 1.500-.9H13z", settings: "M2.500 4.500h6M12 4.500h1.500M2.500 11.500h1.500M7.500 11.500h6M10.200 6.200a1.700 1.700 0 1 0 0-3.400 1.700 1.700 0 0 0 0 3.400M5.700 13.200a1.700 1.700 0 1 0 0-3.400 1.700 1.700 0 0 0 0 3.400",
  search: "M7 11.500a4.500 4.500 0 1 0 0-9 4.500 4.500 0 0 0 0 9M10.300 10.300l3.200 3.200", plus: "M8 3v10M3 8h10", close: "M4 4l8 8M12 4l-8 8", minus: "M3 8h10", whole: "M2.800 6V2.800H6M10 2.800h3.200V6M13.200 10v3.200H10M6 13.200H2.800V10", bell: "M4 10.800V7a4 4 0 0 1 8 0v3.800l1 1.200H3zM6.700 13.800h2.600",
  bug: "M8 5.200a2.800 2.800 0 0 1 2.800 2.800v2.200a2.800 2.800 0 0 1-5.600 0V8A2.800 2.800 0 0 1 8 5.200M6.300 5.400 5 3.300M9.700 5.400 11 3.300M5.200 8.800H2.500M10.800 8.800h2.700M5.600 11.400l-2 1.600M10.400 11.400l2 1.600", security: "M8 2.300 3.300 4v3.900c0 2.800 1.900 4.900 4.700 5.900 2.800-1 4.700-3.100 4.700-5.900V4z", feature: "M8 2.200l1.500 4.300L13.800 8 9.500 9.500 8 13.800 6.500 9.500 2.200 8l4.300-1.500z",
  design: "M3 13l.8-3.200 6.700-6.700a1.300 1.300 0 0 1 1.900 0l.5.5a1.300 1.300 0 0 1 0 1.900L6.200 12.200z", content: "M4 2.500h5.500L12.500 5.500v8H4zM6 8h4.500M6 10.500h4.500", polish: "M3 11.500 9.500 5l1.500 1.500L4.500 13zM11.500 2.500v2.400M13.700 3.700h-2.400M13 8.500v1.500", cleanup: "M3 4.500h10M6.300 4.500V3h3.400v1.500M4.500 4.500l.6 8.700h5.800l.6-8.700", architecture: "M6 2.500h4v3H6zM2.500 10.500h4v3h-4zM9.500 10.500h4v3h-4zM8 5.500V8M4.500 10.500V8h7v2.500",
  research: "M6.300 2.500h3.400M7 2.500v4L3.500 12a1 1 0 0 0 .9 1.500h7.200a1 1 0 0 0 .9-1.500L9 6.500v-4", check: "M3 8.500l3.200 3.200L13 4.800", copy: "M5.500 5.500h7.500V13H5.500zM10.500 5.500V3H3v7.500h2.500"};
const icon = name => `<svg class="i" viewBox="0 0 16 16" aria-hidden="true"><path d="${ICONS[name] || ICONS.check}"/></svg>`;

const PAGES = [["home", "Home"], ["backlog", "Board"], ["agents", "Agents"], null, ["code", "Code map"], ["knowledge", "Knowledge"], ["settings", "Settings"]];
const PAGE_ICON = {backlog: "board"};
const pageName = id => PAGES.find(p => p && p[0] === id)[1];

function theme(next) {
  const wanted = next || kept.get("brain-theme") || "dark";
  document.documentElement.dataset.theme = wanted;
  byId("theme").textContent = wanted === "dark" ? "Light colours" : "Dark colours";
  if (codeStarted && C.data) { lensBar(); drawCode(); sidePanel(); }
}
function otherTheme() { const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark"; kept.set("brain-theme", next); theme(next); }

async function call(path, body) {
  const answer = await fetch(path, {method: body ? "POST" : "GET", headers: {"X-Hub-Key": START.key, "Content-Type": "application/json"}, body: body ? JSON.stringify(body) : undefined});
  const value = await answer.json();
  if (!answer.ok) throw new Error(value.error || "That did not work");
  return value;
}
const fault = error => error instanceof TypeError ? "The page has no contact with the Brain. Start an agent, or run: python Brain/tools/brain.py hub" : error.message;

let hideToast;
function toast(text, {bad, undo} = {}) {
  const box = byId("toast");
  box.innerHTML = `<span>${safe(text)}</span>${undo ? "<button>Undo</button>" : ""}`;
  box.className = bad ? "on bad" : "on";
  if (undo) box.querySelector("button").onclick = () => { box.className = ""; undo(); };
  clearTimeout(hideToast); hideToast = setTimeout(() => { box.className = ""; }, text.includes("\n") ? 12000 : undo ? 8000 : bad ? 7000 : 3200);
}
async function act(path, body, done, undo) {
  try { const value = await call(path, body); data = value.state; paint(true); toast(done || value.said.text || value.said, {undo: undo && (() => undo(value))}); return value; }
  catch (error) { if (!drafts.size) paint(true); toast(fault(error), {bad: true}); return null; }
}

function ago(when) {
  const minutes = Math.max(0, Math.floor((Date.now() / 1000 - when) / 60));
  return minutes < 1 ? "just now" : minutes < 60 ? `${minutes} min ago` : minutes < 2880 ? `${Math.round(minutes / 60)} h ago` : `${Math.round(minutes / 1440)} days ago`;
}
function lasted(seconds) { const minutes = Math.max(0, Math.round(seconds / 60)); return minutes < 1 ? "under a minute" : minutes < 90 ? `${minutes} min` : minutes < 2880 ? `${Math.round(minutes / 60)} h` : `${Math.round(minutes / 1440)} days`; }
function clock(when) {
  const day = new Date(when * 1000), today = new Date();
  const time = `${String(day.getHours()).padStart(2, "0")}:${String(day.getMinutes()).padStart(2, "0")}`;
  return day.toDateString() === today.toDateString() ? time : day.toLocaleDateString("en-GB", {day: "numeric", month: "short"});
}

const STATES = {open: "Needs your yes", "waits for owner": "Needs your decision", approved: "Approved", "in progress": "In progress", "on hold": "On hold", done: "Finished", dropped: "Dropped"};
const NAMES = {type: "Category", priority: "Priority", state: "Stage"};
const spoken = (field, value) => field === "state" ? STATES[value] || value : upper(value);
const tint = (field, value) => field === "priority" && value === "high" ? "bad" : field === "state" ? {open: "warn", "waits for owner": "warn", "in progress": "go"}[value] || "" : "";
const waits = i => i.status === "open" || i.status === "waits for owner";
const items = () => data.backlog.items.map(i => waiting.has(i.id) ? {...i, ...waiting.get(i.id), moving: true} : i);
const itemOf = id => items().find(i => i.id === id);
const needsYes = () => items().filter(waits);
const agentOf = i => crew.agents.find(a => a.items.includes(i.id) && (!i.agent || a.name === i.agent)) || crew.agents.find(a => a.items.includes(i.id));
const kindOf = type => `<span class="kind ${safe(type)}">${icon(type)}${safe(upper(type))}</span>`;
const bars = p => `<span class="bars ${safe(p)}" role="img" title="${safe(upper(p))} priority" aria-label="${safe(upper(p))} priority"><u></u><u></u><u></u></span>`;
const card = (title, note, body, more = "") => `<section class="card ${more}"><header><h2>${title}</h2><small>${note || ""}</small></header>${body}</section>`;
const segments = (choices, now, name, title = "") => `<div class="seg" role="group" ${title && `aria-label="${title}"`}>${choices.map(([v, label, n]) => `<button data-${name}="${safe(v)}" aria-pressed="${String(v) === String(now)}">${safe(label)}${n === undefined ? "" : ` <i>${n}</i>`}</button>`).join("")}</div>`;
const pick = (i, field, value) => { const all = data.backlog.choices[field] || []; return `<select class="pick ${tint(field, value)}" data-item="${safe(i.id)}" data-field="${field}" title="${NAMES[field]}" aria-label="${NAMES[field]} of ${safe(i.id)}" ${isLive ? "" : "disabled"}>${[...new Set([value, ...all])].sort((a, b) => all.indexOf(a) - all.indexOf(b)).map(v => `<option value="${safe(v)}" ${v === value ? "selected" : ""}>${safe(spoken(field, v))}</option>`).join("")}</select>`; };
const opens = (kind, id, label) => `data-${kind}="${safe(id)}" tabindex="0" role="button" aria-label="${safe(label)}"`;

function asked({title, text, field, button, danger}) {
  const box = byId("ask");
  box.className = "";
  box.innerHTML = `<form method="dialog"><h2 id="ask-title">${safe(title)}</h2><p>${safe(text)}</p>${field ? `<input class="field" id="ask-text" maxlength="200" placeholder="${safe(field)}" aria-label="${safe(field)}">` : ""}<div class="end"><button class="btn" type="button" id="ask-no">Cancel</button><button class="btn ${danger ? "stop" : "main"}" value="yes">${safe(button)}</button></div></form>`;
  box.returnValue = "";
  return new Promise(answer => {
    byId("ask-no").onclick = () => box.close();
    box.onclose = () => answer(box.returnValue === "yes" ? {reason: byId("ask-text")?.value.trim()} : null);
    box.showModal();
  });
}

const blank = () => ({summary: "", type: "bug", priority: "medium", where: "", done_when: "", approved: true});
let draft = blank();
function newItem() {
  if (!isLive) return;
  const box = byId("ask"), options = field => data.backlog.choices[field].map(v => `<option value="${safe(v)}" ${v === draft[field] ? "selected" : ""}>${safe(spoken(field, v))}</option>`).join("");
  box.className = "wide";
  box.innerHTML = `<form><h2 id="ask-title">New item</h2><p>Every agent in this project sees it at once.</p>
  <label>What has to happen?<textarea class="field" name="summary" maxlength="4000" required autofocus placeholder="The save button does nothing when the form is empty">${safe(draft.summary)}</textarea></label>
  <div class="pair"><label>Category<select class="field" name="type">${options("type")}</select></label><label>Priority<select class="field" name="priority">${options("priority")}</select></label></div>
  <label>Where? <small>(may stay empty)</small><input class="field" name="where" maxlength="500" placeholder="A page, a part of the project or a file" value="${safe(draft.where)}"></label>
  <label>When is it finished? <small>(may stay empty, one point per line)</small><textarea class="field low" name="done_when" maxlength="2000" placeholder="An empty form shows a message">${safe(draft.done_when)}</textarea></label>
  <label class="check"><input type="checkbox" name="approved" ${draft.approved ? "checked" : ""}> Agents may start on it right away</label>
  <p class="wrong" role="alert" hidden></p><div class="end"><button class="btn" type="button" id="ask-no">Cancel</button><button class="btn main">Add</button></div></form>`;
  const form = box.querySelector("form"), send = form.querySelector(".main"), wrong = form.querySelector(".wrong");
  form.oninput = () => { draft = {...Object.fromEntries(new FormData(form)), approved: form.approved.checked}; };
  form.onkeydown = event => { if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) { event.preventDefault(); form.requestSubmit(); } };
  form.onsubmit = async event => {
    event.preventDefault();
    if (send.disabled) return;
    send.disabled = true; wrong.hidden = true;
    try {
      const value = await call("/api/add", draft);
      data = value.state; draft = blank(); Object.assign(look, {type: "all", priority: "all", who: "all", text: "", stage: "all"});
      box.close(); show("backlog"); toast(value.said);
    } catch (error) {
      wrong.textContent = error instanceof TypeError ? "The page has no contact with the Brain. Your text stays here: start an agent in this project and try again." : error.message;
      wrong.hidden = false; send.disabled = false;
    }
  };
  byId("ask-no").onclick = () => box.close();
  box.onclose = null;
  box.showModal();
}

let found = [], chosen = 0;
function everything() {
  const go = id => () => show(id);
  const actions = [...(isLive ? [["plus", "New item", "action", newItem]] : []), ...PAGES.filter(Boolean).map(([id, label]) => [PAGE_ICON[id] || id, label, "page", go(id)]), ["settings", "Switch between light and dark", "action", otherTheme]];
  return [...actions, ...crew.agents.map(a => ["agents", `${nameOf(a)}: ${doingText(a)}`, "agent", () => openAgent(a.id)]),
    ...items().map(i => [i.type, i.text, i.id, () => openItem(i.id)]), ...data.backlog.closed.map(c => ["check", c.summary, `${c.id} finished`, () => openItem(c.id)]), ...data.backlog.dropped.map(c => [c.type, c.summary, `${c.id} dropped`, () => openItem(c.id)]),
    ...data.settings.flatMap((g, n) => g.entries.map(e => ["settings", e.title, "setting", () => { look.settings = n; look.wish = ""; show("settings"); }])),
    ...["skills", "roles", "pipelines"].flatMap(kind => (data.knowledge[kind] || []).map(s => ["knowledge", s.name, kind.slice(0, -1), () => { look.knowledge = kind; look.learned = s.name; show("knowledge"); }])),
    ...["lessons", "decisions"].flatMap(kind => (data.knowledge[kind] || []).map(s => ["knowledge", s.what || s.subject, kind.slice(0, -1), () => { look.knowledge = kind; look.learned = s.what || s.subject; show("knowledge"); }]))];
}
function jump() {
  const box = byId("palette"), all = everything();
  box.innerHTML = `<input type="text" placeholder="Search items, agents, settings, skills" aria-label="Search or jump to" role="combobox" aria-expanded="true" aria-controls="palette-list" autocomplete="off"><ul id="palette-list" role="listbox"></ul>`;
  const input = box.querySelector("input"), list = box.querySelector("ul");
  const draw = () => {
    const words = input.value.toLowerCase().split(/\s+/).filter(Boolean);
    found = all.filter(([, label, note]) => words.every(w => `${label} ${note}`.toLowerCase().includes(w)));
    if (words.length) found.sort((a, b) => !a[1].toLowerCase().startsWith(words[0]) - !b[1].toLowerCase().startsWith(words[0]));
    found = found.slice(0, words.length ? 40 : 9);
    chosen = Math.min(chosen, Math.max(0, found.length - 1));
    list.innerHTML = found.map(([sign, label, note], n) => `<li id="hit-${n}" role="option" data-hit="${n}" aria-selected="${n === chosen}">${icon(sign)}<span>${safe(label)}</span><small>${safe(note)}</small></li>`).join("") || `<li class="void">Nothing found</li>`;
    input.setAttribute("aria-activedescendant", `hit-${chosen}`);
    list.querySelector("[aria-selected=true]")?.scrollIntoView({block: "nearest"});
  };
  const open = n => { const hit = found[n]; box.close(); hit?.[3](); };
  input.oninput = () => { chosen = 0; draw(); };
  input.onkeydown = event => {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") { event.preventDefault(); chosen = (chosen + (event.key === "ArrowDown" ? 1 : -1) + found.length) % (found.length || 1); draw(); }
    if (event.key === "Enter") { event.preventDefault(); open(chosen); }
  };
  list.onclick = event => { const hit = event.target.closest("[data-hit]"); if (hit) open(Number(hit.dataset.hit)); };
  box.onclick = event => { if (event.target === box) box.close(); };
  chosen = 0; draw(); box.showModal(); input.focus();
}
