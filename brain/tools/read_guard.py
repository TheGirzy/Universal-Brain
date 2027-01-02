import json
import os
import re
import time
from pathlib import Path

import code_map
from backlog import home, tidy
from common import TOOL, config, guards, locked, read_json, write

LONG = 400
HEAVY = 12000
ROOM = 2600
SEARCHES = 3
FILES = 12
LOOKS = 150
DAYS = 7
PRINT = re.compile(r"^\s*(?:cat|type|bat|Get-Content|gc)\s+((?:-Raw\s+|-n\s+|-Path\s+|-Encoding\s+\S+\s+)*)(\"[^\"]+\"|'[^']+'|[^\s|;&<>]+)\s*((?:-Raw|-Encoding\s+\S+)?)\s*$", re.I)
SEARCH = re.compile(r"^\s*(?:git\s+grep|grep|rg|Select-String|sls)\b(.*)$", re.I | re.S)
RECURSIVE = re.compile(r"^\s*(?:git\s+grep|rg)\b|\s-(?:[A-Za-z]*[rR][A-Za-z]*|-recursive)\b|\*\*", re.I)
SHORT_ANSWER = re.compile(r"\s-(?:[A-Za-z]*[lLcqm][A-Za-z]*\d*|-files-with-matches|-count|-max-count\S*|-quiet|List|Quiet)\b")
NAMED = re.compile(r"(?<![\w./\\-])(?:\\b|\\<)?([A-Za-z_]\w{3,})(?:\\b|\\>)?(?![\w./\\*-])")
QUOTED = re.compile(r"\"([^\"]+)\"|'([^']+)'")


def place(state, session):
    return state / "reading" / re.sub(r"[^\w-]", "_", session)


def steps(command):
    return [re.sub(r"^\s*cd\s+(?:\"[^\"]*\"|'[^']*'|\S+)\s*$", "", part) for part in re.split(r"&&|\|\||;|\n", command)]


def moved_to(command, root):
    found = re.match(r"\s*cd\s+(?:\"([^\"]*)\"|'([^']*)'|(\S+))\s*(?:&&|;|\n)", command)
    where = next((g for g in found.groups() if g), "") if found else ""
    where = re.sub(r"^/([a-zA-Z])/", r"\1:/", where)
    return Path(root, where) if where else Path(root)


def printed(payload, root):
    data = payload.get("tool_input") or {}
    if payload.get("tool_name") == "Read":
        return [] if data.get("limit") or data.get("offset") else [Path(root, str(data.get("file_path") or ""))]
    command = str(data.get("command") or "")
    if "<<" in command:
        return []
    base = moved_to(command, root)
    return [base / re.sub(r"^/([a-zA-Z])/", r"\1:/", m[2].strip("\"'")) for part in steps(command) for m in [PRINT.match(part)] if m]


def searched(payload):
    data = payload.get("tool_input") or {}
    if payload.get("tool_name") == "Grep":
        text = str(data.get("pattern") or "")
        return [text] if data.get("output_mode") == "content" and not data.get("head_limit") and not os.path.splitext(str(data.get("path") or ""))[1] else []
    command, found = str(data.get("command") or ""), []
    for part in steps(command) if "<<" not in command else ():
        first, *after = re.split(r"(?<![\\\"'\w])\|(?!\|)", part)
        hit = SEARCH.match(first)
        if hit and not after and RECURSIVE.search(first) and not SHORT_ANSWER.search(first):
            quoted = QUOTED.search(hit[1])
            found.append(next(g for g in quoted.groups() if g) if quoted else next((w for w in hit[1].split() if not w.startswith("-")), ""))
    return found


def outline(root, path):
    name = tidy(path, root)
    extension = os.path.splitext(name)[1].lower()
    if extension not in code_map.LANGUAGE or name.startswith((".", "/")) or ":" in name or not path.is_file() or not HEAVY <= path.stat().st_size <= code_map.MAX_BYTES:
        return None
    text = path.read_text(encoding="utf-8", errors="replace")
    size = text.count("\n") + 1
    if size < LONG:
        return None
    defs = code_map.parsed(text, extension)["defs"]
    if len(defs) < 3:
        return None
    lines, room = [], ROOM
    for d in defs:
        line = f"{'  ' if d[5] else ''}{d[2]}-{d[3]} {d[1]} {d[0]}"
        room -= len(line) + 1
        if room < 0:
            lines.append(f"and {len(defs) - len(lines)} more: `{TOOL} map {name}`")
            break
        lines.append(line)
    return (f"{name} has {size} lines, about {len(text) // 3600}k tokens, and each later step pays for them again. These are its parts:\n" + "\n".join(lines) +
            f"\nRead the lines that you need (`sed -n '<from>,<to>p' {name}`, or offset and limit), or one part: `{TOOL} map --show <Name>`. "
            "Do you need the whole file? Do the same again; this check stops you once per file.")


def known_names(root, pattern):
    return [m[1] for part in re.split(r"\\?\|", pattern) for m in [NAMED.fullmatch(part.strip().strip("()"))] if m][:3]


def answer(root, names):
    the_map = code_map.Map(root)
    links = the_map.linked()
    found = [n for n in names if any(m[1] >= 0 for m in links.find(n)) and sum(n in v["used"] for v in the_map.files.values()) > 2]
    if not found:
        return None
    text = "\n\n".join(the_map.of_name(n, 8) for n in found)
    return ("The code map answers this with less to read:\n" + text[:ROOM] +
            f"\nOne part of the code: `{TOOL} map --show <Name>`. A question: `{TOOL} map --ask <words>`. Do you need the text of every hit? Do the same search again; this check stops you once per name.")


def refusal(root, payload, state):
    session = payload.get("session_id") or ""
    if payload.get("tool_name") not in ("Read", "Grep", "Bash", "PowerShell") or not session:
        return None
    full = place(state, session).with_suffix(".full")
    if full.exists():
        return None
    if guards(root).get("reading", True) is False:
        write(full, "")
        return None
    files, patterns = printed(payload, root), searched(payload)
    if not files and not patterns:
        return None
    path = place(state, session).with_suffix(".json")
    with locked(state) as held:
        if not held:
            return None
        try:
            memory = {"files": [], "names": [], "looks": 0, "stops": 0, **read_json(path, {})}
        except ValueError:
            memory = {"files": [], "names": [], "looks": 0, "stops": 0}
        said = None
        memory["looks"] += 1
        for file in files:
            key = str(file).replace("\\", "/").casefold()
            if key not in memory["files"] and len(memory["files"]) < FILES:
                said = outline(home(file, root), file)
                if said:
                    memory["files"].append(key)
                    break
        for pattern in patterns if not said and memory["stops"] < SEARCHES else ():
            names = [n for n in known_names(root, pattern) if n not in memory["names"]]
            said = answer(root, names) if names else None
            memory["names"] += names
            if said:
                memory["stops"] += 1
                break
        write(path, json.dumps(memory))
        if memory["looks"] >= LOOKS or memory["stops"] >= SEARCHES and len(memory["files"]) >= FILES:
            write(full, "")
        clean_up(path.parent)
    return said


def clean_up(folder):
    for old in folder.iterdir():
        if time.time() - old.stat().st_mtime > DAYS * 86400:
            old.unlink(missing_ok=True)
