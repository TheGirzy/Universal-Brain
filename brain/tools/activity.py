import contextlib
import json
import os
import re
import threading
import time
from collections import deque
from datetime import date, datetime
from pathlib import Path

from common import ROOT, config, git, state_dir

KEPT_DAYS = 14
PASSING = ("add", "approve", "change", "delete", "assign")
READ_DAYS = 3
SHORT = 200
TAIL = 400_000
STEPS = 40
FEED = 80
EVENTS = 6000
FRESH = 600
LONG_RUN = 3600
RECENT = 12 * 3600
REST_SHOWN = 4 * 3600
ENDED_SHOWN = 900
HELPER_SHOWN = 1800
SETTLE = 3
TOUCHED_EACH = 20
SILENT = ("SessionEnd", "SubagentStart", "SubagentStop", "Notification", "PermissionRequest", "Interrupt")
EDITING = {"Edit": "file_path", "Write": "file_path", "MultiEdit": "file_path", "NotebookEdit": "notebook_path"}
ASKING = ("AskUserQuestion", "ExitPlanMode", "request_user_input", "request_user_input_async")
PATCHED = re.compile(r"^\*\*\* (?:Add|Update|Delete) File: (.+)$", re.M)
WORD = re.compile(r"[A-Za-z][\w:.-]*")
MODELS = (("claude", "Anthropic"), ("gpt", "OpenAI"), ("codex", "OpenAI"), ("gemini", "Google"), ("grok", "xAI"), ("deepseek", "DeepSeek"), ("qwen", "Alibaba"), ("mistral", "Mistral"), ("llama", "Meta"))
CHANGES = ("add", "approve", "change", "delete", "assign", "start", "files", "stop", "done")


def folder(root):
    return state_dir(root) / "activity"


def watched(root):
    return config(root).get("track_agents", True) is not False


def short(text, size=SHORT):
    text = " ".join(str(text or "").split())
    return text if len(text) <= size else text[:size - 1].rstrip() + "…"


def request(text):
    text = re.sub(r"<([a-z_-]+)[^>]*>.*?</\1>", " ", str(text or ""), flags=re.S)
    return "" if text.lstrip().startswith("<") else short(text)


def inside(path, root):
    path = str(path or "").replace("\\", "/")
    if not re.match(r"/|[A-Za-z]:", path):
        return path
    for place, base in ((path, str(root)), (os.path.realpath(path), os.path.realpath(root))):
        place, base = place.replace("\\", "/"), base.replace("\\", "/").rstrip("/")
        if place.casefold().startswith(base.casefold() + "/"):
            return place[len(base) + 1:]
    return path.rsplit("/", 1)[-1]


def program(command):
    line = next((t for t in str(command or "").splitlines() if t.strip()), "").strip()
    line = re.sub(r"^(?:cd\s+(?:\"[^\"]*\"|'[^']*'|\S+)\s*(?:&&|;)\s*)+", "", line)
    words = [w for w in line.split() if not re.match(r"\w+=", w)]
    if not words:
        return "a command"
    first = re.sub(r"\.exe$", "", words[0].strip("\"'").replace("\\", "/").rsplit("/", 1)[-1])
    if not WORD.fullmatch(first):
        return "a command"
    name = words[1].strip("\"'").replace("\\", "/").rsplit("/", 1)[-1] if len(words) > 1 else ""
    return f"{first} {name}" if WORD.fullmatch(name) and len(name) < 30 else first


def question(data):
    asked = data.get("questions")
    first = asked[0] if isinstance(asked, list) and asked and isinstance(asked[0], dict) else {}
    return short(first.get("question") or first.get("title") or data.get("question") or "")


def step(tool, data, root):
    tool, data = str(tool or ""), data if isinstance(data, dict) else {}
    if tool in EDITING:
        return "edit", inside(data.get(EDITING[tool]), root)
    if tool == "apply_patch":
        given = data.get("command") or data.get("patch") or data.get("input") or ""
        return "edit", ", ".join(inside(p.strip(), root) for p in PATCHED.findall(given if isinstance(given, str) else "\n".join(map(str, given)))[:5])
    if tool in ("Bash", "PowerShell", "shell", "exec_command", "local_shell"):
        return "run", short(data.get("description") or program(data.get("command") or data.get("cmd")), 120)
    if tool in ("Read", "NotebookRead"):
        return "read", inside(data.get("file_path"), root)
    if tool in ("Grep", "Glob"):
        return "search", short(data.get("pattern"), 80)
    if tool in ("WebSearch", "WebFetch"):
        return "web", short(data.get("query") or re.sub(r"^\w+://([^/]+).*", r"\1", str(data.get("url") or "")), 80)
    if tool in ("Agent", "Task"):
        return "delegate", short(data.get("description"), 100)
    if tool in ASKING:
        return "ask", question(data)
    if tool == "Skill":
        return "read", f"skill {short(data.get('skill'), 60)}"
    if tool.startswith("mcp__"):
        server, _, name = tool[5:].partition("__")
        return "use", short(f"{server}: {name.replace('_', ' ')}", 80)
    return "use", "code" if tool == "exec" else tool.replace("_", " ")


