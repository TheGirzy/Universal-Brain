import difflib
import functools
import re
from pathlib import Path

import autonomy
import code_map
import dup_guard
from backlog import covers
from common import config, content, git, is_pointer
from recall import inside as in_project

EXTRA = "Brain/project.json"


def on_disk(root, path):
    try:
        return (Path(root) / path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def at(root, revision, path):
    name = f"{revision}:{path}"
    return content(root, revision, path) if git(root, "rev-parse", "-q", "--verify", name) else None


def staged_pairs(root):
    fields, pairs, spot = git(root, "diff", "--cached", "--name-status", "-z", "-M").split("\0"), [], 0
    while spot < len(fields) - 1:
        status = fields[spot][:1]
        if status in "RC":
            pairs.append((fields[spot + 1], fields[spot + 2]))
            spot += 3
        else:
            pairs.append((None if status == "A" else fields[spot + 1], None if status == "D" else fields[spot + 1]))
            spot += 2
    return renamed(root, pairs)


def alike(one, two):
    return difflib.SequenceMatcher(None, one.splitlines(), two.splitlines(), autojunk=False).quick_ratio() > 0.5


def renamed(root, pairs):
    gone, fresh = [b for b, a in pairs if a is None], [a for b, a in pairs if b is None]
    if not gone or not fresh:
        return pairs
    joined, large = {}, None
    for path in gone:
        if not is_pointer(git(root, "show", f"HEAD:{path}")):
            continue
        large = [a for a in fresh if is_pointer(git(root, "show", f":{a}"))] if large is None else large
        was = content(root, "HEAD", path)
        left = sorted((a for a in large if a not in joined and Path(a).suffix == Path(path).suffix), key=lambda a: Path(a).name != Path(path).name)
        near = next((a for a in left if is_pointer(was) or alike(was, content(root, "", a))), None)
        if near:
            joined[near] = path
    return [(joined.get(a, b), a) for b, a in pairs if not (a is None and b in joined.values())]


def unknown(old, path):
    return bool(path) and is_pointer(old(path))


def inside(text, path, names):
    extension = Path(path).suffix.lower()
    if extension not in code_map.LANGUAGE:
        return ""
    lines = text.split("\n")
    return "\n".join("\n".join(lines[d[2] - 1:d[3]]) for d in code_map.parsed(text, extension)["defs"] if d[0] in names)


def count(entry, path, read):
    text = read(path) if path and any(covers(p, path) for p in entry["files"]) else None
    if text is None:
        return 0
    if entry.get("inside"):
        text = inside(text, path, entry["inside"])
    return len(re.findall(entry["pattern"], text, re.M))


def instead(entries, pairs, old, new):
    found = []
    for entry in entries:
        for before, after in pairs:
            if after and after not in entry.get("allowed", []) and not unknown(old, before) and count(entry, after, new) > count(entry, before, old):
                found.append(f"{after}: [{entry['id']}] {entry['use']}. If this place needs it, add the file to `allowed` of this entry in {EXTRA}, with the owner's yes")
    return found


def keep(entries, pairs, old, new):
    found, touched = [], {p for pair in pairs for p in pair if p}
    for entry in entries:
        path = entry["file"]
        if path in touched:
            was, now = old(path), new(path)
            if is_pointer(now):
                continue
            if was is not None and re.search(entry["pattern"], was, re.M) and (now is None or not re.search(entry["pattern"], now, re.M)):
                found.append(f"{path}: [{entry['id']}] is gone. {entry['why']}. Put it back; when you moved it, change its entry in {EXTRA} in this commit")
        elif EXTRA in touched and not is_pointer(new(path)) and not re.search(entry["pattern"], new(path) or "", re.M):
            found.append(f"{EXTRA}: [{entry['id']}] does not match {path}, so it protects nothing")
    return found


def layer_of(layers, path):
    fits = [(len(folder), name) for name, layer in layers.items() for folder in layer["folders"] if path.startswith(folder.rstrip("/") + "/")]
    return max(fits)[1] if fits else None


def as_type(word, text, language):
    name = rf"{re.escape(word)}(?:<[^;{{}}]*?>)?\??(?:\[\])*"
    return re.search(rf"(?<![.\w]){name}\s+\w|\bnew\s+{name}\b|[<(:]\s*{name}\s*[>,){{]|(?<![.\w]){re.escape(word)}\.\w|\b(?:is|as)\s+(?:not\s+)?{name}(?!\w)|,\s*{name}\s*[>{{]", code_map.cleaned(text, language))


def split(root, word, family):
    return all(re.search(rf"\bpartial\s+(?:class|struct|interface|record)\s+{re.escape(word)}\b", on_disk(root, m) or "") for m in family)


def outside(root, the_map, layers, mine, value, known, word, text):
    family = sorted(m for m in known if the_map.files[m]["language"] == value["language"])
    homes = {layer_of(layers, m) for m in family}
    clear = value["language"] == "cs" and len(family) > 2 and not homes & {None, mine, *layers[mine].get("may_use", [])}
    return family[:1] if clear and split(root, word, family) and as_type(word, text, value["language"]) else []


def crossings(root, layers, pairs, old, new, the_map=None):
    found = []
    pairs = [(b, a) for b, a in pairs if a and layer_of(layers, a) and Path(a).suffix.lower() in code_map.LANGUAGE]
    if not pairs:
        return found
    the_map = the_map or code_map.Map(root)
    makers = {}
    for name, defs in the_map.main.items():
        for d in defs:
            makers.setdefault(d[0], set()).add(name)
    for before, after in pairs:
        if unknown(old, before):
            continue
        mine = layer_of(layers, after)
        extension = Path(after).suffix.lower()
        value = code_map.parsed(new(after) or "", extension)
        was = set(code_map.parsed(old(before) or "", extension)["used"]) if before and layer_of(layers, before) == mine else set()
        own, seen = {d[0] for d in value["defs"]}, set()
        for word in sorted(set(value["used"]) - was - own):
            known = makers.get(word, set()) - {after} if after in the_map.system else set()
            for maker in the_map.choose(after, value, word, known) or outside(root, the_map, layers, mine, value, known, word, new(after) or ""):
                theirs = layer_of(layers, maker)
                seen.add(maker)
                if theirs and theirs != mine and theirs not in layers[mine].get("may_use", []):
                    found.append(f"{after}: `{word}` is in layer {theirs} ({maker}), and {mine} may use only {', '.join(layers[mine].get('may_use', [])) or 'itself'}. "
                                 "Talk through a contract in a layer that both may use")
        earlier = the_map.resolve(before, code_map.parsed(old(before) or "", extension)) if before and layer_of(layers, before) == mine else set()
        for maker in sorted(the_map.resolve(after, value) - earlier - seen):
            theirs = layer_of(layers, maker)
            if theirs and theirs != mine and theirs not in layers[mine].get("may_use", []):
                found.append(f"{after}: it imports {maker} of layer {theirs}, and {mine} may use only {', '.join(layers[mine].get('may_use', [])) or 'itself'}")
    return found


LISTS = {"needs": ("name", "check"), "keep": ("id", "file", "pattern", "why"), "instead": ("id", "files", "pattern", "use"), "checks": ("name", "command"), "lint": ("name", "files", "command")}


def examples(entry):
    try:
        rule = re.compile(entry["pattern"], re.M)
        shown = {kind: entry[kind] if isinstance(entry.get(kind), list) else [] for kind in ("bad", "good")}
        missed, hit = [t for t in shown["bad"] if not rule.search(t)], [t for t in shown["good"] if rule.search(t)]
    except (KeyError, TypeError, re.error) as error:
        return [f"{EXTRA}: [{entry.get('id')}] in `instead` has a wrong pattern or example ({error})"]
    return [f"{EXTRA}: [{entry.get('id')}] does not find its bad example: {t}" for t in missed] + [f"{EXTRA}: [{entry.get('id')}] stops its good example: {t}" for t in hit]


def settings(root, facts=None):
    facts, found = config(root) if facts is None else facts, []
    for key, wanted in LISTS.items():
        value = facts.get(key, [])
        for entry in value if isinstance(value, list) else [value]:
            if not isinstance(value, list) or not isinstance(entry, dict) or any(k not in entry for k in wanted):
                found.append(f"{EXTRA}: each entry of `{key}` needs {', '.join(wanted)}; see Brain/SETTINGS.md")
                break
    better, linters = facts.get("instead", []), facts.get("lint", [])
    found += [bad for entry in (better if isinstance(better, list) else []) if isinstance(entry, dict) for bad in examples(entry)]
    if isinstance(linters, list) and any(isinstance(e, dict) and all(k in e for k in LISTS["lint"]) and not (
            isinstance(e["files"], list) and e["files"] and all(isinstance(v, str) and v.strip() for v in [e["name"], e["command"], e.get("fix", "-"), e.get("in", "-"), *e["files"]])) for e in linters):
        found.append(f"{EXTRA}: `lint` holds `name`, `command` and `fix` as text, `in` as a folder, and `files` as a list of paths; see Brain/SETTINGS.md")
    if isinstance(linters, list) and any("{" in f for e in linters if isinstance(e, dict) and isinstance(e.get("files"), list) for f in e["files"] if isinstance(f, str)):
        found.append(f"{EXTRA}: `files` in `lint` takes `*` and `**`; write `{{a,b}}` as two paths")
    layers = facts.get("layers", {})
    if not isinstance(layers, dict) or any(not isinstance(v, dict) or not isinstance(v.get("folders"), list) for v in layers.values()):
        found.append(f"{EXTRA}: `layers` is an object of names, each with `folders` and `may_use`; see Brain/SETTINGS.md")
    if not isinstance(facts.get("done_when", []), list) or not all(isinstance(c, str) and c.strip() for c in facts.get("done_when", [])):
        found.append(f"{EXTRA}: `done_when` is a list of sentences; see Brain/SETTINGS.md")
    found += [f"{EXTRA}: {bad}; see Brain/SETTINGS.md" for bad in autonomy.settings_problems(facts)]
    if not isinstance(facts.get("guards", {}), dict):
        found.append(f"{EXTRA}: `guards` is an object of switches; see Brain/SETTINGS.md")
    for key in ("not_ours", "work_folders", "recall", "skills_off", "map_skip"):
        value = facts.get(key, [])
        if not isinstance(value, list) or not all(isinstance(entry, str) and entry.strip() for entry in value):
            found.append(f"{EXTRA}: `{key}` is a list of names; see Brain/SETTINGS.md")
        elif key in ("work_folders", "recall") and not all(map(in_project, value)):
            found.append(f"{EXTRA}: `{key}` holds paths inside the project; see Brain/SETTINGS.md")
        elif key == "skills_off":
            found += [f"{EXTRA}: `skills_off` names {name}, and there is no such skill" for name in value if not (Path(root) / "Brain/skills" / name / "SKILL.md").is_file()]
    if not dup_guard.sound(facts.get("duplicates", {})):
        found.append(f"{EXTRA}: `duplicates` holds `lines` and `characters` (whole numbers above 0), and `only` and `skip` (lists of paths); see Brain/SETTINGS.md")
    days = facts.get("best_practices_days", 0)
    if type(days) is not int or days < 0:
        found.append(f"{EXTRA}: `best_practices_days` is a whole number of days, 0 for never; see Brain/SETTINGS.md")
    if facts.get("auto_update", True) not in (True, False, "ask") or type(facts.get("auto_update", True)) is int:
        found.append(f"{EXTRA}: `auto_update` is true, \"ask\" or false; see Brain/SETTINGS.md")
    run = facts.get("tests") if isinstance(facts.get("tests"), dict) else {}
    if not isinstance(run.get("command", ""), str) or not isinstance(run.get("on_commit", False), bool):
        found.append(f"{EXTRA}: in `tests`, `command` is text and `on_commit` is true or false; see Brain/SETTINGS.md")
    if not isinstance(facts.get("tests", {}), dict):
        found.append(f"{EXTRA}: `tests` is an object with `command`; see Brain/SETTINGS.md")
    elif not isinstance(facts.get("tests", {}).get("without", {}), dict) or not all(isinstance(w, str) and w.strip() for w in facts.get("tests", {}).get("without", {}).values()):
        found.append(f"{EXTRA}: `tests.without` names paths, each with its reason; see Brain/SETTINGS.md")
    return found


def problems(root, pairs=None):
    facts = config(root)
    layers, kept, better = facts.get("layers", {}), facts.get("keep", []), facts.get("instead", [])
    if not (layers or kept or better):
        return []
    staged = pairs is None
    pairs = staged_pairs(root) if staged else pairs

    @functools.lru_cache(maxsize=None)
    def old(path):
        return at(root, "HEAD", path)

    @functools.lru_cache(maxsize=None)
    def new(path):
        return at(root, "", path) if staged else on_disk(root, path)

    try:
        return instead(better, pairs, old, new) + keep(kept, pairs, old, new) + crossings(root, layers, pairs, old, new)
    except (KeyError, TypeError, AttributeError, re.error) as error:
        return [f"{EXTRA}: `layers`, `keep` or `instead` has a wrong entry ({error!r}); see Brain/SETTINGS.md"]
