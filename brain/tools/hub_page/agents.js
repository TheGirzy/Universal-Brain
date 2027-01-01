const DOES = {edit: "Editing", run: "Running:", read: "Reading", search: "Searching for", web: "Looking up", delegate: "Handing over", use: "Using", ask: "Asking"};
const DID = {edit: "edited", run: "ran:", use: "used", delegate: "handed over", ask: "asked you:", asked: "got a request:", rest: "finished its turn.", needs: "needs you:", ended: "ended its session", hello: "began",
  add: "added", approve: "approved", change: "changed", assign: "assigned", start: "started", files: "claimed files for", stop: "gave back", done: "finished"};
const PILLS = {needs: ["Needs you", "warn"], working: ["Working", "go"], quiet: ["Quiet", ""], waiting: ["Your turn", ""], away: ["Other computer", ""], ended: ["Ended", ""]};
const CLIENTS = {claude: "Claude", codex: "Codex", gemini: "Gemini", cursor: "Cursor"};
const nameOf = a => a.name === "owner" ? "You" : /^(claude|codex|gemini|cursor)-[\w]{6}$/.test(a.name) ? `${CLIENTS[a.name.split("-")[0]]} ${a.name.split("-")[1]}` : a.name;
const face = (a, more = "") => `<span class="face ${safe(a.company || "")} ${more}" title="${safe(a.company || a.name)}" aria-hidden="true">${safe((a.name || "?").charAt(0).toUpperCase())}</span>`;
const you = (more = "") => `<span class="face you ${more}" aria-hidden="true">Y</span>`;
const pill = a => `<span class="tag ${PILLS[a.state][1]}"><i class="dot"></i>${PILLS[a.state][0]}</span>`;
const modelName = model => model.replace(/^claude-/, "Claude ").replace(/^gpt-/, "GPT-").replace(/-(\d+)-(\d+)(?=$|\[)/, " $1.$2").replace(/-/g, " ").replace(/\b[a-z]/g, c => c.toUpperCase()).replace(/\[.*\]$/, "").replace(/^GPT /, "GPT-");
const stepText = ([, kind, text]) => `${DOES[kind] || "Using"} ${text || (kind === "run" ? "a command" : "") || (kind === "edit" ? "a file" : kind === "read" ? "a file" : "")}`.trim();
function doingText(a) {
  if (a.state === "needs") return a.needs;
  if (a.state === "away") return "Works on another computer";
  if (a.state === "ended") return "The session ended";
  if (a.state === "waiting") return a.interrupted ? "You stopped it. It waits for you." : a.asked ? "Finished its turn and waits for you" : "Started, and waits for your first message";
  if (a.busy) return `${count(a.busy, "background task runs", "background tasks run")}`;
  if (!a.doing) return a.asked ? "Thinking about your request" : a.items.length ? `Works on ${a.items.join(", ")}` : "Started";
  return a.state === "quiet" ? `No sign since: ${stepText(a.doing).toLowerCase()}` : stepText(a.doing);
}
const SEEN = 1000;
const size = n => n >= SEEN ? `${Math.round(n / SEEN)}k` : String(n);

function agentCard(a) {
  const held = a.items.map(itemOf).filter(Boolean), now = Date.now() / 1000;
  const on = held.length ? held.map(i => `<div class="on"><span class="id">${safe(i.id)}</span><span>${safe(i.text)}</span></div>`).join("") : a.asked ? `<div class="on"><span>Asked:</span><span>${safe(a.asked)}</span></div>` : "";
  const facts = [a.state === "away" ? "" : `${a.state === "working" ? "Since" : "Seen"} ${a.state === "working" ? clock(a.began) : ago(a.seen)}`, a.edits && count(a.edits, "edit", "edits"), a.helpers.length && count(a.helpers.length, "helper", "helpers"), a.context && `${size(a.context)} tokens in context`, !a.hooks && !a.away && "Reports only through the Brain commands"].filter(Boolean);
  const step = a.doing && ["working", "quiet"].includes(a.state) && now - a.doing[0] > 60 ? ` <small>${ago(a.doing[0])}</small>` : "";
  return `<article class="agent ${a.state}" ${opens("agent", a.id, `${nameOf(a)}, ${PILLS[a.state][0]}, ${doingText(a)}`)}><div class="who">${face(a)}<div><b>${safe(nameOf(a))}</b><small>${safe(a.model ? modelName(a.model) : a.company || "Model not known")}</small></div>${pill(a)}</div><p class="doing">${safe(doingText(a))}${step}</p>${on}<div class="facts">${facts.map(f => `<span>${safe(f)}</span>`).join("")}</div></article>`;
}
const agentRow = a => `<div class="row" ${opens("agent", a.id, `${nameOf(a)}, ${doingText(a)}`)}>${face(a)}<div class="grow"><p>${safe(doingText(a))}</p><div class="meta">${safe(nameOf(a))}${a.items.length ? ` on ${a.items.map(safe).join(", ")}` : ""} · ${ago(a.seen)}</div></div>${pill(a)}</div>`;
function happened(e) {
  const mine = e.who === "owner", id = e.i ? `<button class="link" data-open="${safe(e.i)}">${safe(e.i)}</button>` : "", text = ["approve", "start"].includes(e.k) ? "" : safe(e.x);
  const told = e.k === "rest" ? (text ? `finished its turn: ${text}` : "finished its turn") : e.k === "asked" && !text ? "went on" : `${DID[e.k] || safe(e.k)} ${id} ${text}`;
  return `<div class="row"><time>${clock(e.t)}</time>${mine ? you("tiny") : face({name: e.who, company: e.company}, "tiny")}<div class="grow"><b>${mine ? "You" : safe(nameOf({name: e.who}))}</b> ${told}${e.n > 1 ? ` <span class="id">${e.n}×</span>` : ""}</div></div>`;
}
const feedCard = (title, n) => card(title, "", crew.feed.length ? crew.feed.slice(0, n).map(happened).join("") : `<p class="none">${crew.on ? "What agents do appears here from their next step on." : "Tracking is off. Switch on “Show what agents do” under Settings."}</p>`, "feed");

function agents() {
  const list = crew.agents, groups = ["needs", "working", "quiet", "waiting", "away", "ended"].map(s => [s, list.filter(a => a.state === s).length]).filter(([, n]) => n);
  byId("agents").innerHTML = `<div class="hold"><p class="lead">${groups.length ? groups.map(([s, n]) => `${n} ${{needs: n === 1 ? "needs you" : "need you", working: "working", quiet: "quiet", waiting: "waiting for your next message", away: "on another computer", ended: "just ended"}[s]}`).join(", ") + "." : "No agent is active."} ${list.length ? "" : isLive ? "Start any agent in this project, and it appears here with its model, its task and each step." : "The live page shows them."}</p>
  ${list.length ? `<div class="crew">${list.map(agentCard).join("")}</div>` : ""}${feedCard("Activity", 60)}</div>`;
}

function openAgent(id) {
  if (edits) return closeDrawer().then(done => done && openAgent(id));
  openDrawer({kind: "agent", id}); drawAgent(); byId("drawer").querySelector("[data-closedrawer]").focus({preventScroll: true});
}
function drawAgent() {
  if (opened?.kind !== "agent") return;
  const a = crew.agents.find(x => x.id === opened.id), box = byId("drawer"), scroll = box.querySelector(".body")?.scrollTop || 0, spot = box.contains(document.activeElement) ? Object.entries(document.activeElement.dataset)[0] : null;
  const head = (title, end) => `<header>${a ? face(a) : ""}<div class="grow"><h2 id="drawer-title">${safe(title)}</h2>${a ? `<div class="meta">${safe([a.model && modelName(a.model), a.company].filter(Boolean).join(", "))}</div>` : ""}</div>${end}<button class="btn bare" data-closedrawer aria-label="Close">${icon("close")}</button></header>`;
  if (!a) { box.innerHTML = `${head("Agent", "")}<div class="body"><p>This agent is no longer active.</p></div>`; return; }
  const held = a.items.map(itemOf).filter(Boolean), section = (title, body) => body ? `<section><h3>${title}</h3>${body}</section>` : "";
  box.innerHTML = `${head(nameOf(a), pill(a))}<div class="body"><div class="box"><div style="font-size:15px">${safe(doingText(a))}</div><div class="meta">Last sign ${ago(a.seen)}. Session of ${lasted(Date.now() / 1000 - a.began)}${a.context ? `, ${size(a.context)} tokens in context` : ""}${a.edits ? `, ${count(a.edits, "edit", "edits")}` : ""}.</div></div>
  ${section("Works on", held.map(i => `<p><button class="link" data-open="${safe(i.id)}">${safe(i.id)}</button> ${safe(i.text)}</p>`).join(""))}
  ${section("Your last request", a.asked && `<p>${safe(a.asked)}</p>`)}${section("Its last message", a.said && `<p>${safe(a.said)}</p>`)}
  ${section("Helpers", a.helpers.length && `<p>${a.helpers.map(safe).join(", ")}</p>`)}
  ${section("Files", a.files.length && a.files.map(f => `<p class="code">${safe(f)}</p>`).join(""))}
  ${section("Last steps", a.steps.length && `<ul class="steps">${a.steps.map(s => `<li><time>${clock(s[0])}</time><span>${safe(stepText(s))}</span></li>`).join("")}</ul>`)}
  ${a.hooks || a.away ? "" : `<p class="meta">This client sends no steps to the Brain. You see what it claims, and the last change in its files.</p>`}</div>`;
  box.querySelector(".body").scrollTop = scroll;
  if (spot) box.querySelector(`[data-${spot[0]}="${CSS.escape(spot[1])}"]`)?.focus({preventScroll: true});
}

const wantsNotice = () => kept.get("brain-notify") === "on" && "Notification" in window && Notification.permission === "granted";
async function switchNotice() {
  if (wantsNotice()) { kept.set("brain-notify", "off"); frame(); return toast("Notices are off"); }
  if (!("Notification" in window)) return toast("This browser has no notices", {bad: true});
  if (await Notification.requestPermission() !== "granted") return toast("The browser did not allow notices. Allow them in the site settings of this page.", {bad: true});
  kept.set("brain-notify", "on"); frame(); toast("You get a notice when an agent needs you or is ready, as long as this page is open");
}
function noticeChanges(before, after) {
  if (!wantsNotice() || document.hasFocus()) return;
  for (const a of after) {
    const old = before.find(x => x.id === a.id)?.state;
    if (!old || old === a.state || !(a.state === "needs" || a.state === "waiting" && old === "working")) continue;
    const note = new Notification(`${nameOf(a)} ${a.state === "needs" ? "needs you" : "is ready"}`, {body: a.state === "needs" ? a.needs : a.said || "It waits for you", tag: a.id});
    note.onclick = () => { focus(); openAgent(a.id); note.close(); };
  }
}
