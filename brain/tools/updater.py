import argparse
import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from backlog import DONE, OPEN, Backlog, covers
from common import ROOT, TOOL, config, git, locked, main_root, read_json, state_dir, write

DEFAULT = "https://github.com/TheGirzy/Universal-Brain.git"
MANIFEST = "Brain/.installed.json"
RELEASED = "stable"
EACH = 3600
SOON = 600
PATIENCE = 120
UNFINISHED = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply", "index.lock")
JOIN = "Join the Brain update"
TELLS = ("updated", "available", "failed")


class Later(Exception):
    pass


def home():
    return Path(os.environ.get("BRAIN_HOME") or Path.home() / ".universal-brain")


def record_file(root):
    return state_dir(root) / "update.json"


def record(root):
    try:
        return read_json(record_file(root), {})
    except (OSError, ValueError):
        return {}


def note(root, **facts):
    value = {**record(root), **facts}
    write(record_file(root), json.dumps(value, ensure_ascii=False, indent=1))
    return value


def mode(root):
    try:
        facts = json.loads((Path(root) / "Brain/project.json").read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        facts = {}
    except (OSError, ValueError):
        return False
    value = facts.get("auto_update", True) if isinstance(facts, dict) else False
    return value if value is True or value is False else "ask"


def installed(root):
    return read_json(Path(root) / MANIFEST, {})


def number(text):
    found = re.match(r"\s*(\d+(?:\.\d+)*)", text or "")
    return tuple(map(int, found[1].split("."))) if found else ()


def short(text):
    return (text or "").split(" ")[0]


def source(root):
    given = config(root).get("update_from")
    return given if isinstance(given, str) and given.strip() else installed(root).get("source") or DEFAULT


def run_git(folder, *args):
    env = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE", "GIT_PREFIX")}
    env.update(GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never", LC_ALL="C")
    try:
        done = subprocess.run(["git", *args], cwd=folder, capture_output=True, encoding="utf-8", errors="replace", env=env, timeout=PATIENCE)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Later(f"the source cannot be reached ({type(error).__name__})") from None
    if done.returncode:
        lines = [line for line in done.stderr.splitlines() if line.strip()]
        raise Later("the source cannot be reached: " + re.sub(r"//[^/@\s]+@", "//", lines[-1] if lines else "git failed")[:200])
    return done.stdout


def copy_of(where):
    folder = home() / "sources" / hashlib.sha256(where.encode()).hexdigest()[:12]
    if not (folder / ".git").is_dir():
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True, exist_ok=True)
        run_git(folder, "init", "-q")
        run_git(folder, "config", "core.autocrlf", "false")
    for left in (folder / ".git").rglob("*.lock"):
        left.unlink(missing_ok=True)
    run_git(folder, "fetch", "-q", "--prune", "--no-tags", "--", where, "+HEAD:refs/remotes/source/HEAD", "+refs/heads/*:refs/remotes/source/*")
    return folder


def newest(folder):
    for name in (RELEASED, "HEAD"):
        with contextlib.suppress(Later):
            return run_git(folder, "rev-parse", "--verify", "-q", f"refs/remotes/source/{name}^{{commit}}").strip()
    raise Later("the source holds no version")


def changes(folder, commit, old, new):
    try:
        text = run_git(folder, "show", f"{commit}:CHANGES.md")
    except Later:
        return ""
    parts = re.split(r"^## (?=\d)", text, flags=re.M)[1:]
    return "\n".join(p.split("\n", 1)[1].strip() for p in parts if number(old) < number(p) <= number(new)).strip()


def elsewhere(root):
    upstream = git(root, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}").strip()
    if not upstream:
        return False
    with contextlib.suppress(Later):
        run_git(root, "fetch", "-q", "--no-tags", "--no-recurse-submodules")
    base = git(root, "merge-base", "HEAD", upstream).strip()
    return bool(base) and bool(git(root, "diff", "--name-only", base, upstream, "--", MANIFEST).strip())


def busy(root):
    where = git(root, "rev-parse", "--absolute-git-dir").strip()
    if where and any((Path(where) / name).exists() for name in UNFINISHED):
        return "a merge, rebase or commit is not finished"
    if where and not git(root, "symbolic-ref", "-q", "HEAD").strip():
        return "an older commit is checked out"
    if where and elsewhere(root):
        return "another computer updated the Brain already; pull first"
    ours = list(installed(root).get("files", {}))
    for ident, claim in Backlog(root).memory()["claims"].items():
        if any(covers(pattern, name) for pattern in claim["files"] for name in ours):
            return f"{claim['agent']} works on files of the Brain ({ident})"
    return ""


def dirty(root):
    fields = git(root, "status", "--porcelain", "-z", "--no-renames", "--untracked-files=all").split("\0")
    return {field[3:] for field in fields if field}


def commit(root, changed, before, new):
    top = git(root, "rev-parse", "--show-toplevel").strip()
    if not top or Path(top).resolve() != Path(root).resolve():
        return False
    ignored = set(filter(None, git(root, "ls-files", "-z", "-o", "-i", "--exclude-standard", "--directory").split("\0")))
    tracked = set(git(root, "ls-files", "-z").split("\0"))
    now = dirty(root)
    if MANIFEST not in tracked:
        return None if MANIFEST in ignored or "Brain/" in ignored else False
    if not config(root).get("update_commit", True) or changed & before:
        return False
    names = sorted(n for n in now - before if n not in ignored and (n in changed or n.startswith(("Brain/skills/", ".claude/skills/", ".agents/skills/", ".claude/agents/", ".codex/agents/"))))
    if not names:
        return False
    with tempfile.TemporaryDirectory() as folder:
        listed = Path(folder) / "paths"
        listed.write_bytes("\0".join(names).encode("utf-8"))
        given = ("--pathspec-from-file", str(listed), "--pathspec-file-nul")
        try:
            run_git(root, "add", *given)
            run_git(root, "-c", "commit.gpgsign=false", "commit", "-q", "--no-verify", "--only", "-m", f"Update the Brain to {new}", *given)
        except Later:
            with contextlib.suppress(Later):
                run_git(root, "reset", "-q", *given)
            return False
    return True


def plan_join(root, new, names):
    import session
    summary = f"{JOIN} {new}: {len(names)} file(s) changed here and in the new version on the same lines"
    if any(f"{JOIN} {new}:" in Backlog(root).read(name) for name in (OPEN, DONE)):
        return None
    with locked(state_dir(root)) as held:
        log = Backlog(root)
        if held and summary not in log.read(OPEN) + log.read(DONE):
            return session.plan(log, summary, "Brain/skills/grow-the-brain/SKILL.md, section Join an update")
    return None


def install(root, folder, commit_id, new, take=False):
    old, before = installed(root), dirty(root)
    run_git(folder, "checkout", "-q", "-f", "--detach", commit_id)
    run_git(folder, "clean", "-q", "-ffdx")
    with tempfile.TemporaryDirectory() as given:
        report = Path(given) / "report.json"
        done = subprocess.run([sys.executable, str(folder / "install.py"), "update", str(root), "--report", str(report), *(["--take"] if take else [])], cwd=folder, capture_output=True, encoding="utf-8", errors="replace",
                              env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"})
        if done.returncode or not report.is_file():
            if report.is_file():
                plan_join(root, new, json.loads(report.read_text(encoding="utf-8"))["clash"])
            why = (done.stderr.strip().splitlines() or ["the installer stopped"])[-1][:900]
            return note(root, status="failed", version=new, refused=commit_id, text=why, told=False)
        facts = json.loads(report.read_text(encoding="utf-8"))
    kept = commit(root, set(facts["changed"]), before, new)
    joining = facts["conflict"]
    if joining or facts["taken"]:
        plan_join(root, new, joining + facts["taken"])
    return note(root, status="updated", version=new, was=short(old["version"]), committed=kept, joining=joining, joined=facts["joined"],
                taken=facts["taken"], news=changes(folder, commit_id, old["version"], new), text="", refused="", told=False, at=time.time())


def look(root, by_itself=False, only_look=False, take=False):
    root = Path(root)
    if by_itself and (mode(root) is False or time.time() - record(root).get("checked", 0) < EACH):
        return record(root)
    if by_itself:
        note(root, checked=time.time() - EACH + SOON)
    if not installed(root):
        raise Later("this project has no Brain from the installer")
    home().mkdir(parents=True, exist_ok=True)
    with locked(home() / "busy", stale=900, wait=0 if by_itself else 60) as held:
        if not held:
            raise Later("another project is updating now")
        try:
            folder = copy_of(source(root))
            commit_id = newest(folder)
            new, old = run_git(folder, "show", f"{commit_id}:VERSION").strip(), installed(root)["version"]
        except Later as error:
            return note(root, checked=time.time(), status="unreachable", text=str(error))
        if not number(new) > number(old):
            text = "" if record(root).get("status") != "updated" else record(root).get("text", "")
            keep = record(root).get("status") == "updated" and record(root).get("version") == short(old)
            return note(root, checked=time.time(), **({} if keep else {"status": "current", "version": short(old), "text": text}))
        if by_itself and record(root).get("refused") == commit_id:
            return note(root, checked=time.time())
        if only_look or by_itself and mode(root) == "ask":
            same = record(root).get("status") == "available" and record(root).get("version") == new
            return note(root, checked=time.time(), status="available", version=new, was=short(old), news=changes(folder, commit_id, old, new), text="", **({} if same else {"told": False}))
        reason = busy(root)
        if reason:
            return note(root, checked=time.time() - EACH + SOON, status="waiting", version=new, was=short(old), text=reason)
        note(root, checked=time.time())
        try:
            return install(root, folder, commit_id, new, take)
        except Later as error:
            shutil.rmtree(folder, ignore_errors=True)
            return note(root, status="unreachable", text=str(error))


def notice(root):
    if record(root).get("told", True) or record(root).get("status") not in TELLS:
        return None
    now = note(root, told=True)
    news = f"\nWhat is new:\n{now['news'][:1500]}" if now.get("news") else ""
    if now["status"] == "available":
        return f"Brain {now['version']} is available (here: {now['was']}). Tell the owner in one line; on a yes: `{TOOL} update`.{news}"
    if now["status"] == "failed":
        return f"The Brain could not update itself to {now['version']}; everything is as it was. Tell the owner in one line: {now['text']}"
    out = f"The Brain updated itself from {now['was']} to {now['version']}; what this project changed is kept. Tell the owner in one line."
    if now.get("committed") is False:
        out += " The new files are not committed yet: commit them apart from your own work."
    if now.get("joining"):
        out += f" {len(now['joining'])} file(s) need joining by hand; an item for it is on the backlog."
    if now.get("taken"):
        out += (f" This project had changed {', '.join(now['taken'])}: the new version is in use, and the own one is in Brain/work/brain-update-{now['version']}/. "
                "Say so to the owner; an item on the backlog compares them.")
    return out + news


def described(value):
    status = value.get("status")
    if status == "updated":
        return f"The Brain is {value['version']} (updated from {value['was']})" + (f"; join by hand: {', '.join(value['joining'])}" if value.get("joining") else "")
    return {"current": f"The Brain is current: {value.get('version')}", "available": f"Brain {value.get('version')} is available; here is {value.get('was')}",
            "waiting": f"Brain {value.get('version')} waits: {value.get('text')}", "failed": f"The update to {value.get('version')} was taken back: {value.get('text')}",
            "unreachable": value.get("text", "")}.get(status, "The Brain has not looked for a new version yet")


def again(root):
    folder = copy_of(source(root))
    found = re.search(r"\(([0-9a-f]{7,40})\)", installed(root)["version"])
    commit_id = run_git(folder, "rev-parse", "--verify", f"{found[1]}^{{commit}}").strip() if found else newest(folder)
    run_git(folder, "checkout", "-q", "-f", "--detach", commit_id)
    return folder


def main(argv=None, root=ROOT):
    top = argparse.ArgumentParser(prog="brain.py update", description="Bring this Brain to the newest version. What the project changed stays")
    top.add_argument("--check", action="store_true", help="only look")
    top.add_argument("--by-itself", action="store_true", help="for the background: at most once an hour, and as the settings say")
    top.add_argument("--conflicts", action="store_true", help="put the new texts that wait for joining in Brain/.update again")
    top.add_argument("--take", action="store_true", help="when tools of this project clash with the new version: use the new ones, and keep yours in Brain/work")
    top.add_argument("--resolved", nargs="*", metavar="file", help="you joined these files (none: all that wait)")
    top.add_argument("--original", nargs="*", metavar="file", help="put these files of the core back as they came (none: all that this project changed), and keep the own text in Brain/work/brain-own")
    a = top.parse_args(argv)
    try:
        if a.conflicts or a.resolved is not None or a.original is not None:
            folder = again(root)
            command = ["original", str(root), *a.original] if a.original is not None else ["resolved", str(root), *(a.resolved or [])] if a.resolved is not None else ["update", str(root)]
            return subprocess.run([sys.executable, str(folder / "install.py"), *command], cwd=folder).returncode
        value = look(root, a.by_itself, a.check, a.take)
    except (Later, OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    print(described(value))
    if not a.by_itself and value.get("status") in ("updated", "available"):
        note(root, told=True)
        if value.get("news"):
            print(value["news"])
    return int(value.get("status") in ("failed", "unreachable", "waiting"))
