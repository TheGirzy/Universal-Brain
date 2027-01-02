const STATE_EACH = 5000, AGENTS_EACH = 2000, HIDDEN_EACH = 45000, NOTICE_EACH = 8000;
const views = {home, backlog, agents, code, knowledge, settings};
byId("theme").onclick = otherTheme;
byId("jump-icon").innerHTML = icon("search");

function frame() {
  const calls = crew.agents.filter(a => a.state === "needs").length, yes = needsYes().length, busy = crew.agents.filter(a => a.state === "working").length;
  document.title = `${calls ? `(${calls}) ` : ""}${data.name} · Brain Hub`;
  byId("project").textContent = data.name;
  byId("version").textContent = `Brain ${data.version}`;
  const sign = {backlog: yes && ["warn", yes, "Needs your yes"], agents: calls ? ["warn", calls, "Needs you"] : busy && ["", busy, "Working"]};
  byId("nav").innerHTML = PAGES.map(p => p ? `<button data-tab="${p[0]}" ${p[0] === tab ? 'aria-current="page"' : ""}>${icon(PAGE_ICON[p[0]] || p[0])}<span>${p[1]}</span>${sign[p[0]] ? `<i class="${sign[p[0]][0]}" title="${sign[p[0]][2]}">${sign[p[0]][1]}</i>` : ""}</button>` : "<hr>").join("");
  byId("live-dot").className = `dot ${!isLive || lost ? "off" : ""}`;
  byId("live-text").textContent = !isLive ? "Saved copy" : lost ? "No contact" : "Live";
  byId("title").textContent = pageName(tab);
  const end = isLive ? `${tab === "agents" || tab === "home" ? `<button class="btn" data-notice aria-pressed="${wantsNotice()}" title="A notice on your computer when an agent needs you or is ready">${icon("bell")}Notify me</button>` : ""}<button class="btn main" data-new>${icon("plus")}New item</button>` : "";
  if (byId("bar-end").dataset.now !== end) { byId("bar-end").innerHTML = end; byId("bar-end").dataset.now = end; }
}
function editing() { const a = document.activeElement; return byId("ask").open || !!a?.dataset?.item || tab === "settings" && a && /INPUT|TEXTAREA/.test(a.tagName) && a.id !== "wish" || drafts.size > 0 && tab === "settings"; }
function keepPlace(work) {
  const page = byId(tab), scroll = page.scrollTop, a = document.activeElement, spot = a && a !== document.body && !byId("drawer").contains(a) && Object.entries(a.dataset)[0];
  work();
  page.scrollTop = scroll;
  if (spot && !document.contains(a)) document.querySelector(`#rail [data-${spot[0]}="${CSS.escape(spot[1])}"],#content [data-${spot[0]}="${CSS.escape(spot[1])}"]`)?.focus({preventScroll: true});
}
function paint(force) {
  stale = !force && editing();
  keepPlace(() => { frame(); if (!stale) views[tab](); });
  drawItem(); drawAgent();
}
function show(id) {
  tab = views[id] ? id : id === "overview" ? "home" : "home";
  for (const page of Object.keys(views)) byId(page).hidden = page !== tab;
  history.replaceState(null, "", `#${tab}`);
  paint(true);
  if (tab !== "code") byId(tab).scrollTop = 0;
}
function banner(text, button) {
  byId("banner").hidden = !text;
  byId("banner").innerHTML = text ? `<span>${safe(text)}</span>${button || ""}` : "";
}
function toList(stage) { Object.assign(look, {layout: "list", stage, type: "all", priority: "all", who: "all", text: ""}); show("backlog"); }

