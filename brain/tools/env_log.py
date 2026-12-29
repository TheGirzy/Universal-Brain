import datetime
import json
import os
import re
import time
from operator import itemgetter
from pathlib import Path

from common import config, state_dir, write

LOG = "Brain/CHANGELOG-ENV.md"
WORKAROUNDS = "Brain/WORKAROUNDS.md"
EVALS = "Brain/tests/MODEL-RESULTS.md"
MODEL = "Claude model"
CLIENT = "Claude Code"
REMIND_DAYS = 7
PRACTICE_DAYS = 30
LOOKED_UP = "Best practices"
ASKED = "best-practices"
TAIL = 300_000
RECENT = 3 * 86400
NEWEST = 50
LABEL = re.compile(r"\[(W\d{2,})\]")


def clean(value):
    return re.sub(r"[^\w .,+()/@-]", "_", str(value), flags=re.ASCII).strip() or "unknown"


def package_version(value):
    if not isinstance(value, str):
        value = value.get("version", "set") if isinstance(value, dict) else "set"
    if "#" in value:
        return value.rsplit("#", 1)[1]
    if value.startswith(("file:", "link:", "workspace:")):
        return "local"
    return "url" if "://" in value else value


def read(path):
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def table(text):
    rows = []
    for line in text.splitlines():
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if not set("".join(cells)) <= set("-: "):
                rows.append(cells)
    return rows[1:]


def history(root):
    seen = {}
    for cells in table(read(root / LOG)):
        if len(cells) >= 4:
            seen.setdefault(cells[1], []).append(cells[3])
    return seen


def watched_versions(root):
    found = {}
    for item in config(root).get("watch", []):
        text = read(root / item.get("file", ""))
        if not text:
            continue
        if item.get("pattern"):
            hit = re.search(item["pattern"], text, re.M)
            if hit:
                found[item["name"]] = hit[1]
            continue
        try:
            part = json.loads(text)
            for key in item.get("path", []):
                part = part[key]
        except (ValueError, KeyError, TypeError):
            continue
        skipped = tuple(item.get("skip", []))
        for name, version in part.items() if isinstance(part, dict) else ():
            if not (skipped and name.startswith(skipped)):
                found[f"{item['name']} {name}"] = package_version(version)
    return found


def tail(path):
    with open(path, "rb") as f:
        f.seek(max(0, os.path.getsize(path) - TAIL))
        return f.read().decode("utf-8", errors="ignore").splitlines()


def chat_models(path):
    found = []
    try:
        lines = tail(path)
    except OSError:
        return found
    for line in lines:
        if '"assistant"' not in line or '"model"' not in line:
            continue
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        message = entry.get("message") if isinstance(entry, dict) else None
        model = message.get("model") if isinstance(message, dict) else None
        if isinstance(model, str) and model.startswith("claude-") and not entry.get("isSidechain"):
            found.append(model)
    return list(dict.fromkeys(found))


def recent_models(data, now):
    chat = data.get("transcript_path")
    folder = Path(chat).parent if chat else None
    chats = []
    for path in folder.glob("*.jsonl") if folder and folder.is_dir() else []:
        try:
            chats.append((path.stat().st_mtime, path))
        except OSError:
            continue
    chats = [path for when, path in sorted(chats, key=itemgetter(0), reverse=True)[:NEWEST] if now - when < RECENT]
    return sorted({model for path in chats for model in chat_models(path)}, key=natural)


def natural(value):
    return [(0, int(p), "") if p.isdigit() else (1, 0, p) for p in re.split(r"(\d+)", value) if p]


def session_versions(data, client, env=os.environ, now=None):
    found = {}
    model = data.get("model")
    model = model.get("id") if isinstance(model, dict) else model
    if isinstance(model, str) and model:
        found[MODEL if client == "claude" else f"{client.title()} model"] = re.sub(r"\[.*\]$", "", model)
    agent = re.match(r"claude-code_(\d+)-(\d+)-(\d+)", env.get("AI_AGENT", ""))
    if client == "claude" and agent:
        found[CLIENT] = ".".join(agent.groups())
    if client == "claude":
        models = recent_models(data, now or time.time())
        found.update({MODEL: [m for m in models if m != found.get(MODEL)] + ([found[MODEL]] if MODEL in found else [])} if models else {})
    return found


def model_now(root, data, client):
    found = session_versions({"model": data.get("model")}, client, {})
    if not found and client == "claude" and data.get("transcript_path"):
        found = {MODEL: chat_models(data["transcript_path"])}
    seen = history(root)
    return {name: value for name, value in found.items() if any(clean(v) not in seen.get(clean(name), []) for v in listed(value))}


def listed(value):
    return value if isinstance(value, list) else [value]


