import os
import random
import re
import sys
import unittest
from collections import Counter
from datetime import datetime
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from computers import Computers, call

import backlog

DEFAULT_SEED, DEFAULT_STEPS = 20, 50
SEEDS = [int(s) for s in os.environ.get("RANDOM_WORK_SEEDS", str(DEFAULT_SEED)).split(",")]
STEPS = int(os.environ.get("RANDOM_WORK_STEPS", str(DEFAULT_STEPS)))
MINUTES = int(os.environ.get("RANDOM_WORK_MINUTES", "0"))
FILES = ("src/a.py", "src/b.py", "src", "src/*.py", "docs/x.md", "docs/**")


class RandomWork(Computers):
    clones = 2

    def run_tool(self, *args, root=None, session="s1"):
        self.clock += MINUTES * 60
        with mock.patch.object(backlog, "datetime", mock.Mock(wraps=datetime, now=lambda: datetime.fromtimestamp(self.clock))):
            code, out = super().run_tool(*args, root=root, session=session)
        self.worked[args[0]] += not code
        self.kept |= set(re.findall(r"is (B\d+) and stays open", out))
        return code, out

    def test_three_computers_agree_after_random_work(self):
        for turn, seed in enumerate(SEEDS):
            with self.subTest(seed=seed):
                if turn:
                    self.doCleanups()
                    self.setUp()
                self.work(random.Random(seed))

    def test_items_of_several_branches_all_stay(self):
        for turn, seed in enumerate(SEEDS):
            with self.subTest(seed=seed):
                if turn:
                    self.doCleanups()
                    self.setUp()
                self.work(random.Random(seed), ("switch", "switch"))

    def switch(self, root, to):
        call(["git", "commit", "-qam", "x"], root)
        code, out = call(["git", "switch", "-q", to], root)
        self.assertEqual(code, 0, out)

    def work(self, dice, more=()):
        self.clock, self.worked, self.kept = datetime(2026, 1, 2, 9).timestamp(), Counter(), set()
        for root in [self.root, *self.others] if more else ():
            self.git("branch", "side", root=root)
        roots, down, made, closed, told = [self.root, *self.others], False, set(), set(), []
        for step in range(STEPS):
            root = dice.choice(roots)
            agent = f"agent{roots.index(root)}{dice.choice('xy')}"
            ident = dice.choice([backlog.cells(r)[0] for r in self.rows(root)] or ["B001"])
            act = dice.choice(("add", "add", "start", "start", "files", "approve", "stop", "done", "hand", "commit", "pull", "net", "live", *more))
            own = sorted((i, c["agent"]) for i, c in self.claims(root).items() if c["agent"].startswith(f"agent{roots.index(root)}"))
            if own and act in ("files", "stop", "done") and dice.random() < 0.7:
                ident, agent = dice.choice(own)
            summary = backlog.cells(self.row(ident, root) or "| " * 9)[4].split(" **")[0]
            offline = ["--offline"] if down else []
            if act == "done" and not summary:
                continue
            if act == "add":
                code, _ = self.run_tool("add", "--type", "bug", "--priority", dice.choice(backlog.PRIORITIES), "--summary", f"unique{step}", "--where", "w", "--by", "lead", root=root)
                self.assertEqual(code, 0)
                made.add(f"unique{step}")
            elif act == "start":
                self.run_tool("start", ident, "--task", agent, "--agent", agent, "--files", dice.choice(FILES), *offline, root=root, session=agent)
            elif act == "files":
                self.run_tool("files", ident, dice.choice(FILES), *offline, root=root, session=agent)
            elif act == "approve":
                self.run_tool("approve", ident, root=root)
            elif act == "stop":
                self.run_tool("stop", ident, "--left", "x", root=root, session=agent)
            elif act == "done":
                if not self.run_tool("done", ident, "--summary", f"closed {summary}", "--reason", "r", root=root, session=agent)[0]:
                    closed.add(summary)
            elif act == "hand" and self.row(ident, root):
                self.cell(ident, *dice.choice(((2, dice.choice(backlog.PRIORITIES)), (5, f"where{step}"))), root=root)
            elif act == "commit":
                call(["git", "commit", "-qam", "x"], root)
            elif act == "pull" and not down:
                call(["git", "commit", "-qam", "x"], root)
                code, out = call(["git", "pull", "-q", "--no-rebase", "--no-edit", "origin", "main"], root)
                self.assertEqual(code, 0, out)
                call(["git", "push", "-q", "origin", "HEAD:main"], root)
            elif act == "net":
                self.offline(not down)
                down = not down
            elif act == "switch":
                self.switch(root, dice.choice(("main", "side")))
            elif act == "live":
                self.run_tool("live", root=root)
            told.append((act, ident, agent))
        if down:
            self.offline(False)
        for branch in ("side", "main") if more else ():
            for root in roots:
                self.switch(root, branch)
                self.run_tool("live", root=root)
        self.same()
        opened = [backlog.cells(r)[4].split(" **")[0] for r in self.rows()]
        ended = [backlog.cells(r)[4].removeprefix("closed ") for r in self.rows(name=backlog.DONE)]
        self.assertEqual(sorted(opened + ended), sorted(made), told)
        self.assertLessEqual(len(closed - set(ended)), len(self.kept), told)
        everybody = [self.claims(root) for root in roots]
        for claims in everybody:
            self.assertEqual({i: (c["computer"], c["files"]) for i, c in claims.items()}, {i: (c["computer"], c["files"]) for i, c in everybody[0].items()})
        held = list(everybody[0].values())
        for n, one in enumerate(held):
            for two in held[n + 1:]:
                if backlog.owner(one) != backlog.owner(two):
                    self.assertIsNone(backlog.overlap(one["files"], two["files"], ["src/a.py", "src/b.py"]), told)
        busy = {re.match(r"\| (B\d+)", r)[1] for r in self.rows() if "in progress" in r}
        self.assertEqual(busy, set(everybody[0]), told)
        if not more and (SEEDS, STEPS) == ([DEFAULT_SEED], DEFAULT_STEPS):
            self.assertEqual([c for c in ("start", "files", "approve", "stop", "done") if not self.worked[c]] + ["claim at the end"] * (not held), [], "choose a default seed that uses all of these")


if __name__ == "__main__":
    unittest.main()
