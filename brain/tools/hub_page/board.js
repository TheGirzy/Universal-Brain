const LANES = [["open", "Needs your yes", waits, "Agents put proposals here. Drag one to Approved to say yes."], ["approved", "Approved", i => i.status === "approved", "Agents take the top item first."], ["on hold", "On hold", i => i.status === "on hold", "Agents leave these alone."], ["in progress", "In progress", i => i.status === "in progress", "Work that an agent or you took."]];
const FINISHED_SHOWN = 40, LISTED = 200;
const RANKS = ["high", "medium", "low"];
const rank = i => { const at = RANKS.indexOf(i.priority); return at < 0 ? RANKS.length : at; };
const inOrder = list => [...list].sort((a, b) => rank(a) - rank(b));
const laneOf = i => LANES.find(([, , fits]) => fits(i))?.[0] || "open";
const whoOf = i => i.status === "in progress" ? i.agent : i.to !== "anyone" ? i.to : "";
let drag = null, carried = null, adding = null, quick = "", blockClick = false;

const words = () => look.text.toLowerCase().split(/\s+/).filter(Boolean);
const fitsText = (i, list) => list.every(w => [i.id, i.summary, i.where, i.type, i.agent, i.to, i.reason].join(" ").toLowerCase().includes(w));
function passes(except) {
  const list = words();
  return i => (except === "type" || look.type === "all" || i.type === look.type) && (except === "priority" || look.priority === "all" || i.priority === look.priority || !i.priority) && (look.who === "all" || whoOf(i) === look.who) && fitsText(i, list);
}
const filtered = () => look.type !== "all" || look.priority !== "all" || look.who !== "all" || look.text;

function ticket(i) {
  const agent = i.status === "in progress" ? agentOf(i) : null, mine = i.agent === "owner";
  const note = i.after.filter(id => data.backlog.items.some(x => x.id === id)).length ? `Waits for ${i.after.filter(id => data.backlog.items.some(x => x.id === id)).join(", ")}` : i.reason && i.reason !== "by the owner" ? i.reason : i.status === "waits for owner" ? "Needs your decision" : i.where === "not said" ? "" : i.where;
  const now = agent ? `<div class="line now ${agent.state === "needs" ? "warn" : ""}">${face(agent, "tiny")}<span class="grow">${safe(doingText(agent))}</span><span>${safe(ago(agent.seen))}</span></div>`
    : i.status === "in progress" ? `<div class="line now">${mine ? you("tiny") : face({name: i.agent, company: ""}, "tiny")}<span class="grow">${mine ? "You do this" : safe(nameOf({name: i.agent}))}</span><span>since ${safe(i.since.slice(5))}</span></div>` : "";
  return `<article class="ticket ${i.moving ? "wait" : ""} ${isLive ? "" : "still"}" data-open="${safe(i.id)}" data-lane="${laneOf(i)}" data-rank="${safe(i.priority)}" tabindex="0" role="button" aria-roledescription="Movable item" aria-label="${safe(`${i.id}, ${i.text}, ${i.type}, ${i.priority} priority. Enter opens it${isLive ? ", space picks it up" : ""}.`)}"><div class="line">${kindOf(i.type)}<span class="grow"></span><span class="id">${safe(i.id)}</span></div><p>${safe(i.text)}</p><div class="line">${bars(i.priority)}<span class="grow" title="${safe(note)}">${safe(note)}</span>${i.to !== "anyone" && !now ? `<span class="tag">For ${safe(i.to)}</span>` : ""}</div>${now}</article>`;
}
const finishedTicket = c => `<article class="ticket still" data-open="${safe(c.id)}" tabindex="0" role="button" aria-label="${safe(`${c.id}, ${c.summary}`)}"><div class="line">${kindOf(c.type)}<span class="grow"></span><span class="id">${safe(c.id)}</span></div><p>${safe(closedText(c))}</p><div class="line"><span class="grow" title="${safe(c.result === "dropped" ? c.reason : "")}">${safe(c.result === "dropped" ? c.reason : c.date)}</span>${["done", "dropped"].includes(c.result) ? "" : `<span class="tag">${safe(upper(c.result))}</span>`}</div></article>`;