document.addEventListener("click", event => {
  if (blockClick) { event.preventDefault(); return event.stopPropagation(); }
  const b = event.target.closest("button"), d = b?.dataset;
  if (b && !b.disabled) {
    if (d.tab) return show(d.tab);
    if (tab === "code" && codeStarted && C.data && clickCode(d, b)) return;
    if (d.approve) { b.disabled = true; return act("/api/approve", {ids: [d.approve]}, `${d.approve} is approved`, () => moveItem(d.approve, "open", {}, {silent: true})).then(() => drawItem(true)); }
    if ("all" in d) { const ids = needsYes().filter(d.all === "every" ? () => true : passes()).map(i => i.id); return asked({title: `Approve ${ids.length} items?`, text: "Agents may then start on all of them.", button: "Approve"}).then(yes => yes && act("/api/approve", {ids}, `${ids.length} items are approved`)); }
    if (d.layout) { look.layout = d.layout; kept.set("brain-layout", d.layout); return backlog(); }
    if ("dropped" in d) { look.dropped = !look.dropped; backlog(); return look.dropped ? document.querySelector('.lane[data-stage="dropped"]')?.scrollIntoView({inline: "nearest"}) : undefined; }
    if (d.category) { look.type = d.category; return backlog(); }
    if (d.status) { look.stage = d.status; return backlog(); }
    if (d.list) return toList(d.list);
    if (d.lanes) { look.layout = "board"; show("backlog"); return document.querySelector(`.lane[data-stage="${d.lanes}"]`)?.scrollIntoView({inline: "nearest"}); }
    if ("clear" in d) { Object.assign(look, {type: "all", priority: "all", who: "all", text: ""}); return backlog(); }
    if (d.quick) { adding = d.quick; backlog(); return byId("backlog").querySelector(".quick textarea")?.focus(); }
    if ("noquick" in d) { adding = null; quick = ""; document.activeElement.blur(); return backlog(); }
    if ("full" in d) { draft = {...draft, summary: byId("backlog").querySelector(".quick textarea").value, approved: adding === "approved", type: look.type === "all" ? "feature" : look.type}; adding = null; quick = ""; backlog(); return newItem(); }
    if ("new" in d) return newItem();
    if ("jump" in d) return jump();
    if ("notice" in d) return switchNotice();
    if ("closedrawer" in d) return closeDrawer();
    if ("saveitem" in d) return saveItem();
    if ("undoitem" in d) { edits = null; return drawItem(true); }
    if (d.copyitem) return copyItem(d.copyitem);
    if (d.again) { b.disabled = true; return act("/api/again", {id: d.again}).then(made => made && openItem(made.said.split(" ")[0])); }
    if (d.remove) return removeThing(d.kind, d.remove);
    if (d.restore) { b.disabled = true; return act("/api/restore", {id: d.restore}); }
    if (d.skill) { b.disabled = true; return act("/api/skill", {name: d.skill, on: b.getAttribute("aria-checked") !== "true"}); }
    if (d.knowledge) { look.knowledge = d.knowledge; return knowledge(); }
    if (d.group) { look.settings = Number(d.group); look.wish = ""; return settings(); }
    if ("update" in d) { b.disabled = true; b.textContent = "Looking…"; return act("/api/update", {}); }
    if (d.switch) return save(d.switch, b.getAttribute("aria-checked") !== "true");
    if (d.choice) return save(d.for, {true: true, false: false}[d.choice] ?? d.choice);
    if (d.may) {
      if (d.may === "allow" && entry(d.for).kind === "money") { drafts.add(d.for); settings(); return document.querySelector(`[data-limit="${d.for}"]`).focus(); }
      drafts.delete(d.for); return save(d.for, d.may);
    }
    if (d.save) return save(d.save, document.querySelector(`[data-lines="${d.save}"]`).value.split("\n").map(s => s.trim()).filter(Boolean));
    if (d.savelimit) return saveLimit(d.savelimit);
    if (d.reset) { drafts.delete(d.reset); return save(d.reset, entry(d.reset).default); }
  }
  if (event.target.closest("select,textarea,input,label")) return;
  const open = event.target.closest("[data-open]"), agent = event.target.closest("[data-agent]");
  if (open) openItem(open.dataset.open); else if (agent) openAgent(agent.dataset.agent);
  else if (!byId("drawer").hidden && !b && byId("content").contains(event.target)) closeDrawer();
}, true);
document.addEventListener("submit", event => { if (event.target.matches(".quick")) { event.preventDefault(); addQuick(event.target); } });
document.addEventListener("input", event => { if (event.target.closest(".quick")) quick = event.target.value; });
document.addEventListener("change", event => {
  const d = event.target.dataset;
  if (d.item) return change(event.target);
  if (d.filter) { look[d.filter] = event.target.value; return backlog(); }
  if (d.number) save(d.number, Number(event.target.value));
});
document.addEventListener("keydown", event => {
  const a = event.target, typing = /INPUT|TEXTAREA|SELECT/.test(a.tagName), modal = byId("ask").open || byId("palette").open;
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") { event.preventDefault(); return byId("palette").open ? byId("palette").close() : byId("ask").open ? null : jump(); }
  if (modal) return;
  if (carried) { event.preventDefault(); return carry(event); }
  if (a.closest(".quick")) {
    if (event.key === "Enter" && !event.shiftKey && a.tagName === "TEXTAREA") { event.preventDefault(); return a.form.requestSubmit(); }
    if (event.key === "Escape") { adding = null; quick = ""; a.blur(); return backlog(); }
  }
  if (event.key === "Enter" && a.dataset.limit) return document.querySelector(`[data-savelimit="${a.dataset.limit}"]`).click();
  if (event.key === "Escape" && !byId("drawer").hidden) return closeDrawer();
  if (typing || event.ctrlKey || event.metaKey || event.altKey) return;
  if (a.matches(".ticket[data-lane]") && event.key === " " && isLive) { event.preventDefault(); return carry(event, a); }
  if ((event.key === "Enter" || event.key === " ") && a.matches("[role=button]")) { event.preventDefault(); return a.dataset.open ? openItem(a.dataset.open) : a.dataset.agent ? openAgent(a.dataset.agent) : null; }
  if (event.key === "/") { event.preventDefault(); return jump(); }
  if (event.key === "n" && isLive) { event.preventDefault(); newItem(); }
});

