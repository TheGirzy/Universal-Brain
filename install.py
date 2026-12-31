import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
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


HOME_GIT = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE", "GIT_PREFIX")}


class Refused(Exception):
    pass


class Broken(Exception):
    pass


class Journal(dict):
    wrote = {}

    def note(self, path):
        if path not in self:
            self[path] = path.read_bytes() if path.is_file() else None

    def restore(self):
        changed = []
        for path, data in self.items():
            if (path.read_bytes() if path.is_file() else None) not in (self.wrote.get(path), data):
                changed.append(path)
            elif data is not None:
                write(path, data)
            elif path.is_file():
                path.unlink()
        return changed


JOURNAL = Journal()
OLD = "Brain-old"
PATIENCE = int(os.environ.get("BRAIN_PATIENCE") or 60)
MOVE = "Brain/work/move-old-brain/LIST.md"
TOOLS = "Brain/tools/"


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


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    draft.write_bytes(data)
    if path.exists():
        shutil.copymode(path, draft)
    for wait in (0.05, 0.2, 0.5, 1, None):
        try:
            os.replace(draft, path)
            return
        except OSError:
            if wait is None:
                draft.unlink(missing_ok=True)
                raise
            time.sleep(wait)


def put(path, data):
    JOURNAL.note(path)
    JOURNAL.wrote[path] = data
    if JOURNAL[path] != data or not path.is_file():
        write(path, data)


def drop(path):
    JOURNAL.note(path)
    JOURNAL.wrote[path] = None
    path.unlink()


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


def home_git(*args):
    done = subprocess.run(["git", "-C", str(HOME), *args], capture_output=True, env=HOME_GIT)
    return done.stdout if done.returncode == 0 else b""


def origin():
    url = home_git("remote", "get-url", "origin").decode("utf-8", "replace").strip()
    return re.sub(r"//[^/@\s]+@", "//", url)


def before_text(name, old, names):
    commit = re.search(r"\(([0-9a-f]{7,40})\)", old["version"])
    inside = name.split("/", 1)[1]
    for place in [f"brain/{inside}", *(f"packs/{n}/{inside}" for n in names)] if commit else []:
        data = home_git("show", f"{commit[1]}:{place}")
        if data and digest(data) == old["files"].get(name):
            return data
    return None


def joined(mine, base, theirs):
    if base is None or b"\0" in mine + base + theirs:
        return None
    with tempfile.TemporaryDirectory() as folder:
        paths = []
        for name, data in (("mine", mine), ("base", base), ("theirs", theirs)):
            paths.append(Path(folder) / name)
            paths[-1].write_bytes(data.replace(b"\r\n", b"\n"))
        done = subprocess.run(["git", "merge-file", "-p", *map(str, paths)], capture_output=True, env=HOME_GIT)
    return done.stdout if done.returncode == 0 else None


PROBE_CALLS = [{"tool_name": "Write", "tool_input": {"file_path": "src/probe.py", "content": "def probe():\n    return 1\n"}},
               {"tool_name": "mcp__engine__create_script", "tool_input": {"path": "src/probe.py", "contents": "def probe():\n    return 1\n"}},
               {"tool_name": "Bash", "tool_input": {"command": "git commit -m x"}},
               {"tool_name": "Bash", "tool_input": {"command": "rm -rf src/none"}}]


def put_probe(copy, env):
    (copy / "src").mkdir(exist_ok=True)
    (copy / "src/probe.py").write_text("def probe():\n    return 1\n", encoding="utf-8")
    for args in (("init", "-q"), ("add", "-A")):
        subprocess.run(["git", *args], cwd=copy, capture_output=True, env=env)