function filters() {
  const open = items(), type = passes("type"), all = look.layout === "list" && isEnd(look.stage) ? endOf(look.stage).filter(c => type(plainClosed(c))) : inStage(open.filter(type));
  const types = (data.backlog.choices.type || []).filter(t => t === look.type || all.some(i => i.type === t));
  const people = [...new Set(open.map(whoOf).filter(Boolean))].sort();
  return `<div class="seg" role="group" aria-label="Layout"><button data-layout="board" aria-pressed="${look.layout === "board"}">Board</button><button data-layout="list" aria-pressed="${look.layout === "list"}">List</button></div>
  <div style="display:contents">  <select class="pick" data-filter="priority" aria-label="Priority">${[["all", "Any priority"], ...RANKS.map(r => [r, `${upper(r)} only`])].map(([v, l]) => `<option value="${v}" ${v === look.priority ? "selected" : ""}>${l}</option>`).join("")}</select>
  ${people.length ? `<select class="pick" data-filter="who" aria-label="Who">${[["all", "Anyone"], ...people.map(p => [p, nameOf({name: p})])].map(([v, l]) => `<option value="${safe(v)}" ${v === look.who ? "selected" : ""}>${safe(l)}</option>`).join("")}</select>` : ""}${filtered() ? `<button class="link" data-clear>Clear filters</button>` : ""}${look.layout === "board" ? `<button class="btn small" data-dropped aria-pressed="${look.dropped}" title="Ideas that you said no to. Agents can look them up">${look.dropped ? "Hide" : "Show"} dropped <i>${data.backlog.dropped.length}</i></button>` : ""}</div>
  <div class="chips" role="group" aria-label="Category">${[["all", "All", all.length], ...types.map(t => [t, upper(t), all.filter(i => i.type === t).length])].map(([v, label, n]) => `<button class="chip" data-category="${safe(v)}" aria-pressed="${v === look.type}">${safe(label)} <i>${n}</i></button>`).join("")}</div>`;
}
const isEnd = stage => stage === "closed" || stage === "dropped";
const endOf = stage => stage === "dropped" ? data.backlog.dropped : data.backlog.closed;
const endedItem = id => [...data.backlog.closed, ...data.backlog.dropped].find(c => c.id === id);
const closedText = c => c.summary.split(" Checked: ")[0];
const plainClosed = c => ({id: c.id, summary: c.summary, where: c.where, type: c.type, agent: "", to: "", reason: c.reason, status: "closed"});
const inStage = list => look.layout === "list" && look.stage !== "all" && !isEnd(look.stage) ? list.filter(LANES.find(([id]) => id === look.stage)[2]) : list;

function backlog() {
  if (drag || carried) return;
  const page = byId("backlog");
  if (!byId("find")) {
    page.innerHTML = `<div class="filters"><input class="field" id="find" type="search" placeholder="Filter items" aria-label="Filter items"><div id="filter" style="display:contents"></div></div><div id="place" style="display:contents"></div>`;
    byId("find").oninput = event => { look.text = event.target.value; backlog(); };
  }
  if (byId("find").value !== look.text) byId("find").value = look.text;
  const spot = document.activeElement, back = spot && page.contains(spot) && spot.id !== "find" ? spot.dataset.open ? `.ticket[data-open="${spot.dataset.open}"],tr[data-open="${spot.dataset.open}"]` : Object.entries(spot.dataset).slice(0, 2).map(([k, v]) => `[data-${k}="${CSS.escape(v)}"]`).join("") : "";
  const scrolls = [...page.querySelectorAll(".lane>div")].map(l => l.scrollTop), side = byId("lanes")?.scrollLeft || 0;
  byId("filter").innerHTML = filters();
  if (!document.activeElement?.closest(".quick")) byId("place").innerHTML = look.layout === "board" ? lanes() : listing();
  page.querySelectorAll(".lane>div").forEach((l, n) => { l.scrollTop = scrolls[n] || 0; });
  if (byId("lanes")) byId("lanes").scrollLeft = side;
  if (back) page.querySelector(back)?.focus({preventScroll: true});
}

