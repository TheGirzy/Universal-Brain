import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from collections import Counter
from fnmatch import fnmatch
from pathlib import Path

import affected
import project_guard
from backlog import covers, not_ours
from common import ROOT, TOOL, config, git, guards
from cover_guard import is_test
from pipelines import stop

ROOM = 6000
MINUTES = 10
MISSING = (126, 127, 9009)
BUILT_IN = {"call", "cd", "set", "if", "for", "pushd", "echo", "type"}
OURS = ("Brain/", ".claude/", ".agents/", ".codex/")
OWN = ("Brain/own/", "Brain/pipelines/")
JS = ["**/*.js", "**/*.jsx", "**/*.mjs"]
TS = [*JS, "**/*.ts", "**/*.tsx"]
PY = ["**/*.py"]
CSS = ["**/*.css", "**/*.scss"]
FLAT = "npx --no-install eslint --no-warn-ignored"
STYLE = "npx --no-install stylelint --allow-empty-input"
KNOWN = [
    ("ESLint", ["eslint.config.*"], "", TS, f"{FLAT} {{files}}", f"{FLAT} --fix {{files}}"),
    ("ESLint", [".eslintrc*"], "typescript", TS, "npx --no-install eslint {files}", "npx --no-install eslint --fix {files}"),
    ("ESLint", [".eslintrc*"], "", JS, "npx --no-install eslint {files}", "npx --no-install eslint --fix {files}"),
    ("ESLint", ["package.json"], '"eslintConfig"', JS, "npx --no-install eslint {files}", "npx --no-install eslint --fix {files}"),
    ("Biome", ["biome.json*", ".biome.json*"], "", TS, "npx --no-install biome check --no-errors-on-unmatched {files}", "npx --no-install biome check --write --no-errors-on-unmatched {files}"),
    ("Stylelint", [".stylelintrc*", "stylelint.config.*"], "", CSS, f"{STYLE} {{files}}", f"{STYLE} --fix {{files}}"),
    ("Stylelint", ["package.json"], '"stylelint": {', CSS, f"{STYLE} {{files}}", f"{STYLE} --fix {{files}}"),
    ("Ruff", ["ruff.toml", ".ruff.toml"], "", PY, "ruff check --force-exclude {files}", "ruff check --force-exclude --fix {files}"),
    ("Ruff", ["pyproject.toml"], "[tool.ruff", PY, "ruff check --force-exclude {files}", "ruff check --force-exclude --fix {files}"),
    ("Flake8", [".flake8"], "", PY, "flake8 {files}", ""),
    ("Flake8", ["setup.cfg", "tox.ini"], "[flake8]", PY, "flake8 {files}", ""),
    ("golangci-lint", [".golangci.*"], "", ["**/*.go"], "golangci-lint run --new-from-rev=HEAD", "golangci-lint run --new-from-rev=HEAD --fix"),
    ("RuboCop", [".rubocop.yml"], "", ["**/*.rb"], "bundle exec rubocop --force-exclusion {files}", "bundle exec rubocop --force-exclusion -a {files}"),
    ("Clippy", ["clippy.toml", ".clippy.toml"], "", ["**/*.rs"], "cargo clippy --all-targets -- -D warnings", ""),
    ("SwiftLint", [".swiftlint.yml"], "", ["**/*.swift"], "swiftlint lint --strict --force-exclude {files}", "swiftlint lint --fix --force-exclude {files}"),
]
USUAL = {".py": "Ruff", ".js": "ESLint or Biome", ".jsx": "ESLint or Biome", ".ts": "ESLint or Biome", ".tsx": "ESLint or Biome", ".cs": "the .NET analyzers with an .editorconfig", ".go": "golangci-lint",
         ".rs": "Clippy", ".rb": "RuboCop", ".swift": "SwiftLint", ".kt": "ktlint or detekt", ".java": "Checkstyle", ".php": "PHP CS Fixer", ".dart": "dart analyze", ".sh": "ShellCheck", ".css": "Stylelint", ".scss": "Stylelint"}
ENOUGH = 3


def entries(root):
    found = config(root).get("lint", [])
    return [e for e in found if sound(e)] if isinstance(found, list) else []


def sound(entry):
    return (isinstance(entry, dict) and all(isinstance(entry.get(k, "-" if k in ("fix", "in") else None), str) and entry.get(k, "-").strip() for k in ("name", "command", "fix", "in"))
            and isinstance(entry.get("files"), list) and bool(entry["files"]) and all(isinstance(f, str) for f in entry["files"]))


def fits(entry, path):
    folder = entry.get("in", "").strip("/")
    if folder:
        if not path.startswith(f"{folder}/"):
            return False
        path = path[len(folder) + 1:]
    return any(covers(p, path) or p.startswith("**/") and covers(p[3:], path) for p in entry["files"])


def ours(path):
    return path.startswith(OURS) and not path.startswith(OWN)


