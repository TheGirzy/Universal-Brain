import atexit
import contextlib
import functools
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HOME = Path(__file__).resolve().parents[1]
TOOLS = HOME / "brain/tools"
sys.path.insert(0, str(TOOLS))
import backlog
import doctor
import hook as hooks
import share

HEAD = "# Open\n\n| Id | Type | Priority | State | Summary | Where | For | Added | By |\n|---|---|---|---|---|---|---|---|---|\n"
DONE_HEAD = "# Closed\n\n| Id | Type | Result | Closed | Summary | Reason |\n|---|---|---|---|---|---|\n"
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "CLAUDE"))}
ENV.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com", PYTHONDONTWRITEBYTECODE="1", GIT_SSH_COMMAND="ssh -o BatchMode=yes")


def call(args, cwd, stdin=None, **env):
    done = subprocess.run([str(a) for a in args], cwd=cwd, input=stdin, capture_output=True, encoding="utf-8", errors="replace", env={**ENV, **env})
    return done.returncode, done.stdout + done.stderr


@functools.lru_cache(maxsize=None)
def template():
    kept = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    atexit.register(kept.cleanup)
    base = Path(kept.name).resolve()
    (base / "gitconfig").write_text("[core]\n\tautocrlf = true\n", encoding="utf-8")
    ENV.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=str(base / "gitconfig"), GIT_TEMPLATE_DIR=str(base / "nothing"))
    (base / "nothing").mkdir()
    start = base / "start"
    root, remote = start / "my project", start / "remote.git"
    for name, text in {backlog.OPEN: HEAD, backlog.DONE: DONE_HEAD, "src/a.py": "a = 1\n", "src/b.py": "b = 1\n", ".gitignore": "/Brain/.state/\n", "Brain/project.json": '{"approval_before_start": false, "guards": {"skills": false}}\n',
                       ".gitattributes": "Brain/BACKLOG*.md merge=union\n"}.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8", newline="\n")
    for args in (["init", "-q", "--bare", "-b", "main", remote], ["init", "-q", "-b", "main", root], ["-C", root, "add", "-A"], ["-C", root, "commit", "-qm", "x"],
                 ["-C", root, "remote", "add", "origin", remote.as_posix()], ["-C", root, "push", "-q", "origin", "main"],
                 *(["clone", "-q", remote.as_posix(), start / f"laptop{n}"] for n in range(2))):
        code, out = call(["git", *args], base)
        if code:
            raise RuntimeError(out)
    return start


class Computers(unittest.TestCase):
    clones = 1

    def setUp(self):
        start = template()
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve() / "computers"
        patch = mock.patch.dict(os.environ, ENV, clear=True)
        patch.start()
        self.addCleanup(patch.stop)
        self.root, self.remote = self.base / "my project", self.base / "remote.git"
        self.others = [self.base / f"laptop{n}" for n in range(self.clones)]
        self.other = self.others[0]
        shutil.copytree(start, self.base, ignore=lambda where, names: {f"laptop{n}" for n in range(self.clones, 2)} & set(names))
        for root in (self.root, *self.others):
            config = root / ".git/config"
            config.write_text(config.read_text(encoding="utf-8").replace((start / "remote.git").as_posix(), self.remote.as_posix()), encoding="utf-8")
            self.assertIn(self.remote.as_posix(), config.read_text(encoding="utf-8"))

    def git(self, *args, root=None):
        code, out = call(["git", *args], root or self.root)
        self.assertEqual(code, 0, out)
        return out

    def put(self, name, text, root=None):
        path = (root or self.root) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        windows = path.is_file() and b"\r\n" in path.read_bytes()
        path.write_text(text, encoding="utf-8", newline="\r\n" if windows else "\n")

    def text(self, name, root=None):
        return ((root or self.root) / name).read_text(encoding="utf-8")

    def save(self, root=None):
        self.git("add", "-A", root=root)
        self.git("commit", "-qm", "x", root=root)

    def offline(self, off=True):
        (self.base / ("remote.git" if off else "away.git")).rename(self.base / ("away.git" if off else "remote.git"))

    def run_tool(self, *args, root=None, session="s1"):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            args = [str(a) for a in args]
            if args[:2] == ["check", "--staged"]:
                found = doctor.pre_commit(root or self.root)
                print(found)
                return int(bool(found)), out.getvalue()
            if args[0] == "live":
                text, failed = share.show(root or self.root, "--repair" in args)
                print(text)
                return int(failed), out.getvalue()
            if args[0] in ("done", "stop", "files") and "--agent" not in args:
                ident = args[1]
                claim = backlog.Backlog(root or self.root).memory()["claims"].get(ident)
                args += ["--agent", claim["agent"] if claim and session == "s1" else session]
            code = backlog.main(args, root or self.root, None, session)
        return code, out.getvalue()

    def good(self, *args, **kw):
        code, out = self.run_tool(*args, **kw)
        self.assertEqual(code, 0, out)
        return out

    def bad(self, *args, **kw):
        code, out = self.run_tool(*args, **kw)
        self.assertEqual(code, 1, out)
        return out

    def add(self, summary, *more, by=None, root=None):
        by = by or ("t" if root in (None, self.root) else "u")
        return re.search(r"(B\d+) added", self.good("add", "--type", "feature", "--priority", "medium", "--summary", summary, "--where", "src", "--by", by, *more, root=root))[1]

    def start(self, ident, agent, *files, root=None, more=(), use="good"):
        return getattr(self, use)("start", ident, "--task", f"t-{agent}", "--agent", agent, *(["--files", *files] if files else []), *more, root=root, session=agent)

    def done(self, ident, agent, summary="ready", root=None, use="good", more=()):
        return getattr(self, use)("done", ident, "--summary", summary, *more, root=root, session=agent)

    def hook(self, event, session="s1", root=None, now=None, **data):
        with mock.patch.object(hooks.hub, "in_background"), mock.patch.object(hooks.updater, "notice", return_value=None):
            return hooks.handle({"session_id": session, "hook_event_name": event, **data}, "claude", root or self.root)

    def edit(self, path, session="s1", root=None):
        out = self.hook("PreToolUse", session, root, tool_name="Edit", tool_input={"file_path": str((root or self.root) / path)})
        return out and out["hookSpecificOutput"]["permissionDecisionReason"]

    def rows(self, root=None, name=backlog.OPEN):
        return re.findall(r"^\| B\d+ .*$", self.text(name, root), re.M)

    def row(self, ident, root=None, name=backlog.OPEN):
        return next((r for r in self.rows(root, name) if r.startswith(f"| {ident} |")), "")

    def cell(self, ident, number, value, root=None):
        row = self.row(ident, root)
        parts = backlog.cells(row)
        parts[number] = value
        self.put(backlog.OPEN, self.text(backlog.OPEN, root).replace(row, backlog.line(parts)), root)

    def claims(self, root=None):
        return backlog.Backlog(root or self.root).memory()["claims"]

    def same(self):
        roots = [self.root, *self.others]
        for root in (*roots, *roots):
            self.good("live", root=root)
        for name in (backlog.OPEN, backlog.DONE):
            for other in self.others:
                self.assertEqual(sorted(self.rows(name=name)), sorted(self.rows(other, name)))
        for root in roots:
            self.good("check", root=root)