function lanes() {
  const open = inOrder(items().filter(passes())), fits = passes(), closed = data.backlog.closed.filter(c => fits(plainClosed(c))), gone = data.backlog.dropped.filter(c => fits(plainClosed(c)));
  const lane = (id, title, n, body, empty, end = "") => `<section class="lane" data-stage="${id}" aria-label="${title}, ${n}"><header><h2>${title}</h2><i>${n}</i>${end}</header><div>${body || (adding === id ? "" : `<p class="none">${filtered() ? "Nothing fits the filters." : empty}</p>`)}</div></section>`;
  return `<div id="lanes">${LANES.map(([id, title, fit, empty]) => {
    const list = open.filter(fit), plus = isLive && (id === "open" || id === "approved") ? `<button class="btn bare" data-quick="${id}" aria-label="Add to ${title}">${icon("plus")}</button>` : "";
    const all = id === "open" && list.length > 1 && isLive ? `<button class="btn bare" data-all title="Approve ${filtered() ? "these" : "all"}" aria-label="Approve ${filtered() ? "these" : "all"}">${icon("check")}</button>` : "";
    return lane(id, title, list.length, (adding === id ? quickForm() : "") + list.map(ticket).join(""), empty, all + plus);
  }).join("")}${lane("closed", "Finished", filtered() ? closed.length : data.backlog.closed_total, closed.slice(0, FINISHED_SHOWN).map(finishedTicket).join("") + (closed.length > FINISHED_SHOWN ? `<button class="link" data-list="closed">See more in the list</button>` : ""), "Finished work appears here.")}${look.dropped ? lane("dropped", "Dropped", gone.length, gone.slice(0, FINISHED_SHOWN).map(finishedTicket).join("") + (gone.length > FINISHED_SHOWN ? `<button class="link" data-list="dropped">See more in the list</button>` : ""), "Drag an idea here that you do not want, or not now. Agents leave it alone and can look it up.") : ""}</div>`;
}
const quickForm = () => `<form class="quick"><textarea class="field" maxlength="4000" placeholder="What has to happen? Enter adds it" aria-label="What has to happen?">${safe(quick)}</textarea><div><button class="btn main small">Add</button><button class="btn small" type="button" data-noquick>Cancel</button><button class="btn bare small" type="button" data-full>More fields</button></div></form>`;
async function addQuick(form) {
  const text = form.querySelector("textarea").value.trim(), lane = adding;
  if (!text || form.dataset.busy) return;
  form.dataset.busy = "1"; form.querySelector("textarea").disabled = true;
  const type = look.type === "all" ? "feature" : look.type, priority = look.priority === "all" ? "medium" : look.priority;
  const made = await act("/api/add", {summary: text, type, priority, where: "", done_when: "", approved: lane === "approved"});
  quick = made ? "" : text;
  if (document.activeElement?.closest(".quick")) document.activeElement.blur();
  backlog();
  byId("backlog").querySelector(".quick textarea")?.focus();
}

function listing() {
  const open = items().filter(passes()), fits = passes(), closed = data.backlog.closed.filter(c => fits(plainClosed(c))), gone = data.backlog.dropped.filter(c => fits(plainClosed(c))), ends = look.stage === "dropped" ? gone : closed;
  const stages = [["all", "Open", open.length], ...LANES.map(([id, title, fit]) => [id, title, open.filter(fit).length]), ["closed", "Finished", closed.length], ["dropped", "Dropped", gone.length]];
  const list = isEnd(look.stage) ? ends.slice(0, LISTED) : inOrder(inStage(open));
  const row = isEnd(look.stage) ? c => `<tr data-open="${safe(c.id)}"><td class="id">${safe(c.id)}</td><td class="what">${safe(closedText(c))}</td><td>${kindOf(c.type)}</td><td class="id">${safe(c.date)}</td><td>${c.result === "dropped" ? safe(c.reason) : `<span class="tag">${safe(upper(c.result))}</span>`}</td></tr>`
    : i => `<tr data-open="${safe(i.id)}" class="${i.moving ? "wait" : ""}"><td class="id">${safe(i.id)}</td><td class="what">${safe(i.text)}${i.after.length ? `<div class="meta">After ${safe(i.after.join(", "))}</div>` : ""}</td><td>${pick(i, "type", i.type)}</td><td>${pick(i, "priority", i.priority)}</td><td>${pick(i, "state", i.status)}</td><td class="id">${safe(nameOf({name: whoOf(i) || "Anyone"}))}</td></tr>`;
  const heads = isEnd(look.stage) ? ["", "Item", "Category", look.stage === "dropped" ? "Dropped" : "Closed", look.stage === "dropped" ? "Why" : "Result"] : ["", "Item", "Category", "Priority", "Stage", "Who"];
  return `<div id="listing"><div style="margin-bottom:12px">${segments(stages, look.stage, "status", "Stage")}</div>${list.length ? `<table class="items"><thead><tr>${heads.map(h => `<th scope="col">${h || '<span class="unseen">Number</span>'}</th>`).join("")}</tr></thead><tbody>${list.map(row).join("")}</tbody></table>${isEnd(look.stage) && ends.length > LISTED ? `<p class="meta">The newest ${LISTED} of ${ends.length}. Filter to find older ones.</p>` : ""}` : `<p class="none">${filtered() ? "Nothing fits the filters." : "Nothing here yet."}</p>`}</div>`;
}

