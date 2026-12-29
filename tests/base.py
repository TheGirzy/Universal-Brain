import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HOME = Path(__file__).resolve().parents[1]
SHELL = shutil.which("sh") or r"C:\Program Files\Git\bin\sh.exe"
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "CLAUDE", "AI_AGENT"))}
ENV.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com",
           PYTHONDONTWRITEBYTECODE="1", BRAIN_QUIET="1", PYTHONIOENCODING="utf-8")


def call(args, cwd, stdin=None, **env):
    done = subprocess.run([str(a) for a in args], cwd=cwd, input=stdin, capture_output=True, encoding="utf-8", errors="replace", env={**ENV, **env})
    return done.returncode, done.stdout + done.stderr


def install(*args):
    return call([sys.executable, HOME / "install.py", *args], HOME)


class Project(unittest.TestCase):
    packs = "coding"
    before = {}

    def setUp(self):
        self.base = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.base, True)
        self.root = self.base / "my project"
        self.root.mkdir()
        self.git("init", "-q", "-b", "main")
        for name, text in {"src/a.py": "a = 1\n", "src/b.py": "b = 1\n", **self.before}.items():
            self.put(name, text)
        self.git("add", "-A")
        self.git("commit", "-qm", "start")
        code, out = install("init", self.root, "--packs", self.packs)
        self.assertEqual(code, 0, out)
        self.assertIn("The Brain is in order.", out)

    def put(self, name, text, root=None):
        path = (root or self.root) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")

    def text(self, name, root=None):
        return ((root or self.root) / name).read_text(encoding="utf-8")

    def git(self, *args, root=None):
        code, out = call(["git", *args], root or self.root)
        self.assertEqual(code, 0, out)
        return out

    def brain(self, *args, root=None, **env):
        return call([sys.executable, "Brain/tools/brain.py", *args], root or self.root, **env)

    def good(self, *args, **kw):
        code, out = self.brain(*args, **kw)
        self.assertEqual(code, 0, out)
        return out

    def bad(self, *args, **kw):
        code, out = self.brain(*args, **kw)
        self.assertNotEqual(code, 0, out)
        self.assertNotIn("Traceback", out)
        return out

    def add(self, summary="Do it", *more):
        return re.search(r"B\d+", self.good("add", "--type", "feature", "--priority", "medium", "--summary", summary, "--where", "src", "--by", "t", *more))[0]

    def hook(self, event, session="s1", client="claude", root=None, **data):
        payload = json.dumps({"session_id": session, "hook_event_name": event, "transcript_path": str(self.base / "none.jsonl"), **data}, separators=(",", ":"))
        root = root or self.root
        if client == "claude":
            code, out = call([SHELL, (root / "Brain/tools/hook.sh").as_posix()], root, payload, CLAUDE_PROJECT_DIR=root.as_posix())
        else:
            code, out = call([sys.executable, "Brain/tools/hook.py", client], root, payload)
        self.assertEqual(code, 0, out)
        self.assertNotIn("skipped", out)
        return json.loads(out) if out.strip() else None

    def edit(self, path, session="s1", **kw):
        out = self.hook("PreToolUse", session, tool_name="Edit", tool_input={"file_path": str(self.root / path), "old_string": "a", "new_string": "b"}, **kw)
        return out and out["hookSpecificOutput"]["permissionDecisionReason"]
