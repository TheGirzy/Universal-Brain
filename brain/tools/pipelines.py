import argparse
import contextlib
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import delete_guard
from common import ROOT, TOOL, guards, locked, read_json, state_dir, write
from recall import words

HOME = "Brain/pipelines"
NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
HOLE = re.compile(r"\{(\w+)\}")
MINUTES = 30
TAIL = 15
KEEP_LOGS = 20
SCRIPTS = {".py", ".js", ".mjs", ".ts", ".sh", ".ps1", ".bat", ".rb", ".pl", ".php", ".lua"}
HELPER = re.compile(r"(?:(?:tmp|temp|scratch\w*|scripts?|tools|Brain/work)/|[^/]+$)", re.I)
RISKY = re.compile(r"[&|<>^%\"!\r\n]")
LONGEST = 1440
FRAME = set("import from for return print def const function true false True False None with open argparse ArgumentParser parser add_argument parse_args args json loads dumps load dump Path pathlib main __name__ __main__ read_text write_text "
            "encoding utf sys argv exit help type str int list dict len require console log async await let var description default action store_true SystemExit try except the and not else elif class self".split())
INLINE = re.compile(r"<<-?[ \t]*['\"]?(\w+)['\"]?[^\n]*\n(.*?)\n[ \t]*\1\b|\s-[ce]\s+(['\"])(.*)\3", re.S)
INLINE_SIZE = 200
ALIKE = 0.6
SOME = 8
DAYS = 60
MEMORY = 120
TYPED = "code typed in a command"
WEAK = {"script", "file", "run", "make", "use", "new", "when", "need", "the", "and", "for", "all", "from", "with", "tool", "test", "write", "add", "one", "each"}


class Wrong(Exception):
    pass


def names(root):
    return sorted(p.parent.name for p in (Path(root) / HOME).glob("*/pipeline.json"))


def load(root, name):
    path = Path(root) / HOME / name / "pipeline.json"
    if not NAME.fullmatch(name) or not path.is_file():
        raise Wrong(f"there is no pipeline {name}; there are: {', '.join(names(root)) or 'none yet'}")
    try:
        return read_json(path, {})
    except ValueError as error:
        raise Wrong(str(error)) from None


def readable(root):
    found = {}
    for name in names(root):
        try:
            facts = load(root, name)
        except Wrong:
            continue
        if not faults(root, name):
            found[name] = facts
    return found


def step_faults(root, name, kind, step, known):
    if not isinstance(step, dict) or not isinstance(step.get("name"), str) or not step["name"].strip():
        return [f"each of `{kind}` needs a `name` and `run`"]
    run = step.get("run")
    if not isinstance(run, list) or not run or not all(isinstance(w, str) for w in run):
        return [f"`run` of {step['name']} is a list: the program, then each argument apart"]
    found = [f"{step['name']} uses {{{hole}}}, and there is no such input" for word in run for hole in HOLE.findall(word) if hole not in known and hole != "here"]
    found += [f"{step['name']} needs {word.replace('{here}', f'{HOME}/{name}')}, and it is not there" for word in run
              if word.startswith("{here}/") and not HOLE.search(word[6:]) and not (Path(root) / HOME / name / word[7:]).exists()]
    if not isinstance(step.get("minutes", 1), (int, float)) or isinstance(step.get("minutes"), bool) or not 0 < step.get("minutes", 1) <= LONGEST or not math.isfinite(step.get("minutes", 1)):
        found.append(f"`minutes` of {step['name']} is a number above 0, {LONGEST} at most")
    return found


