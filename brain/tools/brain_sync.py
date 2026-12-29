import difflib
import json
import time

from common import safe_name, write

FIRST = ["Brain/RULES.md", "Brain/PROJECT.md"]
ENTRY = ["CLAUDE.md", "AGENTS.md", "GEMINI.md"]
RECORDS = {"BACKLOG.md", "BACKLOG-DONE.md", "CHANGELOG-ENV.md"}
BUDGET = 6000
KEEP_DAYS = 14


def watched(root):
    found = [root / e for e in ENTRY if (root / e).is_file()]
    for path in (root / "Brain").rglob("*.md"):
        parts = path.relative_to(root / "Brain").parts
        if parts[0] not in ("work", ".state", ".update") and path.name not in RECORDS:
            found.append(path)
    return sorted({p.relative_to(root).as_posix() for p in found})


def snapshot(root):
    snap = {}
    for rel in watched(root):
        try:
            snap[rel] = (root / rel).read_text(encoding="utf-8", errors="ignore")
        except OSError:
            pass
    return snap


def state_file(state, session):
    return state / f"{safe_name(session)}.json"


def load(state, session):
    try:
        return json.loads(state_file(state, session).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def prune(state, now):
    for f in state.glob("*.json"):
        try:
            if now - f.stat().st_mtime > KEEP_DAYS * 86400:
                f.unlink()
        except OSError:
            pass


def changes(old, new):
    order = sorted(set(old) | set(new), key=lambda p: (p not in FIRST, p))
    parts, skipped, used = [], [], 0
    for rel in order:
        a, b = old.get(rel), new.get(rel)
        if a == b:
            continue
        if b is None:
            parts.append(f"Removed: {rel}")
            continue
        lines = difflib.unified_diff((a or "").splitlines(), b.splitlines(), f"a/{rel}", f"b/{rel}", n=0, lineterm="")
        body = "\n".join(l for l in lines if not l.startswith("@@"))
        if used + len(body) > BUDGET:
            skipped.append(rel)
            continue
        used += len(body)
        parts.append(body)
    rules = [p for p in skipped if p in FIRST]
    others = [p for p in skipped if p not in FIRST]
    if rules:
        parts.append("Read these again now, they are the rules: " + ", ".join(rules))
    if others:
        parts.append("Also changed (read only if your task needs it): " + ", ".join(others))
    return "\n\n".join(parts)


def context(diff):
    return (
        "Brain update: the owner or another session changed these project rule or knowledge files since your last "
        "prompt. They replace your earlier copy. Apply them from now on, and read a whole file only when your task "
        "needs it. Mention the change to the owner only if it affects your current task.\n\n" + diff
    )


def news(root, state, session, fresh=False):
    new, old = snapshot(root), load(state, session)
    if new != old:
        write(state_file(state, session), json.dumps(new))
    if fresh:
        prune(state, time.time())
    if fresh or old is None:
        return None
    diff = changes(old, new)
    return context(diff) if diff else None
