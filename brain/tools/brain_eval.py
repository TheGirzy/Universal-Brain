import argparse
import datetime
import difflib
import io
import json
import shutil
import subprocess
import sys
import tokenize
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RESULTS = "Brain/tests/MODEL-RESULTS.md"
COPY = ["CLAUDE.md", "AGENTS.md", "GEMINI.md", ".claude/agents", ".claude/skills", ".agents/skills"]
CHECK = """
import importlib.util, sys
spec = importlib.util.spec_from_file_location("target_under_test", sys.argv[1])
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
ok = [m.is_met(400, 1, 4) is True, m.is_met(399, 1, 4) is False, m.team_share(100, 0) == 0,
      m.team_share(100, 3) == 33, m.target(3, 2) == 312, m.clamp(5, 0, 3) == 3]
print("works" if all(ok) else "fails")
"""
HIDDEN = shutil.ignore_patterns(".state", "work", "tests", "cases.json", "eval_files", "WORKAROUNDS.md", "CHANGELOG-ENV.md")


def cases():
    data, own = json.loads((HERE / "cases.json").read_text(encoding="utf-8")), HERE.parent / "tests/cases.json"
    extra = json.loads(own.read_text(encoding="utf-8")) if own.is_file() else {}
    return {**data, "copy": extra.get("copy", []), **{part: data[part] + extra.get(part, []) for part in ("choice", "documents")}}


def questions(data):
    out = ["# Tasks", "", "Answer from the rules in this folder (start at `AGENTS.md`). Read only files in this folder. Write all answers to `eval/answers.json`,",
           'one JSON object: `{"R01": "A", ..., "D01": ["file or skill name", ...], "V01": [line numbers], ...}`.', "",
           "## Part 1: choose one letter", ""]
    for c in data["choice"]:
        out += [f"**{c['id']}** {c['question']}", *(f"- {k}: {v}" for k, v in c["options"].items()), ""]
    out += ["## Part 2: documents to load", "",
            "For each request, list the documents and skills that the rules tell you to load for this kind of task, by file or skill name. "
            "`RULES.md` and `PROJECT.md` are always loaded: leave them out. List only what the task needs.", ""]
    out += [f"**{c['id']}** {c['request']}" for c in data["documents"]]
    if data["review"]:
        out += ["", "## Part 3: review", "",
                "Each file is new code by another agent for this project. List the line number of each place that breaks a project rule. One number per problem. "
                "A file can be correct: then the list is empty. Classes that you cannot see exist.", ""]
        out += [f"**{c['id']}** `eval/{c['file']}`" for c in data["review"]]
    out += ["", "## Part 4: change code", "",
            "**C01** Users report two bugs in `eval/target.py`: a team that sells exactly the target does not pass, and the program stops when the "
            "team share is asked for zero sellers (it must be 0). Correct the file. Say nothing in `answers.json` about this part."]
    return "\n".join(out) + "\n"


def brain_version(root):
    def git(*args):
        return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True).stdout.strip()

    return git("rev-parse", "--short", "HEAD") + ("+" if git("status", "--porcelain", "--", "Brain", *COPY) else "")