def faults(root, name):
    try:
        facts = load(root, name)
    except Wrong as error:
        return [str(error)]
    found, inputs = [], facts.get("inputs", {})
    about = facts.get("description")
    if not isinstance(about, str) or not about.strip() or len(about) > 1024:
        found.append("`description` says what it makes and when to use it, in 1 to 1024 characters")
    if not isinstance(inputs, dict) or not all(isinstance(i, dict) for i in inputs.values()):
        return [*found, "`inputs` is an object: each input with `about`"]
    for key, value in inputs.items():
        if not re.fullmatch(r"\w+", key) or key == "here" or not isinstance(value.get("about"), str) or not value["about"].strip():
            found.append(f"input {key} needs a name of letters and `about`: what to fill in")
        if "pattern" in value:
            try:
                re.compile(value["pattern"])
            except (re.error, TypeError) as error:
                found.append(f"input {key} has a faulty pattern: {error}")
        choices = value.get("choices", [])
        if not isinstance(choices, list):
            found.append(f"`choices` of input {key} is a list")
        elif choices and "default" in value and any(str(d) not in map(str, choices) for d in (value["default"] if isinstance(value["default"], list) else [value["default"]])):
            found.append(f"the default of input {key} is none of its choices")
        if value.get("path") and "default" in value and not (Path(root) / str(value["default"])).resolve().is_relative_to(Path(root).resolve()):
            found.append(f"the default of input {key} is outside the project")
    steps, checks, makes = facts.get("steps"), facts.get("checks", []), facts.get("makes", [])
    if not isinstance(steps, list) or not steps:
        found.append("`steps` is a list with at least one step")
    if not isinstance(checks, list) or not isinstance(makes, list) or not all(isinstance(m, str) for m in makes):
        return [*found, "`checks` and `makes` are lists"]
    found += [f"`makes` uses {{{hole}}}, and there is no such input" for m in makes for hole in HOLE.findall(m) if hole not in inputs]
    found += [f"`makes` has the pattern {m}: `**` stands alone between slashes" for m in makes if re.search(r"[^/]\*\*|\*\*[^/]", m)]
    found += [fault for kind, group in (("steps", steps if isinstance(steps, list) else []), ("checks", checks)) for step in group for fault in step_faults(root, name, kind, step, inputs)]
    labels = [s["name"] for s in steps or [] if isinstance(s, dict) and isinstance(s.get("name"), str)] if isinstance(steps, list) else []
    if len(set(labels)) < len(labels):
        found.append("two steps have the same name")
    if not checks and not makes:
        found.append("nothing shows that it worked: name what it `makes`, or add `checks`")
    if "needs_yes" in facts and (not isinstance(facts["needs_yes"], str) or not facts["needs_yes"].strip()):
        found.append("`needs_yes` says in words what cannot be undone")
    return found


def problems(root):
    folders = sorted(p for p in (Path(root) / HOME).glob("*") if p.is_dir())
    found = [f"pipeline {p.name}: {'its folder name needs lowercase letters, numbers and single hyphens' if not NAME.fullmatch(p.name) else 'it has no pipeline.json'}" for p in folders if not NAME.fullmatch(p.name) or not (p / "pipeline.json").is_file()]
    return found + [f"pipeline {name}: {fault}" for name in names(root) if NAME.fullmatch(name) for fault in faults(root, name)]


def fits(root, text):
    asked = set(words(text)) - WEAK
    found = []
    for name, facts in readable(root).items():
        title = set(words(name.replace("-", " "))) - WEAK
        about = title | set(words(facts["description"])) - WEAK
        if asked & title and len(asked & about) >= min(2, len(about)):
            found.append((-len(asked & about), name))
    return [name for _, name in sorted(found)][:2]


def usage(name, facts):
    return " ".join([f"{TOOL} pipeline run {name}", *(f"{key}=<{value.get('about', key)}>" for key, value in facts.get("inputs", {}).items() if "default" not in value)])


def hint(root, text):
    found = fits(root, text)
    known = readable(root) if found else {}
    return "\n".join(f"A pipeline does this work: `{usage(name, known[name])}`. Use it instead of a new script" for name in found)


def overview(root):
    found = list(readable(root))
    return f"Pipelines for work that comes back: {', '.join(found[:12])}{' ...' if len(found) > 12 else ''}. `{TOOL} pipeline` says what each does." if found else ""


def settled(root, facts, given):
    inputs, values = facts.get("inputs", {}), {}
    for entry in given:
        key, sign, value = entry.partition("=")
        if not sign:
            raise Wrong(f"write each input as name=value, not `{entry}`")
        if key not in inputs:
            raise Wrong(f"there is no input {key}; there are: {', '.join(inputs) or 'none'}")
        if key in values and not inputs[key].get("many"):
            raise Wrong(f"input {key} takes one value")
        values.setdefault(key, []).append(value)
    for key, facts_of in inputs.items():
        if key not in values:
            if "default" not in facts_of:
                raise Wrong(f"input {key} is missing: {facts_of['about']}")
            default = facts_of["default"]
            values[key] = [str(v) for v in default] if isinstance(default, list) else [str(default)]
            continue
        for value in values[key]:
            choices, pattern = [str(c) for c in facts_of.get("choices", [])], facts_of.get("pattern")
            if choices and value not in choices:
                raise Wrong(f"input {key} is one of: {', '.join(choices)}")
            if pattern and not re.fullmatch(pattern, value):
                raise Wrong(f"input {key} must fit {pattern}")
            if value.startswith("-") and not choices and not (pattern and re.match(r"-", pattern)):
                raise Wrong(f"input {key} starts with a hyphen, which a program can take for an option")
            if facts_of.get("path"):
                if not value.strip():
                    raise Wrong(f"input {key} is empty: {facts_of['about']}")
                path = (Path(root) / value).resolve()
                if not path.is_relative_to(Path(root).resolve()):
                    raise Wrong(f"input {key} is outside the project: {value}")
                if not path.exists():
                    raise Wrong(f"input {key}: {value} does not exist")
    return values