def quoted(path):
    path = f"./{path}" if path.startswith("-") else path
    return '"' + path.replace("%", '"^%"') + '"' if os.name == "nt" else shlex.quote(path)


def groups(command, files):
    if "{files}" not in command:
        return [(command, len(files))]
    found, size = [[]], 0
    for name in map(quoted, files):
        if found[-1] and size + len(name) > ROOM:
            found.append([])
            size = 0
        found[-1].append(name)
        size += len(name) + 1
    return [(command.replace("{files}", " ".join(group)), len(group)) for group in found]


def absent(folder, command, code):
    first = re.match(r"[\w.-]+(?=\s|$)", command)
    if code in MISSING:
        return True
    package = re.match(r"npx --no-install ([\w@/.-]+)", command)
    if package:
        return not any((place / "node_modules/.bin" / package[1].split("/")[-1]).exists() for place in [Path(folder), *Path(folder).parents]) and not shutil.which(package[1])
    module = re.match(r"(python3?|py) -m (\w+)", command)
    if module and shutil.which(module[1]):
        return bool(subprocess.run([module[1], "-c", f"import {module[2]}"], cwd=folder, capture_output=True).returncode)
    return os.name == "nt" and code == 1 and bool(first) and first[0].casefold() not in BUILT_IN and not shutil.which(first[0], path=f"{folder}{os.pathsep}{os.environ.get('PATH', '')}")


def started(line, folder, minutes):
    process = subprocess.Popen(line, cwd=folder, shell=True, start_new_session=os.name != "nt")
    try:
        return process.wait(minutes * 60)
    except subprocess.TimeoutExpired:
        stop(process)
        return None
    except BaseException:
        stop(process)
        raise


def run(root, paths, fix=False):
    failed = []
    paths = [p for p in paths if not ours(p)]
    for entry in entries(root):
        folder = Path(root) / entry.get("in", "").strip("/")
        files = [p for p in paths if fits(entry, p) and (Path(root) / p).is_file() and not not_ours(root, p)]
        if not files:
            continue
        inside = [Path(root, p).relative_to(folder).as_posix() for p in files]
        codes, gone = [], False
        minutes = entry.get("minutes") if type(entry.get("minutes")) in (int, float) and 0 < entry["minutes"] < 1000 else MINUTES
        for line, number in groups(entry.get("fix") or entry["command"] if fix else entry["command"], inside):
            print(f"{entry['name']}: {number} file(s)", flush=True)
            codes.append(started(line, folder, minutes))
            if codes[-1] is None:
                break
            gone = gone or bool(codes[-1]) and absent(folder, line, codes[-1])
        if None in codes:
            failed.append(f"{entry['name']} gave no answer within {minutes:g} minutes and was stopped. Look why; `minutes` in its entry gives it more time")
        elif gone:
            failed.append(f"{entry['name']} does not start. Is it installed on this computer? {TOOL} setup shows what the project needs")
        elif any(codes):
            repair = f" `{TOOL} lint --fix` repairs what the tool can." if entry.get("fix") and not fix else ""
            failed.append(f"{entry['name']} found faults, see above. Repair the code and leave the rule as strict as it is.{repair}")
    return failed


def staged(root):
    known = entries(root)
    if guards(root).get("lint", True) is False or not known or git(root, "rev-parse", "-q", "--verify", "MERGE_HEAD"):
        return []
    gone = set(git(root, "diff", "--cached", "--relative", "--name-only", "--diff-filter=D", "-z").split("\0"))
    looked = [p for p in affected.changed(root, staged=True) if p not in gone and not ours(p) and any(fits(e, p) for e in known)]
    apart = sorted(p for p in set(looked) & set(git(root, "diff", "--relative", "--name-only", "-z").split("\0")) if not not_ours(root, p))
    if apart:
        return [f"only a part of {', '.join(apart)} is staged, so the lint rules would judge another version than the commit. Commit the whole file"]
    return run(root, looked)


def text_of(path):
    try:
        return path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return ""


def files_of(root):
    return [n for n in git(root, "ls-files", "-z", "-c", "-o", "--exclude-standard").split("\0") if n and not n.startswith(OURS) and not not_ours(root, n)]


def set_up(root, names):
    found = {}
    for name, places, mark, files, command, fix in KNOWN:
        for path in names:
            folder, _, last = path.rpartition("/")
            if (name, folder) not in found and any(fnmatch(last, p) for p in places) and (not mark or mark in text_of(Path(root) / path)):
                found[name, folder] = {"name": f"{name} {folder}".strip(), "files": files, "command": command, **({"fix": fix} if fix else {}), **({"in": folder} if folder else {})}
    return list(found.values())


