import argparse
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace

from backlog import covers, not_ours
from common import config, resolved

ROOT = Path(__file__).resolve().parents[2]
ALLOWED = "Brain/duplicates-allowed.txt"
USUAL = {"lines": 10, "characters": 200, "only": [], "skip": []}
CODE = re.compile(r".*\.(?:cs|js|jsx|ts|tsx|mjs|py|java|kt|swift|go|rs|c|h|cpp|hpp|php|rb|dart|gd|vue|svelte|css|scss|shader|hlsl|glsl)$")
NOT_OURS = re.compile(r"(?:^|/)(?:Brain|node_modules|vendor|third_party|dist|build|Plugins|Samples|\.venv|migrations|generated|archive)/|\.min\.|\.generated\.")
PART = re.compile(r".*\.(?:fbx|obj|glb|gltf|blend|bbmodel|png|jpg|webp|tga|psd|svg|wav|ogg|mp3|mat|prefab|asset|anim|controller)$")
SKIPPED_LINE = re.compile(r"(?:using|import|from|namespace|#include|#pragma)\b|\[\w+(?:\(.*\))?\]$")


def sound(facts):
    return isinstance(facts, dict) and set(facts) <= set(USUAL) and all(
        type(value) is int and value > 0 if isinstance(USUAL[name], int) else isinstance(value, list) and all(isinstance(v, str) and v.strip() for v in value) for name, value in facts.items())


def limits_of(root):
    facts = config(root).get("duplicates", {})
    return SimpleNamespace(**{**USUAL, **(facts if sound(facts) else {})})


def judged(path, limits, root):
    return (not limits.only or any(covers(p, path) for p in limits.only)) and not any(covers(p, path) for p in limits.skip) and not not_ours(root, path)


def is_code(path):
    return bool(CODE.match(path)) and not NOT_OURS.search(path)


def is_part(path):
    return bool(PART.match(path)) and not NOT_OURS.search(path)


def code_lines(text):
    lines = []
    for number, line in enumerate(text.splitlines(), 1):
        if SKIPPED_LINE.match(line.strip()):
            continue
        packed = re.sub(r"\s+", "", line)
        if len(packed) > 3:
            lines.append((number, packed))
    return lines


def blocks(text, limits):
    lines = code_lines(text)
    for start in range(len(lines) - limits.lines + 1):
        window = lines[start:start + limits.lines]
        key = "\n".join(line for _, line in window)
        if len(key) >= limits.characters:
            yield key, window[0][0], window[-1][0]


def pair(a, b):
    return tuple(sorted((a, b)))


def read_allowed(text):
    pairs, faults = set(), []
    for line in text.splitlines():
        if not line.strip():
            continue
        cells = [cell.strip() for cell in line.split("|")]
        if len(cells) == 3 and all(cells):
            pairs.add(pair(cells[0], cells[1]))
        else:
            faults.append(f"{ALLOWED}: write 'file | other file | reason', not '{line.strip()}'")
    return pairs, faults


def copied_code(before, after, changed, allowed, limits):
    old_places, places = defaultdict(set), defaultdict(dict)
    for path, text in before.items():
        for key, _, _ in blocks(text, limits):
            old_places[key].add(path)
    for path, text in after.items():
        for key, first, last in blocks(text, limits):
            places[key].setdefault(path, (first, last))
    gone = {line for path in before.keys() - after.keys() for _, line in code_lines(before[path])}
    seen, problems = set(), []
    for path in changed:
        known = {line for _, line in code_lines(before[path])} if path in before else gone
        new_lines = {number for number, line in code_lines(after.get(path, "")) if line not in known}
        runs = defaultdict(list)
        for key, first, last in blocks(after.get(path, ""), limits):
            others = [other for other in places[key] if other != path and pair(path, other) not in allowed]
            if not others or len(places[key]) <= len(old_places[key]):
                continue
            other = min(others, key=lambda name: (name in changed, name))
            other_first, other_last = places[key][other]
            found = runs[other]
            if found and first <= found[-1][1] + 1:
                found[-1][1], found[-1][3] = last, max(found[-1][3], other_last)
            else:
                found.append([first, last, other_first, other_last])
        for other, found in runs.items():
            for first, last, other_first, other_last in found:
                copied = sum(first <= number <= last for number in new_lines)
                if copied >= limits.lines and (other, path, other_first) not in seen:
                    seen.add((path, other, first))
                    problems.append(f"{path}:{first}-{last} is the same code as {other}:{other_first}-{other_last}")
    return problems


