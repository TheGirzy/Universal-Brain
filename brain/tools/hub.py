import argparse
import contextlib
import hashlib
import hmac
import http.client
import json
import os
import re
import secrets
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import webbrowser
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from socketserver import TCPServer

import activity
import autonomy
import code_links
import code_map
import env_log
import options
import share
import pipelines
import skills
import trash
import updater
from backlog import BY, CELLS, CHOICES, DONE, DONE_WHEN, OPEN, PARTS, PRIORITIES, STATUS, SUMMARY, TAKEN, TYPES, WHERE, Backlog, assigned, awaited, bare, covers, is_deleted, is_dropped, rows
from common import ROOT, config, locked, main_root, paths_of, read_json, state_dir, write

PAGE = "Brain/Hub.html"
HERE = Path(__file__).resolve().parent
OPEN_FOR = 150
IDLE = 6 * 3600
LIVE = 60
SNAPSHOT = 600
START_WAIT = 20
CONTACT = 65
RECENT = 1000
UNDO_FOR = 60
UNDO = {}
LOOK_AGAIN = 3
SAME_PLACE = 12
REST = 15
LONGEST = 4000
SCRIPTS = ("app.js", "code_map.js", "board.js", "agents.js", "pages.js", "start.js")
PAGE_PARTS = ("hub.html", "hub_page/style.css", *(f"hub_page/{name}" for name in SCRIPTS))


def quiet(env=os.environ):
    return any(env.get(name) for name in ("BRAIN_QUIET", "CI", "CLAUDE_CODE_REMOTE"))


def has_screen(env=os.environ):
    if env.get("SSH_CONNECTION") or env.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk"):
        return False
    return os.name == "nt" or sys.platform == "darwin" or bool(env.get("DISPLAY") or env.get("WAYLAND_DISPLAY"))


def tool(root):
    return str(Path(root) / "Brain/tools/brain.py")


def detach(root, *args):
    how = {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    subprocess.Popen([sys.executable, tool(root), *args], cwd=Path.home(), env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, **how)


def in_background():
    if not quiet():
        with contextlib.suppress(OSError):
            detach(ROOT, "hub", "--by-itself")


def folder(root):
    return state_dir(root) / "hub"


def place(root):
    return str(Path(root).resolve())


def facts(root):
    try:
        found = read_json(folder(root) / "hub.json", {})
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) and found.get("place") == place(root) else {}


def remember(root, **more):
    write(folder(root) / "hub.json", json.dumps({**facts(root), **more, "place": place(root)}))


def stamp(root):
    tools = Path(root) / "Brain/tools"
    parts = [p.read_bytes() for p in [*sorted(tools.glob("*.py")), *(tools / name for name in PAGE_PARTS)]]
    return hashlib.sha256(b"".join(parts)).hexdigest()[:12]


def ask(root, path, data=None):
    known = facts(root)
    if not known.get("port"):
        return None
    request = urllib.request.Request(f"http://127.0.0.1:{known['port']}{path}", data=json.dumps(data).encode() if data is not None else None,
                                     headers={"X-Hub-Key": known["key"], "Content-Type": "application/json"})
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=3) as answer:
            return json.loads(answer.read())
    except (OSError, ValueError, http.client.HTTPException):
        return None


def address(root):
    known = facts(root)
    return f"http://127.0.0.1:{known['port']}/?key={known['key']}"


def ensure(root):
    if not (Path(root) / "Brain/tools/hub.html").is_file():
        return None
    with locked(folder(root), wait=START_WAIT) as held:
        if not held:
            return ask(root, "/api/alive")
        alive = ask(root, "/api/alive")
        if alive and alive["stamp"] == stamp(root):
            return alive
        if alive:
            ask(root, "/api/stop", {})
            time.sleep(0.5)
        detach(root, "hub", "--serve")
        deadline = time.time() + START_WAIT
        while time.time() < deadline:
            alive = ask(root, "/api/alive")
            if alive and alive["stamp"] == stamp(root):
                return alive
            time.sleep(0.2)
    return None


