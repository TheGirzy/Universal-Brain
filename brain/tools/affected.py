import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import code_map
from backlog import tidy
from common import ROOT, config, git, read_json, state_dir, write

DEPTH = 12
TEST = re.compile(r"(?:^|/)(?:test_[^/]*|tests?\.\w+|[^/]*[._-](?:tests?|spec)\.\w+|[^/]*Tests?\.\w+|__tests__/.*)$")
KEEP = 300


def changed(root, staged=False):
    if staged:
        return [f for f in git(root, "diff", "--cached", "--relative", "--name-only", "-z").split("\0") if f]
    return sorted({f for args in (("diff", "HEAD", "--relative", "--name-only", "-z"), ("ls-files", "-o", "--exclude-standard", "-z")) for f in git(root, *args).split("\0") if f})


def named(root, paths):
    found = [tidy(p, root) for p in paths]
    lost = [p for p in found if not (Path(root) / p).exists() and not git(root, "ls-files", "--", p)]
    if lost:
        raise SystemExit(f"no such file, name it from the project folder: {', '.join(lost)}")
    return found


def tests_for(the_map, paths, depth=DEPTH):
    seen, edge = {p for p in paths if p in the_map.files}, None
    edge = set(seen)
    for _ in range(depth):
        edge = {u for p in edge for u in the_map.used_by[p]} - seen
        seen |= edge
    found = {p for p in seen if TEST.search(p)}
    for shared in [p for p in paths if Path(p).name == "conftest.py"]:
        found |= {n for n in the_map.files if TEST.search(n) and Path(shared).parent in Path(n).parents}
    stems = {Path(p).stem.casefold() for p in paths}
    found |= {n for n in the_map.files if TEST.search(n) and any(s in Path(n).stem.casefold() for s in stems if len(s) > 3)}
    return sorted(found)


def signature(root, command):
    head = git(root, "rev-parse", "HEAD").strip()
    if not head:
        return None
    total = hashlib.sha256(f"{head}\n{command}".encode())
    for name in changed(root):
        path = Path(root) / name
        if name.startswith("Brain/"):
            continue
        total.update(name.encode() + (hashlib.sha256(path.read_bytes()).digest() if path.is_file() else b"gone"))
    return total.hexdigest()[:24]


def run(root, paths, only_list=False):
    import cover_guard
    the_map = code_map.Map(root)
    found = tests_for(the_map, paths)
    unknown = [p for p in paths if p not in the_map.files and not p.startswith(("Brain/", ".claude/", ".agents/", ".codex/")) and not p.endswith(".md")]
    print("Tests that these changes can affect: " + (", ".join(found) or "none found"))
    if not found and any(p in the_map.files for p in paths):
        print("Warning: code changed without a test that the map can find. Choose or write one.")
    for text in cover_guard.stale(root, paths, the_map):
        print(f"Out of date: {text}. Change the test, or remove it with its subject.")
    if unknown:
        print("Outside the map, choose their tests yourself: " + ", ".join(unknown[:10]))
    command = config(root).get("tests", {}).get("command")
    if only_list or not found:
        return 0
    if not isinstance(command, str) or not command.strip():
        print("Set `tests.command` in Brain/project.json to run them from here, for example \"python -m pytest {files}\".")
        return 0
    line = command.replace("{files}", subprocess.list2cmdline(found))
    file = state_dir(root) / "tests.json"
    mark, passed = signature(root, line), read_json(file, [])
    if mark in passed:
        print("These passed already on exactly this code.")
        return 0
    print(line, flush=True)
    code = subprocess.run(line, cwd=root, shell=True).returncode
    if not code and mark and mark == signature(root, line):
        write(file, json.dumps([*passed, mark][-KEEP:]))
    print("passed" if not code else "FAILED")
    return 1 if code else 0


def main(argv=None, root=ROOT):
    top = argparse.ArgumentParser(prog="brain.py tests", description="The tests that your changes can affect")
    top.add_argument("paths", nargs="*", help="changed files; default: everything that differs from the last commit")
    top.add_argument("--list", action="store_true", help="only name them")
    top.add_argument("--audit", action="store_true", help="look at the whole project: code without tests, tests without a subject, pipeline")
    a = top.parse_args(argv)
    if a.audit:
        import cover_guard
        print(cover_guard.report(root))
        return 0
    return run(root, named(root, a.paths) or changed(root), a.list)


if __name__ == "__main__":
    sys.exit(main())
