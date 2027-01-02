import base64
import hashlib
import json
import re
import secrets
import shutil
import time
from pathlib import Path

import updater
from common import state_dir, write

KEPT = 60
DAYS = 30
BIGGEST = 20_000_000
TABLES = {"lesson": ("Brain/LESSONS.md", 1), "decision": ("Brain/decisions/DECISIONS.md", 1), "model": ("Brain/CHANGELOG-ENV.md", 1)}
PLACES = {"skill": "Brain/skills/{}", "role": "Brain/roles/{}.md", "pipeline": "Brain/pipelines/{}"}
NAME = re.compile(r"[\w-]+")
ENTRY = re.compile(r"\d+-[0-9a-f]{6}")


def folder(root):
    return state_dir(root) / "trash"


def key(line):
    return hashlib.sha1(line.strip().encode("utf-8")).hexdigest()[:12]


def cells(line):
    return [c.strip() for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


def keys(root, kind):
    path = Path(root) / TABLES[kind][0]
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    return [key(line) for line in lines if line.startswith("|") and not set(line) <= set("|-: ")][1:]


def keep(root, kind, title, **more):
    now = time.time()
    ident = f"{int(now * 1000)}-{secrets.token_hex(3)}"
    write(folder(root) / f"{ident}.json", json.dumps({"id": ident, "kind": kind, "title": title, "at": now, **more}, ensure_ascii=False))
    old = sorted(folder(root).glob("*.json"), key=lambda p: p.name, reverse=True)
    for path in [*old[KEPT:], *(p for p in old[:KEPT] if now - int(p.name.split("-")[0]) / 1000 > DAYS * 86400)]:
        path.unlink(missing_ok=True)
    return ident


def load(root, ident):
    path = folder(root) / f"{ident}.json"
    if not ENTRY.fullmatch(str(ident)) or not path.is_file():
        raise ValueError("this is no longer in the list of deleted things")
    return json.loads(path.read_text(encoding="utf-8"))


def forget(root, ident):
    (folder(root) / f"{ident}.json").unlink(missing_ok=True)


def listed(root):
    found = []
    for path in sorted(folder(root).glob("*.json"), key=lambda p: p.name, reverse=True):
        try:
            entry = json.loads(path.read_text(encoding="utf-8"))
            found.append({name: entry[name] for name in ("id", "kind", "title", "at")})
        except (OSError, ValueError, KeyError):
            continue
    return found


def lines_of(path):
    return path.read_bytes().decode("utf-8").splitlines(keepends=True)


def drop_rows(root, kind, name):
    place, column = TABLES[kind]
    path = Path(root) / place
    lines = lines_of(path)
    table = [n for n, line in enumerate(lines) if line.startswith("|") and not set(line.strip()) <= set("|-: ")][1:]
    hit = [n for n in table if (cells(lines[n])[1:2] == [name] if kind == "model" else key(lines[n]) == name)]
    if not hit:
        raise ValueError("it changed or is gone already; look again")
    hit = hit if kind == "model" else hit[:1]
    ident = keep(root, kind, name if kind == "model" else cells(lines[hit[0]])[column], place=place, rows=[lines[n].strip() for n in hit], before=[lines[n - 1].strip() for n in hit])
    write(path, "".join(line for n, line in enumerate(lines) if n not in hit))
    return ident


def drop_files(root, kind, name):
    root = Path(root)
    path = root / PLACES[kind].format(name)
    if not NAME.fullmatch(name) or not path.exists():
        raise ValueError(f"there is no {kind} {name}")
    files = [p for p in sorted(path.rglob("*")) if p.is_file() and "__pycache__" not in p.parts] if path.is_dir() else [path]
    names = [p.relative_to(root).as_posix() for p in files]
    if set(names) & set(updater.installed(root).get("files", {})):
        raise ValueError(f"{name} comes with the Brain, and an update would bring it back. Switch it off instead")
    if sum(p.stat().st_size for p in files) > BIGGEST:
        raise ValueError(f"{name} holds more than {BIGGEST // 1_000_000} MB. Delete {PLACES[kind].format(name)} by hand")
    ident = keep(root, kind, name, files={n: base64.b64encode(p.read_bytes()).decode("ascii") for n, p in zip(names, files)})
    if path.is_dir():
        shutil.rmtree(path)
    else:
        path.unlink()
    return ident


def drop(root, kind, name):
    if not isinstance(name, str) or kind not in {**TABLES, **PLACES}:
        raise ValueError("name what must go")
    return (drop_rows if kind in TABLES else drop_files)(root, kind, name)


def bring_back(root, entry):
    root = Path(root)
    if "files" in entry:
        taken = [n for n in entry["files"] if (root / n).exists()]
        if taken:
            raise ValueError(f"{taken[0]} exists again; rename or remove it first")
        for name, data in entry["files"].items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_bytes(base64.b64decode(data))
        return
    path = root / entry["place"]
    lines = lines_of(path)
    end = "\r\n" if lines and lines[0].endswith("\r\n") else "\n"
    for row, before in zip(entry["rows"], entry["before"]):
        plain = [line.strip() for line in lines]
        spot = plain.index(before) if before in plain else next(n for n, line in enumerate(plain) if line.startswith("|") and set(line) <= set("|-: "))
        lines[spot] = lines[spot].rstrip("\r\n") + end
        lines.insert(spot + 1, row + end)
    write(path, "".join(lines))


def still_named(root, name):
    root = Path(root)
    places = [*(root / "Brain").glob("*.md"), *(root / "Brain/skills").glob("*/*.md"), *(root / "Brain/roles").rglob("*.md")]
    return [p.relative_to(root).as_posix() for p in places if p.name not in ("INDEX.md", "BACKLOG-DONE.md") and re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", p.read_text(encoding="utf-8", errors="replace"))]