def by_itself(root):
    detach(root, "hub", "--ready")
    if updater.mode(root) is not False:
        subprocess.run([sys.executable, tool(root), "update", "--by-itself"], cwd=root, stdin=subprocess.DEVNULL, capture_output=True)


def ready(root):
    if quiet():
        return
    alive = ensure(root)
    today = date.today().isoformat()
    known, deadline = facts(root), time.time() + CONTACT
    while alive and not alive["open"] and known.get("opened") not in (None, today) and not known.get("left") and time.time() < deadline:
        time.sleep(1)
        alive = ask(root, "/api/alive")
    if not alive or alive["open"] or not has_screen() or config(root).get("open_hub", True) is not True:
        return
    with locked(folder(root)) as held:
        if held and facts(root).get("opened") != today:
            remember(root, opened=today)
            webbrowser.open(address(root))


def keyed(root, kind):
    return [(k, c) for k, c in zip(trash.keys(root, kind), env_log.table(env_log.read(root / trash.TABLES[kind][0]))) if len(c) >= 3]


def about(root, name):
    return skills.front(root / "Brain/skills" / name / "SKILL.md").get("description", "").strip("\"'")


def item(row):
    taken, (name, needed) = TAKEN.fullmatch(row[STATUS]), assigned(row)
    done_when = [c for found in DONE_WHEN.findall(row[SUMMARY]) for c in found.split("; ")]
    held = re.fullmatch(r"on hold \((.+)\)", row[STATUS])
    text, *stops = re.split(r" \*\*Stopped (?=\d)", bare(row[SUMMARY]))
    return {"id": row[0], "text": plain(text), "stops": [plain(s) for s in stops], "type": row[1], "priority": row[2], "status": "in progress" if taken else row[STATUS].split(" (")[0], "agent": taken[2] if taken else "", "reason": plain(held[1]) if held else "",
            "since": taken[3] if taken else "", "summary": plain(bare(row[SUMMARY])), "where": plain(row[WHERE]), "to": name, "skills": needed,
            "after": awaited(row[SUMMARY]), "done_when": done_when, "added": row[7], "by": row[BY]}


def plain(text):
    return re.sub(r"\\\|", "|", text).replace("**", "").replace("`", "")


def ended(row):
    parts = {name: plain(text) for name, text in PARTS.findall(row[4])} if is_dropped(row) else {}
    return {"id": row[0], "type": row[1], "result": row[2], "date": row[3], "summary": plain(PARTS.sub("", row[4]) if parts else row[4]), "reason": plain(row[5]),
            "where": parts.get("Where", ""), "done_when": [c for c in parts.get("Done when", "").split("; ") if c], "why": parts.get("Why dropped", "")}


def backlog_facts(root):
    log = Backlog(root)
    here = share.computer(root) if share.remote(root) else ""
    log.here = here
    active = [{"id": i, "agent": c["agent"], "since": c["since"], "sign": f"{c['sign']:%Y-%m-%d %H:%M}", "files": c["files"][:12], "away": bool(log.away(c))} for i, c in log.active().items()]
    memory = log.memory()
    opened = [item(r) for r in sorted((r for r in rows(log.read(OPEN)) if len(r) == CELLS), key=lambda r: log.turn(r, memory))]
    gone = sorted((ended(r) for r in rows(log.read(DONE)) if len(r) == 6 and not is_deleted(r)), key=lambda r: r["date"], reverse=True)
    closed, dropped = ([c for c in gone if (c["result"] == "dropped") is out] for out in (False, True))
    return {"choices": {"type": TYPES, "priority": PRIORITIES, "state": CHOICES}, "active": active, "items": opened, "closed": closed[:RECENT], "closed_total": len(closed), "dropped": dropped}


