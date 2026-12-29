import argparse
import math
import re
import sys
from collections import Counter
from pathlib import Path

import skill_guard
from common import ROOT, git, paths_of, reading
from recall import words

MARK = "This is a discovery stub."
SKILL_STUBS = (".claude/skills", ".agents/skills")
ROLE_STUBS = ".claude/agents"
INDEX = "Brain/skills/INDEX.md"
GATES = {"task-workflow", "specification", "verification", "git-integration", "autonomous-mode", "grow-the-brain"}
MOST = 3
ENOUGH = 3
NEAR = 0.5
NAMED = 5
COMMON = set(words("""use used before after when any also only not new old make makes made making change changed changes create review judge improve keep need needs add set
    work working works task project thing something read write part one two all each every other them they you your its into with without between start fix repair correct
    replace update app good fast kind way own time place person people"""))
NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def front(path):
    match = re.match(r"---\r?\n(.*?)\r?\n---\r?\n", path.read_text(encoding="utf-8"), re.S)
    found = {}
    for line in match[1].splitlines() if match else ():
        key, sign, value = line.partition(":")
        if sign and not line.startswith((" ", "\t", "-")):
            found[key.strip()] = value.strip()
    return found


def entries(root):
    off = paths_of(root, "skills_off")
    skills = {p.parent.name: front(p) for p in sorted((root / "Brain/skills").glob("*/SKILL.md")) if p.parent.name not in off}
    roles = {p.stem: front(p) for p in sorted((root / "Brain/roles").glob("*.md"))}
    return skills, roles


def stub(name, facts, places, extra=""):
    target, *own = [places] if isinstance(places, str) else places
    more = f"Then read `{own[0]}` in full: it says what holds in this project, and it wins.\n" if own else ""
    return (f"---\nname: {name}\ndescription: {facts.get('description', '')}\n{extra}---\n{MARK} The text is in `{target}`, one place for every agent.\n\n"
            f"Read `{target}` in full now and follow it. Paths in it that start with `Brain/` are from the project root.\n{more}")


def index(skills, roles, root):
    def plain(text):
        return text.strip("\"'").replace("|", "/")

    rows = [f"| [{n}]({n}/SKILL.md) | {plain(f.get('description', ''))} |" for n, f in skills.items()]
    people = [f"| [{n}](../roles/{n}.md) | {plain(f.get('description', ''))} |" for n, f in roles.items()]
    return "\n".join([
        "# Skills and roles", "",
        "Made by `python Brain/tools/brain.py sync`; only that command writes this file. A skill is a Markdown file that any model can follow. "
        "Clients that look for skills themselves find them through stubs in `.claude/skills` (Claude Code) and `.agents/skills` (Codex, Gemini, Antigravity, Copilot, Windsurf) [W11].", "",
        "| Skill | What it does and when to use it |", "|---|---|", *rows, "",
        "## Roles", "", "A role is a separate agent with its own job. A client without helper agents runs a role in a new session: give it the role file.", "",
        "| Role | Job |", "|---|---|", *people, ""])


def wanted(root):
    skills, roles = entries(root)
    files = {INDEX: index(skills, roles, root)}
    for name, facts in skills.items():
        for folder in SKILL_STUBS:
            files[f"{folder}/{name}/SKILL.md"] = stub(name, facts, reading(root, "skills", name))
    for name, facts in roles.items():
        extra = f"disallowedTools: {facts['disallowedTools']}\n" if facts.get("disallowedTools") else ""
        files[f"{ROLE_STUBS}/{name}.md"] = stub(name, facts, reading(root, "roles", name), extra)
    return files


def same(path, text):
    return path.is_file() and path.read_bytes().decode("utf-8", "replace").replace("\r\n", "\n") == text


def ours(path):
    return MARK in path.read_text(encoding="utf-8", errors="replace")


def state(root):
    files = wanted(root)
    old = [p for folder in SKILL_STUBS for p in (root / folder).glob("*/SKILL.md")] + list((root / ROLE_STUBS).glob("*.md"))
    gone = [p for p in old if p.relative_to(root).as_posix() not in files and ours(p)]
    taken = [n for n in files if n != INDEX and (root / n).is_file() and not ours(root / n)]
    stale = [n for n, text in files.items() if n not in taken and not same(root / n, text)]
    return files, stale, gone, taken


