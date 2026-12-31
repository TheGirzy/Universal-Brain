import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import affected
import comment_guard
import core_guard
import cover_guard
import delete_guard
import dup_guard
import env_log
import lint
import pipelines
import project_guard
import share
import skills
from backlog import DONE, OPEN, Backlog, problems
from common import TOOL, config, guards as guards_of, git, read_json, state_dir

LINK = re.compile(r"\]\((?!https?:|#|mailto:)([^)\s]+)\)")
PROHIBITION = re.compile(r"(?:^|[.:;,|>(*]\s*|^\s*(?:-|\d+\.)\s+|\b(?:and|or|but|so)\s+)\**(?:never|do not|don't|avoid)\b|\b(?:must|may|should) (?:not|never)\b", re.I)
LOADED = 20_000
DELEGATE = '#!/bin/sh\nexec sh "$(git rev-parse --show-toplevel)/Brain/tools/pre-commit" "$@"\n'


def dead_links(root):
    found = []
    for path in sorted((root / "Brain").rglob("*.md")):
        if path.relative_to(root / "Brain").parts[0] in ("work", ".state", ".update"):
            continue
        text = re.sub(r"```.*?```|`[^`\n]*`", "", path.read_text(encoding="utf-8", errors="replace"), flags=re.S)
        for target in LINK.findall(text):
            if not (path.parent / target.split("#")[0]).exists():
                found.append(f"{path.relative_to(root).as_posix()}: dead link {target}")
    return found


def wording(root):
    found = []
    for path in rule_files(root):
        text = re.sub(r"```.*?```|`[^`\n]*`", lambda m: re.sub(r"[^\n]", " ", m[0]), path.read_text(encoding="utf-8", errors="replace"), flags=re.S)
        for number, line in enumerate(text.splitlines(), 1):
            if PROHIBITION.search(line):
                found.append(f"{path.relative_to(root).as_posix()}:{number}: say what to do instead: {line.strip()[:110]}")
    return found


def weight(root):
    names = ("AGENTS.md", "CLAUDE.md", "Brain/RULES.md", "Brain/PROJECT.md")
    sizes = {n: len((root / n).read_text(encoding="utf-8", errors="replace")) for n in names if (root / n).is_file()}
    total, general = sum(sizes.values()), core_guard.files(root)
    own = [p.parent for p in sorted((root / "Brain/skills").glob("*/SKILL.md")) if p.relative_to(root).as_posix() not in general]
    found = [f"Skill {p.name} is of this project and has no trigger.txt, so nothing chooses it or asks for it: add its words (Brain/CHANGING-THE-BRAIN.md, step 4)" for p in own if not (p / "trigger.txt").is_file()]
    found += core_guard.unread(root) + lint.hints(root)
    core = core_guard.changed(root)
    if core:
        found.append(f"This project changed or added {len(core)} file(s) in the core that updates replace: {', '.join(core[:5])}{' ...' if len(core) > 5 else ''}. "
                     "Move the own text to its own place (Brain/skills/grow-the-brain/SKILL.md, section Core and own)")
    if total <= LOADED:
        return found
    return [*found, f"Every session loads {total:,} characters of rules, about {total // 4:,} tokens ({', '.join(f'{n} {s:,}' for n, s in sizes.items())}). "
            "Keep there only what every task needs and an agent cannot find by itself; move the rest to a skill or a document"]


def rule_files(root):
    brain = root / "Brain"
    return [brain / "RULES.md", *sorted((brain / "skills").rglob("*.md")), *sorted((brain / "roles").rglob("*.md"))]


def run_checks(root, only_commit=False):
    failed = []
    for check in config(root).get("checks", []):
        if only_commit and not check.get("on_commit"):
            continue
        print(f"{check['name']}: {check['command']}", flush=True)
        if (alone(root, check["command"]) if only_commit and check.get("clean") else subprocess.run(check["command"], cwd=root, shell=True).returncode):
            failed.append(f"check failed: {check['name']}")
    return failed