def agents_now(root, watch):
    log = Backlog(root)
    log.here = share.computer(root) if share.remote(root) else ""
    claims = {i: {"agent": c["agent"], "session": c.get("session"), "files": c["files"], "since": c["since"], "sign": c["sign"].timestamp(), "away": bool(log.away(c))} for i, c in log.active().items()}
    return watch.look(claims, lambda client, session: f"{client or 'agent'}-{session.removeprefix('agent:')[:6]}", covers)


def knowledge(root):
    known_skills, roles = skills.entries(root)
    managed = updater.installed(root).get("files", {})
    return {"lessons": [{"key": k, "date": c[0], "what": plain(c[1]), "do": plain(c[2]), "seen": c[3] if len(c) > 3 else ""} for k, c in keyed(root, "lesson")],
            "decisions": [{"key": k, "date": c[0], "subject": plain(c[1]), "decision": plain(c[2]), "why": plain(c[3]) if len(c) > 3 else ""} for k, c in keyed(root, "decision")],
            "skills": [{"name": n, "text": f.get("description", "").strip("\"'"), "own": f"Brain/skills/{n}/SKILL.md" not in managed} for n, f in known_skills.items()]
            + [{"name": n, "text": about(root, n), "own": f"Brain/skills/{n}/SKILL.md" not in managed, "off": True} for n in paths_of(root, "skills_off") if (root / "Brain/skills" / n / "SKILL.md").is_file()],
            "roles": [{"name": n, "text": f.get("description", "").strip("\"'"), "own": f"Brain/roles/{n}.md" not in managed} for n, f in roles.items()],
            "pipelines": [{"name": n, "text": f["description"], "use": pipelines.usage(n, f)} for n, f in pipelines.readable(root).items()],
            "models": [{"name": n, "values": v} for n, v in env_log.history(root).items()], "deleted": trash.listed(root)}


def runs(root):
    return [{"id": r["id"], "until": r["until"], "keep_going": bool(r.get("keep_going")), "open": sum(t["state"] in ("open", "active") for t in r["tasks"]), "all": len(r["tasks"])}
            for _, r in autonomy.active(state_dir(root) / "runs")]


def part(work, empty):
    try:
        return work()
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError) as error:
        return {**empty, "problem": str(error)} if isinstance(empty, dict) else empty


def state(root):
    live = share.Share(root)
    update = part(lambda: dict(updater.record(root)), {})
    manifest = part(lambda: dict(updater.installed(root)), {})
    return {"name": main_root(root).resolve().name, "version": part(lambda: updater.short(manifest.get("version")), "") or "development", "packs": manifest.get("packs", []),
            "update": {**{k: update.get(k) for k in ("status", "version", "was", "checked", "at", "text", "news", "joining")}, "said": updater.described(update)},
            "live": {"on": bool(live.where), "problem": part(live.problem, "")},
            "backlog": part(lambda: backlog_facts(root), {"choices": {}, "active": [], "items": [], "closed": [], "closed_total": 0, "dropped": []}),
            "knowledge": part(lambda: knowledge(root), {"lessons": [], "decisions": [], "skills": [], "roles": [], "pipelines": [], "models": []}),
            "runs": part(lambda: runs(root), []), "settings": options.listed(root), "stamp": stamp(root)}


def page(data, live="", key="", agents=None):
    inline = json.dumps({"state": data, "live": live, "key": key, "agents": agents or {"agents": [], "feed": [], "on": True}}, ensure_ascii=False).replace("<", "\\u003c")
    shell, style, *scripts = ((HERE / name).read_text(encoding="utf-8") for name in PAGE_PARTS)
    return shell.replace("__STYLE__", style).replace("__SCRIPT__", "\n".join(scripts)).replace("__DATA__", inline)


def snapshot(root):
    with contextlib.suppress(OSError):
        write(root / PAGE, page(state(root), address(root)))