const dropping = (item, lose) => ({title: `Drop ${item.id}?`, text: `${item.text.slice(0, 160).replace(/[.\s]*$/, ".")} It goes to the hidden list Dropped. Agents leave it alone, and can look it up with your reason. ${lose}`, field: "Why not, or why not now? (may stay empty)", button: "Drop it"});
const taking = i => i.status === "in progress" && i.agent && i.agent !== "owner" ? i.agent : "";
async function moveItem(id, lane, near = {}, {silent} = {}) {
  const item = itemOf(id), from = item && laneOf(item);
  if (!item || from === lane && !near.above && !near.below) return;
  const body = {id, ...near}, busy = lane === from ? "" : taking(item);
  const lose = busy ? `${busy} works on this now and loses its claim. Tell that agent to stop too.` : "";
  if (lane !== from) {
    body.state = lane === "closed" ? "done" : lane;
    const question = lane === "dropped" ? dropping(item, lose) : lane === "closed" ? {title: `Close ${id} as finished?`, text: `${item.text.slice(0, 160)}. ${lose}`, button: "Close it"} : lane === "in progress" && !busy ? {title: `Work on ${id} yourself?`, text: "It is then yours, and agents leave it alone.", button: "I do it"} : busy ? {title: `Take ${id} from ${busy}?`, text: lose, button: "Take it"} : null;
    const said = question && !silent ? await asked(question) : {};
    if (!said) return backlog();
    if (said.reason) body.reason = said.reason;
    if (busy) body.take_over = true;
  }
  const undo = busy || isEnd(lane) || lane === from || silent ? null : () => moveItem(id, from, {}, {silent: true}).then(() => item.reason && from === "on hold" ? act("/api/item", {id, state: "on hold", reason: item.reason}, "Undone") : null);
  await send(id, body, {status: isEnd(lane) ? item.status : body.state || item.status, agent: body.state === "in progress" ? "owner" : lane === from ? item.agent : ""}, near, lane === from ? `${id} moved` : `${id}: ${STATES[body.state].toLowerCase()}`, undo);
}
async function send(id, body, patch, near, done, undo) {
  const before = data.backlog.items;
  waiting.set(id, patch);
  const other = near?.above || near?.below;
  if (other) {
    const list = before.filter(i => i.id !== id), at = list.findIndex(i => i.id === other);
    list.splice(at + (near.below ? 1 : 0), 0, before.find(i => i.id === id));
    data.backlog.items = list;
  }
  backlog();
  try { const value = await call("/api/item", body); waiting.delete(id); data = value.state; paint(true); toast(done, {undo}); return true; }
  catch (error) { waiting.delete(id); data.backlog.items = before; paint(true); toast(fault(error), {bad: true}); return false; }
}

async function change(choice) {
  const {item: id, field} = choice.dataset, value = choice.value, item = itemOf(id), byKey = choice.matches(":focus-visible");
  const busy = field === "state" ? taking(item) : "", body = {id, [field]: value};
  const lose = busy ? `${busy} works on this now and loses its claim. Tell that agent to stop too.` : "";
  const question = field !== "state" ? null
    : value === "on hold" ? {title: `Put ${id} on hold?`, text: lose || "Agents leave it alone until you approve it again.", field: "Why? (may stay empty)", button: "Put on hold"}
    : value === "dropped" ? dropping(item, lose)
    : value === "done" ? {title: `Close ${id} as finished?`, text: `${item.text.slice(0, 160)}. It moves to the finished items. ${lose}`, button: "Close it"}
    : value === "in progress" ? {title: `Work on ${id} yourself?`, text: lose || "It is then yours, and agents leave it alone.", button: "I do it"}
    : busy ? {title: `Take ${id} from ${busy}?`, text: lose, button: "Take it"} : null;
  if (question) {
    const said = await asked(question);
    if (!said) { paint(true); return drawItem(true); }
    if (said.reason) body.reason = said.reason;
  }
  if (busy) body.take_over = true;
  choice.disabled = true;
  await act("/api/item", body, `${id}: ${spoken(field, value).toLowerCase()}`);
  drawItem(true);
  if (byKey) document.querySelector(`[data-item="${id}"][data-field="${field}"]`)?.focus();
}

