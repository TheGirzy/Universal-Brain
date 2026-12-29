import json
import shutil
import sys
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from computers import Computers, call

import backlog
import common

OPEN, DONE = backlog.OPEN, backlog.DONE


class Recovery(Computers):
    def state(self, name, root=None):
        return (root or self.root) / "Brain/.state" / name

    def damage(self):
        blob = call(["git", "hash-object", "-w", "--stdin"], self.remote, stdin="{broken")[1].strip()
        tree = call(["git", "mktree", "-z"], self.remote, stdin=f"100644 blob {blob}\tlive.json\0")[1].strip()
        self.git("update-ref", "refs/brain/live", call(["git", "commit-tree", tree, "-m", "x"], self.remote)[1].strip(), root=self.remote)

    def two_items_the_other_one_works_on(self):
        self.add("Lamp flickers")
        self.add("Door sticks")
        self.good("live", root=self.other)
        self.start("B001", "b", "src/b.py", root=self.other)
        self.done("B002", "b", "door ready", root=self.other, more=["--reason", "r"])

    def test_a_rebuilt_live_backlog_keeps_claims_and_closed_items_of_everybody(self):
        for lose, repair in ((self.damage, ["--repair"]), (lambda: self.git("update-ref", "-d", "refs/brain/live", root=self.remote), [])):
            with self.subTest(repair):
                self.doCleanups()
                self.setUp()
                self.two_items_the_other_one_works_on()
                lose()
                self.good("live", *repair)
                self.same()
                self.assertEqual([backlog.cells(r)[4] for r in self.rows()], ["Lamp flickers"])
                self.assertIn("door ready", self.row("B002", name=DONE))
                self.assertIn("in progress (t-b, b,", self.row("B001"))
                self.assertIn("on another computer", self.start("B001", "a", "src/b.py", use="bad"))

    def test_a_rebuilt_live_backlog_does_not_bring_a_released_claim_back(self):
        self.add("One")
        self.start("B001", "a", "src/a.py")
        self.good("live", root=self.other)
        self.good("stop", "B001", "--left", "x", session="a")
        self.damage()
        self.good("live", "--repair")
        self.same()
        self.assertEqual(self.claims(self.other), {})

    def test_a_damaged_local_claim_stays_on_its_own_computer(self):
        self.add("One")
        self.start("B001", "a", "src/a.py")
        path = self.state("claims.json")
        for key, value in (("files", None), ("since", "never")):
            memory = json.loads(path.read_text(encoding="utf-8"))
            memory["claims"]["B001"][key] = value
            path.write_text(json.dumps(memory), encoding="utf-8")
            self.run_tool("live")
            self.good("live", root=self.other)
        self.assertIn("claims.json", self.bad("live"))

    def test_a_known_claim_holds_when_the_backlog_file_cannot_be_used(self):
        self.add("One")
        self.start("B001", "b", "src/a.py", root=self.other)
        self.good("live")
        (self.root / OPEN).unlink()
        self.state("share/contact.json").unlink()
        self.assertIn("claimed by b", self.edit("src/a.py"))
        self.git("checkout", "--", OPEN)
        self.state("share/contact.json").unlink(missing_ok=True)
        self.add("Two", root=self.other)
        real = common.os.replace

        def replace(old, new):
            if str(new).endswith("BACKLOG.md"):
                raise PermissionError(13, "locked")
            real(old, new)

        with mock.patch.object(common, "WAITS", (0.01,)), mock.patch.object(common.os, "replace", side_effect=replace):
            self.assertIn("claimed by b", self.edit("src/a.py"))

    def test_an_edit_in_a_worktree_is_held_too(self):
        self.add("One")
        self.save()
        self.start("B001", "b", "src/a.py", root=self.other)
        self.good("live")
        for tree, relative in ((self.base / "tree", "false"), (self.root / ".claude/worktrees/tree", "false"), (self.base / "near", "true")):
            self.git("-c", f"worktree.useRelativePaths={relative}", "worktree", "add", "-q", "--detach", tree)
            for path, held in (("src/a.py", True), ("src/b.py", False)):
                self.assertEqual(bool(self.hook("PreToolUse", tool_name="Edit", tool_input={"file_path": str(tree / path)})), held, tree / path)

    def test_an_old_row_that_comes_back_leaves_the_item_closed(self):
        self.add("One")
        self.save()
        self.good("approve", "B001")
        old = self.text(OPEN), self.text(DONE)
        self.done("B001", "a", more=["--reason", "r"])
        self.put(OPEN, old[0])
        self.put(DONE, old[1])
        self.assertIn("B001 stays closed", self.good("live"))
        self.same()
        self.assertEqual((self.rows(), len(self.rows(name=DONE))), ([], 1))

    def test_other_data_in_the_small_state_files_is_ignored(self):
        self.add("One")
        for name, data in (("notes.json", [1, {"text": 3}]), ("contact.json", {"tried": "x"})):
            self.state(f"share/{name}").write_text(json.dumps(data), encoding="utf-8")
            self.hook("UserPromptSubmit")
            self.good("live")

    def test_two_items_that_share_a_number_after_a_pull_are_both_kept(self):
        self.add("Lamp flickers near the stairs")
        self.same()
        row = self.row("B001", self.other)
        self.put(OPEN, self.text(OPEN, self.other).replace(row, row + "\n" + row.replace("Lamp flickers near the stairs", "Door sticks after a save")), self.other)
        self.same()
        self.assertEqual(sorted(backlog.cells(r)[4] for r in self.rows()), ["Door sticks after a save", "Lamp flickers near the stairs"])

    def test_a_branch_with_another_item_under_a_known_number_loses_nothing(self):
        self.good("live", root=self.other)
        self.offline()
        self.git("switch", "-qc", "agent", root=self.other)
        self.add("Invoice total is wrong", root=self.other)
        self.save(self.other)
        self.offline(False)
        self.add("Login page needs a captcha")
        self.save()
        self.git("push", "-q", "origin", "agent", root=self.other)
        self.git("fetch", "-q")
        self.git("switch", "-q", "agent")
        self.assertIn("is now B002", self.good("live"))
        self.assertEqual([backlog.cells(r)[4] for r in self.rows()], ["Login page needs a captcha", "Invoice total is wrong"])
        self.same()

    def foreign(self, summary, done=False, by="u", at=None):
        minute = at or datetime(2026, 1, 2, 9)
        with mock.patch.object(backlog, "datetime", mock.Mock(wraps=datetime, now=lambda: minute)):
            self.git("switch", "-qc", "agent", root=self.other)
            self.offline()
            self.add(summary, by=by, root=self.other)
            self.save(self.other)
            if done:
                self.done("B001", "b", f"{summary} ready", root=self.other, more=["--reason", "r"])
                self.save(self.other)
            self.offline(False)
            self.git("push", "-q", "origin", "agent", root=self.other)
        self.git("fetch", "-q")
        shutil.rmtree(self.other / "Brain/.state")

    def everything(self):
        self.good("live")
        return sorted(backlog.cells(r)[4] for name in (OPEN, DONE) for r in self.rows(name=name))

    def test_an_open_item_of_another_branch_and_a_closed_one_with_its_number_both_stay(self):
        for way in ("switch", "merge"):
            with self.subTest(way):
                self.doCleanups()
                self.setUp()
                self.add("Login page needs a captcha")
                self.save()
                self.done("B001", "a", "captcha ready", more=["--reason", "r"])
                self.save()
                self.foreign("Invoice total is wrong")
                self.git(way, "-q", *(["--no-edit", "origin/agent"] if way == "merge" else ["agent"]))
                for _ in range(2):
                    self.assertEqual(self.everything(), ["Invoice total is wrong", "captcha ready"])
                self.assertIn("captcha ready", self.row("B001", name=DONE))
                self.git("add", "-A")
                call(["git", "commit", "-qm", "x"], self.root)
                self.git("switch", "-q", "agent" if way == "merge" else "main")
                self.assertEqual(self.everything(), ["Invoice total is wrong", "captcha ready"])

    def test_a_closed_item_of_another_branch_closes_no_open_one_with_its_number(self):
        for way in ("switch", "merge"):
            with self.subTest(way):
                self.doCleanups()
                self.setUp()
                self.add("Login page needs a captcha")
                self.save()
                self.foreign("Invoice total is wrong", done=True)
                self.git(way, "-q", *(["--no-edit", "origin/agent"] if way == "merge" else ["agent"]))
                for _ in range(2):
                    self.assertEqual(self.everything(), ["Invoice total is wrong ready", "Login page needs a captcha"])
                self.assertIn("captcha", self.row("B001"))
                self.git("add", "-A")
                call(["git", "commit", "-qm", "x"], self.root)
                self.git("switch", "-q", "agent" if way == "merge" else "main")
                self.assertEqual(self.everything(), ["Invoice total is wrong ready", "Login page needs a captcha"])

    def test_a_row_closed_on_another_branch_still_closes_its_own_item(self):
        self.add("Login page needs a captcha")
        self.save()
        self.git("switch", "-qc", "agent")
        self.offline()
        self.done("B001", "a", "captcha ready", more=["--reason", "r"])
        self.save()
        self.offline(False)
        self.git("push", "-q", "origin", "agent")
        self.good("live", root=self.other)
        self.git("fetch", "-q", root=self.other)
        self.git("checkout", "-q", "--", ".", root=self.other)
        self.git("switch", "-q", "agent", root=self.other)
        self.good("live", root=self.other)
        self.assertEqual(self.rows(self.other), [])
        self.assertEqual(len(self.rows(self.other, DONE)), 1)

    def test_items_of_one_minute_and_one_name_on_another_branch_both_stay(self):
        for mine, theirs in (("Login page needs a captcha", "Invoice total is wrong with discount"), ("Repair door sound in level 1", "Repair door sound in level 2")):
            with self.subTest(theirs):
                self.doCleanups()
                self.setUp()
                minute = datetime(2026, 1, 2, 9)
                with mock.patch.object(backlog, "datetime", mock.Mock(wraps=datetime, now=lambda: minute)):
                    self.add(mine, by="owner")
                    self.save()
                self.foreign(theirs, by="owner", at=minute)
                self.git("switch", "-q", "agent")
                self.assertEqual(self.everything(), sorted([mine, theirs]))
                self.git("commit", "-qam", "x")
                self.git("switch", "-q", "main")
                self.assertEqual(self.everything(), sorted([mine, theirs]))

    def test_work_started_offline_on_another_branch_opens_no_closed_item(self):
        self.add("Login page needs a captcha")
        self.save()
        self.good("live", root=self.other)
        self.git("branch", "older", "HEAD~1")
        self.offline()
        self.start("B001", "a", "src/a.py", more=["--offline"])
        self.save()
        self.offline(False)
        self.done("B001", "b", "captcha ready", root=self.other, more=["--reason", "r"])
        self.git("switch", "-q", "older")
        self.good("live")
        self.git("checkout", "-q", "--", ".")
        self.git("switch", "-q", "main")
        self.assertIn("B001 stays closed", self.good("live"))
        self.same()
        self.assertEqual(self.everything(), ["captcha ready"])

    def test_the_first_contact_from_a_branch_without_the_item_keeps_it(self):
        self.git("branch", "older")
        self.offline()
        self.add("Invoice total is wrong")
        self.start("B001", "a", "src/a.py", more=["--offline"])
        self.save()
        self.git("switch", "-q", "older")
        self.offline(False)
        self.add("Fonts are too small")
        self.save()
        self.good("live", root=self.other)
        self.assertEqual(self.claims(self.other), {})
        self.git("switch", "-q", "main")
        self.assertEqual(self.everything(), ["Fonts are too small", "Invoice total is wrong"])
        self.same()

    def test_a_change_by_hand_on_an_old_branch_opens_no_closed_item(self):
        self.add("Login page needs a captcha")
        self.save()
        self.good("live")
        self.git("branch", "older")
        self.done("B001", "a", "captcha ready", more=["--reason", "r"])
        self.save()
        self.git("switch", "-q", "older")
        self.cell("B001", backlog.PRIORITY, "high")
        self.assertIn("B001 stays closed", self.good("live"))
        self.assertEqual(self.everything(), ["captcha ready"])

    def test_a_closed_item_can_be_opened_again_by_hand(self):
        self.add("Login page needs a captcha")
        self.save()
        self.good("live")
        row = self.row("B001")
        self.done("B001", "a", "captcha ready", more=["--reason", "r"])
        self.put(DONE, self.text(DONE).replace(self.row("B001", name=DONE) + "\n", ""))
        self.put(OPEN, self.text(OPEN).rstrip("\n") + "\n" + row.replace("| open |", "| approved |") + "\n")
        self.assertIn("B001 is open again", self.good("live"))
        self.assertEqual(self.everything(), ["Login page needs a captcha"])

    def test_an_unshared_item_on_another_branch_costs_nobody_a_claim(self):
        self.git("branch", "older")
        self.good("live")
        self.offline()
        self.add("Invoice total is wrong")
        self.save()
        self.offline(False)
        self.add("Login page needs a captcha", root=self.other)
        self.start("B001", "b", "src/b.py", root=self.other)
        self.git("switch", "-q", "older")
        for _ in range(3):
            self.good("live")
            self.assertEqual([c["agent"] for c in self.claims().values()], ["b"])
        self.good("live", root=self.other)
        self.assertEqual([c["agent"] for c in self.claims(self.other).values()], ["b"])

    def test_a_summary_changed_by_hand_stays_one_item(self):
        self.add("Login page needs a captcha")
        self.save()
        self.good("live")
        self.cell("B001", backlog.SUMMARY, "Customers cannot order twice")
        self.save()
        self.good("live")
        self.assertEqual([backlog.cells(r)[4] for r in self.rows()], ["Customers cannot order twice"])
        self.same()

    def test_live_on_another_branch_remembers_what_was_made_offline(self):
        for ended in (False, True):
            with self.subTest(ended=ended):
                self.doCleanups()
                self.setUp()
                self.git("branch", "older")
                self.good("live")
                self.good("live", root=self.other)
                self.offline()
                self.add("Invoice total is wrong")
                if ended:
                    self.done("B001", "a", "invoice ready", more=["--reason", "r"])
                self.save()
                self.offline(False)
                self.add("Login page needs a captcha", root=self.other)
                if not ended:
                    self.done("B001", "b", "captcha ready", root=self.other, more=["--reason", "r"])
                self.git("switch", "-q", "older")
                self.good("live")
                self.git("checkout", "-q", "--", ".")
                self.good("live")
                self.git("checkout", "-q", "--", ".")
                self.git("switch", "-q", "main")
                self.good("live")
                self.same()
                self.assertEqual(self.everything(), sorted(["invoice ready", "Login page needs a captcha"] if ended else ["Invoice total is wrong", "captcha ready"]))

    def test_two_items_that_look_alike_and_share_a_number_are_both_kept(self):
        for shared in (False, True):
            with self.subTest(shared), mock.patch.object(backlog, "datetime", mock.Mock(wraps=datetime, now=lambda: datetime(2026, 1, 2, 9))):
                self.doCleanups()
                self.setUp()
                self.good("live", root=self.other)
                self.offline()
                self.add("Repair door sound in level 2", by="owner", root=self.other)
                self.save(self.other)
                if shared:
                    self.offline(False)
                self.add("Repair door sound in level 1", by="owner")
                self.save()
                if not shared:
                    self.offline(False)
                self.git("push", "-q", "origin", "HEAD:agent", root=self.other)
                self.git("fetch", "-q")
                self.git("merge", "-q", "--no-edit", "origin/agent")
                self.good("live")
                self.same()
                self.assertEqual(sorted(backlog.cells(r)[4] for r in self.rows()), ["Repair door sound in level 1", "Repair door sound in level 2"])

    def test_an_old_number_closed_offline_closes_the_item_that_was_meant(self):
        self.add("Lamp flickers")
        self.add("Door sticks")
        self.same()
        self.done("B001", "a", "lamp repaired", more=["--reason", "r"])
        self.same()
        self.offline()
        row = self.row("B002", self.other)
        self.put(OPEN, self.text(OPEN, self.other).replace(row, row + "\n" + row.replace("B002", "B001")), self.other)
        self.done("B001", "a", "door repaired", root=self.other, more=["--reason", "r"])
        self.offline(False)
        self.good("live", root=self.other)
        self.same()
        self.assertIn("lamp repaired", self.row("B001", name=DONE))
        self.assertIn("door repaired", self.row("B002", name=DONE))
        self.assertEqual(self.rows(), [])

    def test_a_new_item_survives_a_closed_one_with_its_number_from_a_pull(self):
        self.offline()
        self.add("Door sticks", root=self.other)
        self.done("B001", "b", "door ready", root=self.other, more=["--reason", "r"])
        self.git("commit", "-qam", "x", root=self.other)
        self.add("Lamp flickers")
        self.start("B001", "a", "src/a.py", more=["--offline"])
        self.offline(False)
        self.git("push", "-q", "origin", "HEAD:main", root=self.other)
        self.save()
        self.git("pull", "-q", "--no-rebase", "--no-edit", "origin", "main")
        self.good("live")
        self.same()
        self.assertIn("door ready", self.row("B001", name=DONE))
        self.assertIn("Lamp flickers", self.row("B002"))
        self.assertIn("B002", self.claims(self.other))

    def test_two_items_closed_with_one_number_that_meet_in_a_pull_are_both_kept(self):
        self.offline()
        for root, name in ((self.root, "Lamp"), (self.other, "Door")):
            self.add(name, root=root)
            self.done("B001", "a", f"{name} ready", root=root, more=["--reason", "r"])
            self.git("commit", "-qam", "x", root=root)
        self.offline(False)
        self.git("push", "-q", "origin", "HEAD:main")
        self.git("pull", "-q", "--no-rebase", "--no-edit", "origin", "main", root=self.other)
        self.good("live", root=self.other)
        self.good("check", root=self.other)
        self.same()
        self.assertEqual(sorted(backlog.cells(r)[4] for r in self.rows(name=DONE)), ["Door ready", "Lamp ready"])

    def meet_in_a_pull(self, here, there):
        self.offline()
        for root, items in ((self.root, there), (self.other, here)):
            for summary, after in items:
                self.add(summary, *(["--after", after] if after else []), root=root)
        for root in (self.root, self.other):
            self.git("commit", "-qam", "x", root=root)
        self.offline(False)
        self.git("push", "-q", "origin", "HEAD:main")
        self.git("pull", "-q", "--no-rebase", "--no-edit", "origin", "main", root=self.other)

    def waits(self, root=None):
        found = {backlog.cells(r)[0]: backlog.cells(r)[backlog.SUMMARY] for r in self.rows(root)}
        return {backlog.bare(s): [backlog.bare(found[i]) for i in backlog.awaited(s)] for s in found.values()}

    def test_items_that_meet_in_a_pull_wait_for_the_item_that_was_meant(self):
        lamp, save = "Lamp flickers near the stairs", "Save file is lost after a crash"
        cases = (([(save, ""), ("Crash report misses the time", "B001")], [(lamp, ""), ("Stairs need a sound", "B001")]),
                 ([(save, "")], [(lamp, ""), ("Stairs need a sound", "B001")]),
                 ([(save, ""), ("Crash report misses the time", "B001")], [(lamp, "")]))
        for here, there in cases:
            for first in ("there", "here"):
                with self.subTest(len(here) * 10 + len(there), first=first):
                    self.doCleanups()
                    self.setUp()
                    self.meet_in_a_pull(here, there)
                    self.good("live", root=self.root if first == "there" else self.other)
                    self.same()
                    wanted = {s: [items[0][0]] if after else [] for items in (here, there) for s, after in items}
                    self.assertEqual(self.waits(), wanted)
                    self.assertEqual(self.waits(self.other), wanted)

    def test_a_pulled_item_keeps_waiting_for_the_shared_item_that_was_meant(self):
        xray, hum, save = "Xray machine hums", "Stairs need a sound", "Save file is lost after a crash"
        self.offline()
        self.add(save, root=self.other)
        self.offline(False)
        self.add(xray)
        self.offline()
        self.add(hum, "--after", "B001")
        for root in (self.root, self.other):
            self.git("commit", "-qam", "x", root=root)
        self.offline(False)
        self.git("push", "-q", "origin", "HEAD:main")
        self.git("pull", "-q", "--no-rebase", "--no-edit", "origin", "main", root=self.other)
        self.good("live", root=self.other)
        self.same()
        self.assertEqual(self.waits(), {xray: [], hum: [xray], save: []})

    def test_an_order_that_cannot_be_known_is_reported(self):
        self.add("Zebra crossing is missing")
        self.same()
        self.offline()
        self.add("Lamp flickers near the stairs")
        self.add("Save file is lost after a crash", root=self.other)
        self.good("assign", "B001", "--after", "B002", root=self.other)
        for root in (self.root, self.other):
            self.git("commit", "-qam", "x", root=root)
        self.offline(False)
        self.git("push", "-q", "origin", "HEAD:main")
        self.git("pull", "-q", "--no-rebase", "--no-edit", "origin", "main", root=self.other)
        self.assertIn("check its order", self.good("live", root=self.other))
        self.same()

    def test_an_old_number_is_refused_once_after_a_pull_gave_it_to_another_item(self):
        self.meet_in_a_pull([("Save file is lost after a crash", "")], [("Lamp flickers near the stairs", "")])
        self.state("share/contact.json", self.other).unlink()
        self.edit("src/b.py", root=self.other)
        said = self.start("B001", "a", root=self.other, use="bad")
        self.assertIn("B002 (Lamp flickers near the stairs)", said)
        self.assertIn("B001 is now: Save file is lost after a crash", said)
        self.start("B001", "a", root=self.other)

    def test_another_item_closed_in_the_same_minute_is_no_correction(self):
        self.add("One")
        self.done("B001", "a", "lamp ready", more=["--reason", "r"])
        self.same()
        row = self.row("B001", self.other, DONE)
        self.put(DONE, self.text(DONE, self.other).replace(row, row + "\n" + row.replace("lamp ready", "door ready")), self.other)
        self.good("live", root=self.other)
        self.same()
        self.assertEqual(sorted(backlog.cells(r)[4] for r in self.rows(name=DONE)), ["door ready", "lamp ready"])

    def test_items_closed_offline_with_one_text_are_all_closed(self):
        for shared, second in ((True, self.root), (True, self.other), (False, self.root), (False, self.other)):
            with self.subTest(shared=shared, second=second.name), mock.patch.object(backlog, "datetime", mock.Mock(wraps=datetime, now=lambda: datetime(2026, 1, 2, 9))):
                self.doCleanups()
                self.setUp()
                second = self.root if second.name == self.root.name else self.other
                if shared:
                    self.add("One")
                    self.add("Two")
                    self.same()
                self.offline()
                if not shared:
                    self.add("One")
                    self.add("Two", root=second)
                numbers = ("B001", "B002") if shared or second == self.root else ("B001", "B001")
                for ident, root in zip(numbers, (self.root, second)):
                    self.done(ident, "a", "no longer needed", root=root, more=["--result", "dropped", "--reason", "owner"])
                self.offline(False)
                self.same()
                self.assertEqual((self.rows(), len(self.rows(name=DONE))), ([], 2))

    def test_one_item_closed_on_two_computers_stays_one_after_a_pull(self):
        self.add("One")
        self.same()
        for root in (self.root, self.other):
            self.save(root)
        self.offline()
        self.done("B001", "b", "closed there", root=self.other, more=["--reason", "r"])
        self.save(self.other)
        self.done("B001", "a", "closed here", more=["--reason", "r"])
        self.offline(False)
        self.good("live", root=self.other)
        self.git("push", "-q", "origin", "HEAD:main", root=self.other)
        self.save()
        self.git("pull", "-q", "--no-rebase", "--no-edit", "origin", "main")
        self.assertEqual(len(self.rows(name=DONE)), 2)
        self.good("live")
        self.same()
        self.assertEqual([backlog.cells(r)[4] for r in self.rows(name=DONE)], ["closed there"])

    def test_another_closing_text_of_the_same_minute_replaces_nothing(self):
        self.add("One")
        self.done("B001", "a", "lamp ready", more=["--reason", "r"])
        self.same()
        self.put(DONE, self.text(DONE, self.other).replace("lamp ready", "door sticks no more"), self.other)
        self.good("live", root=self.other)
        self.good("live")
        self.assertIn("lamp ready", self.row("B001", name=DONE))

    def test_a_computer_that_is_behind_keeps_the_newer_rows_after_a_rebuild(self):
        self.add("One")
        self.good("live", root=self.other)
        self.good("approve", "B001")
        self.cell("B001", backlog.PRIORITY, "high")
        self.good("live")
        for first, second in ((self.root, self.other), (self.other, self.root)):
            with self.subTest(first.name):
                self.git("update-ref", "-d", "refs/brain/live", root=self.remote)
                self.good("live", root=first)
                self.good("live", root=second)
                self.same()
                self.assertIn("| high | approved", self.row("B001"))
                self.assertIn("| high | approved", self.row("B001", self.other))

    def test_a_corrected_closing_line_reaches_the_others(self):
        self.add("One")
        self.done("B001", "a", "lamp repaird", more=["--reason", "r"])
        self.same()
        self.put(DONE, self.text(DONE).replace("repaird", "repaired"))
        self.good("live")
        closed = backlog.cells(self.row("B001", name=DONE))[3]
        self.put(DONE, self.text(DONE).replace(closed, "2025-01-01 10:00"))
        self.good("live")
        self.same()
        self.assertIn("| 2025-01-01 10:00 | lamp repaired", self.row("B001", self.other, DONE))


if __name__ == "__main__":
    unittest.main()