def by_owner(root, *args):
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_SESSION_ID"}
    done = subprocess.run([sys.executable, tool(root), *args], cwd=root, env=env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace")
    if done.returncode:
        raise ValueError(done.stderr.strip().split("error: ")[-1] or "not changed")
    return done.stdout.strip()


def change(root, given):
    ident, wanted = given.get("id"), {name: given[name] for name in ("type", "priority", "state", "reason", "summary", "where", "to", "above", "below") if given.get(name) is not None}
    if not isinstance(ident, str) or not re.fullmatch(r"B\d+", ident) or not all(isinstance(v, str) and len(v) <= (LONGEST if name in ("summary", "where") else 300) for name, v in wanted.items()):
        raise ValueError("name the item and what changes")
    points = given.get("done_when")
    if points is not None and not (isinstance(points, str) and len(points) <= LONGEST):
        raise ValueError(f"each field is a text of at most {LONGEST} signs")
    wanted = [f"--{name}={value}" for name, value in wanted.items()] + ([f"--done-when={text.strip()}" for text in points.splitlines() or [""]] if points is not None else [])
    return by_owner(root, "change", ident, *wanted, *(["--take-over"] if given.get("take_over") is True else []))


def add(root, given):
    new = {name: given.get(name) or "" for name in ("summary", "type", "priority", "where", "done_when")}
    if not all(isinstance(v, str) and len(v) <= LONGEST for v in new.values()):
        raise ValueError(f"each field is a text of at most {LONGEST} signs")
    if not new["summary"].strip():
        raise ValueError("say what has to happen")
    wanted = [f"--done-when={text.strip()}" for text in new["done_when"].splitlines() if text.strip()]
    made, *alike = by_owner(root, "add", f"--summary={new['summary']}", f"--type={new['type']}", f"--priority={new['priority']}", f"--where={new['where'].strip() or 'not said'}",
                            "--by=owner", *wanted, *(["--approved"] if given.get("approved") is True else [])).splitlines()
    return "\n".join([made, *(plain(text.split(". When it is the same")[0]) for text in alike if text.startswith("Looks like"))])


def again(root, ident):
    old = next((r for r in rows(Backlog(root).read(DONE)) if len(r) == 6 and r[0] == ident), None)
    if not old:
        raise ValueError(f"{ident} is not a finished item")
    if is_deleted(old):
        raise ValueError(f"{ident} is deleted")
    if is_dropped(old):
        idea = ended(old)
        made = by_owner(root, "add", f"--summary={idea['summary']}", f"--type={old[1] if old[1] in TYPES else 'check'}", "--priority=medium", f"--where={idea['where'] or 'not said'}", "--by=owner", *(f"--done-when={c}" for c in idea["done_when"])).splitlines()[0].split()[0]
        by_owner(root, "delete", ident)
        return f"{made} is back, under Needs your yes"
    text = plain(old[4]).split(" Checked: ")[0]
    return by_owner(root, "add", f"--summary={text} (again, was {ident})", f"--type={old[1] if old[1] in TYPES else 'check'}", "--priority=medium", "--where=not said", "--by=owner", "--approved").splitlines()[0]


def approve(root, ids):
    if not isinstance(ids, list) or not ids or not all(isinstance(i, str) and re.fullmatch(r"B\d+", i) for i in ids):
        raise ValueError("name the items to approve")
    return by_owner(root, "approve", *ids)


def remembered(entry):
    for old in [i for i, (until, _) in UNDO.items() if until < time.time()]:
        del UNDO[old]
    ident = f"now-{secrets.token_hex(6)}"
    UNDO[ident] = time.time() + UNDO_FOR, entry
    return ident


def delete(root, given):
    kind, name = given.get("kind"), given.get("name")
    if kind == "item":
        log = Backlog(root)
        here = next((r for r in rows(log.read(OPEN)) if r[0] == name and len(r) == CELLS), None)
        gone = next((r for r in rows(log.read(DONE)) if r[0] == name and len(r) == 6 and not is_deleted(r)), None)
        if not here and not gone:
            raise ValueError(f"{name} is not on the backlog")
        said = by_owner(root, "delete", name, *(["--take-over"] if given.get("take_over") is True else []))
        kept = remembered({"kind": kind, "row": here or gone, "open": bool(here)})
        return {"text": f"{name} is deleted{said.partition('brings it back')[2]}", "undo": kept}
    kept = trash.drop(root, kind, name)
    if kind in ("skill", "role"):
        skills.sync(root)
    named = trash.still_named(root, name) if kind in trash.PLACES else []
    return {"text": "Deleted" + (f". Still named in {', '.join(named[:3])}" if named else ""), "undo": kept}


def restore(root, ident):
    until, entry = UNDO.pop(ident, (0, None)) if isinstance(ident, str) else (0, None)
    if entry and until < time.time():
        raise ValueError("this is deleted for good")
    entry = entry or trash.load(root, ident)
    if entry["kind"] == "item":
        row = entry["row"]
        if entry["open"]:
            state = row[STATUS] if row[STATUS].startswith("on hold") or row[STATUS] == "waits for owner" else "open"
            wanted = [f"--done-when={c}" for found in DONE_WHEN.findall(row[SUMMARY]) for c in found.split("; ")]
            said = by_owner(root, "add", f"--summary={plain(bare(row[SUMMARY]))}", f"--type={row[1]}", f"--priority={row[2]}", f"--where={plain(row[WHERE])}", f"--by={row[BY]}", f"--state={state}",
                            *wanted, *([] if state != "open" or row[STATUS] == "open" else ["--approved"])).splitlines()[0]
            said = f"{said.split()[0]} is back, with a new number"
        else:
            old = ended(row)
            made = by_owner(root, "add", f"--summary={old['summary']}", f"--type={row[1]}", "--priority=low", f"--where={old['where'] or 'not said'}", "--by=owner", *(f"--done-when={c}" for c in old["done_when"])).split()[0]
            by_owner(root, "change", made, f"--state={'dropped' if row[2] == 'dropped' else 'done'}", f"--reason={old['reason'] if row[2] == 'dropped' else 'put back by the owner'}")
            said = f"{made} is back, with a new number"
    else:
        trash.bring_back(root, entry)
        if entry["kind"] in ("skill", "role"):
            skills.sync(root)
        said = "It is back"
    trash.forget(root, ident)
    return said


def switch_skill(root, name, on):
    if not isinstance(name, str) or not (root / "Brain/skills" / name / "SKILL.md").is_file() or not skills.NAME.fullmatch(name):
        raise ValueError(f"there is no skill {name}")
    if name in skills.GATES and not on:
        raise ValueError(f"The rules of the Brain need {name}, so it stays on")
    options.switch_skill(name, on, root)
    skills.sync(root)
    return f"{name} is {'on' if on else 'off'}"


def update_now(root):
    done = subprocess.run([sys.executable, tool(root), "update"], cwd=root, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace")
    return (done.stdout or done.stderr).strip()


class Index:
    def __init__(self, root):
        self.root, self.lock, self.links, self.mark, self.looked, self.took = root, threading.Lock(), None, "", 0.0, 0.0

    def fresh(self, renew=False):
        with self.lock:
            begin = time.time()
            if not self.links or renew and begin - self.looked > max(LOOK_AGAIN, REST * self.took):
                scanned = code_map.scan(self.root)
                mark = code_map.mark(self.root)
                if mark != self.mark or not self.links:
                    self.links, self.mark = code_map.Map(self.root, scanned).linked(), mark
                self.looked, self.took = time.time(), time.time() - begin
            return self.links, self.mark


class Server(ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"
    daemon_threads = True

    def server_bind(self):
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def __init__(self, root, port):
        super().__init__(("127.0.0.1", port), Answer)
        self.root, self.key, self.stamp = root, facts(root).get("key") or secrets.token_urlsafe(24), stamp(root)
        self.seen, self.used, self.refreshed = 0.0, time.time(), 0.0
        self.names = {f"127.0.0.1:{self.server_port}", f"localhost:{self.server_port}"}
        self.work, self.watch = threading.Lock(), activity.Watch(root)
        self.index = Index(root)


class Answer(BaseHTTPRequestHandler):
    def log_message(self, *_):
        return

    def send(self, code, body, kind="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        for name, value in (("Content-Type", kind), ("Content-Length", str(len(data))), ("Cache-Control", "no-store"), ("Referrer-Policy", "no-referrer"), ("X-Frame-Options", "DENY"),
                            ("X-Content-Type-Options", "nosniff"), ("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; img-src data:")):
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    def allowed(self, given):
        return self.headers.get("Host") in self.server.names and hmac.compare_digest((given or "").encode("utf-8"), self.server.key.encode("utf-8"))

    def do_GET(self):
        try:
            self.read()
        except (ConnectionError, TimeoutError):
            return
        except Exception as error:
            self.send(500, {"error": f"{type(error).__name__}: {error}"})

    def came(self):
        self.server.seen = time.time()
        if facts(self.server.root).get("left"):
            remember(self.server.root, left=False)

    def agents(self):
        return agents_now(self.server.root, self.server.watch)

    def read(self):
        path, _, query = self.path.partition("?")
        if path == "/":
            given = next((p[4:] for p in query.split("&") if p.startswith("key=")), "")
            if not self.allowed(given):
                return self.send(403, "Open Brain/Hub.html in the project to come here.".encode(), "text/plain; charset=utf-8")
            self.server.used = time.time()
            self.came()
            return self.send(200, page(state(self.server.root), key=self.server.key, agents=part(self.agents, {})).encode("utf-8"), "text/html; charset=utf-8")
        if not self.allowed(self.headers.get("X-Hub-Key")):
            return self.send(403, {"error": "no access"})
        self.server.used = time.time()
        if path == "/api/alive":
            return self.send(200, {"stamp": self.server.stamp, "open": time.time() - self.server.seen < OPEN_FOR})
        if path == "/api/state":
            self.came()
            return self.send(200, state(self.server.root))
        if path == "/api/agents":
            self.came()
            return self.send(200, part(self.agents, {}))
        if path.startswith("/api/history/"):
            return self.send(200, {"events": activity.history(self.server.root, path.rsplit("/", 1)[1])})
        if path.startswith("/api/code"):
            return self.code(path[len("/api/code"):], {k: v[0] for k, v in urllib.parse.parse_qs(query).items()})
        return self.send(404, {"error": "not here"})

    def code(self, what, given):
        index = self.server.index
        try:
            if what == "/mark":
                return self.send(200, {"mark": index.fresh(renew=True)[1]})
            links, mark = index.fresh(renew=not what)
            found = {"": lambda: {"map": code_links.atlas(links), "mark": mark}, "/find": lambda: {"hits": code_links.search(links, given.get("q", "")[:300])},
                     "/way": lambda: code_links.way(links, given.get("a", ""), given.get("b", "")), "/part": lambda: code_links.detail(links, given.get("path", ""), int(given["n"]) if "n" in given else None)}.get(what)
        except ValueError as error:
            return self.send(400, {"error": str(error)})
        if not found:
            return self.send(404, {"error": "not here"})
        try:
            return self.send(200, found())
        except ValueError as error:
            return self.send(400, {"error": str(error)})

    def do_POST(self):
        if not self.allowed(self.headers.get("X-Hub-Key")):
            return self.send(403, {"error": "no access"})
        self.server.used = time.time()
        try:
            size = int(self.headers.get("Content-Length") or 0)
            if not 0 <= size <= 100_000:
                raise ValueError("too much text")
            given = json.loads(self.rfile.read(size) or b"{}")
            if not isinstance(given, dict):
                raise ValueError("an object is needed")
            said = self.act(given)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            return self.send(400, {"error": str(error)})
        if said is None:
            return self.send(404, {"error": "not here"})
        self.send(200, {"said": said, "state": state(self.server.root)} if self.path not in ("/api/stop", "/api/left") else {"said": said})
        if self.path == "/api/stop":
            threading.Thread(target=self.server.shutdown, daemon=True).start()

    def act(self, given):
        root = self.server.root
        if self.path == "/api/stop":
            return "stopped"
        if self.path == "/api/left":
            self.server.seen = 0.0
            remember(root, left=True)
            return "until later"
        with self.server.work:
            if self.path == "/api/setting":
                options.change(str(given.get("name")), given.get("value"), root)
                return "Saved"
            if self.path == "/api/approve":
                return approve(root, given.get("ids"))
            if self.path == "/api/item":
                return change(root, given)
            if self.path == "/api/again":
                return again(root, given.get("id"))
            if self.path == "/api/add":
                return add(root, given)
            if self.path == "/api/delete":
                return delete(root, given)
            if self.path == "/api/restore":
                return restore(root, given.get("id"))
            if self.path == "/api/skill":
                return switch_skill(root, given.get("name"), given.get("on") is True)
            if self.path == "/api/update":
                return update_now(root)
        return None


def care(server):
    root, last, tried = server.root, 0.0, 0.0
    while True:
        now = time.time()
        if now - server.used > IDLE or not (root / "Brain").is_dir():
            return server.shutdown()
        if now - last > SNAPSHOT:
            last = now
            snapshot(root)
        if now - server.seen < OPEN_FOR and now - server.refreshed > LIVE:
            server.refreshed = now
            with contextlib.suppress(Exception):
                share.Share(root, patience=share.QUICK).refresh(LIVE)
        if not quiet() and now - tried > updater.SOON and updater.mode(root) is not False and now - updater.record(root).get("checked", 0) > updater.EACH:
            tried = now
            with contextlib.suppress(Exception):
                subprocess.run([sys.executable, tool(root), "update", "--by-itself"], cwd=root, stdin=subprocess.DEVNULL, capture_output=True, timeout=900)
        with contextlib.suppress(OSError):
            if stamp(root) != server.stamp:
                server.again = True
                return server.shutdown()
        time.sleep(5)


def serve(root):
    server, known = None, facts(root).get("port") or 0
    for port in [known] * (SAME_PLACE if known else 0) + [0]:
        alive = ask(root, "/api/alive")
        if alive and alive["stamp"] == stamp(root):
            return 0
        with contextlib.suppress(OSError, OverflowError):
            server = Server(root, port)
            break
        time.sleep(0.25)
    if not server:
        return 1
    server.again = False
    remember(root, port=server.server_port, key=server.key, pid=os.getpid())
    threading.Thread(target=care, args=(server,), daemon=True).start()
    server.serve_forever(poll_interval=0.5)
    server.server_close()
    if server.again:
        detach(root, "hub", "--serve")
    return 0


def main(argv=None, root=ROOT):
    top = argparse.ArgumentParser(prog="brain.py hub", description="The page of this Brain for people: work, code, knowledge and settings")
    which = top.add_mutually_exclusive_group()
    which.add_argument("--no-open", action="store_true", help="only print the address")
    which.add_argument("--stop", action="store_true", help="stop the page on this computer")
    which.add_argument("--by-itself", action="store_true", help=argparse.SUPPRESS)
    which.add_argument("--ready", action="store_true", help=argparse.SUPPRESS)
    which.add_argument("--serve", action="store_true", help=argparse.SUPPRESS)
    a = top.parse_args(argv)
    root = main_root(root)
    if a.serve:
        return serve(root)
    if a.by_itself:
        return by_itself(root)
    if a.ready:
        return ready(root)
    if a.stop:
        print("stopped" if ask(root, "/api/stop", {}) else "it was not running")
        return 0
    alive = ensure(root)
    if not alive:
        print("The page could not start.", file=sys.stderr)
        return 1
    print(f"Brain Hub: {address(root)}\nYou can also open {PAGE} yourself.")
    if alive["open"]:
        print("It is open already.")
    elif not a.no_open and has_screen() and not quiet():
        webbrowser.open(address(root))
    return 0
