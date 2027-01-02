import json
import re
import shutil
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

from tests.base import Project, call


class TwoComputers(Project):
    def setUp(self):
        super().setUp()
        self.remote = self.base / "remote.git"
        self.git("init", "-q", "--bare", "-b", "main", str(self.remote))
        self.git("remote", "add", "origin", str(self.remote))
        self.git("add", "-A")
        self.git("commit", "-qm", "brain")
        self.git("push", "-q", "origin", "main")
        self.other = self.base / "laptop"
        self.git("clone", "-q", str(self.remote), str(self.other))

    def offline(self, off=True):
        (self.base / ("remote.git" if off else "away.git")).rename(self.base / ("away.git" if off else "remote.git"))

    def rows(self, root=None, name="BACKLOG"):
        return re.findall(r"^\| B\d+ .*$", self.text(f"Brain/{name}.md", root), re.M)

    def test_an_item_a_claim_and_a_closure_reach_the_other_computer_without_commit(self):
        item = self.add("Shared", "--approved")
        self.assertIn(item, self.good("next", "--agent", "b", root=self.other))
        self.good("start", item, "--agent", "a", "--files", "src/a.py")
        self.assertIn("taken by a on another computer", self.bad("start", item, "--agent", "b", root=self.other))
        two = self.add("Two", "--approved")
        self.assertIn("claimed by a on another computer", self.bad("start", two, "--agent", "b", "--files", "src", root=self.other))
        self.good("start", two, "--agent", "b", "--files", "src/b.py", root=self.other)
        self.assertIn("b on another computer", self.good("active"))
        self.assertIn("not by you", self.bad("done", item, "--agent", "a", "--summary", "x", root=self.other))
        self.good("done", item, "--agent", "a", "--summary", "ready")
        self.assertNotIn(item, self.good("active", root=self.other))
        self.assertEqual((self.rows(), self.rows(name="BACKLOG-DONE")), (self.rows(self.other), self.rows(self.other, "BACKLOG-DONE")))
        self.good("check")
        self.good("check", root=self.other)
        self.assertIn("refs/brain/live", self.git("ls-remote", "origin"))
        self.assertEqual(self.git("ls-remote", "--heads", "origin").count("\n"), 1)

    def test_the_order_and_a_new_text_reach_the_other_computer(self):
        one, two, three = (self.add(name, "--approved") for name in ("One", "Two", "Three"))
        self.good("change", three, "--above", one)
        self.good("live", root=self.other)
        self.assertIn(three, self.good("next", "--agent", "b", root=self.other))
        self.good("change", two, "--above", three, root=self.other)
        self.good("live")
        self.assertIn(two, self.good("next", "--agent", "a"))
        self.good("change", two, "--summary", "Another text", "--where", "src/b.py")
        self.good("live", root=self.other)
        self.assertIn("Another text", "".join(self.rows(self.other)))
        self.assertEqual(self.rows(), self.rows(self.other))

    def test_a_deleted_item_goes_everywhere_and_stays_away(self):
        one, two, three = (self.add(name, "--approved") for name in ("Secret one", "Secret two", "Secret three"))
        self.good("start", two, "--agent", "a")
        self.good("done", two, "--agent", "a", "--summary", "Secret result")
        self.good("live", root=self.other)
        self.good("delete", one, two)
        self.good("live", root=self.other)
        for root in (self.root, self.other):
            text = self.text("Brain/BACKLOG.md", root) + self.text("Brain/BACKLOG-DONE.md", root)
            self.assertNotRegex(text, "Secret (?:one|two|result)")
            self.good("check", root=root)
        self.offline()
        self.good("delete", three, root=self.other)
        self.good("start", three, "--agent", "a", "--offline")
        self.offline(False)
        self.good("live", root=self.other)
        self.good("live")
        self.good("live", root=self.other)
        self.assertEqual((self.rows(), self.rows(name="BACKLOG-DONE")), (self.rows(self.other), self.rows(self.other, "BACKLOG-DONE")))
        self.assertNotIn("Secret", "".join(self.rows(self.other)))
        self.assertEqual(self.add("Next"), "B004")

    def test_a_change_of_the_owner_reaches_the_other_computer_also_back_and_forth(self):
        item = self.add("Shared", "--approved")
        self.git("add", "-A")
        self.git("commit", "-qm", "item")
        for priority in ("high", "low", "high", "medium", "low"):
            self.good("change", item, "--priority", priority)
            self.good("live", root=self.other)
            self.assertIn(f"| {priority} |", self.rows(self.other)[0])
            self.assertEqual(self.rows(), self.rows(self.other))
        self.good("start", item, "--agent", "b", "--files", "src/b.py", root=self.other)
        self.assertIn("b on another computer", self.bad("change", item, "--state", "on hold"))
        self.good("change", item, "--state", "on hold", "--take-over")
        self.assertIn("Nobody", self.good("active", root=self.other))
        self.assertEqual(self.rows(), self.rows(self.other))
        self.good("start", item, "--agent", "b", "--approved", root=self.other)
        self.good("change", item, "--state", "done", "--take-over")
        self.good("live", root=self.other)
        self.assertEqual((self.rows(self.other), len(self.rows(self.other, "BACKLOG-DONE"))), ([], 1))

    def test_the_same_agent_name_on_two_computers_is_two_agents(self):
        item = self.add("x", "--approved")
        self.good("start", item, "--agent", "codex-1")
        self.assertIn("on another computer", self.bad("start", item, "--agent", "codex-1", root=self.other))
        self.good("start", item, "--agent", "codex-1", "--take-over", root=self.other)
        self.assertIn("on another computer", self.bad("start", item, "--agent", "codex-1"))

    def test_a_race_between_computers_has_one_winner_and_unique_numbers(self):
        item = self.add("Race", "--approved")
        roots = [self.root, self.other]
        with ThreadPoolExecutor(6) as pool:
            codes = [c for c, _ in pool.map(lambda n: self.brain("start", item, "--agent", f"agent-{n}", root=roots[n % 2]), range(6))]
            made = [o for c, o in pool.map(lambda n: self.brain("add", "--type", "bug", "--priority", "low", "--summary", f"n{n}", "--where", "x", "--by", "t", root=roots[n % 2]), range(6))]
        self.assertEqual(codes.count(0), 1)
        self.assertEqual(len({re.search(r"B\d+", o)[0] for o in made}), 6, made)
        self.good("live")
        self.good("live", root=self.other)
        self.assertEqual(sorted(self.rows()), sorted(self.rows(self.other)))
        self.assertEqual(len(self.rows()), 7)

    def test_without_the_remote_a_claim_is_refused_and_offline_work_joins_later(self):
        item, two = self.add("One", "--approved"), self.add("Two", "--approved")
        self.good("live", root=self.other)
        self.offline()
        self.assertIn("cannot reach origin", self.bad("start", item, "--agent", "a"))
        self.good("start", item, "--agent", "a", "--files", "src/a.py", "--offline")
        self.good("start", two, "--agent", "b", "--files", "src/a.py", "--offline", root=self.other)
        self.assertIn("B003", self.good("add", "--type", "bug", "--priority", "high", "--summary", "mine", "--where", "here", "--by", "t"))
        self.assertIn("B003", self.good("add", "--type", "bug", "--priority", "high", "--summary", "yours", "--where", "there", "--by", "t", root=self.other))
        self.offline(False)
        self.good("live")
        said = self.good("live", root=self.other)
        self.assertIn("B003 of this computer is now B004", said)
        self.assertIn(f"{two} lost its claim", said)
        self.assertIn("a on another computer", self.good("active", root=self.other))
        self.good("live")
        self.assertEqual(sorted(self.rows()), sorted(self.rows(self.other)))
        self.assertEqual(len(self.rows()), 4)
        self.good("check")

    def test_an_older_branch_does_not_turn_back_the_live_state(self):
        item = self.add("One")
        self.git("add", "-A")
        self.git("commit", "-qm", "open")
        self.good("approve", item)
        self.git("commit", "-qam", "approved")
        self.git("checkout", "-q", "HEAD~1")
        self.assertIn(item, self.good("next", "--agent", "a"))
        self.assertIn(item, self.good("next", "--agent", "b", root=self.other))

    def test_an_edit_by_hand_is_shared(self):
        self.add("One")
        self.good("live", root=self.other)
        text = self.text("Brain/BACKLOG.md")
        row = self.rows()[0]
        self.put("Brain/BACKLOG.md", text.replace(row, row.replace("| open |", "| approved (2027-01-01) |")))
        self.good("live")
        self.assertIn("B001", self.good("next", "--agent", "b", root=self.other))

    def test_both_commit_and_pull_without_a_conflict(self):
        one, two = self.add("One", "--approved"), self.add("Two", "--approved")
        self.good("start", one, "--agent", "a")
        self.good("start", two, "--agent", "b", root=self.other)
        self.good("done", two, "--agent", "b", "--summary", "ready", root=self.other)
        for root in (self.root, self.other):
            self.git("add", "-A", root=root)
            self.git("commit", "-qm", "backlog", root=root)
        self.git("push", "-q", "origin", "main")
        self.git("pull", "-q", "--no-rebase", "--no-edit", "origin", "main", root=self.other)
        self.good("live", root=self.other)
        self.good("check", root=self.other)
        self.assertEqual(len(self.rows(self.other)), 1)

    def test_the_hooks_know_the_claims_of_the_other_computer(self):
        item = self.add("One", "--approved")
        self.good("start", item, "--agent", "b", "--files", "src/a.py", root=self.other)
        said = self.hook("SessionStart", source="startup", model="m")["hookSpecificOutput"]["additionalContext"]
        self.assertIn("b on another computer", said)
        self.assertIn("claimed by b", self.edit("src/a.py"))

    def test_a_new_clone_gets_the_commit_check(self):
        said = self.hook("SessionStart", root=self.other, source="startup", model="m")["hookSpecificOutput"]["additionalContext"]
        self.assertIn("commit check of the Brain is now installed", said)

    def test_a_lost_remote_does_not_stop_the_hooks(self):
        self.good("live")
        self.offline()
        said = self.hook("SessionStart", source="startup", model="m")["hookSpecificOutput"]["additionalContext"]
        self.assertIn("cannot reach origin", said)
        self.assertIsNone(self.edit("src/a.py"))

    def test_it_can_be_switched_off(self):
        value = json.loads(self.text("Brain/project.json"))
        self.put("Brain/project.json", json.dumps({**value, "share_live": False}))
        self.add("One")
        self.assertIn("off", self.good("live"))
        self.assertNotIn("refs/brain", self.git("ls-remote", "origin"))

    def cell(self, ident, number, value, root=None):
        row = next(r for r in self.rows(root) if r.startswith(f"| {ident} |"))
        parts = row.strip("| ").split(" | ")
        parts[number] = value
        text = self.text("Brain/BACKLOG.md", root)
        (( root or self.root) / "Brain/BACKLOG.md").write_text(text.replace(row, "| " + " | ".join(parts) + " |"), encoding="utf-8", newline="\n")

    def save(self, root=None):
        self.git("add", "-A", root=root)
        self.git("commit", "-qm", "x", root=root)

    def row(self, ident, root=None, name="BACKLOG"):
        return next((r for r in self.rows(root, name) if r.startswith(f"| {ident} |")), "")

    def both(self):
        for root in (self.root, self.other, self.root):
            self.good("live", root=root)
        self.assertEqual((sorted(self.rows()), sorted(self.rows(name="BACKLOG-DONE"))), (sorted(self.rows(self.other)), sorted(self.rows(self.other, "BACKLOG-DONE"))))
        self.good("check")
        self.good("check", root=self.other)

    def test_an_item_made_and_closed_offline_leaves_the_other_with_its_number_alone(self):
        self.add("One")
        self.good("live", root=self.other)
        self.offline()
        self.assertEqual(self.add("Mine"), "B002")
        self.good("done", "B002", "--agent", "a", "--summary", "mine is ready", "--reason", "r")
        self.offline(False)
        self.assertIn("B002", self.good("add", "--type", "bug", "--priority", "high", "--summary", "Theirs", "--where", "there", "--by", "b", root=self.other))
        self.both()
        self.assertIn("Theirs", self.row("B002"))
        self.assertIn("mine is ready", self.row("B003", name="BACKLOG-DONE"))

    def test_an_order_follows_an_item_that_gets_a_new_number(self):
        self.add("One")
        self.good("live", root=self.other)
        self.offline()
        self.assertEqual(self.add("Mine"), "B002")
        self.assertEqual(self.add("Mine later", "--after", "B002"), "B003")
        self.good("assign", "B001", "--after", "B002")
        self.save()
        self.offline(False)
        self.add_there("Theirs")
        self.both()
        mine, later = (next(r.split(" | ")[0].strip("| ") for r in self.rows() if f"| {name} " in r) for name in ("Mine |", "Mine later"))
        self.assertNotEqual(mine, "B002")
        self.assertIn(f"**After:** {mine} ", self.row(later))
        self.assertIn(f"**After:** {mine} ", self.row("B001"))

        self.git("checkout", "--", "Brain/BACKLOG.md")
        self.both()
        self.assertNotIn("**After:** B002", "".join(self.rows()))

    def test_a_command_means_the_item_that_was_seen_here(self):
        self.add("One")
        self.good("live", root=self.other)
        self.offline()
        self.assertEqual(self.add("Mine", "--approved"), "B002")
        self.offline(False)
        self.add_there("Theirs")
        self.good("add", "--type", "bug", "--priority", "high", "--summary", "Waits", "--where", "x", "--by", "t", "--after", "B002")
        self.both()
        self.assertIn("**After:** B003 ", next(r for r in self.rows() if "Waits" in r))

    def test_orders_that_meet_in_a_circle_are_opened(self):
        one, two = self.add("One work", "--approved"), self.add("Two work", "--approved")
        self.good("live", root=self.other)
        self.offline()
        self.good("assign", one, "--after", two)
        self.good("assign", two, "--after", one, root=self.other)
        self.offline(False)
        self.good("live")
        self.assertIn("circle", self.good("live", root=self.other))
        self.both()
        self.assertEqual("".join(self.rows()).count("**After:**"), 1)

    def test_two_computers_that_plan_the_same_check_make_one_item(self):
        log = "Brain/CHANGELOG-ENV.md"
        for root, minute in ((self.root, "10:00"), (self.other, "10:07")):
            self.put(log, self.text(log, root) + "| 2020-01-01 | Claude Code | - | 1 |\n", root)
        self.offline()
        for root in (self.root, self.other):
            self.good("hello", "--agent", "gemini-1", root=root)
        text = self.text("Brain/BACKLOG.md", self.other)
        self.put("Brain/BACKLOG.md", re.sub(r"\d\d:\d\d \| brain", "00:01 | brain", text), self.other)
        fresh = next((self.other / "Brain/.state/share").glob("fresh-*.json"))
        fresh.write_text(re.sub(r"(\d{4}-\d\d-\d\d) \d\d:\d\d", r"\1 00:01", fresh.read_text(encoding="utf-8")), encoding="utf-8")
        self.offline(False)
        self.both()
        self.assertEqual("".join(self.rows()).count("Look up current"), 1)

    def test_an_item_that_waits_for_a_double_check_follows_the_one_that_stays(self):
        log = "Brain/CHANGELOG-ENV.md"
        self.offline()
        self.add("One")
        for root in (self.root, self.other):
            self.put(log, self.text(log, root) + "| 2020-01-01 | Claude Code | - | 1 |\n", root)
            self.good("hello", "--agent", "gemini-1", root=root)
        self.add("Waits", "--after", "B002")
        text = self.text("Brain/BACKLOG.md", self.other)
        self.put("Brain/BACKLOG.md", re.sub(r"\d\d:\d\d \| brain", "00:01 | brain", text), self.other)
        fresh = next((self.other / "Brain/.state/share").glob("fresh-*.json"))
        fresh.write_text(re.sub(r"(\d{4}-\d\d-\d\d) \d\d:\d\d", r"\1 00:01", fresh.read_text(encoding="utf-8")), encoding="utf-8")
        self.offline(False)
        self.good("live", root=self.other)
        self.both()
        look = [r.split(" | ")[0].strip("| ") for r in self.rows() if "Look up current" in r]
        self.assertEqual(len(look), 1)
        self.assertIn(f"**After:** {look[0]} ", next(r for r in self.rows() if "| Waits " in r))

    def two_with_one_number(self, *more):
        self.add("One")
        self.good("live", root=self.other)
        self.offline()
        self.assertEqual(self.add("Mine", *more), "B002")
        self.offline(False)
        self.add_there("Theirs")

    def test_a_refused_command_tells_the_new_number(self):
        self.two_with_one_number("--done-when", "it is seen")
        said = self.bad("done", "B002", "--agent", "a", "--summary", "x", "--reason", "r")
        self.assertIn("B002 of this computer is now B003", said)
        self.assertIn("B003 is done when", said)

    def test_an_old_number_is_refused_once_with_both_items(self):
        self.two_with_one_number("--approved")
        self.good("live")
        said = self.bad("start", "B002", "--agent", "a")
        self.assertIn("B003", said)
        self.assertIn("Mine", said)
        self.assertIn("Theirs", said)
        self.good("start", "B003", "--agent", "a")
        self.bad("add", "--type", "bug", "--priority", "low", "--summary", "New", "--where", "x", "--by", "c", "--after", "B002")
        self.good("done", "B002", "--agent", "a", "--summary", "really theirs", "--reason", "r")

    def test_one_item_that_both_close_offline_keeps_one_row(self):
        one = self.add("One")
        self.good("live", root=self.other)
        self.offline()
        self.good("done", one, "--agent", "a", "--summary", "from A", "--reason", "r")
        self.good("done", one, "--agent", "b", "--summary", "from B", "--reason", "r", root=self.other)
        self.offline(False)
        self.good("live")
        self.assertIn("closed on another computer first", self.good("live", root=self.other))
        self.both()
        self.assertIn("from A", self.row(one, name="BACKLOG-DONE"))

    def test_the_same_check_in_the_same_minute_or_already_started_is_one_item(self):
        log = "Brain/CHANGELOG-ENV.md"
        self.offline()
        self.add("One")
        for root in (self.root, self.other):
            self.put(log, self.text(log, root) + "| 2020-01-01 | Claude Code | - | 1 |\n", root)
            self.good("hello", "--agent", "gemini-1", root=root)
        self.offline(False)
        self.good("start", "B001", "--agent", "gemini-1", root=self.other)
        self.both()
        self.assertEqual("".join(self.rows()).count("Look up current"), 1)

    def test_a_command_that_waits_follows_the_new_number(self):
        self.two_with_one_number("--approved")
        two = self.good("add", "--type", "bug", "--priority", "high", "--summary", "Holds", "--where", "x", "--by", "b", "--approved", root=self.other)
        two = re.search(r"B\d+", two)[0]
        self.good("start", two, "--agent", "b", "--files", "src", root=self.other)
        with ThreadPoolExecutor(1) as pool:
            waiting = pool.submit(self.brain, "start", "B002", "--agent", "a", "--files", "src/a.py", "--wait", "40")
            time.sleep(4)
            self.good("stop", two, "--agent", "b", "--left", "x", root=self.other)
            code, out = waiting.result()
        self.assertEqual(code, 0, out)
        self.both()
        self.assertIn("in progress", next(r for r in self.rows() if "| Mine " in r))
        self.assertIn("| open |", next(r for r in self.rows() if "| Theirs " in r))

    def test_without_write_access_a_command_follows_the_new_number(self):
        self.two_with_one_number()
        self.put("remote.git/hooks/pre-receive", "#!/bin/sh\necho no >&2\nexit 1\n", self.base)
        (self.remote / "hooks/pre-receive").chmod(0o755)
        self.assertIn("B002 of this computer is now B003", self.good("approve", "B002"))
        self.assertIn("approved", next(r for r in self.rows() if "| Mine " in r))
        self.assertIn("| open |", next(r for r in self.rows() if "| Theirs " in r))

    def add_there(self, summary):
        self.good("add", "--type", "bug", "--priority", "high", "--summary", summary, "--where", "there", "--by", "b", root=self.other)

    def test_an_edit_that_was_committed_first_is_kept(self):
        self.add("One")
        self.add("Two", "--approved")
        self.save()
        self.offline()
        self.cell("B001", 2, "high")
        self.good("start", "B002", "--agent", "a", "--files", "src/a.py", "--offline")
        self.save()
        self.offline(False)
        self.both()
        self.assertIn("| high |", self.row("B001", self.other))
        self.assertIn("in progress", self.row("B002", self.other))
        self.good("stop", "B002", "--agent", "a", "--left", "all")

    def test_a_new_worktree_and_a_new_clone_change_nothing(self):
        self.add("One", "--approved")
        self.add("Two")
        self.save()
        self.git("push", "-q", "origin", "main")
        self.good("start", "B001", "--agent", "a", "--files", "src/a.py")
        self.cell("B001", 5, "elsewhere")
        self.good("live")
        self.good("done", "B002", "--agent", "a", "--summary", "x", "--reason", "r")
        tree, clone = self.base / "tree", self.base / "clone"
        self.git("worktree", "add", "-q", str(tree))
        self.git("clone", "-q", str(self.remote), str(clone))
        for root in (tree, clone):
            self.assertNotIn("is now", self.good("live", root=root))
            self.assertIn("elsewhere", self.row("B001", root))
            self.assertEqual(len(self.rows(root)), 1)
        self.good("live")
        self.assertIn("src/a.py", self.good("active"))
        self.assertEqual(len(self.rows()), 1)

    def test_what_was_closed_before_sharing_stays_closed(self):
        self.offline()
        self.add("One")
        self.save()
        self.good("done", "B001", "--agent", "a", "--summary", "x", "--reason", "r")
        self.save()
        self.offline(False)
        self.good("live")
        self.git("checkout", "-q", "HEAD~1")
        self.good("live")
        self.assertEqual(self.rows(), [])
        self.good("live", root=self.other)
        self.assertIn("B001", self.row("B001", self.other, "BACKLOG-DONE"))

    def test_a_stop_between_push_and_write_makes_no_double(self):
        self.add("One")
        self.good("live", root=self.other)
        self.offline()
        self.add("Mine")
        self.offline(False)
        self.assertIn("B002", self.good("add", "--type", "bug", "--priority", "high", "--summary", "Theirs", "--where", "there", "--by", "b", root=self.other))
        shutil.copytree(self.root / "Brain", self.base / "before", ignore=shutil.ignore_patterns("tools", "skills", "__pycache__"))
        self.good("live")
        shutil.copytree(self.base / "before", self.root / "Brain", dirs_exist_ok=True)
        self.both()
        self.assertEqual(len(self.rows()), 3)

    def test_edits_by_hand_on_both_sides_are_joined(self):
        self.add("One")
        self.save()
        self.good("live", root=self.other)
        self.cell("B001", 2, "high")
        self.good("approve", "B001", root=self.other)
        self.good("live")
        self.assertRegex(self.row("B001"), r"\| high \| approved")
        self.cell("B001", 4, "Mine")
        self.cell("B001", 4, "Theirs", self.other)
        self.good("live", root=self.other)
        self.assertIn("the first one stays", self.good("live"))
        self.both()
        self.assertIn("Theirs", self.row("B001"))

    def test_an_edit_before_the_first_contact_is_kept(self):
        self.offline()
        self.add("One")
        self.save()
        self.offline(False)
        self.git("push", "-q", "origin", "main")
        self.git("pull", "-q", root=self.other)
        self.good("live", root=self.other)
        self.cell("B001", 2, "high")
        self.good("live")
        self.assertIn("| high |", self.row("B001"))

    def test_the_owner_can_reopen_by_hand_and_a_removed_row_is_explained(self):
        self.add("One")
        self.add("Two")
        self.save()
        opened, row = self.text("Brain/BACKLOG.md"), self.row("B001")
        self.good("done", "B001", "--agent", "a", "--summary", "x", "--reason", "r")
        self.good("live", root=self.other)
        self.put("Brain/BACKLOG-DONE.md", self.text("Brain/BACKLOG-DONE.md").replace(self.row("B001", name="BACKLOG-DONE") + "\n", ""))
        self.put("Brain/BACKLOG.md", opened.replace(row, row.replace("| open |", "| approved (2027-01-01) |")))
        self.assertIn("B001 is open again", self.good("live"))
        self.both()
        self.assertIn("approved", self.row("B001", self.other))
        self.put("Brain/BACKLOG.md", self.text("Brain/BACKLOG.md").replace(self.row("B002") + "\n", ""))
        self.assertIn("B002 was removed", self.good("live"))

    def test_a_left_lock_does_not_hold_up_an_edit(self):
        self.good("live")
        self.put("Brain/.state/share/lock", "")
        self.put("Brain/.state/share/contact.json", "{}")
        begin = time.time()
        self.assertIsNone(self.edit("src/a.py"))
        self.assertIsNone(self.edit("src/b.py"))
        self.assertLess(time.time() - begin, 12)

    def test_without_write_access_the_others_are_still_seen(self):
        self.add("One", "--approved")
        self.good("start", "B001", "--agent", "a")
        self.offline()
        self.good("add", "--type", "bug", "--priority", "low", "--summary", "Local", "--where", "x", "--by", "b", root=self.other)
        self.offline(False)
        hook = self.remote / "hooks/pre-receive"
        hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8", newline="\n")
        hook.chmod(0o755)
        said = self.good("active", root=self.other)
        self.assertIn("a on another computer", said)
        self.assertIn("may not write", said)
        self.assertIn("may not write", self.bad("start", "B002", "--agent", "b", "--approved", root=self.other))
        hook.unlink()
        self.both()
        self.assertEqual(len(self.rows()), 2)

    def test_a_damaged_live_backlog_is_named_and_repaired(self):
        self.add("One", "--approved")
        self.good("live", root=self.other)
        for text in ("[]", "no", '{"rows": null}', '{"rows": {"B001": 3}}', '{"rows": {"B001": ["B001"]}}', '{"claims": {"B001": {}}}'):
            (self.base / "live.json").write_text(text, encoding="utf-8")
            blob = self.git("hash-object", "-w", str(self.base / "live.json")).strip()
            tree = call(["git", "mktree"], self.root, f"100644 blob {blob}\tlive.json\n")[1].strip()
            self.git("push", "-qf", "origin", self.git("commit-tree", tree, "-m", "x").strip() + ":refs/brain/live")
            self.assertIn("--repair", self.bad("start", "B001", "--agent", "a"))
            self.assertIsNone(self.edit("src/a.py"))
        self.good("live", "--repair")
        self.good("start", "B001", "--agent", "a")
        self.both()

    def test_new_files_that_clash_leave_the_claim_whole(self):
        self.add("One", "--approved")
        self.add("Two", "--approved")
        self.good("start", "B001", "--agent", "a", "--files", "src/a.py")
        self.offline()
        self.good("files", "B001", "src/b.py", "--agent", "a", "--offline")
        self.offline(False)
        self.good("start", "B002", "--agent", "b", "--files", "src/b.py", root=self.other)
        self.assertIn("keeps only its earlier files (src/a.py)", self.good("live"))
        self.both()
        self.assertIn("in progress", self.row("B001", self.other))
        self.good("stop", "B001", "--agent", "a", "--left", "x")

    def test_a_commit_leaves_out_what_others_hold(self):
        one, two, three = (self.add(n, "--approved") for n in ("One", "Two", "Three"))
        self.save()
        self.good("start", one, "--agent", "a", "--files", "src/a.py")
        self.good("start", two, "--agent", "b", "--files", "src/b.py")
        self.good("start", three, "--agent", "c", "--files", "src/c.py", root=self.other)
        self.good("live")
        for name in "abc":
            self.put(f"src/{name}.py", "x = 2\n")
        self.git("add", "-A")
        code, said = call(["git", "commit", "-qm", "x"], self.root)
        self.assertEqual(code, 1, said)
        self.assertIn("src/c.py is claimed by c on another computer", said)
        self.assertIn("files of a, b", said)
        self.git("commit", "-qm", "x", "--only", "--", "src/a.py")

    def test_the_first_commands_agree_on_the_computer(self):
        shutil.rmtree(self.root / "Brain/.state", ignore_errors=True)
        sys.path.insert(0, str(self.root / "Brain/tools"))
        import share
        with ThreadPoolExecutor(12) as pool:
            self.assertEqual(len(set(pool.map(lambda _: share.computer(self.root), range(24)))), 1)

    def test_a_broken_row_stays_single_and_can_be_repaired(self):
        self.add("One")
        row = self.row("B001")
        self.put("Brain/BACKLOG.md", self.text("Brain/BACKLOG.md").replace(row, row.replace("| open ", "")))
        self.good("live")
        self.assertEqual(len(self.rows()), 1)
        self.put("Brain/BACKLOG.md", self.text("Brain/BACKLOG.md").replace(self.row("B001"), row.replace("One", "Better")))
        self.both()
        self.assertIn("Better", self.row("B001", self.other))

    def test_a_pulled_row_with_a_number_that_is_in_use_changes_no_item(self):
        self.add("One")
        self.save()
        self.git("push", "-q", "origin", "main")
        self.git("pull", "-q", root=self.other)
        self.good("live", root=self.other)
        self.offline()
        self.add("Mine")
        self.save()
        self.offline(False)
        self.good("add", "--type", "bug", "--priority", "high", "--summary", "Theirs", "--where", "there", "--by", "b", root=self.other)
        self.save(self.other)
        self.git("push", "-q", "origin", "main")
        self.git("pull", "-q", "--no-rebase", "--no-edit", "origin", "main", root=self.other)
        self.good("live", root=self.other)
        self.assertIn("Theirs", self.row("B002", self.other))
        self.both()
        self.assertEqual(len(self.rows()), 3)


if __name__ == "__main__":
    unittest.main()
