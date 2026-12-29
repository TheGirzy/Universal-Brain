import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HOME = Path(__file__).resolve().parent
CORE, PACKS, ENTRY = HOME / "brain", HOME / "packs", HOME / "entry"
MANIFEST = "Brain/.installed.json"
NEWS = "Brain/.update"
START, END = "<!-- brain:start -->", "<!-- brain:end -->"
SEEDS = {"PROJECT.md", "project.json", "BACKLOG.md", "BACKLOG-DONE.md", "LESSONS.md", "CHANGELOG-ENV.md", "WORKAROUNDS.md",
         "decisions/DECISIONS.md", "tests/MODEL-RESULTS.md", "tests/OPTIMIZER-LOG.md"}
SKIPPED = {"__pycache__", ".state", ".update", ".pytest_cache"}
IGNORED_FOLDERS = {".git", "node_modules", "Library", "Brain", ".venv", "venv", "dist", "build", "Temp", "obj", "bin"}


class Refused(Exception):
    pass


def digest(data):
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()[:16]


def pack(name):
    path = PACKS / name / "pack.json"
    if not path.is_file():
        raise Refused(f"there is no pack {name}; there are: {', '.join(all_packs())}")
    return json.loads(path.read_text(encoding="utf-8"))


def all_packs():
    return sorted(p.parent.name for p in PACKS.glob("*/pack.json"))


def with_needed(names):
    found, todo = [], list(names)
    while todo:
        name = todo.pop(0)
        if name not in found:
            found.append(name)
            todo += pack(name).get("with", [])
    return sorted(found)


def tree(folder):
    return [p for p in sorted(folder.rglob("*")) if p.is_file() and not SKIPPED & set(p.relative_to(folder).parts) and p.suffix != ".tmp"]


def contents(names):
    files, seeds = {}, {}
    for path in tree(CORE):
        name = path.relative_to(CORE).as_posix()
        if name.startswith("tools/tests/"):
            continue
        (seeds if name in SEEDS else files)[f"Brain/{name}"] = path.read_bytes()
    for name in names:
        facts = pack(name)
        for kind in ("skills", "roles"):
            for path in tree(PACKS / name / kind) if (PACKS / name / kind).is_dir() else []:
                files[f"Brain/{path.relative_to(PACKS / name).as_posix()}"] = path.read_bytes()
        for source, target in facts.get("seed", {}).items():
            seeds[f"Brain/{target}"] = (PACKS / name / source).read_bytes()
    return files, seeds


def suggest(root):
    names, seen = [], []
    for folder, below, files in os.walk(root):
        below[:] = [b for b in below if b not in IGNORED_FOLDERS]
        seen += [(Path(folder) / f).relative_to(root).as_posix() for f in files]
        if len(seen) > 50000:
            break
    for name in all_packs():
        for pattern in pack(name)["detect"]:
            regex = "".join({"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*"}.get(p, re.escape(p)) for p in re.split(r"(\*\*/|\*\*|\*)", pattern))
            if any(re.fullmatch(regex, f, re.I) for f in seen):
                names.append(name)
                break
    return names


def load(path, what):
    try:
        found = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return {}
    except ValueError as error:
        raise Refused(f"{path} is not plain JSON ({error}); nothing was changed. Repair it first, then run this again") from None
    if not isinstance(found, dict):
        raise Refused(f"{path} is not {what}; nothing was changed")
    return found


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def dump(path, value):
    put(path, (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))


def merge_hooks(current, ours):
    hooks = current.setdefault("hooks", {})
    for event, groups in ours["hooks"].items():
        kept = []
        for group in hooks.get(event, []):
            left = [h for h in group.get("hooks", []) if "Brain/tools/hook." not in h.get("command", "")]
            if left:
                kept.append({**group, "hooks": left})
        hooks[event] = kept + groups
    return current


def entry_text(current, name):
    block = f"{START}\n{(ENTRY / name).read_text(encoding='utf-8').strip()}\n{END}\n"
    if START in current and END in current:
        before, rest = current.split(START, 1)
        return before + block.rstrip("\n") + rest.split(END, 1)[1]
    return block + ("\n" + current if current.strip() else "")


def clients(root):
    merged = {}
    for name, source in ((".claude/settings.json", "claude-settings.json"), (".codex/hooks.json", "codex-hooks.json")):
        ours = json.loads((ENTRY / source).read_text(encoding="utf-8"))
        merged[name] = merge_hooks(load(root / name, "a settings file"), ours)
    entries = {}
    for name in ("AGENTS.md", "CLAUDE.md", "GEMINI.md"):
        path = root / name
        entries[name] = entry_text(path.read_bytes().decode("utf-8-sig") if path.is_file() else "", name)
    return merged, entries


