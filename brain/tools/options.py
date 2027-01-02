import json

import autonomy
import project_guard
from common import ROOT, config, locked, state_dir, write

FILE = "Brain/project.json"
UPDATES = [[True, "Install by itself"], ["ask", "Tell me first"], [False, "Off"]]
MAY = [["ask", "Ask at the start"], ["wait", "Always wait for me"], ["allow", "Allow"]]
GROUPS = [
    ("Working together", [
        ("approval_before_start", "switch", True, "You approve work first", "Agents start only what you asked for or approved. They find work faster than you can judge it."),
        ("share_live", "switch", True, "Share live between computers", "Claims and the backlog go through your Git remote at once, so two computers never do the same work."),
        ("guards.deletion", "switch", True, "Protect the project from deletion", "An agent cannot delete the whole project, its history, most of its files or your home folder, also when someone asks for it in the chat. Only you switch this off."),
        ("guards.claims", "switch", True, "Protect claimed files", "An agent cannot change a file that another agent is working on."),
    ]),
    ("Quality", [
        ("guards.skills", "switch", True, "Read the skill first", "An agent is stopped once when it starts work without reading the skill for it."),
        ("guards.comments", "switch", True, "Code without comments", "Scripts consist solely of code. Comments cost tokens each time they are read, and go out of date."),
        ("guards.pipelines", "switch", True, "One pipeline for work that comes back", "An agent is stopped once when it writes the third script for the same work, or one for which a pipeline exists."),
        ("guards.reading", "switch", True, "Look at the map before reading a lot", "An agent that prints a whole long code file or searches the whole project gets the short answer of the code map first: where it is and who uses it. Doing it again always works. It saves tokens, because all that an agent reads is paid for again at each later step."),
        ("guards.duplicates", "switch", False, "Stop copies of code", "A commit with a new copy of existing code or files is refused."),
        ("guards.tests", "switch", False, "New code comes with a test", "A commit with new code that no test reaches is refused. Work that only a person can judge is listed as an exception, with its reason."),
        ("tests.on_commit", "switch", False, "Run the tests before each commit", "Runs the tests that a change can touch and refuses the commit when one fails. It needs a test command: ask any agent to set it. Best when they take less than a minute."),
        ("guards.lint", "switch", True, "Enforce the lint rules", "A commit with findings of the connected linters is refused. Ask any agent which linter fits this project."),
        ("done_when", "lines", [], "Always check before closing", "One condition per line. An agent must say what it saw for each one before any item closes."),
    ]),
    ("Autonomous runs", [
        (f"autonomous.{name}", "money" if name == "money" else "limit", "ask", title, why) for name, title, why in (
            ("money", "Spend money", "Up to the amount that you name."),
            ("publish", "Publish", "Push, merge, tag, release, or put something online."),
            ("delete", "Delete for good", "Delete or overwrite what cannot be recovered."),
            ("dependencies", "Add dependencies", "Add a new library, package or tool."),
            ("rules", "Change the rules", "Change a rule, guard or hook of the Brain."))
    ]),
    ("Staying current", [
        ("auto_update", "choice", True, "New versions of the Brain", "Takes over tested versions. What this project changed or added stays, and a version that does not work here is taken back. While this is on, agents leave the core files of the Brain as they came and put own rules, skills and scripts in their own places."),
        ("update_commit", "switch", True, "Commit an update", "Commits only the files of the update, on this computer. It never pushes."),
        ("best_practices_days", "number", 30, "Look for best practices every … days", "Puts a short search on the backlog. 0 switches it off."),
    ]),
    ("This page", [
        ("track_agents", "switch", True, "Show what agents do", "Keeps a short log on this computer, outside Git: which agent reads, edits or runs what. Agents never read it, so it costs no tokens."),
        ("open_hub", "switch", True, "Open this page by itself", "At most once a day, and only when it is not open yet. When off, open Brain/Hub.html yourself."),
        ("save_images", "switch", False, "Save chat pictures", "Keeps the pictures of Claude Code chats in ChatImages, outside Git. They take room and can be private."),
    ]),
]
KNOWN = {entry[0]: entry for _, entries in GROUPS for entry in entries}


def found(facts, name, default):
    for part in name.split("."):
        facts = facts.get(part) if isinstance(facts, dict) else None
    return default if facts is None else facts


def listed(root=ROOT):
    facts = config(root)
    return [{"title": title, "entries": [
        {"name": name, "kind": kind, "value": found(facts, name, default), "default": default, "title": label, "why": why,
         "choices": UPDATES if kind == "choice" else MAY if kind in ("limit", "money") else []} for name, kind, default, label, why in entries]} for title, entries in GROUPS]


def suits(kind, value):
    if kind == "switch":
        return isinstance(value, bool)
    if kind == "number":
        return type(value) is int and 0 <= value <= 3650
    if kind == "lines":
        return isinstance(value, list) and all(isinstance(v, str) and v.strip() for v in value)
    if kind == "choice":
        return any(value is choice or isinstance(value, str) and value == choice for choice, _ in UPDATES)
    return isinstance(value, str) and len(value) < 300


def switch_skill(name, on, root=ROOT):
    with locked(state_dir(root)) as held:
        if not held:
            raise ValueError("the settings are in use, try again")
        path = root / FILE
        facts = json.loads(path.read_text(encoding="utf-8-sig"))
        off = [n for n in facts.get("skills_off") or [] if n != name]
        facts["skills_off"] = off if on else [*off, name]
        write(path, json.dumps(facts, indent=2, ensure_ascii=False) + "\n")


def change(name, value, root=ROOT):
    if name not in KNOWN:
        raise ValueError(f"there is no setting {name}")
    if not suits(KNOWN[name][1], value):
        raise ValueError(f"{name} cannot be {json.dumps(value, ensure_ascii=False)}")
    if name.startswith("autonomous."):
        problem = autonomy.answer_problem(name.split(".")[1], value)
        if problem:
            raise ValueError("Name the highest amount with its currency, for example: at most 20 euro per run" if name == "autonomous.money" and value.startswith("allow") else problem)
    with locked(state_dir(root)) as held:
        if not held:
            raise ValueError("the settings are in use, try again")
        path = root / FILE
        facts = json.loads(path.read_text(encoding="utf-8-sig"))
        before = set(project_guard.settings(root, facts))
        place = facts
        *above, last = name.split(".")
        for part in above:
            if not isinstance(place.get(part), dict):
                place[part] = {}
            place = place[part]
        place[last] = value
        fresh = set(project_guard.settings(root, facts)) - before
        if fresh:
            raise ValueError("; ".join(sorted(fresh)))
        write(path, json.dumps(facts, indent=2, ensure_ascii=False) + "\n")