def sync(root):
    files, stale, gone, taken = state(root)
    for name in stale:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(files[name], encoding="utf-8", newline="\n")
    for path in gone:
        path.unlink()
        if path.name == "SKILL.md" and not any(path.parent.iterdir()):
            path.parent.rmdir()
    out = [f"skills: {len(stale)} file(s) written, {len(gone)} removed"]
    out += [f"left alone, the project has its own file: {n}" for n in taken]
    return out


def problems(root):
    found = skill_guard.problems(root)
    skills, roles = entries(root)
    for kind, group in (("skill", skills), ("role", roles)):
        for name, facts in group.items():
            about = facts.get("description", "")
            if facts.get("name") != name:
                found.append(f"{kind} {name}: `name` in the header must be the same as the folder or file")
            if not NAME.fullmatch(name) or len(name) > 64:
                found.append(f"{kind} {name}: use lowercase letters, numbers and single hyphens, 64 at most")
            if not about or len(about) > 1024:
                found.append(f"{kind} {name}: the description needs 1 to 1024 characters, has {len(about)}")
            if about[:1] not in "\"'" and (": " in about or " #" in about):
                found.append(f"{kind} {name}: put the description in double quotes, it holds `: ` or ` #`")
    _, stale, gone, _ = state(root)
    if stale or gone:
        found.append(f"stubs or index are out of date ({len(stale) + len(gone)}): run `python Brain/tools/brain.py sync`")
    return found


def expanded(root, files):
    from backlog import covers
    known = git(root, "ls-files", "-co", "--exclude-standard", "-z").split("\0") if any(not (root / f).is_file() for f in files) else []
    return list(dict.fromkeys(name for f in files for name in ([k for k in known if k and covers(f.rstrip("/"), k)] or [f])))


def ranked(root, task, files=()):
    skills, _ = entries(root)
    asked = set(words(task)) - COMMON
    texts = {name: (set(words(name.replace("-", " "))), set(words(f"{name.replace('-', ' ')} {facts.get('description', '')}"))) for name, facts in skills.items()}
    seen = Counter(w for _, about in texts.values() for w in about)
    value = {name: (len(asked & about) >= ENOUGH and name not in GATES) * sum(math.log(1 + len(texts) / seen[w]) * (1.5 if w in title else 1) for w in asked & about) for name, (title, about) in texts.items()}
    for skill, kind, _, pattern in skill_guard.rules_of(root):
        if kind == "task" and skill in value:
            value[skill] += NAMED * min(2, len({m[0].casefold() for m in re.finditer(rf"(?<!\w)(?:{pattern})(?!\w)", task, re.I)}))
    real = expanded(root, files)
    sure = [skill for skill, kind, _, pattern in skill_guard.rules_of(root) if kind == "file" and real and 2 * sum(bool(re.search(pattern, f)) for f in real) >= len(real)]
    best = max(value.values(), default=0)
    close = [name for name in sorted(value, key=lambda n: (-value[n], n)) if value[name] >= max(1, NEAR * best)]
    return list(dict.fromkeys([*sure, *close]))[:MOST]


def for_item(root, task, files=()):
    return [name for name in ranked(Path(root), task, files) if name not in GATES]


def main(argv=None, root=ROOT):
    top = argparse.ArgumentParser(prog="brain.py skills", description="Choose the few skills that fit a task. Say in a few English words what the work is")
    top.add_argument("words", nargs="*")
    top.add_argument("--files", nargs="+", default=[], help="the files that the work changes")
    a = top.parse_args(argv)
    skills, _ = entries(root)
    found = ranked(root, " ".join(a.words), [f.replace("\\", "/") for f in a.files])
    for name in found:
        print(f"{' and '.join(reading(root, 'skills', name))}: {skills[name].get('description', '').strip(chr(34))}")
    rest = ", ".join(name for name in skills if name not in found)
    print(f"Read only those of these that the work needs, in full. The others stay closed until the work turns to them: {rest}" if found else
          f"No skill clearly fits these words. Read one only when its name covers the work: {rest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