def faults(root, known=None):
    found = {}
    probes = [(["hook.py", "claude"], json.dumps({"hook_event_name": event, "session_id": "brain-update", "source": "startup", "prompt": "x"})) for event in ("SessionStart", "UserPromptSubmit", "PostToolUse", "Stop")]
    probes += [(["hook.py", "claude"], json.dumps({"hook_event_name": "PreToolUse", "session_id": "brain-update", "transcript_path": "none.jsonl", **call})) for call in PROBE_CALLS]
    env = {**{k: v for k, v in HOME_GIT.items() if not k.startswith("CLAUDE")}, "BRAIN_QUIET": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        copy = Path(folder)
        shutil.copytree(root / "Brain", copy / "Brain", ignore=shutil.ignore_patterns(".state", ".update", "__pycache__"))
        facts = {k: v for k, v in load(copy / "Brain/project.json", "a settings file").items() if k not in ("checks", "tests", "needs")}
        facts["guards"] = dict.fromkeys(("claims", "comments", "deletion", "duplicates", "lint", "pipelines", "skills", "tests"), True)
        (copy / "Brain/project.json").write_text(json.dumps(facts), encoding="utf-8")
        put_probe(copy, env)
        for args, given in ((["brain.py", "doctor"], ""), (["brain.py", "active"], ""), (["brain.py", "map"], ""), *probes, (["brain.py", "pre-commit"], "")):
            try:
                done = subprocess.run([sys.executable, str(copy / "Brain/tools" / args[0]), *args[1:]], cwd=copy, input=given, capture_output=True, encoding="utf-8", errors="replace", env=env, timeout=PATIENCE)
                fault = done.stderr.strip().splitlines()[-1] if any(sign in done.stderr for sign in ("Traceback", "brain hook skipped", "SyntaxError")) else ""
            except subprocess.TimeoutExpired:
                fault = f"{' '.join(args)} gives no answer"
            if fault and (*args, given) not in (known or {}):
                found[(*args, given)] = fault
                if known is not None:
                    break
    return found


def brain(root, *args):
    result = subprocess.run([sys.executable, str(root / "Brain/tools/brain.py"), *args], cwd=root, capture_output=True, encoding="utf-8", errors="replace", timeout=PATIENCE)
    return (result.stdout + result.stderr).strip()


def version():
    text = (HOME / "VERSION").read_text(encoding="utf-8").strip()
    commit = home_git("rev-parse", "--short=10", "HEAD").decode().strip()
    return f"{text} ({commit})" if commit else text


def own_versions():
    return f"Brain/work/brain-update-{(HOME / 'VERSION').read_text(encoding='utf-8').strip()}"


def aside(root, name, data, folder=None):
    turn, inner = 1, Path(name).relative_to("Brain")
    while True:
        path = root / ((folder or own_versions()) + (f"-{turn}" if turn > 1 else "")) / inner
        if not path.is_file() or path.read_bytes() == data:
            return put(path, data)
        turn += 1


def installed(root):
    found = load(root / MANIFEST, "the list of the Brain")
    if not found:
        raise Refused(f"{root} has no Brain from this installer; use init")
    return found


def current(root):
    old = installed(root)
    here, there = (tuple(map(int, re.match(r"[\d.]+", text)[0].strip(".").split("."))) for text in (version(), old["version"]))
    if here < there:
        raise Refused(f"this folder holds Brain {version()}, and the project has {old['version']} already. Run `git pull` in {HOME} first")
    return old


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
        raise Refused(f"{root / 'Brain'} exists and is not from this installer; nothing was changed. To replace it and keep what it knows: adopt (see PORTING.md)")
    guess = suggest(root)
    names = with_needed([n.strip() for n in a.packs.split(",") if n.strip()] if a.packs is not None else guess)
    files, seeds = contents(names)
    prepared = clients(root)
    for name, data in {**files, **seeds}.items():
        put(root / name, data)
    (root / "Brain/work").mkdir(exist_ok=True)
    settings(root, names, {"comments": False} if a.allow_comments else None)
    write_clients(root, prepared)
    dump(root / MANIFEST, {"version": version(), "source": origin(), "packs": names, "files": {n: digest(d) for n, d in files.items()}})
    print(f"The Brain is in {root}\nPacks: {', '.join(names) or 'none'}" + ("" if a.packs is not None else " (chosen from the files in the project)"))
    print(brain(root, "sync"))
    print(brain(root, "install-hook"))
    print(brain(root, "doctor"))
    print("\nNext: open the project in any agent and say: \"Set up the Brain for this project.\"")


def listed(text):
    return {m[2]: (m[1] != " ", m[3].strip()) for m in re.finditer(r"^- \[(.)\] `([^`]+)`(.*)$", text, re.M)}


def adopt(a):
    root = project(a.project)
    ours, before, steps = root / "Brain", root / OLD, root / MOVE
    if a.check:
        if not steps.is_file():
            raise Refused(f"there is no {MOVE}; adopt this project first")
        found = listed(steps.read_text(encoding="utf-8"))
        wanted = [p.relative_to(root).as_posix() for p in tree(before)] if before.is_dir() else []
        open_ = [n for n in dict.fromkeys([*found, *wanted]) if not found.get(n, (False, ""))[0]]
        silent = [n for n, (ticked, where) in found.items() if ticked and not where.strip(" ->:")]
        if open_ or silent:
            raise Refused("\n".join([f"{len(open_)} open, {len(silent)} ticked without a place or reason:", *(f"  {n}" for n in open_ + silent)]))
        print(f"All {len(found)} files have a place or a reason. {OLD} can go; Git keeps it.")
        return
    if (root / MANIFEST).exists():
        raise Refused("this project already has the Universal Brain; use update")
    if not ours.is_dir() or before.exists():
        raise Refused(f"adopt needs a folder Brain to replace, and no {OLD} yet")
    status = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all", "--", "Brain"], cwd=root, capture_output=True, encoding="utf-8", errors="replace")
    if status.returncode or status.stdout.strip():
        raise Refused("commit everything in Brain first, so that Git keeps it; nothing was changed")
    missing = [n for n in a.also if not (root / n).exists()]
    if missing:
        raise Refused(f"not found: {', '.join(missing)}")
    os.replace(ours, before)
    try:
        init(a)
    except BaseException:
        JOURNAL.restore()
        shutil.rmtree(ours, ignore_errors=True)
        os.replace(before, ours)
        raise
    more = [p for n in a.also for p in (tree(root / n) if (root / n).is_dir() else [root / n])]
    lines = [f"- [ ] `{p.relative_to(root).as_posix()}` ->" for p in [*tree(before), *more]]
    put(steps, "\n".join(["# Move the old Brain", "", "Tick a file when all it holds has a place in the new Brain, and write the place behind the arrow, or the reason why nothing of it is needed. "
                          "The guide is PORTING.md of the Universal Brain. Ready: `install.py adopt <project> --check`.", "", *lines, ""]).encode("utf-8"))
    print(f"\nThe old Brain is in {OLD}, unchanged. {MOVE} lists its {len(lines)} files; each one needs a place or a reason.")


def renew(root, names, old, take=""):
    files, seeds = contents(names)
    known, result = dict(old["files"]), {"new": [], "updated": [], "joined": [], "kept": [], "conflict": [], "taken": [], "removed": []}
    prepared = clients(root)
    for path in [p for p in (root / NEWS).rglob("*") if p.is_file()]:
        drop(path)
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
        elif take == "all" and name.startswith(TOOLS):
            if now is not None:
                aside(root, name, path.read_bytes())
            put(path, data)
            known[name] = fresh
            result["taken"].append(name)
        elif before == fresh:
            result["kept"].append(name)
        elif now is None:
            known[name] = fresh
            result["kept"].append(name)
        else:
            both = joined(path.read_bytes(), before_text(name, old, names), data)
            if both is None and take and name.startswith(TOOLS):
                aside(root, name, path.read_bytes())
                put(path, data)
                known[name] = fresh
                result["taken"].append(name)
            elif both is None:
                put(root / NEWS / Path(name).relative_to("Brain"), data)
                result["conflict"].append(name)
            else:
                put(path, both)
                known[name] = fresh
                result["joined"].append(name)
    for name in [n for n in known if n not in files]:
        path = root / name
        if path.is_file() and digest(path.read_bytes()) == known[name]:
            drop(path)
            result["removed"].append(name)
        del known[name]
    for name, data in seeds.items():
        if not (root / name).exists():
            put(root / name, data)
            result["new"].append(name)
    if not any(p.is_file() for p in (root / NEWS).rglob("*")):
        shutil.rmtree(root / NEWS, ignore_errors=True)
    write_clients(root, prepared)
    dump(root / MANIFEST, {"version": version(), "source": old.get("source") or origin(), "packs": names, "files": known})
    words = {"new": "New", "updated": "Updated", "joined": "Changed here and in the new version, on other lines: joined", "removed": "Removed, no longer part of the Brain", "kept": "Changed or removed by this project, left as it is",
             "taken": f"Changed here and in the new version on the same lines: the new version is in use, and the version of this project is in {own_versions()} (or, when that name was taken, in one with a number behind it)",
             "conflict": f"Changed here AND in the new version on the same lines, left as it is. The new text is in {NEWS}; join them, then run `resolved`"}
    for key, title in words.items():
        if result[key]:
            print(f"{title} ({len(result[key])}):\n  " + "\n  ".join(result[key]))
    print(brain(root, "sync"))
    print(brain(root, "install-hook"))
    print(brain(root, "doctor"))
    return result


def new_guards(root, names):
    path = root / "Brain/project.json"
    value = load(path, "a settings file")
    guards = value.get("guards")
    fresh = {k: v for n in names for k, v in pack(n).get("guards", {}).items() if isinstance(guards, dict) and k not in guards}
    if fresh:
        guards.update(fresh)
        dump(path, value)


def renewed(root, names, old, take, before):
    result = renew(root, with_needed(names), old, take)
    clash = [n for n in result["conflict"] if n.startswith(TOOLS)]
    fault = "the tools of the Brain only work together as one version" if clash else ""
    if not clash:
        new_guards(root, names)
        fault = next(iter(faults(root, before).values()), "")
    return result, clash, fault


def taken_back(root):
    kept = JOURNAL.restore()
    JOURNAL.clear()
    JOURNAL.wrote.clear()
    brain(root, "sync")
    return f"; changed meanwhile and left as they are: {', '.join(p.relative_to(root).as_posix() for p in kept)}" if kept else ""


def update(a):
    root = project(a.project)
    old = current(root)
    print(f"{old['version']} -> {version()}")
    names = [n for n in old["packs"] if (PACKS / n / "pack.json").is_file()]
    follows = a.take or load(root / "Brain/project.json", "a settings file").get("auto_update", True) is not False
    before, clash = faults(root), []
    try:
        result, clash, fault = renewed(root, names, old, "clash" if follows else "", before)
        if fault and follows and any(n.startswith(TOOLS) for n in result["joined"] + result["kept"]):
            left = taken_back(root)
            if left:
                raise Broken(fault + left)
            result, clash, fault = renewed(root, names, old, "all", before)
        if fault:
            raise Broken(fault)
    except BaseException as error:
        why = f"{error}" + taken_back(root)
        if a.report and clash:
            Path(a.report).write_text(json.dumps({"clash": clash}), encoding="utf-8")
        if clash:
            why += f"; this project changed these tools on the same lines as the new version: {', '.join(clash)}. With --take the new ones are used, and yours are kept in {own_versions()}"
        raise Broken(why) if isinstance(error, (Broken, subprocess.TimeoutExpired)) else error
    if a.report:
        changed = [p.relative_to(root).as_posix() for p, data in JOURNAL.items() if (p.read_bytes() if p.is_file() else None) != data]
        now = load(root / MANIFEST, "the list of files")["files"]
        changed = sorted({*changed, *(n for n in {*now, *old["files"]} if now.get(n) != old["files"].get(n))})
        if tuple(map(int, re.match(r"[\d.]+", old["version"])[0].strip(".").split("."))) < (1, 8):
            result["conflict"], result["taken"] = result["conflict"] + result["taken"], []
        Path(a.report).write_text(json.dumps({"from": old["version"], "to": version(), "changed": changed, **result}), encoding="utf-8")


def original(a):
    root = project(a.project)
    old, (files, _) = installed(root), contents(installed(root)["packs"])
    ours = [n for n in files if (root / n).is_file() and digest((root / n).read_bytes()) != digest(files[n]) and not (root / NEWS / Path(n).relative_to("Brain")).is_file()]
    if old["version"].split(" ")[0] != version().split(" ")[0]:
        raise Refused(f"this folder holds {version()} and the project has {old['version']}; update the project first")
    waiting = [n for n in files if (root / NEWS / Path(n).relative_to("Brain")).is_file() or n in ours and old["files"].get(n) != digest(files[n])]
    for name in a.files:
        if name not in files:
            raise Refused(f"{name} is not part of the core, so there is no original of it")
        if name in waiting:
            raise Refused(f"{name} waits for joining; do that first (update --conflicts, then --resolved)")
    names = a.files or [n for n in ours if n not in waiting]
    for name in names:
        path = root / name
        if path.is_file():
            aside(root, name, path.read_bytes(), "Brain/work/brain-own")
        put(path, files[name])
    print(brain(root, "sync"))
    print(f"{len(names)} file(s) are as they came. The own texts are in Brain/work/brain-own")
    if waiting:
        print(f"Still waiting for joining (update --conflicts, then --resolved): {', '.join(waiting)}")


def add_pack(a):
    root = project(a.project)
    old = current(root)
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
        elif inside in ("skills", "roles", "tools", "own", "pipelines") and not name.endswith("skills/INDEX.md"):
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
    p = sub.add_parser("adopt", help="replace a Brain that is not from this installer, and list all it holds")
    p.add_argument("project")
    p.add_argument("--packs", help="as with init")
    p.add_argument("--allow-comments", action="store_true", help="as with init")
    p.add_argument("--also", nargs="*", default=[], metavar="path", help="more files or folders of the old Brain, such as its tools")
    p.add_argument("--check", action="store_true", help="is every old file moved, or not needed for a reason?")
    p = sub.add_parser("update", help="bring a project to this version; its own changes stay")
    p.add_argument("project")
    p.add_argument("--take", action="store_true", help="for tools that clash: use the new ones, and keep those of the project in Brain/work")
    p.add_argument("--report", help="write what changed to this file, for a program")
    p = sub.add_parser("add-pack", help="add packs to a project")
    p.add_argument("project")
    p.add_argument("packs", nargs="+")
    p = sub.add_parser("resolved", help="after an update: you joined these files yourself")
    p.add_argument("project")
    p.add_argument("files", nargs="*")
    p = sub.add_parser("original", help="put files of the core back as they came, and keep the own text aside")
    p.add_argument("project")
    p.add_argument("files", nargs="*")
    p = sub.add_parser("learned", help="what a project added or changed, to take back")
    p.add_argument("project")
    p = sub.add_parser("packs", help="list the packs")
    p.add_argument("project", nargs="?")
    a = top.parse_args(argv)
    try:
        {"init": init, "adopt": adopt, "update": update, "add-pack": add_pack, "resolved": resolved, "original": original, "learned": learned, "packs": packs}[a.command](a)
        return 0
    except Refused as error:
        print(error, file=sys.stderr)
        return 1
    except Broken as error:
        print(f"The new version does not work together with this project ({error}). Everything is as it was before.", file=sys.stderr)
        return 3


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
