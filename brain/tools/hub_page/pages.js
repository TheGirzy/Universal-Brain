const DAYS = 14;
function perDay() {
  const days = [...Array(DAYS)].map((_, n) => { const d = new Date(); d.setDate(d.getDate() - (DAYS - 1 - n)); return d; });
  const key = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  return days.map(d => ({label: d.toLocaleDateString("en-GB", {weekday: "short", day: "numeric", month: "short"}), n: data.backlog.closed.filter(c => c.result === "done" && c.date.startsWith(key(d))).length}));
}
function finishedChart() {
  const days = perDay(), top = Math.max(1, ...days.map(d => d.n)), all = days.reduce((t, d) => t + d.n, 0);
  return card("Finished per day", `${all} in two weeks`, all ? `<div class="chart" role="group" aria-label="Finished items per day, the last two weeks">${days.map(d => `<button aria-label="${d.label}: ${d.n}"><span style="height:${Math.round(d.n / top * 88)}%"></span><em>${d.label}: ${d.n}</em></button>`).join("")}</div><div class="axis"><span>${days[0].label}</span><span>Today</span></div>` : `<p class="none">Finished work of the last two weeks appears here.</p>`);
}
function home() {
  const b = data.backlog, yes = inOrder(needsYes()), ready = items().filter(i => i.status === "approved" && !i.after.some(id => b.items.some(x => x.id === id))), calls = crew.agents.filter(a => a.state === "needs"), busy = crew.agents.filter(a => a.state === "working");
  const week = perDay().slice(-7).reduce((t, d) => t + d.n, 0), others = crew.agents.filter(a => a.state !== "needs"), total = calls.length + yes.length;
  const headline = [busy.length ? `${count(busy.length, "agent is", "agents are")} working` : "No agent is working", total ? `${total} ${total === 1 ? "thing needs" : "things need"} you` : "nothing needs you"].join(", ") + ".";
  const number = (n, label, go, warn) => `<button ${go} class="${warn && n ? "warn" : ""}"><b>${n}</b><span>${label}</span></button>`;
  const u = data.update, dot = {available: "warn", waiting: "warn", failed: "bad", unreachable: "off"}[u.status] || "";
  byId("home").innerHTML = `<div class="hold"><p class="headline">${headline}</p>
  <div class="card numbers">${number(busy.length, "Agents working", 'data-tab="agents"')}${number(total, "Need you", yes.length ? 'data-lanes="open"' : 'data-tab="agents"', true)}${number(ready.length, "Ready to start", 'data-lanes="approved"')}${number(week, "Finished in 7 days", 'data-list="closed"')}</div>
  <div class="cols"><div class="stack">
  ${total ? card("Needs you", yes.length > 1 && isLive ? `<button class="link" data-all="every">Approve all ${yes.length}</button>` : "", calls.map(agentRow).join("") + yes.slice(0, 7).map(i => `<div class="row" ${opens("open", i.id, `${i.id}, ${i.text}`)}>${bars(i.priority)}<div class="grow"><p>${safe(i.text)}</p><div class="meta">${safe(i.id)} · ${safe(upper(i.type))} · from ${safe(i.by === "owner" ? "you" : nameOf({name: i.by}))}</div></div>${isLive ? `<button class="btn small" data-approve="${safe(i.id)}" aria-label="Approve ${safe(i.id)}">Approve</button>` : ""}</div>`).join("") + (yes.length > 7 ? `<div class="row"><button class="link" data-lanes="open">See all ${yes.length}</button></div>` : "")) : ""}
  ${card("Agents", others.length ? `<button class="link" data-tab="agents">All agents</button>` : "", others.slice(0, 6).map(agentRow).join("") || `<p class="none">${calls.length ? "No other agent is active." : isLive ? "Start any agent in this project, and you see here what it does." : "The live page shows who works now."}</p>`)}
  ${feedCard("Activity", 12)}
  </div><div class="stack">
  ${finishedChart()}
  ${card("Just finished", b.closed_total ? `<button class="link" data-list="closed">All ${b.closed_total}</button>` : "", b.closed.slice(0, 5).map(c => `<div class="row" ${opens("open", c.id, `${c.id}, ${c.summary}`)}><div class="grow"><p>${safe(closedText(c).length > 150 ? `${closedText(c).slice(0, 149)}…` : closedText(c))}</p><div class="meta">${safe(c.id)} · ${safe(c.date)}${c.result === "done" ? "" : ` · ${safe(c.result)}`}</div></div></div>`).join("") || `<p class="none">Finished work appears here.</p>`)}
  ${card("Brain", `version ${safe(data.version)}`, `<div class="status"><i class="dot ${dot}"></i><div class="grow">${safe(u.said)}${u.checked ? `<small>Looked ${ago(u.checked)}</small>` : ""}</div>${isLive ? `<button class="btn small ${u.status === "available" ? "main" : ""}" data-update>${u.status === "available" ? "Update" : "Look now"}</button>` : ""}</div>
  <div class="status"><i class="dot ${data.live.problem ? "warn" : data.live.on ? "" : "off"}"></i><div class="grow">${data.live.problem ? "Other computers cannot be reached" : data.live.on ? "Shared live between computers" : "Only on this computer"}<small>${data.live.problem ? safe(data.live.problem) : data.live.on ? "Claims and backlog go through the Git remote" : "Add a Git remote to share claims and the backlog"}</small></div></div>
  ${data.runs.map(r => `<div class="status"><i class="dot"></i><div class="grow">Autonomous run: ${r.all - r.open} of ${count(r.all, "task", "tasks")} done<small>${r.keep_going ? "Keeps going until you stop it" : "Ends when the tasks are done"}${r.until ? `, at the latest ${safe(r.until.replace("T", " "))}` : ""}</small></div></div>`).join("")}`)}
  </div></div></div>`;
}

