import json
import re
import time
from collections import Counter
from pathlib import Path

from common import paths_of

KEEP_DAYS = 14
SHELLS = ("Bash", "PowerShell")
EDITS = ("Edit", "Write", "MultiEdit")
READERS = ("Read", *SHELLS)
SKILL_FILE = re.compile(r"\bBrain/+skills/+([\w-]+)/+SKILL\.md")


def rules_of(root):
    found, off = [], paths_of(root, "skills_off")
    for path in sorted((Path(root) / "Brain/skills").glob("*/trigger.txt")):
        if path.parent.name in off:
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                found.append((path.parent.name, *[part.strip() for part in (line.split(";", 2) + ["", ""])[:3]]))
    return found


def needed(payload, rules):
    tool, data = payload.get("tool_name", ""), payload.get("tool_input") or {}
    path = str(data.get("file_path", "")).replace("\\", "/")
    command = str(data.get("command", ""))
    found = []
    for skill, kind, _, pattern in rules:
        hit = (kind == "tool" and re.fullmatch(pattern, tool) or kind == "file" and tool in EDITS and re.search(pattern, path)
               or kind == "command" and tool in SHELLS and re.search(pattern, command))
        if hit and skill not in found:
            found.append(skill)
    return found


def transcript(payload):
    log = Path(payload["transcript_path"])
    agent = payload.get("agent_id")
    return next(log.with_suffix("").rglob(f"agent-{agent}.jsonl"), None) if agent else log


def skills_read(log):
    found = set()
    if log is None or not log.is_file():
        return found
    with open(log, "rb") as lines:
        for line in lines:
            if b"SKILL.md" not in line or b'"tool_use"' not in line:
                continue
            content = (json.loads(line).get("message") or {}).get("content")
            for part in content if isinstance(content, list) else []:
                if part.get("type") == "tool_use" and part.get("name") in READERS:
                    data = part.get("input") or {}
                    found.update(SKILL_FILE.findall(str(data.get("file_path") or data.get("command") or "").replace("\\", "/")))
    return found


def mark_file(state, session, agent, skill):
    return state / f"{session}.{agent}.{skill}"


def mark(state, session, agent, skill, result):
    mark_file(state, session, agent, skill).write_text(result, encoding="utf-8")


def prune(state):
    for old in state.iterdir():
        if time.time() - old.stat().st_mtime > KEEP_DAYS * 86400:
            old.unlink(missing_ok=True)


def missing_skill(payload, root, state):
    session, agent = payload.get("session_id") or "", payload.get("agent_id") or ""
    log = payload.get("transcript_path")
    if not session or not log:
        return None
    waiting = [s for s in needed(payload, rules_of(root)) if not mark_file(state, session, agent, s).exists()]
    if not waiting:
        return None
    state.mkdir(parents=True, exist_ok=True)
    prune(state)
    read = skills_read(transcript(payload))
    missing = [s for s in waiting if s not in read]
    for skill in waiting:
        mark(state, session, agent, skill, "missed" if skill in missing else "read")
    if not missing:
        return None
    files = " and ".join(f"Brain/skills/{s}/SKILL.md" for s in missing)
    return f"You have not read the skill for this work yet. Read {files} in full, then do this action again in line with it. This check stops you only once."


def problems(root):
    found, names = [], {p.parent.name for p in (Path(root) / "Brain/skills").glob("*/SKILL.md")}
    for skill, kind, word, pattern in rules_of(root):
        if skill not in names:
            found.append(f"{skill}: trigger.txt without a SKILL.md")
        elif kind == "none":
            if not pattern:
                found.append(f"{skill}: `none` in trigger.txt needs a reason: none;;<reason>")
        elif kind not in ("tool", "file", "command", "task"):
            found.append(f"{skill}: unknown kind {kind} in trigger.txt; use tool, file, command, task or none")
        elif not pattern or not word and kind != "task":
            found.append(f"{skill}: a line of trigger.txt is `kind;word;pattern`")
        else:
            try:
                re.compile(pattern)
            except re.error as error:
                found.append(f"{skill}: faulty pattern, {error}")
    return found


def report(state):
    count = Counter((path.name.rsplit(".", 1)[1], path.read_text(encoding="utf-8")) for path in state.glob("*.*.*"))
    return [f"{skill}: {count[skill, 'read']} agents had read it, {count[skill, 'missed']} were stopped" for skill in sorted({s for s, _ in count})]
