import json
import os
import re
import shutil
import socket
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from computers import HOME, TOOLS, Computers, call

import backlog
import hook
import share

DONE = backlog.DONE
OPEN = backlog.OPEN
PRIORITY, STATE, SUMMARY, WHERE = 2, 3, 4, 5


class TwoComputers(Computers):
    def test_an_item_a_claim_and_a_closure_reach_the_other_computer_without_a_commit(self):
        item = self.add("Shared")
        self.start(item, "a", "src/a.py")
        self.assertIn("taken by a on another computer", self.start(item, "b", root=self.other, use="bad"))
        two = self.add("Two")
        self.assertIn("claimed by a on another computer", self.start(two, "b", "src", root=self.other, use="bad"))
        self.start(two, "b", "src/b.py", root=self.other)
        self.assertIn("b on another computer", self.good("active"))
        self.assertIn("held by a on another computer", self.done(item, "a", root=self.other, use="bad"))
        self.done(item, "a")
        self.assertNotIn(item, self.good("active", root=self.other))
        self.assertEqual((self.rows(), self.rows(name=DONE)), (self.rows(self.other), self.rows(self.other, DONE)))
        self.assertIn("refs/brain/live", self.git("ls-remote", "origin"))
        self.assertEqual(self.git("ls-remote", "--heads", "origin").count("\n"), 1)

    def test_a_task_moves_to_another_computer_only_on_the_word_of_the_owner(self):
        item = self.add("x")
        self.start(item, "a")
        self.start(item, "a", root=self.other, use="bad")
        self.start(item, "a", root=self.other, more=["--take-over"])
        self.assertIn("on another computer", self.start(item, "a", use="bad"))

    def test_a_race_between_computers_has_one_winner_and_unique_numbers(self):
        item = self.add("Race")
        for root in (self.root, self.other):
            shutil.copytree(TOOLS, root / "Brain/tools", ignore=shutil.ignore_patterns("__pycache__"))
        roots = [self.root, self.other]

        def run(n, *args):
            return call([sys.executable, "Brain/tools/brain.py", *args], roots[n % 2], CLAUDE_CODE_SESSION_ID=f"s{n}")

        with ThreadPoolExecutor(6) as pool:
            codes = [c for c, _ in pool.map(lambda n: run(n, "start", item, "--task", f"t{n}", "--agent", f"agent{n}"), range(6))]
            made = [o for _, o in pool.map(lambda n: run(n, "add", "--type", "bug", "--priority", "low", "--summary", f"n{n}", "--where", "x", "--by", "t"), range(6))]
        self.assertEqual(codes.count(0), 1)
        self.assertEqual(len({re.search(r"B\d+", o)[0] for o in made}), 6, made)
        self.same()
        self.assertEqual(len(self.rows()), 7)

    def test_without_the_remote_a_claim_is_refused_and_offline_work_joins_later(self):
        item, two = self.add("One"), self.add("Two")
        self.good("live", root=self.other)
        self.offline()
        self.assertIn("cannot reach origin", self.start(item, "a", use="bad"))
        self.start(item, "a", "src/a.py", more=["--offline"])
        self.start(two, "b", "src/a.py", root=self.other, more=["--offline"])
        self.assertEqual((self.add("mine"), self.add("yours", root=self.other)), ("B003", "B003"))
        self.offline(False)
        self.good("live")
        said = self.good("live", root=self.other)
        self.assertIn("B003 of this computer is now B004", said)
        self.assertIn(f"{two} lost its claim", said)
        self.same()
        self.assertEqual(len(self.rows()), 4)

    def test_an_item_stopped_offline_is_free_on_every_computer(self):
        item = self.add("One")
        self.start(item, "a", "src/a.py")
        self.good("live", root=self.other)
        self.offline()
        self.good("stop", item, "--left", "all", session="a")
        self.offline(False)
        self.same()
        self.assertIn("| open |", self.row(item, self.other))
        self.start(item, "b", "src/a.py", root=self.other)

    def test_a_command_follows_an_item_that_gets_a_new_number_at_that_moment(self):
        self.good("live", root=self.other)
        self.offline()
        self.assertEqual(self.add("Mine"), "B001")
        self.offline(False)
        self.assertEqual(self.add("Theirs", root=self.other), "B001")
        self.assertIn("B001 of this computer is now B002", self.done("B001", "a", "mine is ready", more=["--reason", "r"]))
        self.same()
        self.assertIn("Theirs", self.row("B001"))
        self.assertIn("mine is ready", self.row("B002", name=DONE))

    def test_an_old_number_is_refused_once_in_each_session_after_a_silent_change(self):
        self.good("live", root=self.other)
        self.offline()
        self.add("Mine")
        self.offline(False)
        self.add("Theirs", root=self.other)
        (self.root / "Brain/.state/share/contact.json").unlink()
        self.edit("src/b.py", session="hook")
        for session in ("a", "b"):
            self.assertIn("it is now B002 (Mine)", self.start("B001", session, use="bad"))
        self.start("B001", "a")

    def test_new_items_of_the_same_minute_stay_apart_at_the_first_contact(self):
        with mock.patch.object(backlog, "datetime", mock.Mock(wraps=datetime, now=lambda: datetime(2026, 1, 2, 9))):
            self.offline()
            self.add("Mine")
            self.save()
            self.add("Theirs", root=self.other)
            self.save(self.other)
            self.offline(False)
            self.same()
        self.assertEqual(len(self.rows()), 2)

    def test_an_item_closed_offline_on_two_computers_keeps_the_first_result(self):
        item = self.add("One")
        self.good("live", root=self.other)
        self.offline()
        self.done(item, "b", "closed later", root=self.other, more=["--reason", "r"])
        self.offline(False)
        self.done(item, "a", "closed first", more=["--reason", "r"])
        self.same()
        self.assertIn("closed first", self.row(item, self.other, DONE))
        self.assertNotIn("closed later", self.text(DONE, self.other))

    def test_a_pulled_row_in_progress_without_its_claim_claims_nothing(self):
        item = self.add("One")
        self.good("live", root=self.other)
        self.offline()
        self.start(item, "a", "src/a.py", more=["--offline"])
        self.save()
        self.offline(False)
        self.git("push", "-q", "origin", "HEAD:main")
        self.git("commit", "-qam", "x", root=self.other)
        self.git("pull", "-q", "--no-rebase", "--no-edit", "origin", "main", root=self.other)
        self.good("live", root=self.other)
        self.assertIn("| open |", self.row(item, self.other))
        self.same()
        self.assertIn("in progress (t-a, a,", self.row(item, self.other))
        self.assertIn(item, self.claims(self.other))

    def test_a_claim_wins_from_an_approval_on_another_computer(self):
        item = self.add("One")
        self.good("live", root=self.other)
        self.offline()
        self.start(item, "a", "src/a.py", more=["--offline"])
        self.offline(False)
        self.good("approve", item, root=self.other)
        self.same()
        self.assertIn("in progress (t-a, a,", self.row(item, self.other))

    def two_items_in_one_file(self):
        self.offline()
        self.add("Lamp flickers near the stairs")
        self.start("B001", "a", "src/a.py", more=["--offline"])
        self.save()
        self.add("Door sticks after a save", root=self.other)
        self.git("commit", "-qam", "x", root=self.other)
        self.offline(False)
        self.git("push", "-q", "origin", "HEAD:main")
        self.git("pull", "-q", "--no-rebase", "--no-edit", "origin", "main", root=self.other)

    def both_are_kept(self, step):
        times = (datetime(2026, 1, 2, 9) + n * step for n in range(10000))
        with mock.patch.object(backlog, "datetime", mock.Mock(wraps=datetime, now=lambda: next(times))):
            self.two_items_in_one_file()
            self.good("live", root=self.other)
            self.assertEqual(len(self.rows(self.other)), 2)
            self.same()
        self.assertEqual(sorted(backlog.cells(r)[SUMMARY] for r in self.rows()), ["Door sticks after a save", "Lamp flickers near the stairs"])
        self.assertEqual(len(self.claims(self.other)), 1)

    def test_two_new_items_of_the_same_minute_that_meet_in_a_pull_are_both_kept(self):
        self.both_are_kept(timedelta(0))

    def test_two_new_items_of_other_minutes_that_meet_in_a_pull_are_both_kept(self):
        self.both_are_kept(timedelta(minutes=1))

    def test_a_kept_item_that_was_closed_meanwhile_stays_closed(self):
        self.two_items_in_one_file()
        stale = self.text(OPEN, self.other)
        self.good("live", root=self.other)
        self.same()
        lamp = next(backlog.cells(r)[0] for r in self.rows() if "Lamp" in r)
        self.done(lamp, "a", "lamp repaired", more=["--reason", "r"])
        self.put(OPEN, stale, self.other)
        self.same()
        self.assertEqual([backlog.cells(r)[4] for r in self.rows()], ["Door sticks after a save"])

    def test_an_older_branch_does_not_turn_back_the_live_state(self):
        item = self.add("One")
        self.save()
        self.good("approve", item)
        self.save()
        self.git("checkout", "-q", "HEAD~1")
        self.good("live")
        self.assertIn("approved", self.row(item))
        self.good("live", root=self.other)
        self.assertIn("approved", self.row(item, self.other))

    def test_a_pull_goes_on_after_both_computers_changed_the_backlog(self):
        one, two = self.add("One"), self.add("Two")
        self.start(one, "a")
        self.start(two, "b", root=self.other)
        self.done(two, "b", root=self.other)
        self.good("live")
        self.save()
        self.git("push", "-q", "origin", "main")
        self.assertNotEqual(call(["git", "pull", "-q", "--ff-only", "origin", "main"], self.other)[0], 0)
        self.git("commit", "-qm", "x", "--", backlog.OPEN, backlog.DONE, root=self.other)
        self.git("pull", "-q", "--no-rebase", "--no-edit", "origin", "main", root=self.other)
        self.same()
        self.assertEqual((len(self.rows()), len(self.rows(name=DONE))), (1, 1))
        self.assertEqual(self.claims(self.other)[one]["agent"], "a")

    def test_both_commit_and_pull_without_a_conflict(self):
        one, two = self.add("One"), self.add("Two")
        self.start(one, "a")
        self.start(two, "b", root=self.other)
        self.done(two, "b", root=self.other)
        for root in (self.root, self.other):
            self.save(root)
        self.git("push", "-q", "origin", "main")
        self.git("pull", "-q", "--no-rebase", "--no-edit", "origin", "main", root=self.other)
        self.same()
        self.assertEqual(len(self.rows(self.other)), 1)

    def test_an_item_made_and_closed_offline_leaves_the_other_with_its_number_alone(self):
        self.add("One")
        self.good("live", root=self.other)
        self.offline()
        self.assertEqual(self.add("Mine"), "B002")
        self.done("B002", "a", "mine is ready", more=["--reason", "r"])
        self.offline(False)
        self.assertEqual(self.add("Theirs", root=self.other), "B002")
        self.same()
        self.assertIn("Theirs", self.row("B002"))
        self.assertIn("mine is ready", self.row("B003", name=DONE))

    def test_an_edit_that_was_committed_first_is_kept(self):
        self.add("One")
        self.add("Two")
        self.save()
        self.offline()
        self.cell("B001", PRIORITY, "high")
        self.start("B002", "a", "src/a.py", more=["--offline"])
        self.save()
        self.offline(False)
        self.same()
        self.assertIn("| high |", self.row("B001", self.other))
        self.assertIn("in progress", self.row("B002", self.other))
        self.good("stop", "B002", "--left", "all", session="a")

    def test_a_new_worktree_and_a_new_clone_change_nothing(self):
        self.add("One")
        self.add("Two")
        self.save()
        self.git("push", "-q", "origin", "main")
        self.start("B001", "a", "src/a.py")
        self.cell("B001", WHERE, "elsewhere")
        self.good("live")
        self.done("B002", "a", more=["--reason", "r"])
        tree, clone = self.base / "tree", self.base / "clone"
        self.git("worktree", "add", "-q", tree)
        self.git("clone", "-q", self.remote, clone)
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
        self.done("B001", "a", more=["--reason", "r"])
        self.save()
        self.offline(False)
        self.good("live")
        self.git("checkout", "-q", "HEAD~1")
        self.good("live")
        self.assertEqual(self.rows(), [])
        self.good("live", root=self.other)
        self.assertTrue(self.row("B001", self.other, DONE))

    def test_a_stop_between_push_and_write_makes_no_double(self):
        self.add("One")
        self.good("live", root=self.other)
        self.offline()
        self.add("Mine")
        self.offline(False)
        self.assertEqual(self.add("Theirs", by="b", root=self.other), "B002")
        with mock.patch.object(share.Share, "settle", side_effect=OSError("power cut")):
            self.bad("live")
        self.same()
        self.assertEqual(len(self.rows()), 3)

    def test_edits_by_hand_on_both_sides_are_joined(self):
        self.add("One")
        self.save()
        self.good("live", root=self.other)
        self.cell("B001", PRIORITY, "high")
        self.good("approve", "B001", root=self.other)
        self.good("live")
        self.assertRegex(self.row("B001"), r"\| high \| approved")
        self.cell("B001", SUMMARY, "Mine")
        self.cell("B001", SUMMARY, "Theirs", self.other)
        self.good("live", root=self.other)
        self.assertIn("the first one stays", self.good("live"))
        self.same()
        self.assertIn("Theirs", self.row("B001"))

    def test_an_edit_before_the_first_contact_is_kept(self):
        self.offline()
        self.add("One")
        self.save()
        self.offline(False)
        self.git("push", "-q", "origin", "main")
        self.git("pull", "-q", root=self.other)
        self.good("live", root=self.other)
        self.cell("B001", PRIORITY, "high")
        self.good("live")
        self.assertIn("| high |", self.row("B001"))

    def test_the_owner_can_reopen_by_hand_and_a_removed_row_is_explained(self):
        self.add("One")
        self.add("Two")
        self.save()
        opened, row = self.text(OPEN), self.row("B001")
        self.done("B001", "a", more=["--reason", "r"])
        self.good("live", root=self.other)
        self.put(DONE, self.text(DONE).replace(self.row("B001", name=DONE) + "\n", ""))
        self.put(OPEN, opened.replace(row, row.replace("| open |", "| approved (2027-01-01) |")))
        self.assertIn("B001 is open again", self.good("live"))
        self.same()
        self.assertIn("approved", self.row("B001", self.other))
        self.put(OPEN, self.text(OPEN).replace(self.row("B002") + "\n", ""))
        self.assertIn("B002 was removed", self.good("live"))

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
        self.add("Theirs", by="b", root=self.other)
        self.save(self.other)
        self.git("push", "-q", "origin", "main")
        self.git("pull", "-q", "--no-rebase", "--no-edit", "origin", "main", root=self.other)
        self.good("live", root=self.other)
        self.assertIn("Theirs", self.row("B002", self.other))
        self.same()
        self.assertEqual(len(self.rows()), 3)

    def test_a_broken_row_stays_single_and_can_be_repaired(self):
        self.add("One")
        row = self.row("B001")
        self.put(OPEN, self.text(OPEN).replace(row, row.replace("| open ", "")))
        self.good("live")
        self.assertEqual(len(self.rows()), 1)
        self.put(OPEN, self.text(OPEN).replace(self.row("B001"), row.replace("One", "Better")))
        self.same()
        self.assertIn("Better", self.row("B001", self.other))

    def test_new_files_that_clash_leave_the_claim_whole(self):
        self.add("One")
        self.add("Two")
        self.start("B001", "a", "src/a.py")
        self.offline()
        self.good("files", "B001", "src/b.py", "--offline", session="a")
        self.offline(False)
        self.start("B002", "b", "src/b.py", root=self.other)
        self.assertIn("keeps only its earlier files (src/a.py)", self.good("live"))
        self.same()
        self.assertIn("in progress", self.row("B001", self.other))

    def test_one_task_may_hold_a_file_for_several_items_and_another_task_may_not(self):
        for name in ("One", "Two", "Three"):
            self.add(name)
        self.start("B001", "a", "src/a.py")
        self.start("B002", "a", "src")
        self.assertIn("src/a.py is claimed by a", self.start("B003", "c", "src/*.py", use="bad"))
        self.same()
        self.assertEqual(set(self.claims(self.other)), {"B001", "B002"})

    def test_a_lost_claims_file_releases_nothing(self):
        self.add("One")
        self.start("B001", "a", "src/a.py")
        (self.root / "Brain/.state/claims.json").write_text("{", encoding="utf-8")
        self.same()
        self.assertEqual(self.claims(self.other)["B001"]["files"], ["src/a.py"])
        self.assertEqual(self.claims()["B001"]["files"], ["src/a.py"])

    def test_a_claim_outside_the_project_is_refused(self):
        self.add("One")
        self.assertIn("outside the project", self.start("B001", "a", "../other/x.cs", use="bad"))
        self.start("B001", "a", self.root / "src/a.py")
        self.assertEqual(self.claims()["B001"]["files"], ["src/a.py"])

    def test_the_first_commands_agree_on_the_computer(self):
        with ThreadPoolExecutor(12) as pool:
            self.assertEqual(len(set(pool.map(lambda _: share.computer(self.root), range(24)))), 1)

    def test_it_can_be_switched_off(self):
        self.put("Brain/project.json", '{"share_live": false}')
        self.add("One")
        self.assertIn("off", self.good("live"))
        self.assertNotIn("refs/brain", self.git("ls-remote", "origin"))