def alone(root, command):
    with tempfile.TemporaryDirectory() as folder:
        git(root, "checkout-index", "-a", f"--prefix={Path(folder).as_posix()}/")
        return subprocess.run(command, cwd=folder, shell=True).returncode


def pre_commit(root):
    found = Backlog(root).staged()
    staged = [f for f in git(root, "diff", "--cached", "--name-only", "-z").split("\0") if f]
    if any(f.startswith(("Brain/skills/", "Brain/roles/")) for f in staged):
        found += skills.problems(root)
    if any(f.startswith("Brain/pipelines/") for f in staged):
        found += pipelines.problems(root)
    guards = guards_of(root)
    if guards.get("claims", True):
        live = share.Share(root, session=os.environ.get("CLAUDE_CODE_SESSION_ID"), patience=share.QUICK)
        live.refresh(told=False)
        log = Backlog(root, session=live.session, here=live.here)
        found += log.mixed(log.staged_paths())
        if mine := log.mine():
            print(f"backlog: still in progress in your name: {', '.join(mine)}. Does this commit finish it? Then use `{TOOL} done`.")
    if guards.get("comments", False):
        found += [f"{path}: added comment: {c[:100]}" for path, c in comment_guard.staged_findings(root)]
    if guards.get("duplicates", False) and dup_guard.main([], root):
        found.append("new copy of code or of a file: use or extend the existing one (Brain/RULES.md rule 10)")
    if guards.get("tests", False) and not git(root, "rev-parse", "-q", "--verify", "MERGE_HEAD"):
        found += cover_guard.untested(root)
    found += core_guard.staged(root) + delete_guard.staged(root)
    found += project_guard.problems(root)
    found += project_guard.settings(root)
    found = found or lint.staged(root)
    tests = not found and config(root).get("tests", {}).get("on_commit")
    staged = set(affected.changed(root, staged=True)) if tests else set()
    apart = sorted(staged & set(git(root, "diff", "--name-only", "-z").split("\0")))
    if apart:
        found.append(f"only a part of {', '.join(apart)} is staged, so the tests would judge another version than the commit. Commit the whole file")
    elif tests and affected.run(root, affected.changed(root, staged=True)):
        found.append("the tests that this change can affect do not pass")
    return found or run_checks(root, only_commit=True)


def install_hook(root):
    where = git(root, "rev-parse", "--git-path", "hooks/pre-commit").strip()
    if not where:
        return "commit check: this folder is not a Git repository, skipped"
    if git(root, "rev-parse", "--show-prefix").strip():
        return "commit check: NOT installed, because this project is a folder inside a larger Git repository"
    hook = root / where
    current = hook.read_text(encoding="utf-8", errors="replace") if hook.exists() else None
    if current == DELEGATE:
        return "commit check: already installed"
    if current is not None:
        if "Brain/tools/pre-commit" in current:
            return "commit check: part of the project's own hook"
        return f"commit check: NOT installed, {where} has other content. Add this line to it: sh Brain/tools/pre-commit || exit 1"
    hook.parent.mkdir(parents=True, exist_ok=True)
    hook.write_text(DELEGATE, encoding="utf-8", newline="\n")
    hook.chmod(0o755)
    return "commit check: installed"


def doctor(root):
    log = Backlog(root)
    found = problems(log.read(OPEN), log.read(DONE), "", log.read(DONE))
    found += skills.problems(root) + pipelines.problems(root) + env_log.problems(root) + dead_links(root) + project_guard.settings(root)
    for name in ("Brain/project.json", ".claude/settings.json", ".codex/hooks.json"):
        try:
            read_json(root / name, {})
        except ValueError as error:
            found.append(str(error))
    probe = state_dir(root) / "probe"
    try:
        probe.parent.mkdir(parents=True, exist_ok=True)
        probe.write_text("x", encoding="utf-8")
        probe.unlink()
    except OSError:
        found.append(f"{probe.parent} cannot be written: agents cannot see each other's claims from here")
    if sys.version_info < (3, 10):
        found.append("Python 3.10 or newer is needed")
    return found
