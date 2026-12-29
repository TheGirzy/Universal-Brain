import re
from pathlib import Path

import code_map
from affected import TEST, tests_for
from backlog import covers, not_ours
from common import config, is_pointer
from project_guard import at, on_disk, staged_pairs

NEAR = 3
FOLDERS = re.compile(r"(?:^|/)(?:tests?|__tests__|specs?|e2e|cypress|testing)/", re.I)
MARKED = re.compile(r"\.cy\.\w+$|IT\.(?:java|kt)$")
INSIDE = re.compile(r"#\[(?:cfg\(test\)|test|tokio::test)\]")
SHELL = {".sh", ".bash", ".ps1", ".psm1"}
DATA = {"constant", "interface", "enum", "namespace", "module", "type", "script"}
OFF = re.compile(r"\bit\.skip\b|\btest\.skip\b|\bdescribe\.skip\b|\bx(?:it|describe)\(|@(?:unittest|pytest\.mark)\.(?:skip|xfail)\w*|\[Ignore\b|@Ignore\b|@Disabled\b|\bt\.Skip\(|#\[ignore|markTestSkipped")
PIPELINES = (".github/workflows/*.y*ml", ".gitlab-ci.yml", "azure-pipelines.yml", "Jenkinsfile", ".circleci/config.yml", "bitbucket-pipelines.yml", ".woodpecker.y*ml", ".forgejo/workflows/*.y*ml", ".gitea/workflows/*.y*ml")


def without(root):
    tests = config(root).get("tests")
    found = tests.get("without") if isinstance(tests, dict) else None
    return found if isinstance(found, dict) else {}


def excused(root, path):
    return any(covers(pattern, path) for pattern in without(root))


def is_test(path):
    return bool(TEST.search(path) or FOLDERS.search(path) or MARKED.search(path))


def is_code(path):
    return Path(path).suffix.lower() in code_map.LANGUAGE and Path(path).suffix.lower() not in SHELL


def reached(the_map, path):
    seen = edge = {path}
    for _ in range(NEAR):
        edge = {u for p in edge for u in the_map.used_by[p]} - seen
        seen = seen | edge
    return any(is_test(p) for p in seen) or bool(tests_for(the_map, [path], NEAR))


def names(text, path):
    return {d[0] for d in code_map.parsed(text or "", Path(path).suffix.lower())["defs"]}


def behaviour(text, path):
    return {d[0] for d in code_map.parsed(text or "", Path(path).suffix.lower())["defs"] if d[1] not in DATA}


def untested(root):
    pairs = staged_pairs(root)
    if any(after and is_test(after) for _, after in pairs):
        return []
    fresh, moved = {}, set()
    for before, after in pairs:
        earlier = at(root, "HEAD", before) if before and is_code(before) else ""
        if is_pointer(earlier):
            continue
        was = behaviour(earlier, before) if earlier else set()
        text = at(root, "", after) if after and is_code(after) else ""
        now = behaviour(text, after) if text else set()
        moved |= was - now
        if now - was and not excused(root, after) and not not_ours(root, after) and not INSIDE.search(text) and not set(after.split("/")[:-1]) & code_map.SKIP:
            fresh[after] = now - was
    fresh = {path: made - moved for path, made in fresh.items() if made - moved}
    if not fresh:
        return []
    the_map = code_map.Map(root)
    return [f"{path}: new code ({', '.join(sorted(made)[:4])}) that no test reaches. Add a test to this commit (skill test-design). When only a person can judge it, add the path with the reason to `tests.without` in Brain/project.json, with the approval that Brain/PROJECT.md asks for"
            for path, made in sorted(fresh.items()) if path in the_map.files and not reached(the_map, path)]


def stale(root, paths, the_map):
    gone = set()
    for path in paths:
        if is_code(path) and not is_test(path):
            gone |= names(at(root, "HEAD", path), path) - names(on_disk(root, path), path)
    if not gone:
        return []
    gone -= {d[0] for value in the_map.files.values() for d in value["defs"]}
    return [f"{name} names {', '.join(sorted(gone & set(value['used'])))}, which is gone" for name, value in sorted(the_map.files.items()) if is_test(name) and gone & set(value["used"])]


def audit(root):
    the_map = code_map.Map(root)
    code = [n for n, v in the_map.files.items() if is_code(n) and not is_test(n) and any(d[1] not in DATA for d in v["defs"])]
    bare = sorted(n for n in code if not excused(root, n) and not reached(the_map, n) and not INSIDE.search(on_disk(root, n) or ""))
    tests = sorted(n for n in the_map.files if is_test(n))
    lonely = [n for n in tests if any(d[1] not in DATA for d in the_map.files[n]["defs"]) and not the_map.uses[n]]
    off = [f"{n} ({count})" for n in tests for count in [len(OFF.findall(on_disk(root, n) or ""))] if count]
    pipeline = [p.relative_to(root).as_posix() for pattern in PIPELINES for p in Path(root).glob(pattern)]
    return {"code": len(code), "tests": len(tests), "bare": bare, "lonely": lonely, "off": off, "pipeline": pipeline}


def report(root):
    found = audit(root)
    out = [f"{found['code']} code files, {found['tests']} test files. This follows links by name: a first list, no measurement of coverage."]
    for key, title in (("bare", "Code that no test reaches"), ("lonely", "Tests that name no code of this project: is their subject gone?"), ("off", "Tests that are switched off: repair or remove them")):
        if found[key]:
            out.append(f"{title} ({len(found[key])}):\n  " + "\n  ".join(found[key][:40]) + (f"\n  and {len(found[key]) - 40} more" if len(found[key]) > 40 else ""))
    out.append(f"Pipeline: {', '.join(found['pipeline'])}" if found["pipeline"] else "Pipeline: none found (skill delivery-pipeline)")
    return "\n".join(out)