class Trouble(Computers):
    def test_a_left_lock_does_not_hold_up_an_edit(self):
        self.good("live")
        self.put("Brain/.state/share/lock", "")
        self.put("Brain/.state/share/contact.json", "{}")
        begin = time.time()
        self.assertIsNone(self.edit("src/a.py"))
        self.assertIsNone(self.edit("src/b.py"))
        self.assertLess(time.time() - begin, 6)

    def test_a_lock_of_a_stopped_command_is_cleared(self):
        self.put("Brain/.state/share/lock", "")
        lock = self.root / "Brain/.state/share/lock"
        os.utime(lock, (time.time() - share.LOCK_STALE - 60,) * 2)
        self.good("live")
        self.assertFalse(lock.exists())

    def test_a_remote_that_does_not_answer_ends_in_time_and_lets_the_edit_through(self):
        silent = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(silent.close)
        self.git("remote", "set-url", "origin", f"http://127.0.0.1:{silent.getsockname()[1]}/x.git")
        with mock.patch.object(share, "QUICK", 2):
            begin = time.time()
            self.assertIsNone(self.edit("src/a.py"))
            self.assertLess(time.time() - begin, 5)
            self.assertIn("no answer within", share.Share(self.root).problem())
            contact = self.root / "Brain/.state/share/contact.json"
            last = json.loads(contact.read_text(encoding="utf-8"))
            contact.write_text(json.dumps({**last, "tried": last["tried"] - hook.LIVE_EDIT - 60}), encoding="utf-8")
            with mock.patch.object(share, "talk", side_effect=AssertionError("asked again")):
                self.assertIsNone(self.edit("src/a.py"))

    def test_a_hook_ends_before_the_client_stops_it(self):
        settings = json.loads((HOME / "entry/claude-settings.json").read_text(encoding="utf-8"))
        limits = [hook["timeout"] for groups in settings["hooks"].values() for group in groups for hook in group["hooks"] if "Brain/tools/hook.sh" in hook.get("command", "")]
        self.assertTrue(limits)
        self.assertLess(share.LOCK_QUICK + share.WHOLE_QUICK, min(limits))

    def test_without_write_access_the_others_are_still_seen(self):
        self.add("One")
        self.start("B001", "a")
        self.offline()
        self.add("Local", by="b", root=self.other)
        self.offline(False)
        hook = self.remote / "hooks/pre-receive"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8", newline="\n")
        hook.chmod(0o755)
        said = self.good("active", root=self.other)
        self.assertIn("a on another computer", said)
        self.assertIn("may not write", said)
        self.assertIn("may not write", self.start("B002", "b", root=self.other, use="bad"))
        hook.unlink()
        self.same()
        self.assertEqual(len(self.rows()), 2)

    def test_a_damaged_live_backlog_is_named_and_repaired(self):
        self.add("One")
        self.good("live", root=self.other)
        for text in ("no", '{"rows": {"B001": 3}}'):
            blob = call(["git", "hash-object", "-w", "--stdin"], self.root, text)[1].strip()
            tree = call(["git", "mktree", "-z"], self.root, f"100644 blob {blob}\tlive.json\0")[1].strip()
            self.assertEqual(self.git("show", f"{tree}:live.json"), text)
            self.git("push", "-qf", "origin", self.git("commit-tree", tree, "-m", "x").strip() + ":refs/brain/live")
            self.assertIn("--repair", self.start("B001", "a", use="bad"))
            (self.root / "Brain/.state/share/contact.json").unlink()
            self.assertIsNone(self.edit("src/a.py"))
            self.assertIn("--repair", share.Share(self.root).problem())
        self.good("live", "--repair")
        self.start("B001", "a")
        self.same()


