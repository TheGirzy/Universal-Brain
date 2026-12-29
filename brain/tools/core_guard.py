import contextlib
import hashlib
import json
from pathlib import Path

from backlog import home, tidy
from common import config, git, read_json

MANIFEST = "Brain/.installed.json"
NEWS = "Brain/.update/"
TOOLS = "Brain/tools/"
JOINING = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "SQUASH_MSG", "rebase-merge", "rebase-apply")
WHY = "It is part of the core that updates replace"


def closed(root):
    return config(root).get("auto_update", True) is not False and ((Path(root) / MANIFEST).is_file() or bool(listed(root, "HEAD")))


def on_disk(root):
    with contextlib.suppress(ValueError):
        found = read_json(Path(root) / MANIFEST, {}).get("files", {})
        return found if isinstance(found, dict) else {}
    return {}


def files(root):
    return on_disk(root) or listed(root, "HEAD")


def joining(root):
    places = git(root, "rev-parse", *[part for name in JOINING for part in ("--git-path", name)]).splitlines()
    return any((Path(root) / place).exists() for place in places)


def own_tools(root, known):
    return [name for path in sorted((Path(root) / TOOLS).rglob("*")) if path.is_file() and "__pycache__" not in path.parts and (name := path.relative_to(root).as_posix()) not in known]


def digest(data):
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()[:16]


def waits(root, name):
    return (Path(root) / NEWS / name.removeprefix("Brain/")).is_file()


def place(name):
    parts = name.split("/")
    if name == MANIFEST:
        return "only the installer writes it"
    if name.startswith(TOOLS):
        return "put a script of this project in Brain/own/, and look in Brain/SETTINGS.md for a setting that does it"
    if parts[1] == "skills" and len(parts) > 3:
        return f"write what holds only here in Brain/skills/{parts[2]}/" + ("trigger.own.txt" if parts[-1] == "trigger.txt" else "THIS-PROJECT.md") + ", which agents read with the skill and which wins from it"
    if parts[1] == "roles":
        return f"write what holds only here in Brain/roles/this-project/{parts[-1]}, which agents read with the role and which wins from it"
    return "write a rule or fact of this project in Brain/PROJECT.md, which wins from it"


def advice(name):
    return (f"{name}: {WHY}, so here it stays as it came; {place(name)}. New skills, roles, rules and scripts of this project are welcome (Brain/CHANGING-THE-BRAIN.md, step 3). "
            "A fault in the core is repaired in the Universal Brain: tell the owner what is wrong")


def refusal(root, paths):
    for path in paths:
        here = home(path, root)
        if not closed(here):
            continue
        name = tidy(path, here)
        known = {n.casefold(): n for n in [*files(here), MANIFEST]}
        real = known.get(name.casefold())
        if not real and name.casefold().startswith(TOOLS.casefold()) and not (Path(here) / name).exists():
            real = name
        if real and not waits(here, real) and not git(here, "ls-files", "-u", "--", real).strip():
            return advice(real)
    return None


def listed(root, revision):
    try:
        found = json.loads(git(root, "show", f"{revision}:{MANIFEST}")).get("files", {})
        return found if isinstance(found, dict) else {}
    except (ValueError, AttributeError):
        return {}


def staged(root):
    if not closed(root):
        return []
    before = listed(root, "HEAD")
    if not before:
        return []
    now = listed(root, "")
    if not now:
        return [f"{MANIFEST}: it is gone or damaged, and without it no update can come. Put it back: `git checkout HEAD -- {MANIFEST}`"]
    if joining(root):
        return []
    found, disk = [], on_disk(root)
    fields = git(root, "diff", "--cached", "--name-status", "--no-renames", "-z", "--", "Brain").split("\0")
    for state, name in zip(fields[::2], fields[1::2]):
        if name not in now:
            if state == "A" and name.startswith(TOOLS) and name not in disk:
                found.append(advice(name))
            continue
        if now[name] != before.get(name) or disk.get(name, now[name]) != now[name] or waits(root, name):
            continue
        if state == "D":
            found.append(f"{name}: {WHY}, and it is gone. Put it back; `skills_off` in Brain/project.json switches off a skill that this project does not want")
        elif digest(git(root, "show", f":{name}").encode("utf-8")) != now[name]:
            found.append(advice(name))
    return found


def changed(root):
    if not closed(root):
        return []
    root, known = Path(root), files(root)
    return [name for name, came in known.items() if not waits(root, name) and (root / name).is_file() and digest((root / name).read_bytes()) != came] + own_tools(root, known)


def unread(root):
    brain = Path(root) / "Brain"
    skills = [path for name in ("THIS-PROJECT.md", "trigger.own.txt") for path in sorted((brain / "skills").glob(f"*/{name}")) if not (path.parent / "SKILL.md").is_file()]
    roles = [path for path in sorted((brain / "roles/this-project").glob("*.md")) if not (brain / "roles" / path.name).is_file()]
    return [f"{path.relative_to(root).as_posix()}: no agent reads it, because there is no {'role' if path in roles else 'skill'} with this name" for path in skills + roles]