def put(root, event):
    place = folder(root)
    place.mkdir(parents=True, exist_ok=True)
    line = json.dumps({"t": round(time.time(), 2), **{k: v for k, v in event.items() if v not in (None, "", [])}}, ensure_ascii=False, separators=(",", ":"))
    with open(place / f"{date.today().isoformat()}.jsonl", "ab") as log:
        log.write(line.encode("utf-8") + b"\n")


def clean_up(root):
    for path in sorted(folder(root).glob("*.jsonl"))[:-KEPT_DAYS]:
        with contextlib.suppress(OSError):
            path.unlink()


def of_hook(root, client, payload):
    event, tool = payload.get("hook_event_name"), payload.get("tool_name")
    if event == "PreToolUse":
        kind, text = step(tool, payload.get("tool_input"), root)
        return {"k": kind, "x": text}
    if event == "PermissionRequest":
        return {"k": "needs", "x": "Permission to " + {"edit": "edit ", "run": "run: "}.get(step(tool, {}, root)[0], "use ") + (step(tool, payload.get("tool_input"), root)[1] or "a tool")}
    if event == "Stop":
        busy = payload.get("background_tasks")
        return {"k": "rest", "x": short(payload.get("last_assistant_message")), "b": len(busy) if isinstance(busy, list) else None}
    kinds = {"SessionStart": ("began", ""), "UserPromptSubmit": ("asked", request(payload.get("prompt"))), "Notification": ("needs", short(payload.get("message"))),
             "Interrupt": ("rest", "Interrupted"), "SubagentStart": ("helper", ""), "SubagentStop": ("helped", ""), "SessionEnd": ("ended", "")}
    if event not in kinds or event == "SessionStart" and payload.get("source") == "compact":
        return None
    return dict(zip(("k", "x"), kinds[event]))


def hook(root, client, payload):
    with contextlib.suppress(Exception):
        found = of_hook(root, client, payload) if payload.get("session_id") and watched(root) else None
        if not found:
            return
        model = payload.get("model")
        whole = found["k"] in ("began", "asked")
        put(root, {"s": payload["session_id"], "c": client, **found, "m": model.get("id") if isinstance(model, dict) else model, "p": payload.get("transcript_path") if whole else None,
                   "g": payload.get("agent_id"), "r": payload.get("agent_type") if payload.get("agent_id") else None})
        if found["k"] == "began":
            clean_up(root)


def command(root, a, session):
    with contextlib.suppress(Exception):
        if a.command not in CHANGES or not watched(root):
            return
        given = vars(a)
        ids = given.get("id") or given.get("made")
        text = {"add": given.get("summary"), "done": given.get("summary"), "stop": given.get("left"), "assign": given.get("to"), "files": ", ".join(given.get("paths") or [])}.get(a.command)
        if a.command == "change":
            text = ", ".join(str(given[name]) for name in ("type", "priority", "state") if given.get(name))
            parts = {"the text": ("summary", "where", "done_when"), "who it is for": ("to",), "the order": ("above", "below")}
            text = ", ".join(filter(None, [text, *(part for part, names in parts.items() if any(given.get(name) is not None for name in names))]))
        who = given.get("agent") or (given.get("by") if a.command == "add" else "owner")
        for ident in ids if isinstance(ids, list) else [ids]:
            put(root, {"s": None if who == "owner" else session, "a": who, "k": a.command, "i": ident, "x": short(text)})


def erase(root, idents):
    for path in folder(root).glob("*.jsonl"):
        with contextlib.suppress(OSError), open(path, "r+b") as log:
            at = 0
            for line in log.read().splitlines(keepends=True):
                with contextlib.suppress(ValueError, AttributeError):
                    event = json.loads(line)
                    if event.get("i") in idents and event.pop("x", ""):
                        log.seek(at)
                        log.write(json.dumps(event, ensure_ascii=False, separators=(",", ":")).encode("utf-8").ljust(len(line) - 1))
                at += len(line)


def hello(root, agent, client, model, session=None):
    with contextlib.suppress(Exception):
        if watched(root):
            put(root, {"s": session, "a": agent, "c": client, "k": "began", "m": model})