const SHELVES = {lessons: ["Lessons", "What went wrong once and should not come back appears here."], decisions: ["Decisions", "Decisions that you make for later work appear here."], skills: ["Skills", "No skills."], roles: ["Roles", "No roles."],
  pipelines: ["Pipelines", "Work that comes back the same way becomes a pipeline: fixed steps that every agent runs. Ask any agent to make one."], models: ["Models", "Each model or tool that works here is recorded, and a new model gets a check."], deleted: ["Deleted", "What you delete stays here for 30 days, on this computer."]};
const KIND_OF = {lessons: "lesson", decisions: "decision", skills: "skill", roles: "role", pipelines: "pipeline", models: "model"};
function knowledge() {
  const k = data.knowledge, page = byId("knowledge"), own = list => [...list].sort((a, b) => b.own - a.own), made = s => s.own ? `<span class="tag go">Made here</span>` : "", drop = (shelf, name, label) => removeButton(KIND_OF[shelf], name, label);
  const turn = s => `<button class="switch" role="switch" aria-checked="${!s.off}" aria-label="Use the skill ${safe(s.name)}" title="${s.off ? "Agents leave this skill alone" : "Agents use this skill"}" data-skill="${safe(s.name)}" ${isLive ? "" : "disabled"}></button>`;
  const shelf = {lessons: k.lessons.map(l => [l.what, l.do, `<span class="id">${safe(l.date)}</span>${drop("lessons", l.key, l.what)}`]), decisions: k.decisions.map(d => [d.subject, [d.decision, d.why].filter(Boolean).join(" Why: "), `<span class="id">${safe(d.date)}</span>${drop("decisions", d.key, d.subject)}`]), skills: own(k.skills).map(s => [s.name, s.text, `${made(s)}${turn(s)}${s.own ? drop("skills", s.name, s.name) : ""}`]), roles: own(k.roles).map(s => [s.name, s.text, `${made(s)}${s.own ? drop("roles", s.name, s.name) : ""}`]),
    pipelines: (k.pipelines || []).map(p => [p.name, p.text, drop("pipelines", p.name, p.name)]), models: k.models.map(m => [m.name, m.values.join(", "), drop("models", m.name, m.name)]),
    deleted: (k.deleted || []).map(d => [d.title, `${upper(d.kind === "item" ? "backlog item" : d.kind)}, deleted ${ago(d.at)}`, isLive ? `<button class="btn small" data-restore="${safe(d.id)}">Put back</button>` : ""])};
  if (!byId("learned")) {
    page.innerHTML = `<div class="split"><nav aria-label="Knowledge"></nav><div><input class="field seek" id="learned" type="search" placeholder="Search what the agents know" aria-label="Search what the agents know"><div id="shelf"></div></div></div>`;
    byId("learned").oninput = event => { look.learned = event.target.value; knowledge(); };
  }
  if (byId("learned").value !== look.learned) byId("learned").value = look.learned;
  const list = look.learned.toLowerCase().split(/\s+/).filter(Boolean), fits = ([a, b]) => list.every(w => `${a} ${b}`.toLowerCase().includes(w)), hits = shelf[look.knowledge].filter(fits);
  page.querySelector("nav").innerHTML = Object.entries(SHELVES).map(([id, [title]]) => `<button data-knowledge="${id}" ${id === look.knowledge ? 'aria-current="page"' : ""}><span>${title}</span><i>${shelf[id].filter(fits).length}</i></button>`).join("");
  byId("shelf").innerHTML = card(SHELVES[look.knowledge][0], "", hits.map(([head, text, end]) => `<div class="row"><div class="grow"><p><b>${safe(head)}</b></p><div class="meta">${safe(text)}</div></div>${end}</div>`).join("") || `<p class="none">${shelf[look.knowledge].length ? "Nothing fits this search." : SHELVES[look.knowledge][1]}</p>`);
}