def write_clients(root, prepared):
    merged, entries = prepared
    for name, value in merged.items():
        dump(root / name, value)
    for name, text in entries.items():
        put(root / name, text.encode("utf-8"))


def settings(root, names, extra=None):
    path = root / "Brain/project.json"
    value = load(path, "a settings file")
    guards, watch = value.setdefault("guards", {}), value.setdefault("watch", [])
    for name in names:
        facts = pack(name)
        guards.update(facts.get("guards", {}))
        known = {w.get("name") for w in watch}
        watch += [w for w in facts.get("watch", []) if w["name"] not in known]
        better = value.setdefault("instead", [])
        better += [b for b in facts.get("instead", []) if b["id"] not in {x.get("id") for x in better}]
    guards.update(extra or {})
    dump(path, value)


def brain(root, *args):
    result = subprocess.run([sys.executable, str(root / "Brain/tools/brain.py"), *args], cwd=root, capture_output=True, encoding="utf-8", errors="replace")
    return (result.stdout + result.stderr).strip()


def version():
    text = (HOME / "VERSION").read_text(encoding="utf-8").strip()
    commit = subprocess.run(["git", "-C", str(HOME), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    return f"{text} ({commit})" if commit else text


def installed(root):
    found = load(root / MANIFEST, "the list of the Brain")
    if not found:
        raise Refused(f"{root} has no Brain from this installer; use init")
    return found


def project(path):
    root = Path(path).resolve()
    if not root.is_dir():
        raise Refused(f"{root} is not a folder")
    if root == HOME or HOME in root.parents:
        raise Refused("that is the Universal Brain itself; name the folder of a project")
    return root


def init(a):
    root = project(a.project)
    if (root / MANIFEST).exists():
        raise Refused("this project already has the Brain; use update or add-pack")
    if (root / "Brain").exists():
        raise Refused(f"{root / 'Brain'} exists and is not from this installer; nothing was changed")
    guess = suggest(root)
    names = with_needed([n.strip() for n in a.packs.split(",") if n.strip()] if a.packs is not None else guess)
    files, seeds = contents(names)
    prepared = clients(root)
    for name, data in {**files, **seeds}.items():
        put(root / name, data)
    (root / "Brain/work").mkdir(exist_ok=True)
    settings(root, names, {"comments": False} if a.allow_comments else None)
    write_clients(root, prepared)
    put(root / "Brain/.state/source", HOME.as_posix().encode("utf-8"))
    dump(root / MANIFEST, {"version": version(), "packs": names, "files": {n: digest(d) for n, d in files.items()}})
    print(f"The Brain is in {root}\nPacks: {', '.join(names) or 'none'}" + ("" if a.packs is not None else " (chosen from the files in the project)"))
    print(brain(root, "sync"))
    print(brain(root, "install-hook"))
    print(brain(root, "doctor"))
    print("\nNext: open the project in any agent and say: \"Set up the Brain for this project.\"")


def renew(root, names, old):
    files, seeds = contents(names)
    known, result = dict(old["files"]), {"new": [], "updated": [], "kept": [], "conflict": [], "removed": []}
    prepared = clients(root)
    shutil.rmtree(root / NEWS, ignore_errors=True)
    for name, data in files.items():
        path, fresh, before = root / name, digest(data), known.get(name)
        now = digest(path.read_bytes()) if path.is_file() else None
        if now == fresh:
            known[name] = fresh
        elif now is None and before is None:
            put(path, data)
            known[name] = fresh
            result["new"].append(name)
        elif now is not None and now == before:
            put(path, data)
            known[name] = fresh
            result["updated"].append(name)
        elif before == fresh:
            result["kept"].append(name)
        else:
            put(root / NEWS / Path(name).relative_to("Brain"), data)
            result["conflict"].append(name)
    for name in [n for n in known if n not in files]:
        path = root / name
        if path.is_file() and digest(path.read_bytes()) == known[name]:
            path.unlink()
            result["removed"].append(name)
        del known[name]
    for name, data in seeds.items():
        if not (root / name).exists():
            put(root / name, data)
            result["new"].append(name)
    write_clients(root, prepared)
    put(root / "Brain/.state/source", HOME.as_posix().encode("utf-8"))
    dump(root / MANIFEST, {"version": version(), "packs": names, "files": known})
    words = {"new": "New", "updated": "Updated", "removed": "Removed, no longer part of the Brain", "kept": "Changed or removed by this project, left as it is",
             "conflict": f"Changed here AND in the new version, left as it is. The new text is in {NEWS}; join them, then run `resolved`"}
    for key, title in words.items():
        if result[key]:
            print(f"{title} ({len(result[key])}):\n  " + "\n  ".join(result[key]))
    print(brain(root, "sync"))
    print(brain(root, "install-hook"))
    print(brain(root, "doctor"))
    return result


def update(a):
    root = project(a.project)
    old = installed(root)
    print(f"{old['version']} -> {version()}")
    renew(root, with_needed(old["packs"]), old)


def add_pack(a):
    root = project(a.project)
    old = installed(root)
    names = with_needed(old["packs"] + a.packs)
    fresh = [n for n in names if n not in old["packs"]]
    if not fresh:
        raise Refused("this project has these packs already")
    renew(root, names, old)
    settings(root, fresh)
    print(f"Added: {', '.join(fresh)}")


def resolved(a):
    root = project(a.project)
    old, (files, _) = installed(root), contents(installed(root)["packs"])
    waiting = [n for n in files if (root / NEWS / Path(n).relative_to("Brain")).is_file()]
    names = a.files or waiting
    for name in names:
        if name not in waiting:
            raise Refused(f"{name} does not wait for a decision; waiting: {', '.join(waiting) or 'nothing'}")
    for name in names:
        old["files"][name] = digest(files[name])
        (root / NEWS / Path(name).relative_to("Brain")).unlink()
    if len(names) == len(waiting):
        shutil.rmtree(root / NEWS, ignore_errors=True)
    dump(root / MANIFEST, old)
    print(f"{len(names)} file(s) settled")


def learned(a):
    root = project(a.project)
    old = installed(root)
    changed, own = [], []
    for path in tree(root / "Brain"):
        name = path.relative_to(root).as_posix()
        inside = name.split("/")[1]
        if name in old["files"]:
            if digest(path.read_bytes()) != old["files"][name]:
                changed.append(name)
        elif inside in ("skills", "roles", "tools") and not name.endswith("skills/INDEX.md"):
            own.append(name)
    lessons = [line for line in (root / "Brain/LESSONS.md").read_text(encoding="utf-8").splitlines() if re.match(r"\| \d{4}", line)] \
        if (root / "Brain/LESSONS.md").is_file() else []
    print("Changed in this project:\n  " + "\n  ".join(changed or ["nothing"]))
    print("Made in this project:\n  " + "\n  ".join(own or ["nothing"]))
    print("Lessons:\n  " + "\n  ".join(lessons or ["none"]))
    print("\nWhat holds for every project can go into the Universal Brain (AGENTS.md there, section \"Take something back\").")


def packs(a):
    for name in all_packs():
        facts = pack(name)
        print(f"{name}: {facts['description']}" + (f" Brings: {', '.join(facts['with'])}." if facts.get("with") else ""))
    if a.project:
        print(f"\nFits {a.project}: {', '.join(with_needed(suggest(project(a.project)))) or 'none found'}")


def main(argv=None):
    top = argparse.ArgumentParser(description="Put the Universal Brain in a project and keep it current")
    sub = top.add_subparsers(dest="command", required=True)
    p = sub.add_parser("init", help="put the Brain in a project")
    p.add_argument("project")
    p.add_argument("--packs", help="with commas; without this they are chosen from the files. Use '' for none")
    p.add_argument("--allow-comments", action="store_true", help="switch the check of rule 1 (scripts consist solely of code) off")
    p = sub.add_parser("update", help="bring a project to this version; its own changes stay")
    p.add_argument("project")
    p = sub.add_parser("add-pack", help="add packs to a project")
    p.add_argument("project")
    p.add_argument("packs", nargs="+")
    p = sub.add_parser("resolved", help="after an update: you joined these files yourself")
    p.add_argument("project")
    p.add_argument("files", nargs="*")
    p = sub.add_parser("learned", help="what a project added or changed, to take back")
    p.add_argument("project")
    p = sub.add_parser("packs", help="list the packs")
    p.add_argument("project", nargs="?")
    a = top.parse_args(argv)
    try:
        {"init": init, "update": update, "add-pack": add_pack, "resolved": resolved, "learned": learned, "packs": packs}[a.command](a)
        return 0
    except Refused as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