function nearest(list, at, priority) {
  for (let n = at - 1; n >= 0; n--) if (list[n].dataset.rank === priority) return {below: list[n].dataset.open};
  for (let n = at; n < list.length; n++) if (list[n].dataset.rank === priority) return {above: list[n].dataset.open};
  return {};
}
const cardsIn = (lane, id) => [...lane.querySelectorAll(".ticket")].filter(t => t.dataset.open !== id && !t.classList.contains("ghost"));
function slotAt(lane, at, id) {
  document.querySelectorAll(".lane.over").forEach(l => l.classList.toggle("over", l === lane));
  const slot = document.querySelector(".slot") || Object.assign(document.createElement("div"), {className: "slot"});
  if (!lane) return slot.remove();
  lane.classList.add("over");
  const next = cardsIn(lane, id)[at], body = lane.querySelector(":scope>div");
  if (isEnd(lane.dataset.stage)) body.prepend(slot);
  else if (next) next.before(slot); else body.append(slot);
}
function land(id, lane, at) {
  const item = itemOf(id), list = cardsIn(lane, id), stage = lane.dataset.stage;
  const near = isEnd(stage) ? {} : nearest(list, at, item.priority), own = [...lane.querySelectorAll(".ticket")].findIndex(t => t.dataset.open === id);
  const wanted = list[at - 1] && RANKS.indexOf(list[at - 1].dataset.rank) > rank(item) || list[at] && RANKS.indexOf(list[at].dataset.rank) < rank(item);
  if (laneOf(item) === stage && own === at) return backlog();
  moveItem(id, stage, near).then(() => { if (wanted && laneOf(item) === stage) toast("The order counts within one priority. Change the priority to move it further."); });
}

function startDrag(event) {
  const card = event.target.closest(".ticket[data-lane]");
  if (!card || !isLive || event.button || event.target.closest("button,select,textarea") || carried) return;
  const begin = {x: event.clientX, y: event.clientY}, box = card.getBoundingClientRect(), touch = event.pointerType === "touch", id = card.dataset.open;
  if (itemOf(id)?.moving) return;
  let timer = touch ? setTimeout(() => lift(), 280) : 0, edge = 0, last = begin;
  const lift = () => {
    const ghost = card.cloneNode(true);
    ghost.classList.add("ghost"); ghost.style.width = `${box.width}px`;
    document.body.append(ghost); card.classList.add("lifted"); document.body.classList.add("dragging"); getSelection()?.removeAllRanges();
    drag = {id, ghost, lane: null, at: 0};
    follow(last);
    edge = setInterval(scrollEdges, 16);
  };
  const follow = spot => {
    drag.ghost.style.left = `${spot.x - (begin.x - box.left)}px`; drag.ghost.style.top = `${spot.y - (begin.y - box.top)}px`;
    const lane = [...document.querySelectorAll(".lane")].find(l => { const r = l.getBoundingClientRect(); return spot.x >= r.left - 6 && spot.x < r.right + 6 && spot.y > r.top - 60 && spot.y < r.bottom + 60; });
    drag.lane = lane || null;
    if (lane) { const list = cardsIn(lane, id), at = list.findIndex(t => { const r = t.getBoundingClientRect(); return spot.y < r.top + r.height / 2; }); drag.at = at < 0 ? list.length : at; }
    slotAt(drag.lane, drag.at, id);
  };
  const scrollEdges = () => {
    const board = byId("lanes"), r = board.getBoundingClientRect(), pace = (v, low, high) => v < low + 50 ? -10 : v > high - 50 ? 10 : 0;
    const before = board.scrollLeft; board.scrollLeft += pace(last.x, r.left, r.right);
    const body = drag.lane?.querySelector(":scope>div");
    if (body) { const b = body.getBoundingClientRect(); body.scrollTop += pace(last.y, b.top, b.bottom); }
    if (board.scrollLeft !== before) follow(last);
  };
  const move = e => {
    last = {x: e.clientX, y: e.clientY};
    const far = Math.hypot(last.x - begin.x, last.y - begin.y);
    if (!drag && touch && far > 9) return end();
    if (!drag && !touch && far > 5) lift();
    if (drag) follow(last);
  };
  const hold = e => { if (drag) e.preventDefault(); };
  const key = e => { if (e.key === "Escape" && drag) { e.stopPropagation(); end(true); } };
  const end = cancel => {
    clearTimeout(timer); clearInterval(edge);
    removeEventListener("pointermove", move); removeEventListener("pointerup", drop); removeEventListener("pointercancel", quit); removeEventListener("touchmove", hold); removeEventListener("keydown", key, true);
    if (!drag) return;
    const {ghost, lane, at} = drag;
    ghost.remove(); card.classList.remove("lifted"); document.body.classList.remove("dragging"); document.querySelectorAll(".lane.over").forEach(l => l.classList.remove("over")); document.querySelector(".slot")?.remove();
    drag = null; blockClick = true; setTimeout(() => { blockClick = false; }, 60);
    if (cancel === true || !lane) backlog(); else land(id, lane, at);
  };
  const drop = () => end(), quit = () => end(true);
  addEventListener("pointermove", move); addEventListener("pointerup", drop); addEventListener("pointercancel", quit); addEventListener("touchmove", hold, {passive: false}); addEventListener("keydown", key, true);
}
document.addEventListener("pointerdown", startDrag);