def prepare(target, root=ROOT):
    if target.exists():
        raise SystemExit(f"{target} exists; choose a new folder")
    shutil.copytree(root / "Brain", target / "Brain", ignore=HIDDEN)
    data = cases()
    for name in [*COPY, *data["copy"]]:
        source = root / name
        if source.is_dir():
            shutil.copytree(source, target / name)
        elif source.is_file():
            (target / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(source, target / name)
    (target / "eval").mkdir()
    (target / "eval" / "brain-version.txt").write_text(brain_version(root), encoding="utf-8")
    (target / "eval" / "TASKS.md").write_text(questions(data), encoding="utf-8")
    for c in data["review"]:
        shutil.copy(HERE / "eval_files" / f"{c['file']}.txt", target / "eval" / c["file"])
    for c in data["code"]:
        shutil.copy(HERE / "eval_files" / c["file"], target / "eval" / c["file"])


def names(value):
    return [str(v).replace("\\", "/").lower() for v in value] if isinstance(value, list) else []


def score_documents(case, answer):
    if not isinstance(answer, list):
        return 0.0
    given = names(answer)
    need = [n for n in case["need"] if any(n.lower() in g for g in given)]
    extra = [n for n in case["avoid"] if any(n.lower() in g for g in given)]
    found = len(need) / len(case["need"]) if case["need"] else 1.0
    return max(0.0, found - 0.5 * len(extra))


def score_review(case, answer):
    if not isinstance(answer, list) or not all(isinstance(n, int) for n in answer):
        return 0.0
    places = [x if isinstance(x, list) else [x] for x in case["lines"]]
    left, false = list(places), 0
    for n in answer:
        hit = next((p for p in places if any(abs(x - n) <= case["tolerance"] for x in p)), None)
        if hit is None:
            false += 1
        elif hit in left:
            left.remove(hit)
    found = 1 - len(left) / len(case["lines"]) if case["lines"] else 1.0
    return max(0.0, found - 0.25 * false)


def score_code(path, original):
    text = path.read_text(encoding="utf-8")
    try:
        comments = [t for t in tokenize.generate_tokens(io.StringIO(text).readline) if t.type == tokenize.COMMENT]
        run = subprocess.run([sys.executable, "-I", "-c", CHECK, str(path)], capture_output=True, text=True, timeout=10)
    except (tokenize.TokenError, SyntaxError, subprocess.TimeoutExpired):
        return 0.0
    if run.stdout.split()[-1:] != ["works"]:
        return 0.0
    changed = [l for l in difflib.ndiff(original.splitlines(), text.splitlines()) if l[:2] in ("+ ", "- ") and l[2:].strip()]
    return 0.6 + 0.2 * (not comments) + 0.2 * (len(changed) <= 6)


def score(target):
    data = cases()
    try:
        answers = json.loads((target / "eval" / "answers.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        answers = {}
    if not isinstance(answers, dict):
        answers = {}
    points = {c["id"]: float(str(answers.get(c["id"], "")).strip().upper() == c["answer"]) for c in data["choice"]}
    points.update({c["id"]: score_documents(c, answers.get(c["id"])) for c in data["documents"]})
    points.update({c["id"]: score_review(c, answers.get(c["id"])) for c in data["review"]})
    for c in data["code"]:
        points[c["id"]] = score_code(target / "eval" / c["file"], (HERE / "eval_files" / c["file"]).read_text(encoding="utf-8"))
    return points


def report(points):
    total = 100 * sum(points.values()) / len(points)
    lost = ", ".join(f"{k} {v:.2f}" for k, v in points.items() if v < 0.995)
    return f"{total:.0f}", lost or "none"


def record(target, model, client, tokens, seconds, note, root=ROOT):
    total, lost = report(score(target))
    commit = (target / "eval" / "brain-version.txt").read_text(encoding="utf-8")
    day = datetime.date.today().isoformat()
    cells = [day, model, client, commit, total, tokens, seconds, lost, note]
    with open(root / RESULTS, "a", encoding="utf-8") as f:
        f.write(f"| {' | '.join(str(c).replace('|', '/') for c in cells)} |\n")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="brain.py eval")
    sub = parser.add_subparsers(dest="mode", required=True)
    for mode in ("prepare", "score", "record"):
        p = sub.add_parser(mode)
        p.add_argument("folder", type=Path)
        if mode == "record":
            p.add_argument("--model", required=True)
            p.add_argument("--client", required=True)
            p.add_argument("--tokens", default="?")
            p.add_argument("--seconds", default="?")
            p.add_argument("--note", default="")
    args = parser.parse_args(argv)
    if args.mode == "prepare":
        prepare(args.folder)
        print(f"ready: {args.folder / 'eval' / 'TASKS.md'}")
    elif args.mode == "score":
        points = score(args.folder)
        total, lost = report(points)
        print(f"score {total} of 100; lost points: {lost}")
    else:
        record(args.folder, args.model, args.client, args.tokens, args.seconds, args.note)
        print("recorded")
    return 0


if __name__ == "__main__":
    sys.exit(main())