def history(root, ident):
    found, sign = [], f'"i":{json.dumps(str(ident))}'
    for path in sorted(folder(root).glob("*.jsonl")):
        with contextlib.suppress(OSError):
            for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
                with contextlib.suppress(ValueError):
                    event = json.loads(line) if sign in line else None
                    if event and event.get("i") == ident:
                        found.append({"t": event.get("t", 0), "who": event.get("a", ""), "k": event.get("k", ""), "x": event.get("x", "")})
    return found[-STEPS:][::-1]


def moment(text):
    try:
        return datetime.fromisoformat(str(text).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def last_lines(path):
    with open(path, "rb") as chat:
        size = chat.seek(0, os.SEEK_END)
        chat.seek(max(0, size - TAIL))
        text = chat.read().decode("utf-8", "ignore")
    return text.split("\n")[1 if size > TAIL else 0:]


def claude_line(entry, found, root):
    message, when = entry.get("message"), moment(entry.get("timestamp"))
    if not isinstance(message, dict) or not when or entry.get("isSidechain"):
        return
    parts = message.get("content")
    parts = parts if isinstance(parts, list) else [{"type": "text", "text": parts}]
    found["last"] = max(found["last"], when)
    if entry.get("type") == "user":
        text = " ".join(str(p.get("text")) for p in parts if isinstance(p, dict) and p.get("type") == "text")
        found["stopped"] = "[Request interrupted by user" in text
        return
    if str(message.get("model") or "").startswith("<"):
        return
    found["stopped"], found["model"] = False, message.get("model") or found["model"]
    used = message.get("usage") or {}
    found["context"] = sum(used.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")) or found["context"]
    for part in parts:
        if part.get("type") == "tool_use":
            kind, text = step(part.get("name"), part.get("input"), root)
            found["steps"].append([when, kind, text])
        elif part.get("type") == "text" and str(part.get("text") or "").strip():
            found["said"] = short(part["text"])


def codex_line(entry, found, root):
    data, when = entry.get("payload"), moment(entry.get("timestamp"))
    if not isinstance(data, dict) or not when:
        return
    kind = data.get("type")
    found["last"] = max(found["last"], when)
    if entry.get("type") == "turn_context":
        found["model"] = data.get("model") or found["model"]
    elif kind in ("function_call", "custom_tool_call", "local_shell_call"):
        found["stopped"] = False
        given = data.get("arguments") or data.get("input") or data.get("action")
        with contextlib.suppress(ValueError, TypeError):
            given = json.loads(given)
        name = f"{data['namespace']}__{data.get('name')}" if str(data.get("namespace") or "").startswith("mcp__") else data.get("name") or "shell"
        found["steps"].append([when, *step(name, given if isinstance(given, dict) else {"input": given}, root)])
    elif kind == "token_count":
        used = ((data.get("info") or {}).get("last_token_usage") or {}).get("input_tokens")
        found["context"] = used or found["context"]
    elif kind == "task_complete":
        found["said"] = short(data.get("last_agent_message")) or found["said"]
    elif kind == "turn_aborted":
        found["stopped"] = True


def chat(path, root):
    found = {"last": 0.0, "steps": [], "model": "", "context": 0, "said": "", "stopped": False}
    for line in last_lines(path):
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict):
            with contextlib.suppress(AttributeError, TypeError, KeyError):
                (codex_line if "payload" in entry else claude_line)(entry, found, root)
    found["steps"] = found["steps"][-STEPS:]
    return found


def company(client, model, agent):
    for text in (model, client, agent):
        for sign, name in MODELS:
            if sign in str(text or "").lower():
                return name
    return ""


class Watch:
    def __init__(self, root=ROOT):
        self.root, self.read, self.sessions, self.events = Path(root), {}, {}, deque(maxlen=EVENTS)
        self.chats, self.changed, self.lock = {}, (0.0, []), threading.Lock()

    def session(self, event):
        key = event.get("s") or (f"agent:{event['a']}" if event.get("a") and event["a"] not in ("owner", "brain") else None)
        if not key:
            return None
        known = self.sessions.get(key)
        if known and known["agent"] and event.get("a") and event["a"] not in ("owner", "brain", known["agent"]):
            key = f"agent:{event['a']}"
        if key.startswith("agent:") and key not in self.sessions:
            if event["k"] in PASSING:
                return None
            key = next((i for i, m in self.sessions.items() if event["a"] in (m["agent"], f"{m['client']}-{i[:6]}")), key)
        return self.sessions.setdefault(key, {"id": key, "client": "", "agent": "", "model": "", "began": event["t"], "seen": 0, "state": "began", "at": event["t"], "doing": None, "asked": "", "said": "", "needs": "",
                                             "busy": 0, "helpers": {}, "edits": 0, "files": [], "chat": "", "steps": [], "hooked": False})

    def take(self, event):
        for old in self.events if event["k"] == "delete" else ():
            if old.get("i") == event.get("i"):
                old.pop("x", None)
        self.events.append(event)
        mine, kind, text, when = self.session(event), event["k"], event.get("x", ""), event["t"]
        if not mine:
            return
        mine["seen"] = when
        for name, key in (("client", "c"), ("agent", "a"), ("chat", "p")):
            mine[name] = event.get(key) or mine[name]
        if event.get("m") and not event.get("g"):
            mine["model"] = event["m"]
        mine["hooked"] = mine["hooked"] or not event.get("a")
        if kind in CHANGES:
            if not mine["hooked"]:
                mine.update(state="rest" if kind in ("done", "stop") else "works", at=when)
            return
        if kind in ("helper", "helped"):
            if kind == "helper":
                mine["helpers"][event.get("g", "")] = [event.get("r") or "helper", when]
            else:
                mine["helpers"].pop(event.get("g", ""), None)
            return
        if event.get("g") in mine["helpers"]:
            mine["helpers"][event["g"]][1] = when
        mine["at"] = when
        if kind in ("began", "ended", "rest"):
            mine["state"], mine["needs"] = kind, ""
            mine["busy"] = event.get("b") or 0
            mine["said"] = text or mine["said"] if kind == "rest" else mine["said"]
            if kind == "ended":
                mine["helpers"] = {}
        elif kind in ("needs", "ask"):
            mine["state"], mine["needs"] = "needs", text or ("It asks you something" if kind == "ask" else "It needs you")
        elif kind == "asked":
            mine.update(state="works", needs="", asked=text or mine["asked"], doing=None)
        else:
            mine.update(state="works", needs="", doing=[when, kind, text])
            mine["steps"] = [*mine["steps"], [when, kind, text]][-STEPS:]
            if kind == "edit" and text:
                mine["edits"] += 1
                mine["files"] = [*(f for f in mine["files"] if f not in text.split(", ")), *text.split(", ")][-30:]

    def renew(self):
        for path in sorted(folder(self.root).glob("*.jsonl"))[-READ_DAYS:]:
            start = self.read.get(path.name, 0)
            with contextlib.suppress(OSError):
                with open(path, "rb") as log:
                    log.seek(start)
                    fresh = log.read()
                whole = fresh.rfind(b"\n") + 1
                self.read[path.name] = start + whole
                for line in fresh[:whole].splitlines():
                    with contextlib.suppress(ValueError, KeyError, TypeError, AttributeError):
                        self.take(json.loads(line))

    def talk(self, mine):
        path = mine["chat"]
        try:
            facts = os.stat(path) if path else None
        except OSError:
            facts = None
        if not facts:
            return None
        mark, known = (facts.st_mtime_ns, facts.st_size), self.chats.get(path)
        if not known or known[0] != mark:
            try:
                known = self.chats[path] = (mark, chat(path, self.root))
            except OSError:
                return None
        return known[1]

    def helpers_sign(self, mine):
        place, newest = Path(mine["chat"]).with_suffix("") / "subagents" if mine["chat"] else None, 0.0
        if mine["helpers"] and place:
            with contextlib.suppress(OSError):
                newest = max((p.stat().st_mtime for p in place.glob("*.jsonl")), default=0.0)
        return newest

    def status(self, mine, said, now):
        state, seen = mine["state"], mine["seen"]
        if state == "ended":
            return "ended", seen
        if said:
            seen = max(seen, min(said["last"], now))
            if said["stopped"] and said["last"] >= mine["at"] - SETTLE:
                return "waiting", seen
            if state in ("needs", "rest") and said["last"] > mine["at"] + SETTLE:
                state = "works"
        seen = max(seen, min(self.helpers_sign(mine), now))
        if state == "needs":
            return "needs", seen
        if state in ("began", "rest") and not mine["busy"]:
            return "waiting", seen
        long = mine["busy"] or mine["doing"] and mine["doing"][1] in ("run", "delegate")
        return "working" if now - seen < (LONG_RUN if long else FRESH) else "quiet", seen

    def touched(self, files, covers):
        if time.time() - self.changed[0] > TOUCHED_EACH:
            listed = [*git(self.root, "diff", "--name-only", "-z", "HEAD").split("\0"), *git(self.root, "ls-files", "-o", "--exclude-standard", "-z").split("\0")]
            found = []
            for name in listed:
                with contextlib.suppress(OSError):
                    if name:
                        found.append((os.stat(self.root / name).st_mtime, name))
            self.changed = (time.time(), sorted(found, reverse=True))
        return next(([when, "edit", name] for when, name in self.changed[1] if any(covers(pattern, name) for pattern in files)), None)

    def look(self, claims, names, covers, now=None):
        with self.lock:
            return self.overview(claims, names, covers, now or time.time())

    def overview(self, claims, names, covers, now):
        self.renew()
        agents, used = [], set()
        own = {m["agent"]: m["id"] for m in self.sessions.values() if m["agent"]}
        for mine in self.sessions.values():
            held = [i for i, c in claims.items() if not c["away"] and (own[c["agent"]] == mine["id"] if c["agent"] in own else c["session"] and c["session"] == mine["id"] or c["agent"] and c["agent"] == names(mine["client"], mine["id"]))]
            used.update(held)
            if now - mine["seen"] > RECENT and not held:
                continue
            said = self.talk(mine)
            state, seen = self.status(mine, said, now)
            if now - seen > {"ended": ENDED_SHOWN, "waiting": REST_SHOWN}.get(state, RECENT) and not held:
                continue
            steps = said["steps"] if said and said["steps"] else mine["steps"]
            doing = max((s for s in (steps[-1] if steps else None, mine["doing"]) if s), key=lambda s: s[0], default=None)
            if not mine["hooked"] and held:
                doing = self.touched([f for i in held for f in claims[i]["files"]], covers)
                seen = max(seen, doing[0] if doing else 0)
                state = "working" if now - seen < FRESH else "quiet"
            model = (said and said["model"]) or mine["model"]
            agents.append({"id": mine["id"], "name": mine["agent"] or names(mine["client"], mine["id"]), "client": mine["client"], "model": model, "company": company(mine["client"], model, mine["agent"]),
                           "state": state, "seen": seen, "began": mine["began"], "doing": doing, "asked": mine["asked"], "said": (said and said["said"]) or mine["said"], "needs": mine["needs"] if state == "needs" else "",
                           "interrupted": bool(state == "waiting" and said and said["stopped"]), "busy": mine["busy"], "helpers": [h for h, when in mine["helpers"].values() if now - when < HELPER_SHOWN],
                           "edits": mine["edits"], "files": mine["files"][::-1], "context": said["context"] if said else 0, "steps": steps[::-1], "items": held, "away": False, "hooks": mine["hooked"]})
        for ident, claim in claims.items():
            if ident in used or claim["agent"] == "owner":
                continue
            known = next((a for a in agents if a["name"] == claim["agent"] and a["away"] == claim["away"]), None)
            if known:
                known["items"].append(ident)
                continue
            doing = None if claim["away"] else self.touched(claim["files"], covers)
            began = time.mktime(time.strptime(claim["since"], "%Y-%m-%d %H:%M"))
            seen = max(began, claim["sign"], doing[0] if doing else 0)
            agents.append({"id": f"claim:{claim['agent']}:{claim['away']}", "name": claim["agent"], "client": "", "model": "", "company": company("", "", claim["agent"]), "state": "away" if claim["away"] else "working" if now - seen < FRESH else "quiet",
                           "seen": seen, "began": began, "doing": doing, "asked": "", "said": "", "needs": "", "interrupted": False, "busy": 0, "helpers": [], "edits": 0, "files": claim["files"], "context": 0, "steps": [], "items": [ident],
                           "away": claim["away"], "hooks": False})
        rank = ("needs", "working", "quiet", "waiting", "away", "ended")
        agents.sort(key=lambda a: (rank.index(a["state"]), -a["seen"] if a["state"] != "working" else a["began"]))
        return {"agents": agents, "feed": self.feed(names), "on": watched(self.root)}

    def feed(self, names):
        out = []
        for event in reversed(self.events):
            if event["k"] in ("read", "search", "web", "helper", "helped", "began") or event.get("g"):
                continue
            mine = self.sessions.get(event.get("s") or f"agent:{event.get('a')}", {})
            who = event.get("a") or mine.get("agent") or names(mine.get("client", ""), event.get("s") or "")
            last = out[-1] if out else None
            if last and (last["who"], last["k"], last["x"], last["i"]) == (who, event["k"], event.get("x", ""), event.get("i", "")):
                last["n"] += 1
                continue
            out.append({"t": event["t"], "who": who, "company": company(mine.get("client"), mine.get("model"), who), "k": event["k"], "x": event.get("x", ""), "i": event.get("i", ""), "n": 1})
            if len(out) >= FEED:
                break
        return out