function announce(text) { byId("spoken").textContent = text; }
function carry(event, card) {
  const all = [...document.querySelectorAll(".lane")], id = carried?.id || card.dataset.open;
  if (!carried) {
    if (itemOf(id)?.moving) return;
    const lane = all.findIndex(l => l.contains(card));
    carried = {id, lane, at: [...all[lane].querySelectorAll(".ticket")].indexOf(card), card};
    card.classList.add("held"); slotAt(all[lane], carried.at, id);
    return announce(`${id} is picked up. Arrow keys move it, space drops it, escape puts it back.`);
  }
  if (event.key === " " || event.key === "Enter" || event.key === "Escape") {
    const {lane, at} = carried;
    carried.card.classList.remove("held"); document.querySelector(".slot")?.remove(); document.querySelectorAll(".lane.over").forEach(l => l.classList.remove("over"));
    carried = null;
    if (event.key === "Escape") { announce(`${id} is back`); backlog(); } else { announce(`${id} is dropped in ${all[lane].querySelector("h2").textContent}`); land(id, all[lane], at); }
    return;
  }
  const step = {ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1]}[event.key];
  if (!step) return;
  carried.lane = Math.max(0, Math.min(all.length - 1, carried.lane + step[0]));
  carried.at = step[0] ? 0 : Math.max(0, Math.min(cardsIn(all[carried.lane], id).length, carried.at + step[1]));
  slotAt(all[carried.lane], carried.at, id);
  all[carried.lane].scrollIntoView({block: "nearest", inline: "nearest"}); document.querySelector(".slot")?.scrollIntoView({block: "nearest"});
  announce(`${all[carried.lane].querySelector("h2").textContent}, place ${carried.at + 1}`);
}