def new_rows(root, single, sessions, day):
    seen, rows = history(root), []
    for name, value in ((clean(n), clean(v)) for n, v in single.items()):
        before = seen.get(name, [])
        if not before or before[-1] != value:
            rows.append((day, name, before[-1] if before else "-", value))
    for name, value in ((clean(n), clean(v)) for n, values in sessions.items() for v in listed(values)):
        before = seen.setdefault(name, [])
        if value not in before:
            rows.append((day, name, before[-1] if before else "-", value))
            before.append(value)
    for item in config(root).get("watch", []):
        prefix = clean(item["name"]) + " "
        now = {clean(n) for n in single if clean(n).startswith(prefix)}
        if item.get("path") and now:
            rows += [(day, n, v[-1], "removed") for n, v in seen.items() if n.startswith(prefix) and n not in now and v[-1] != "removed"]
    return rows


def append(root, rows):
    path = root / LOG
    text = path.read_text(encoding="utf-8")
    lines = "".join(f"| {' | '.join(row)} |\n" for row in rows)
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write(("" if text.endswith("\n") else "\n") + lines)


def is_model(name):
    return name.lower().endswith(" model")


def workarounds(root):
    return [dict(zip(("id", "rule", "why", "made_for", "retest"), cells)) for cells in table(read(root / WORKAROUNDS)) if len(cells) >= 5]


def made_for(item, names):
    pairs = []
    for part in item["made_for"].split(";"):
        part = part.strip()
        name = next((n for n in sorted(names, key=len, reverse=True) if part.startswith(n + " ")), None)
        pairs.append((name, part[len(name) + 1:] if name else part))
    return pairs


def matches(value, prefix):
    return value == prefix or value.startswith(prefix + ".")


def due(root):
    seen = history(root)
    latest = {name: values[-1] for name, values in seen.items()}
    tested = {cells[1] for cells in table(read(root / EVALS)) if len(cells) > 1}
    items = [f"Fit check: no result for {name} {latest[name]} (Brain/tests/MODEL-EVAL.md)"
             for name in sorted(latest) if is_model(name) and len(seen) and latest[name] not in tested]
    for item in workarounds(root):
        pairs = [(n, v) for n, v in made_for(item, latest) if n]
        covered = {n for n, v in pairs if matches(latest[n], v)}
        changed = [f"{n} {latest[n]}" for n in dict.fromkeys(n for n, _ in pairs) if n not in covered]
        if changed:
            items.append(f"{item['id']} ({item['rule']}): made for {item['made_for']}, now {', '.join(changed)}")
    return items


def problems(root):
    listed, used = [item["id"] for item in workarounds(root)], set()
    for path in (root / "Brain").rglob("*.md"):
        inside = path.relative_to(root / "Brain").parts
        if inside[0] not in ("work", ".state", ".update") and path.name not in ("WORKAROUNDS.md", "BACKLOG.md", "BACKLOG-DONE.md"):
            used |= set(LABEL.findall(read(path)))
    out = [f"{i}: listed twice" for i in sorted({i for i in listed if listed.count(i) > 1})]
    out += [f"{i}: no rule carries this label" for i in listed if i not in used]
    out += [f"{i}: label without a row in {WORKAROUNDS}" for i in sorted(used - set(listed))]
    return out


def record(root, sessions, now=None):
    if not (root / LOG).is_file():
        return []
    day = datetime.date.fromtimestamp(now or time.time()).isoformat()
    rows = new_rows(root, watched_versions(root), sessions, day)
    if rows:
        append(root, rows)
    return rows


def practice_days(root):
    days = config(root).get("best_practices_days", PRACTICE_DAYS)
    return days if type(days) is int and days > 0 else 0


def practices_due(root, done, now=None):
    logged = table(read(root / LOG))
    dates = [cells[3] for cells in logged if len(cells) >= 4 and cells[1] == LOOKED_UP] or [cells[0] for cells in logged[:1]]
    dates += [cells[3][:10] for cells in done if len(cells) == 6 and cells[1] == "check" and cells[4].casefold().startswith(LOOKED_UP.casefold())]
    dates += [read(state_dir(root) / ASKED).strip() or "0"]
    known = [d for d in dates if re.fullmatch(r"\d{4}-\d\d-\d\d", d)]
    try:
        return not known or (datetime.date.fromtimestamp(now or time.time()) - datetime.date.fromisoformat(max(known))).days >= practice_days(root)
    except ValueError:
        return False


def practices_asked(root, now=None):
    day = datetime.date.fromtimestamp(now or time.time()).isoformat()
    before = history(root).get(LOOKED_UP, ["-"])[-1]
    if before != day:
        append(root, [(day, LOOKED_UP, before, day)])
    write(state_dir(root) / ASKED, day)


def due_notice(root, state, rows, now=None):
    now, items = now or time.time(), due(root)
    mark = Path(state) / "due_notice"
    last = mark.stat().st_mtime if mark.exists() else 0
    changed = [f"{name} {before} -> {value}" for _, name, before, value in rows if before != "-"]
    if not items or not (changed or now - last > REMIND_DAYS * 86400):
        return None
    mark.parent.mkdir(parents=True, exist_ok=True)
    mark.touch()
    os.utime(mark, (now, now))
    lead = f"The setup changed: {'; '.join(changed)}. " if changed else ""
    return (f"{lead}{len(items)} check(s) of the Brain are due (`due` lists them; how: Brain/WORKAROUNDS.md). "
            "This does not change your task. Tell the owner in one line at the end of your next reply.")