def unconnected(root, names):
    facts = config(root)
    known = [json.dumps(e, default=str).casefold() for key in ("lint", "checks") for e in (facts.get(key) if isinstance(facts.get(key), list) else [])]
    if any(re.search(r"\blint\b", re.sub(r"golangci-lint|\w+lint lint", "", k)) for k in known):
        return []
    return [e for e in set_up(root, names) if not any(e["name"].split()[0].split("-")[0].casefold() in k and (not e.get("in") or e["in"].casefold() in k) for k in known)]


def test_command(root, names):
    root = Path(root)
    try:
        scripts = json.loads(text_of(root / "package.json")).get("scripts", {})
        if isinstance(scripts, dict) and "no test specified" not in str(scripts.get("test", "no test specified")):
            return "npm test"
    except (ValueError, AttributeError):
        pass
    if not any(map(is_test, names)):
        return "cargo test" if "Cargo.toml" in names and any("#[test]" in text_of(root / n) for n in names if n.endswith(".rs")) else ""
    if {"pytest.ini", "conftest.py", "tests/conftest.py"} & set(names) or "[tool.pytest" in text_of(root / "pyproject.toml"):
        return "python -m pytest {files}"
    if "Cargo.toml" in names:
        return "cargo test"
    if "go.mod" in names:
        return "go test ./..."
    if any(n.endswith(".csproj") and "Microsoft.NET.Test.Sdk" in text_of(root / n) for n in names):
        return "dotnet test"
    return ""


def tests_missing(root, names):
    facts = config(root).get("tests", {})
    return test_command(root, names) if isinstance(facts, dict) and not facts.get("command") else ""


def hints(root):
    names = files_of(root)
    found = [f"This project has {e['name']}, and the Brain does not run it: `{TOOL} lint --audit` gives the entry for `lint`" for e in unconnected(root, names)[:3]] if guards(root).get("lint", True) is not False else []
    return found + ([f"This project has tests, and `tests.command` is empty: `{TOOL} lint --audit` proposes one"] if tests_missing(root, names) else [])


def report(root):
    names, own = files_of(root), config(root).get("instead", [])
    out = [f"{len(entries(root))} linter(s) connected, {len(own) if isinstance(own, list) else 0} own rule(s) in `instead`."]
    for entry in unconnected(root, names):
        out.append(f"Connect {entry['name']}, which this project already has. Add to `lint` in Brain/project.json:\n  {json.dumps(entry)}")
    covered = [*entries(root), *set_up(root, names)]
    count = Counter(Path(n).suffix.lower() for n in names if Path(n).suffix.lower() in USUAL and not any(fits(e, n) for e in covered))
    for tool in dict.fromkeys(USUAL[s] for s, _ in count.most_common()):
        number = sum(c for s, c in count.items() if USUAL[s] == tool)
        if number >= ENOUGH:
            out.append(f"{number} file(s) have no linter; the usual one is {tool}. A new tool needs the owner's yes.")
    command = tests_missing(root, names)
    if command:
        out.append(f"`tests.command` is empty; this project looks like: {json.dumps({'command': command, 'on_commit': False})}. Set `on_commit` to true when the tests that a change touches take less than about a minute.")
    out.append("What fits this project, and how to add a rule: skill lint-rules" if (Path(root) / "Brain/skills/lint-rules").is_dir() else "How to add an own rule: `instead` in Brain/SETTINGS.md")
    return "\n".join(out)


def spread(root, paths):
    found = []
    for path in ["." if p == "**" else p for p in paths]:
        found += [n for n in git(root, "ls-files", "-z", "-c", "-o", "--exclude-standard", "--", path).split("\0") if n] if (Path(root) / path).is_dir() else [path]
    return list(dict.fromkeys(found))


def pairs(root, paths):
    fields = git(root, "diff", "HEAD", "--relative", "--name-status", "-M", "--diff-filter=R", "-z").split("\0")
    moved = {new: old for old, new in zip(fields[1::3], fields[2::3])}
    return [(moved.get(p, p), p) for p in paths]


def main(argv=None, root=ROOT):
    top = argparse.ArgumentParser(prog="brain.py lint", description="Run the linters and own rules of this project on your changes")
    top.add_argument("paths", nargs="*", help="files; default: everything that differs from the last commit")
    top.add_argument("--fix", action="store_true", help="let the linters repair what they can")
    top.add_argument("--all", action="store_true", help="every file of the project")
    top.add_argument("--audit", action="store_true", help="what is connected, and what could be set up")
    a = top.parse_args(argv)
    if a.audit:
        print(report(root))
        return 0
    paths = [n for n in git(root, "ls-files", "-z").split("\0") if n] if a.all else spread(root, affected.named(root, a.paths)) or affected.changed(root)
    failed = run(root, paths, a.fix)
    failed += project_guard.settings(root) or ([] if a.all else project_guard.problems(root, pairs(root, paths)))
    print("\n".join(failed) or "lint: ok", file=sys.stderr if failed else sys.stdout)
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main())