let opened = null, edits = null, cameFrom = null, drawnItem = "", holding = false, heights = {};
function fitTexts() {
  byId("drawer").querySelectorAll("textarea").forEach(t => {
    t.style.height = "auto";
    t.style.height = `${heights[t.name] || t.scrollHeight + 2}px`;
  });
}
byId("drawer").addEventListener("pointerdown", event => {
  const t = event.target.closest("textarea"), before = t?.offsetHeight;
  holding = true;
  addEventListener("pointerup", () => { holding = false; if (t && t.offsetHeight !== before) heights[t.name] = t.offsetHeight; }, {once: true});
  addEventListener("pointercancel", () => { holding = false; }, {once: true});
});
function openDrawer(what) { if (byId("drawer").hidden) cameFrom = document.activeElement?.dataset; opened = what; edits = null; heights = {}; drawnItem = ""; byId("drawer").hidden = false; }
async function closeDrawer(force) {
  if (edits && !force && !await asked({title: "Leave without saving?", text: "Your changes of this item are not saved yet.", button: "Leave"})) return false;
  byId("drawer").hidden = true; opened = null; edits = null;
  const back = cameFrom && Object.entries(cameFrom)[0];
  if (back) document.querySelector(`#content [data-${back[0]}="${CSS.escape(back[1])}"]`)?.focus({preventScroll: true});
  return true;
}
async function openItem(id) {
  if (edits && opened?.id !== id && !await closeDrawer()) return;
  openDrawer({kind: "item", id, events: []}); drawItem(true); byId("drawer").querySelector("[data-closedrawer]").focus({preventScroll: true});
  if (!isLive) return;
  try { const value = await call(`/api/history/${id}`); if (opened?.id === id) { opened.events = value.events; drawItem(); } } catch { return; }
}
const ITEM_STEPS = {add: "added it", delete: "deleted it", approve: "approved it", change: "changed it", assign: "assigned it to", start: "started", files: "claimed", stop: "gave it back. Left to do:", done: "closed it:"};
const historyOf = events => events.length ? `<section><h3>History</h3><ul class="steps">${events.map(e => `<li><time>${clock(e.t)}</time><span><b>${safe(nameOf({name: e.who}))}</b> ${ITEM_STEPS[e.k] || safe(e.k)} ${e.k === "add" ? "" : safe(e.x)}</span></li>`).join("")}</ul></section>` : "";
function drawItem(force) {
  if (opened?.kind !== "item") return;
  const box = byId("drawer"), i = itemOf(opened.id), c = endedItem(opened.id);
  if (!force && (holding || edits || box.contains(document.activeElement) && /INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName))) return;
  const scroll = box.querySelector(".body")?.scrollTop || 0, spot = box.contains(document.activeElement) ? Object.entries(document.activeElement.dataset)[0] : null;
  let html = "";
  const head = (id, end) => `<header><div class="grow"><span class="id" id="drawer-title">${safe(id)}</span></div>${end}<button class="btn bare" data-closedrawer aria-label="Close">${icon("close")}</button></header>`;
  if (!i && !c) { edits = null; drawnItem = ""; box.innerHTML = `${head(opened.id, "")}<div class="body"><p>This item is no longer on the backlog.</p></div>`; return; }
  if (!i) {
    edits = null;
    const [text, checked] = c.summary.split(" Checked: ");
    html = `${head(c.id, `<span class="tag">${safe(upper(c.result))}</span>`)}<div class="body"><section><p style="font-size:15px">${safe(text)}</p></section><div class="box"><div class="line">${kindOf(c.type)}<span class="id">${c.result === "dropped" ? "Dropped" : "Closed"} ${safe(c.date)}</span></div>${c.where ? `<div><b>Where:</b> ${safe(c.where)}</div>` : ""}${c.done_when.length ? `<div><b>Finished when:</b> ${safe(c.done_when.join("; "))}</div>` : ""}${c.why ? `<div><b>Why dropped:</b> ${safe(c.why)}</div>` : ""}${checked ? `<div><b>Checked:</b> ${safe(checked)}</div>` : ""}${c.reason ? `<div class="meta">${safe(c.reason)}</div>` : ""}</div>${historyOf(opened.events)}</div>${isLive ? `<footer><button class="btn" data-again="${safe(c.id)}">${c.result === "dropped" ? "Bring back" : "Open again as a new item"}</button><span class="grow"></span>${removeButton("item", c.id, c.id)}</footer>` : ""}`;
  } else {
    const agent = agentOf(i), e = edits || {}, off = isLive ? "" : "disabled", value = name => e[name] ?? {summary: i.text, where: i.where === "not said" ? "" : i.where, done_when: i.done_when.join("\n"), to: i.to}[name];
    const people = [...new Set(["anyone", i.to, ...crew.agents.filter(a => !a.away).map(a => a.name)])], after = i.after.map(id => `<button class="link" data-open="${safe(id)}">${safe(id)}</button>`).join(", ");
    html = `${head(i.id, `${i.moving ? '<span class="tag">Saving</span>' : ""}`)}<div class="body">
    ${agent ? `<div class="box"><div class="line">${face(agent)}<div class="grow"><b>${safe(nameOf(agent))}</b> ${pill(agent)}<div>${safe(doingText(agent))}</div></div></div><button class="link" data-agent="${safe(agent.id)}">See what this agent does</button></div>` : i.status === "in progress" ? `<div class="box">${i.agent === "owner" ? "You do this" : safe(i.agent)} since ${safe(i.since)}</div>` : ""}
    <label>What has to happen?<textarea class="field big" name="summary" maxlength="4000" ${off}>${safe(value("summary"))}</textarea></label>
    <div class="pair"><label>Stage${pick(i, "state", i.status)}</label><label>Priority${pick(i, "priority", i.priority)}</label><label>Category${pick(i, "type", i.type)}</label><label>For<select class="pick" name="to" ${off}>${people.map(p => `<option value="${safe(p)}" ${p === value("to") ? "selected" : ""}>${safe(upper(p))}</option>`).join("")}</select></label></div>
    ${i.reason && i.reason !== "by the owner" ? `<section><h3>On hold because</h3><p>${safe(i.reason)}</p></section>` : ""}
    <label>Where<textarea class="field" name="where" rows="1" maxlength="500" placeholder="A page, a part of the project or a file" ${off}>${safe(value("where"))}</textarea></label>
    <label>When is it finished? One point per line<textarea class="field" name="done_when" maxlength="2000" placeholder="An agent must check each point before it may close the item" ${off}>${safe(value("done_when"))}</textarea></label>
    ${after ? `<section><h3>Waits for</h3><p>${after}</p></section>` : ""}
    ${i.stops.length ? `<section><h3>Left by an earlier agent</h3>${i.stops.map(s => `<p class="meta">${safe(s)}</p>`).join("")}</section>` : ""}
    ${historyOf(opened.events)}<p class="meta">Added ${safe(i.added)} by ${safe(i.by === "owner" ? "you" : i.by)}</p></div>
    ${isLive ? `<footer>${edits ? `<button class="btn main" data-saveitem>Save</button><button class="btn" data-undoitem>Undo</button>` : `${waits(i) ? `<button class="btn main" data-approve="${safe(i.id)}">Approve</button>` : ""}<button class="btn" data-copyitem="${safe(i.id)}">${icon("copy")}Copy for an agent</button><span class="grow"></span>${removeButton("item", i.id, i.id)}`}</footer>` : ""}`;
  }
  if (html === drawnItem) return;
  box.innerHTML = drawnItem = html;
  fitTexts();
  box.querySelector(".body").scrollTop = scroll;
  if (spot) box.querySelector(`[data-${spot[0]}="${CSS.escape(spot[1])}"]`)?.focus({preventScroll: true});
}
byId("drawer").addEventListener("input", event => {
  const name = event.target.name, i = opened?.kind === "item" && itemOf(opened.id);
  if (!name || !i) return;
  const first = !edits;
  if (event.target.tagName === "TEXTAREA" && event.target.scrollHeight > event.target.clientHeight) { event.target.style.height = `${event.target.scrollHeight + 2}px`; heights[name] = event.target.offsetHeight; }
  edits = {...edits, [name]: event.target.value};
  drawnItem = "";
  if (first) byId("drawer").querySelector("footer").innerHTML = `<button class="btn main" data-saveitem>Save</button><button class="btn" data-undoitem>Undo</button>`;
});
byId("drawer").addEventListener("keydown", event => { if (event.key === "Enter" && edits && (event.ctrlKey || event.metaKey || event.target.tagName === "INPUT")) { event.preventDefault(); saveItem(); } });
async function saveItem() {
  const id = opened.id, sent = edits, agent = taking(itemOf(id) || {});
  if ("summary" in sent && !sent.summary.trim()) return toast("Say what has to happen", {bad: true});
  byId("drawer").querySelectorAll("footer button").forEach(b => { b.disabled = true; });
  const made = await act("/api/item", {id, ...sent}, agent ? `Saved. ${agent} works on it already: tell that agent what changed` : "Saved");
  if (made && opened?.id === id && edits === sent) edits = null;
  drawItem(true);
}
const removeButton = (kind, name, label) => isLive ? `<button class="btn bare danger" data-remove="${safe(name)}" data-kind="${kind}" title="Delete" aria-label="Delete ${safe(label)}">${icon("cleanup")}</button>` : "";
const FOR_GOOD = "It is gone for good: the text is not kept, and agents cannot find it. Choose the stage Dropped instead when they may look it up later.";
const PUT_BACK = "You can put it back from Knowledge, Deleted, for 30 days.";
async function removeThing(kind, name) {
  const item = kind === "item" && itemOf(name), busy = item ? taking(item) : "", shown = kind === "item" ? item?.text || closedText(endedItem(name) || {summary: ""}) : kind in SHELF_OF ? data.knowledge[SHELF_OF[kind]].find(k => (k.key || k.name) === name) : null;
  const title = kind === "item" ? name : shown?.what || shown?.subject || name, more = kind === "item" ? `${shown.length > 200 ? `${shown.slice(0, 200)}…` : shown.replace(/[.\s]*$/, ".")} ` : kind === "model" ? "When it works here again, it counts as new and gets a check. " : "";
  if (!await asked({title: `Delete ${title.slice(0, 90)}?`, text: `${more}${busy ? `${busy} works on this now and loses its claim. Tell that agent to stop too. ` : ""}${kind === "item" ? FOR_GOOD : PUT_BACK}`, button: kind === "item" ? "Delete for good" : "Delete", danger: true})) return;
  const made = await act("/api/delete", {kind, name, take_over: !!busy}, "", value => act("/api/restore", {id: value.said.undo}));
  if (made && kind === "item" && opened?.id === name) { edits = null; closeDrawer(true); }
}
const SHELF_OF = {lesson: "lessons", decision: "decisions", skill: "skills", role: "roles", pipeline: "pipelines", model: "models"};
function copyItem(id) {
  const i = itemOf(id), text = [`Work on ${i.id} of the backlog: ${i.text}`, i.where !== "not said" && `Where: ${i.where}`, i.done_when.length && `Done when: ${i.done_when.join("; ")}`, `Claim it first: python Brain/tools/brain.py start ${i.id} --agent <you>${i.status === "approved" ? "" : " --approved"}`].filter(Boolean).join("\n");
  navigator.clipboard.writeText(text).then(() => toast("Copied. Paste it in the chat of any agent."), () => toast("The browser did not allow copying", {bad: true}));
}