def copied_parts(before, after, changed, allowed):
    old_count, places = defaultdict(int), defaultdict(list)
    for blob in before.values():
        old_count[blob] += 1
    for path, blob in after.items():
        places[blob].append(path)
    problems = []
    for path in changed:
        blob = after.get(path)
        if blob is None or before.get(path) == blob or len(places[blob]) <= max(1, old_count[blob]):
            continue
        others = [other for other in places[blob] if other != path and pair(path, other) not in allowed]
        if others:
            problems.append(f"{path} is the same file as {others[0]}")
    return problems


def git(*args, data=None, root=ROOT):
    out = subprocess.run(["git", *args], cwd=root, input=data, capture_output=True)
    if out.returncode != 0:
        raise SystemExit(f"duplicate guard: git {args[0]} failed: {out.stderr.decode('utf-8', 'replace').strip()}")
    return out.stdout


def listed(raw):
    files = {}
    for entry in raw.decode("utf-8", "replace").split("\0"):
        if entry:
            facts, path = entry.split("\t", 1)
            files[path] = next(word for word in facts.split() if len(word) in (40, 64))
    return files


def contents(blobs, root=ROOT):
    wanted = sorted(set(blobs))
    raw = git("cat-file", "--batch", data="".join(blob + "\n" for blob in wanted).encode(), root=root)
    texts, at = {}, 0
    for blob in wanted:
        end = raw.index(b"\n", at)
        size = int(raw[at:end].split()[2])
        texts[blob] = resolved(root, raw[end + 1:end + 1 + size].decode("utf-8", "replace"))
        at = end + size + 2
    return texts


def problems_between(before, after, root=ROOT):
    changed = sorted(path for path, blob in after.items() if before.get(path) != blob)
    allowed, faults = read_allowed(contents([after[ALLOWED]], root)[after[ALLOWED]].lstrip("\ufeff")) if ALLOWED in after else (set(), [])
    limits = limits_of(root)
    before, after = ({path: blob for path, blob in tree.items() if judged(path, limits, root)} for tree in (before, after))
    changed = [path for path in changed if path in after]
    old_parts = {path: blob for path, blob in before.items() if is_part(path)}
    new_parts = {path: blob for path, blob in after.items() if is_part(path)}
    problems = faults + copied_parts(old_parts, new_parts, [path for path in changed if is_part(path)], allowed)
    changed_code = [path for path in changed if is_code(path)]
    if changed_code:
        old_code = {path: blob for path, blob in before.items() if is_code(path)}
        new_code = {path: blob for path, blob in after.items() if is_code(path)}
        texts = contents([*old_code.values(), *new_code.values()], root)
        problems += copied_code({path: texts[blob] for path, blob in old_code.items()},
                                {path: texts[blob] for path, blob in new_code.items()}, changed_code, allowed, limits)
    return problems


def tree(revision, root=ROOT):
    if subprocess.run(["git", "rev-parse", "-q", "--verify", revision], cwd=root, capture_output=True).returncode:
        return {}
    return listed(git("ls-tree", "-r", "-z", revision, root=root))


def main(argv=None, root=ROOT):
    ap = argparse.ArgumentParser(description="Find new copies of code and of files (Brain/RULES.md rule 10)")
    ap.add_argument("--commit", help="show what a finished commit copied")
    args = ap.parse_args(argv)
    if not args.commit and subprocess.run(["git", "rev-parse", "-q", "--verify", "MERGE_HEAD"], cwd=root, capture_output=True).returncode == 0:
        return 0
    if args.commit:
        problems = problems_between(tree(args.commit + "^", root), tree(args.commit, root), root)
    else:
        problems = problems_between(tree("HEAD", root), listed(git("ls-files", "-s", "-z", root=root)), root)
    for problem in problems[:20]:
        print("  " + problem, file=sys.stderr)
    if len(problems) > 20:
        print(f"  and {len(problems) - 20} more", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
