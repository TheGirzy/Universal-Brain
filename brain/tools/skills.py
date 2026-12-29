import re
from pathlib import Path

import skill_guard

MARK = "This is a discovery stub."
SKILL_STUBS = (".claude/skills", ".agents/skills")
ROLE_STUBS = ".claude/agents"
INDEX = "Brain/skills/INDEX.md"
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
    skills = {p.parent.name: front(p) for p in sorted((root / "Brain/skills").glob("*/SKILL.md"))}
    roles = {p.stem: front(p) for p in sorted((root / "Brain/roles").glob("*.md"))}
    return skills, roles


def stub(name, facts, target, extra=""):
    return (f"---\nname: {name}\ndescription: {facts.get('description', '')}\n{extra}---\n{MARK} The text is in `{target}`, one place for every agent.\n\n"
            f"Read `{target}` in full now and follow it. Paths in it that start with `Brain/` are from the project root.\n")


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
            files[f"{folder}/{name}/SKILL.md"] = stub(name, facts, f"Brain/skills/{name}/SKILL.md")
    for name, facts in roles.items():
        extra = f"disallowedTools: {facts['disallowedTools']}\n" if facts.get("disallowedTools") else ""
        files[f"{ROLE_STUBS}/{name}.md"] = stub(name, facts, f"Brain/roles/{name}.md", extra)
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