class Sound(unittest.TestCase):
    def test_only_a_whole_live_backlog_is_accepted(self):
        row = ["B001", "bug", "low", "open", "One", "src", "anyone", "2026-01-02 09:00", "t"]
        claim = {"task": "t", "agent": "a", "session": "s", "files": ["src"], "since": "2026-01-02 09:00", "before": "open", "computer": "c"}
        closed = {"row": ["B002", "bug", "done", "2026-01-02 09:00", "Two", "r"], "of": None}
        whole = {"rows": {"B001": row}, "closed": {"B002": closed}, "claims": {"B001": claim}, "last": 2, "past": {"B001": ["x"]}}
        self.assertTrue(share.sound(whole))
        for wrong in ([], None, {"rows": None}, {"rows": {"B001": 3}}, {"rows": {"B001": ["B001"]}}, {"rows": {"x": row}}, {"claims": {"B001": {}}},
                      {"claims": {"B001": {**claim, "since": "today"}}}, {"claims": {"B001": {**claim, "files": "src"}}}, {"closed": {"B002": {}}},
                      {"closed": {"B002": {**closed, "of": ["t"]}}}, {"last": "2"}, {"past": {"B001": "x"}}):
            with self.subTest(wrong):
                self.assertFalse(share.sound({**whole, **wrong} if isinstance(wrong, dict) else wrong))


