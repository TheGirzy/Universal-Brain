import re
from pathlib import Path

import autonomy
import code_map
from backlog import covers
from common import config, git

EXTRA = "Brain/project.json"


def on_disk(root, path):
    try:
        return (Path(root) / path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def at(root, revision, path):
    name = f"{revision}:{path}"
    return git(root, "show", name) if git(root, "rev-parse", "-q", "--verify", name) else None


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
    return pairs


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
            if after and after not in entry.get("allowed", []) and count(entry, after, new) > count(entry, before, old):
                found.append(f"{after}: [{entry['id']}] {entry['use']}. If this place needs it, add the file to `allowed` of this entry in {EXTRA}, with the owner's yes")
    return found


def keep(entries, pairs, old, new):
    found, touched = [], {p for pair in pairs for p in pair if p}
    for entry in entries:
        path = entry["file"]
        if path in touched:
            was, now = old(path), new(path)
            if was is not None and re.search(entry["pattern"], was, re.M) and (now is None or not re.search(entry["pattern"], now, re.M)):
                found.append(f"{path}: [{entry['id']}] is gone. {entry['why']}. Put it back; when you moved it, change its entry in {EXTRA} in this commit")
        elif EXTRA in touched and not re.search(entry["pattern"], new(path) or "", re.M):
            found.append(f"{EXTRA}: [{entry['id']}] does not match {path}, so it protects nothing")
    return found


def layer_of(layers, path):
    fits = [(len(folder), name) for name, layer in layers.items() for folder in layer["folders"] if path.startswith(folder.rstrip("/") + "/")]
    return max(fits)[1] if fits else None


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
        mine = layer_of(layers, after)
        extension = Path(after).suffix.lower()
        value = code_map.parsed(new(after) or "", extension)
        was = set(code_map.parsed(old(before) or "", extension)["used"]) if before and layer_of(layers, before) == mine else set()
        own, seen = {d[0] for d in value["defs"]}, set()
        for word in sorted(set(value["used"]) - was - own):
            for maker in the_map.choose(after, value, word, makers.get(word, set()) - {after}) if after in the_map.system else []:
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


LISTS = {"needs": ("name", "check"), "keep": ("id", "file", "pattern", "why"), "instead": ("id", "files", "pattern", "use"), "checks": ("name", "command")}


def settings(root, facts=None):
    facts, found = config(root) if facts is None else facts, []
    for key, wanted in LISTS.items():
        value = facts.get(key, [])
        for entry in value if isinstance(value, list) else [value]:
            if not isinstance(value, list) or not isinstance(entry, dict) or any(k not in entry for k in wanted):
                found.append(f"{EXTRA}: each entry of `{key}` needs {', '.join(wanted)}; see Brain/SETTINGS.md")
                break
    layers = facts.get("layers", {})
    if not isinstance(layers, dict) or any(not isinstance(v, dict) or not isinstance(v.get("folders"), list) for v in layers.values()):
        found.append(f"{EXTRA}: `layers` is an object of names, each with `folders` and `may_use`; see Brain/SETTINGS.md")
    if not isinstance(facts.get("done_when", []), list) or not all(isinstance(c, str) and c.strip() for c in facts.get("done_when", [])):
        found.append(f"{EXTRA}: `done_when` is a list of sentences; see Brain/SETTINGS.md")
    found += [f"{EXTRA}: {bad}; see Brain/SETTINGS.md" for bad in autonomy.settings_problems(facts)]
    days = facts.get("best_practices_days", 0)
    if type(days) is not int or days < 0:
        found.append(f"{EXTRA}: `best_practices_days` is a whole number of days, 0 for never; see Brain/SETTINGS.md")
    if facts.get("auto_update", True) not in (True, False, "ask") or type(facts.get("auto_update", True)) is int:
        found.append(f"{EXTRA}: `auto_update` is true, \"ask\" or false; see Brain/SETTINGS.md")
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

    def old(path):
        return at(root, "HEAD", path)

    def new(path):
        return at(root, "", path) if staged else on_disk(root, path)

    try:
        return instead(better, pairs, old, new) + keep(kept, pairs, old, new) + crossings(root, layers, pairs, old, new)
    except (KeyError, TypeError, AttributeError, re.error) as error:
        return [f"{EXTRA}: `layers`, `keep` or `instead` has a wrong entry ({error!r}); see Brain/SETTINGS.md"]