const channel = isLive && "BroadcastChannel" in window ? new BroadcastChannel(`brain-hub-${START.key}`) : null;
function stepAside() {
  aside = true;
  banner("The Hub is open in a newer tab. You can close this one.", `<button class="btn" id="here">Use this one</button>`);
  byId("here").onclick = () => location.reload();
}
if (channel) { channel.onmessage = stepAside; channel.postMessage("newer"); }

async function poll() {
  if (aside) return;
  try {
    const fresh = await call("/api/state");
    if (lost) { lost = false; banner(""); frame(); }
    if (fresh.stamp !== START.state.stamp && !edits && !byId("ask").open) return location.reload();
    if (!waiting.size && !drag && !carried) {
      if (JSON.stringify(fresh) !== JSON.stringify(data)) { data = fresh; paint(false); }
      else if (stale) paint(false);
    }
  } catch { if (!lost) { lost = true; frame(); banner("No contact with the Brain, so this is the last known state. It comes back when an agent starts in this project."); } }
  setTimeout(poll, document.hidden && !lost ? HIDDEN_EACH : STATE_EACH);
}
let drawn = 0;
async function pollAgents() {
  if (aside) return;
  try {
    const fresh = {agents: [], feed: [], on: true, ...await call("/api/agents")}, before = crew;
    const changed = JSON.stringify(fresh) !== JSON.stringify(crew);
    crew = fresh;
    if (changed) noticeChanges(before.agents, fresh.agents);
    if (changed || Date.now() - drawn > 20000) {
      drawn = Date.now();
      if (["home", "agents", "backlog", "code"].includes(tab) && !byId("home").querySelector(".chart button:hover")) paint(false); else keepPlace(frame);
      drawAgent();
    }
  } catch { return void setTimeout(pollAgents, STATE_EACH); }
  setTimeout(pollAgents, !document.hidden ? AGENTS_EACH : wantsNotice() ? NOTICE_EACH : HIDDEN_EACH);
}
document.addEventListener("visibilitychange", () => { if (!document.hidden && isLive && !aside) call("/api/agents").then(fresh => { crew = {agents: [], feed: [], on: true, ...fresh}; paint(false); }).catch(() => null); });

theme();
addEventListener("hashchange", () => { if (location.hash.slice(1) !== tab) show(location.hash.slice(1)); });
show(location.hash.slice(1) || "home");
if (isLive) {
  addEventListener("pagehide", () => { if (!aside) fetch("/api/left", {method: "POST", keepalive: true, headers: {"X-Hub-Key": START.key}, body: "{}"}).catch(() => null); });
  setTimeout(poll, STATE_EACH); setTimeout(pollAgents, AGENTS_EACH);
} else {
  banner("This is a saved copy.", START.live ? `<a class="btn" href="${safe(START.live)}">Open the live page</a>` : "");
  if (START.live) fetch(new URL("/api/alive", START.live), {mode: "no-cors"}).then(() => location.replace(START.live + location.hash), () => banner("This is a saved copy. For the live page with settings, start an agent in this project or run: python Brain/tools/brain.py hub"));
}