class Guards(Computers):
    def setUp(self):
        super().setUp()
        self.item = self.add("One")
        self.start(self.item, "b", "src/a.py", root=self.other)

    def test_the_session_start_and_an_edit_know_the_claims_of_the_other_computer(self):
        said = self.hook("SessionStart")["hookSpecificOutput"]["additionalContext"]
        self.assertIn("b on another computer", said)
        self.assertIn("src/a.py", said)
        self.assertIn("claimed by b on another computer", self.edit("src/a.py"))
        self.assertIn("Claim your own work", self.edit("src/b.py"))
        self.assertIsNone(self.edit("src/b.py"))
        self.assertIsNone(self.edit("src/a.py", session="b", root=self.other))
        self.assertNotIn("another computer", self.hook("SessionStart", root=self.other)["hookSpecificOutput"]["additionalContext"])

    def test_a_claim_of_a_moment_ago_already_stops_the_commit(self):
        self.good("live")
        two = self.add("Two")
        self.start(two, "b", "src/b.py", root=self.other)
        self.put("src/b.py", "x = 2\n")
        self.git("add", "src/b.py")
        self.assertIn("src/b.py", self.bad("check", "--staged"))

    def test_what_a_hook_changed_in_silence_is_told_at_the_next_message(self):
        self.good("live")
        self.offline()
        self.add("Mine")
        self.offline(False)
        self.add("Theirs", by="b", root=self.other)
        (self.root / "Brain/.state/share/contact.json").unlink()
        self.edit("src/b.py")
        self.assertIn("B002 of this computer is now B003", self.hook("UserPromptSubmit")["hookSpecificOutput"]["additionalContext"])
        self.assertIsNone(self.hook("UserPromptSubmit"))

    def test_a_lost_remote_is_named_and_stops_nothing(self):
        self.offline()
        self.assertIn("cannot reach origin", self.hook("SessionStart")["hookSpecificOutput"]["additionalContext"])
        self.assertIsNone(self.edit("src/b.py"))

    def test_a_commit_leaves_out_what_another_computer_holds(self):
        for name in "ab":
            self.put(f"src/{name}.py", "x = 2\n")
        self.git("add", "-A")
        self.assertIn("src/a.py is claimed by b on another computer", self.bad("check", "--staged"))
        self.git("reset", "-q", "--", "src/a.py")
        self.good("check", "--staged")

    def test_a_pull_that_brings_the_work_of_the_other_computer_is_no_edit(self):
        self.put("src/a.py", "theirs\n", self.other)
        self.save(self.other)
        self.git("push", "-q", "origin", "main", root=self.other)
        self.put("src/b.py", "mine\n")
        self.save()
        self.git("fetch", "-q")
        self.git("merge", "-q", "--no-commit", "--no-ff", "origin/main")
        self.good("live")
        self.git("add", "Brain")
        self.good("check", "--staged")
        self.put("src/a.py", "mine too\n")
        self.git("add", "src/a.py")
        self.assertIn("src/a.py", self.bad("check", "--staged"))


if __name__ == "__main__":
    unittest.main()