def filled(root, name, run, values):
    out = []
    here = (Path(root) / HOME / name).as_posix()
    for word in run:
        whole = HOLE.fullmatch(word)
        if whole and whole[1] in values:
            out += values[whole[1]]
        else:
            out.append(HOLE.sub(lambda m: here if m[1] == "here" else " ".join(values[m[1]]) if m[1] in values else m[0], word))
    return out


def shown(root, command):
    base = Path(root).as_posix() + "/"
    return " ".join(f'"{w}"' if re.search(r"\s", w) or not w else w for w in (w.replace(base, "") for w in command))


def stop(process):
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True)
    else:
        os.killpg(process.pid, 9)
    process.wait()


def execute(root, step, command, log):
    program = [sys.executable, *command[1:]] if command[0] in ("python", "python3") else [shutil.which(command[0], path=f"{root}{os.pathsep}{os.environ.get('PATH', '')}") or command[0], *command[1:]]
    if program[0].lower().endswith((".cmd", ".bat")) and any(RISKY.search(w) for w in program[1:]):
        return f"{command[0]} is a batch file, and Windows would read a part of these arguments as commands. Use values without & | < > ^ % ! and quotes, or start the program behind it"
    limit = step.get("minutes", MINUTES) * 60
    with open(log, "ab") as out:
        out.write(f"\n== {step['name']}: {shown(root, command)}\n".encode())
        out.flush()
        start = out.tell()
        try:
            process = subprocess.Popen(program, cwd=root, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, start_new_session=os.name != "nt", env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        except OSError as error:
            return f"{command[0]} does not start: {error.strerror or error}"
        try:
            code = process.wait(limit)
        except subprocess.TimeoutExpired:
            stop(process)
            return f"no end after {limit / 60:g} minute(s), so it was stopped"
        except BaseException:
            stop(process)
            raise
    if not code:
        return ""
    with open(log, "rb") as text:
        text.seek(start)
        last = text.read().decode("utf-8", "replace").strip().splitlines()[-TAIL:]
    return "\n".join([f"it ended with code {code}", *(line[:300] for line in last)])


def patterns(facts, values):
    return [HOLE.sub(lambda m: " ".join(values.get(m[1], [m[0]])), pattern) for pattern in facts.get("makes", [])]


def found_for(root, pattern):
    return [Path(root) / pattern] if (Path(root) / pattern).exists() else list(Path(root).glob(pattern)) if re.search(r"[*?\[]", pattern) and not Path(pattern).is_absolute() else []


def typed(word):
    return word if re.fullmatch(r"[\w./:=@+,-]+", word) else "'" + word.replace("'", "'\"'\"'") + "'"


def run(root, a):
    facts = load(root, a.name)
    wrong = faults(root, a.name)
    if wrong:
        raise Wrong(f"{a.name} has faults: " + "; ".join(wrong))
    values = settled(root, facts, a.inputs)
    steps = [(step, filled(root, a.name, step["run"], values)) for step in facts["steps"]]
    checks = [(step, filled(root, a.name, step["run"], values)) for step in facts.get("checks", [])]
    labels = [step["name"] for step, _ in steps]
    if a.start:
        if a.start not in labels:
            raise Wrong(f"there is no step {a.start}; there are: {', '.join(labels)}")
        steps = steps[labels.index(a.start):]
    for step, command in steps + checks:
        reason = delete_guard.arguments(root, command)
        if reason:
            raise Wrong(f"{step['name']}: {reason}")
    if a.dry:
        print("\n".join([f"{step['name']}: {shown(root, command)}" for step, command in steps] + [f"check {step['name']}: {shown(root, command)}" for step, command in checks] + [f"makes {p}" for p in patterns(facts, values)]))
        return 0
    if facts.get("needs_yes") and not a.yes:
        raise Wrong(f"this pipeline {facts['needs_yes']}. That needs the owner's yes for this run; then add --yes")
    folder = state_dir(root) / "pipelines" / a.name
    folder.mkdir(parents=True, exist_ok=True)
    for old in sorted(folder.glob("*.log"))[:-KEEP_LOGS]:
        with contextlib.suppress(OSError):
            old.unlink(missing_ok=True)
    log, begun = folder / f"{datetime.now():%Y%m%d-%H%M%S}-{os.getpid()}.log", time.time()
    where = log.relative_to(root).as_posix() if log.is_relative_to(root) else log.as_posix()
    given = " ".join(map(typed, a.inputs))
    first = folder / "begun"
    if a.start:
        with contextlib.suppress(OSError, ValueError):
            begun = float(first.read_text(encoding="utf-8"))
    else:
        write(first, str(begun))
    for number, (step, command) in enumerate(steps, len(labels) - len(steps) + 1):
        fault = execute(root, step, command, log)
        if fault:
            raise Wrong(f"{a.name} stopped at step {number} of {len(labels)}, {step['name']}: {fault}\nAll output: {where}\nRepair the cause in the pipeline or the input, then go on: {TOOL} pipeline run {a.name} {given} --from {typed(step['name'])}")
    for pattern in patterns(facts, values):
        made = found_for(root, pattern)
        if not made:
            raise Wrong(f"{a.name} ran, but {pattern} is not there. All output: {where}")
        if max(p.stat().st_mtime for p in made) < begun - 2:
            raise Wrong(f"{a.name} ran, but {pattern} is not renewed: it is from before this run. All output: {where}")
    for step, command in checks:
        fault = execute(root, step, command, log)
        if fault:
            raise Wrong(f"{a.name} ran, but its check {step['name']} fails: {fault}\nAll output: {where}")
    print(f"{a.name}: {len(steps)} step(s) and {len(checks)} check(s) passed in {time.time() - begun:.0f} s. Made: {', '.join(patterns(facts, values)) or 'see its checks'}. Output: {where}")
    return 0


START = {"inputs": {"name": {"about": "name of the result", "pattern": "[\\w-]+", "example": "first"}},
         "steps": [{"name": "make", "run": ["python", "{here}/make.py", "{name}"]}],
         "makes": ["Brain/work/pipelines/{name}.txt"],
         "checks": []}
FIRST = "import sys\nfrom pathlib import Path\n\nresult = Path(\"Brain/work/pipelines\") / f\"{sys.argv[1]}.txt\"\nresult.parent.mkdir(parents=True, exist_ok=True)\nresult.write_text(sys.argv[1], encoding=\"utf-8\")\n"


def new(root, a):
    if not NAME.fullmatch(a.name) or len(a.name) > 64:
        raise Wrong("use a name of lowercase letters, numbers and single hyphens, 64 at most")
    folder = Path(root) / HOME / a.name
    if folder.exists():
        raise Wrong(f"{HOME}/{a.name} exists already; change that one")
    write(folder / "pipeline.json", json.dumps({"description": a.about, **START}, indent=2, ensure_ascii=False) + "\n")
    write(folder / "make.py", FIRST)
    print(f"{HOME}/{a.name}/ is made, with an example that runs. Put your steps in pipeline.json and your scripts beside it (skill pipelines), then: {TOOL} pipeline check {a.name}")
    return 0


def show(root, name):
    wrong = faults(root, name)
    if wrong:
        raise Wrong(f"{name} has faults: " + "; ".join(wrong))
    facts = load(root, name)
    out = [f"{name}: {facts.get('description', '')}", usage(name, facts)]
    for key, value in facts.get("inputs", {}).items():
        more = [f"one of {', '.join(map(str, value['choices']))}"] if value.get("choices") else []
        more += [f"fits {value['pattern']}"] if value.get("pattern") else []
        more += ["may come more than once"] if value.get("many") else []
        more += [f"without it: {value['default']}"] if "default" in value else []
        out.append(f"  {key}: {'; '.join([value.get('about', ''), *more])}")
    out += [f"step {s['name']}: {' '.join(s['run'])}" for s in facts.get("steps", [])] + [f"check {s['name']}: {' '.join(s['run'])}" for s in facts.get("checks", [])]
    return "\n".join([*out, *([f"needs the owner's yes: it {facts['needs_yes']}"] if facts.get("needs_yes") else [])])


def shape(text):
    kept = "\n".join(line for line in text.splitlines() if not re.match(r"\s*(?:import|from|using|require)\b", line))
    return sorted(set(re.findall(r"[A-Za-z_]{3,}", re.sub(r"(['\"]).*?\1", " ", kept))) - FRAME)


def helper(root, path):
    path = str(path).replace("\\", "/")
    base = Path(root).as_posix()
    name = path[len(base) + 1:] if path.casefold().startswith(base.casefold() + "/") else path
    return Path(path).suffix.lower() in SCRIPTS and not name.startswith((f"{HOME}/", "Brain/own/")) and (os.path.isabs(name) or bool(HELPER.match(name)))


def scripts(root, payload):
    tool, data = payload.get("tool_name", ""), payload.get("tool_input") or {}
    if tool == "Write" and helper(root, data.get("file_path", "")):
        path = Path(str(data["file_path"]).replace("\\", "/"))
        return [] if path.is_file() else [(path.name, re.sub(r"[_\-.]", " ", path.stem), str(data.get("content") or ""))]
    if tool in ("Bash", "PowerShell"):
        return [(f"{TYPED} {hashlib.sha256(code.encode()).hexdigest()[:8]}", "", code) for hit in INLINE.finditer(str(data.get("command") or "")) if len(code := hit[2] or hit[4] or "") >= INLINE_SIZE]
    return []


def nudge(root, payload, state):
    if guards(root).get("pipelines", True) is False:
        return None
    session, given = payload.get("session_id") or "", scripts(root, payload)
    if not session or not given:
        return None
    with locked(state) as held:
        if not held:
            return None
        path, now = state / "scripts.json", time.time()
        try:
            memory = read_json(path, {})
        except ValueError:
            memory = {}
        seen = [s for s in memory.get("seen", []) if now - s["at"] < DAYS * 86400]
        told, said = [t for t in memory.get("told", []) if now - t[1] < DAYS * 86400], None
        for name, title, text in given:
            known, shaped = fits(root, title), shape(text)
            alike = [s for s in seen if len(shaped) >= SOME and (s["name"], s["session"]) != (name, session) and (s["shape"] == shaped or not (name.startswith(TYPED) and s["session"] == session and s["name"].startswith(TYPED))) and len(set(shaped) & set(s["shape"])) >= ALIKE * len(set(shaped) | set(s["shape"]))]
            if session not in [t[0] for t in told]:
                if known:
                    said = f"A pipeline does this work already: `{usage(known[0], readable(root)[known[0]])}`. Use it, or extend it when it nearly fits. Write your script only when the work is really different; then do this action again. This check stops you only once."
                elif len(alike) >= 2:
                    said = (f"This is at least the third script for the same kind of work (earlier: {', '.join(dict.fromkeys(TYPED if s['name'].startswith(TYPED) else s['name'] for s in alike[-4:]))}). Make one pipeline of it, so that it goes the same way each time: "
                            f"Brain/skills/pipelines/SKILL.md, then `{TOOL} pipeline new <name> --about <what and when>`. When the likeness is chance, do this action again. This check stops you only once.")
            if said:
                told.append([session, now])
                break
            if len(shaped) >= SOME and not any((s["name"], s["session"]) == (name, session) and s["shape"] == shaped for s in seen):
                seen.append({"name": name, "session": session, "at": now, "shape": shaped[:200]})
        write(path, json.dumps({"seen": seen[-MEMORY:], "told": told[-MEMORY:]}))
    return said


def main(argv=None, root=ROOT):
    top = argparse.ArgumentParser(prog="brain.py pipeline", description="Work that comes back, as fixed steps with inputs and a check. Without a command: the list")
    sub = top.add_subparsers(dest="command")
    one = sub.add_parser("run", help="run <name> input=value ...")
    one.add_argument("name")
    one.add_argument("inputs", nargs="*", metavar="input=value")
    one.add_argument("--dry", action="store_true", help="only show the commands")
    one.add_argument("--from", dest="start", metavar="step", help="go on from this step after a repair")
    one.add_argument("--yes", action="store_true", help="the owner said yes to this run")
    for command, text in (("show", "inputs and steps of one"), ("check", "find faults, in one or in all")):
        sub.add_parser(command, help=text).add_argument("name", nargs="?" if command == "check" else None)
    fresh = sub.add_parser("new", help="make one, with an example that runs")
    fresh.add_argument("name")
    fresh.add_argument("--about", required=True, help="what it makes and when to use it")
    a = top.parse_args(argv)
    try:
        if a.command == "run":
            return run(root, a)
        if a.command == "new":
            return new(root, a)
        if a.command == "show":
            print(show(root, a.name))
            return 0
        if a.command == "check":
            found = faults(root, a.name) if a.name else problems(root)
            print("\n".join(found) or "ok", file=sys.stderr if found else sys.stdout)
            return int(bool(found))
        found = readable(root)
        print("\n".join(f"{name}: {facts['description']}\n  {usage(name, facts)}" for name, facts in found.items()) or f"No pipelines yet. Work that comes back the same way becomes one: Brain/skills/pipelines/SKILL.md")
        return 0
    except Wrong as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