const drafts = new Set();
const entry = name => data.settings.flatMap(g => g.entries).find(e => e.name === name);
function control(e) {
  const off = isLive ? "" : "disabled", name = safe(e.name), split = String(e.value).split(/:\s*(.*)/s), choice = split[0], limit = split[1] || "";
  if (e.kind === "switch") return [`<button class="switch" role="switch" aria-checked="${e.value === true || typeof e.value === "string"}" aria-label="${safe(e.title)}" data-switch="${name}" ${off}></button>`, ""];
  if (e.kind === "number") return [`<input class="field num" type="number" min="0" max="3650" value="${safe(e.value)}" aria-label="${safe(e.title)}" data-number="${name}" ${off}>`, ""];
  if (e.kind === "lines") return ["", `<div class="wide"><textarea class="field" data-lines="${name}" aria-label="${safe(e.title)}" placeholder="The build passes" ${off}>${safe((e.value || []).join("\n"))}</textarea><button class="btn" data-save="${name}" ${off}>Save</button></div>`];
  if (e.kind === "choice") return [segments(e.choices, e.value, "choice").replaceAll("<button ", `<button data-for="${name}" ${off} `), ""];
  const open = choice === "allow" || drafts.has(e.name);
  const extra = open ? `<div class="wide"><input class="field" data-limit="${name}" value="${safe(limit)}" aria-label="Limit for: ${safe(e.title)}" placeholder="${e.kind === "money" ? "at most 20 euro per run" : "Limit, for example: only the test site (may stay empty)"}" ${off}><button class="btn" data-savelimit="${name}" ${off}>Save limit</button></div>` : "";
  return [segments(e.choices, open ? "allow" : choice, "may").replaceAll("<button ", `<button data-for="${name}" ${off} `), extra];
}
function settings() {
  const page = byId("settings");
  if (!byId("wish")) {
    page.innerHTML = `<div class="split"><nav aria-label="Settings"></nav><div><input class="field seek" id="wish" type="search" placeholder="Search the settings" aria-label="Search the settings"><div id="switches" class="stack"></div></div></div>`;
    byId("wish").oninput = event => { look.wish = event.target.value; settings(); };
  }
  if (byId("wish").value !== look.wish) byId("wish").value = look.wish;
  const list = look.wish.toLowerCase().split(/\s+/).filter(Boolean), fits = e => list.every(w => `${e.title} ${e.why} ${e.name}`.toLowerCase().includes(w));
  page.querySelector("nav").innerHTML = data.settings.map((g, n) => `<button data-group="${n}" ${!list.length && n === look.settings ? 'aria-current="page"' : ""}><span>${safe(g.title)}</span>${list.length ? `<i>${g.entries.filter(fits).length}</i>` : ""}</button>`).join("");
  const shown = list.length ? data.settings.map(g => ({...g, entries: g.entries.filter(fits)})).filter(g => g.entries.length) : [data.settings[look.settings]];
  byId("switches").innerHTML = shown.map(g => card(safe(g.title), g.title === "Autonomous runs" ? "What an agent may do when it works without you" : "", g.entries.map(e => {
    const [side, below] = control(e), changed = JSON.stringify(e.value) !== JSON.stringify(e.default);
    return `<div class="setting"><div><b>${safe(e.title)}</b>${changed && isLive ? `<button class="link reset" data-reset="${safe(e.name)}">Back to default</button>` : ""}<p>${safe(e.why)}</p></div><div>${side}</div>${below}</div>`;
  }).join(""))).join("") + `${shown.length ? "" : `<p class="none">No setting fits this search.</p>`}<p class="meta">A change is saved at once in Brain/project.json and holds from the next command of each agent. Commit that file to give other computers the same settings.</p>`;
}
const save = (name, value) => act("/api/setting", {name, value}, "Saved");
async function saveLimit(name) {
  const text = document.querySelector(`[data-limit="${name}"]`).value.trim();
  if (entry(name).kind === "money" && !/\d/.test(text)) return toast("Name the highest amount with its currency, for example: at most 20 euro per run", {bad: true});
  drafts.add(name);
  if (await save(name, text ? `allow: ${text}` : "allow")) { drafts.delete(name); settings(); }
}

let codeStarted = false;
async function code() {
  if (codeStarted) return C.data && requestDraw();
  const say = text => { byId("code").innerHTML = `<div class="say"><p class="lead">${text}</p></div>`; };
  if (!isLive) return say("The map needs the live page. Start an agent in this project, or run <b>python Brain/tools/brain.py hub</b>.");
  codeStarted = true;
  say("Reading the code. The first time takes longest.");
  try {
    const fresh = await call("/api/code");
    if (!fresh.map.files.length) { codeStarted = false; return say("This project has no code that the map knows."); }
    startCode(fresh);
  } catch (error) { codeStarted = false; say(safe(fault(error))); }
}
