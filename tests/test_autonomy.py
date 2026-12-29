import json

from tests.base import Project

NAMES = ("money", "publish", "delete", "dependencies", "rules")


class Autonomy(Project):
    def run_it(self, *args):
        return self.good("run", "--session", "s1", *args)

    def refused(self, *args):
        return self.bad("run", "--session", "s1", *args)

    def settings(self, **values):
        facts = json.loads(self.text("Brain/project.json"))
        self.put("Brain/project.json", json.dumps({**facts, **values}))

    def test_a_start_asks_for_every_permission_that_nobody_answered(self):
        said = self.refused("start", "--task", "one")
        for name in NAMES:
            self.assertIn(name, said)
        self.assertIn("Ask the owner", said)
        self.assertIsNone(self.hook("Stop"))
        said = self.refused("start", "--task", "one", "--allow", "publish", "--wait", "delete", "rules")
        self.assertIn("money", said)
        self.assertNotIn("publish:", said)
        self.run_it("start", "--task", "one", "--allow", "publish", "--wait", "rest")

    def test_the_settings_answer_and_the_owner_s_words_win(self):
        self.settings(autonomous={"money": "wait", "publish": "allow: only the test site", "delete": "wait", "dependencies": "allow", "rules": "ask"})
        said = self.refused("start", "--task", "one")
        self.assertIn("rules:", said)
        self.assertNotIn("money:", said)
        said = self.run_it("start", "--task", "one", "--wait", "rules", "dependencies", "--allow", "delete: only old builds")
        self.assertIn("Allowed: publish (only the test site), delete (only old builds)", said)
        self.assertIn("Wait for the owner: money, dependencies, rules", said)

    def test_money_needs_an_amount(self):
        self.assertIn("amount", self.refused("start", "--task", "one", "--allow", "money", "--wait", "rest"))
        self.settings(autonomous={"money": "allow"})
        self.assertIn("money", self.refused("start", "--task", "one", "--wait", "publish", "delete", "dependencies", "rules"))
        self.assertIn("amount", self.bad("doctor"))
        self.assertIn("at most 20 euro", self.run_it("start", "--task", "one", "--allow", "money: at most 20 euro", "--wait", "rest"))

    def test_an_unknown_name_or_a_double_answer_starts_nothing(self):
        self.assertIn("no such permission", self.refused("start", "--task", "one", "--allow", "everything", "--wait", "rest"))
        self.assertIn("both", self.refused("start", "--task", "one", "--allow", "rules", "--wait", "rules", "rest"))
        for wrong in ({"publish": "yes"}, {"publishing": "allow"}, ["publish"]):
            self.settings(autonomous=wrong)
            self.assertIn("autonomous", self.bad("doctor"))
            self.assertIn("publish:", self.refused("start", "--task", "one"))

    def test_a_run_with_only_tasks_ends_with_the_last_one(self):
        self.run_it("start", "--task", "one", "--wait", "rest")
        self.assertIn("CONTINUE", self.run_it("check"))
        self.assertIn("FINISH", self.run_it("done", "1", "--note", "ok"))

    def test_keep_going_goes_on_after_the_last_task_until_the_owner_stops_it(self):
        self.run_it("start", "--task", "one", "--keep-going", "--wait", "rest")
        said = self.run_it("done", "1", "--note", "ok")
        self.assertIn("CONTINUE", said)
        self.assertIn("next", said)
        self.assertIn("Find the next work", self.hook("Stop")["reason"])
        self.assertIn("goes on", self.refused("finish"))
        self.run_it("add", "two")
        self.run_it("finish", "--owner-stopped")
        self.assertIsNone(self.hook("Stop"))
        report = next((self.root / "Brain/work").glob("*/REPORT.md")).read_text(encoding="utf-8")
        self.assertIn("the owner stopped it", report)
        self.assertIn("Wait for the owner: money", report)

    def test_keep_going_needs_no_task_and_ends_at_its_time(self):
        self.assertIn("--task", self.refused("start", "--wait", "rest"))
        self.run_it("start", "--keep-going", "--for", "1h", "--wait", "rest")
        path = next((self.root / "Brain/.state/runs").glob("*.json"))
        run = json.loads(path.read_text(encoding="utf-8"))
        path.write_text(json.dumps({**run, "until": "2020-01-01T00:00"}), encoding="utf-8")
        self.assertIn("has passed", self.hook("Stop")["reason"])
        self.run_it("finish")

    def test_a_run_that_is_stuck_may_stop(self):
        self.run_it("start", "--keep-going", "--wait", "rest")
        self.assertEqual([bool(self.hook("Stop")) for _ in range(5)], [True, True, True, False, False])

    def test_the_owner_can_change_a_permission_during_the_run(self):
        self.run_it("start", "--task", "one", "--wait", "rest")
        self.assertIn("Allowed: publish", self.run_it("permit", "--allow", "publish"))
        self.assertIn("Wait for the owner: money, publish", self.run_it("permit", "--wait", "publish"))
        self.assertIn("amount", self.refused("permit", "--allow", "money"))

    def test_a_run_of_an_older_version_goes_on(self):
        self.run_it("start", "--task", "one", "--wait", "rest")
        path = next((self.root / "Brain/.state/runs").glob("*.json"))
        run = json.loads(path.read_text(encoding="utf-8"))
        path.write_text(json.dumps({k: v for k, v in run.items() if k not in ("keep_going", "may")}), encoding="utf-8")
        self.assertIn("Wait for the owner: money", self.run_it("check"))
        self.assertIn("one", self.hook("Stop")["reason"])

    def test_a_refusal_or_an_empty_limit_is_no_permission(self):
        for words in ("publish: wait", "delete: no", "dependencies:", "rules: ask me first", "publish: Never", "money: 0 euro", "money: at most 00",
                      "money: at most 20", "money: ask me after 2 euro"):
            self.refused("start", "--task", "one", "--allow", words, "--wait", "rest")
        self.settings(autonomous={"publish": "allow: no"})
        self.assertIn("publish", self.bad("doctor"))
        self.assertIn("publish:", self.refused("start", "--task", "one"))
        self.assertIn("(at most 200 USD)", self.run_it("start", "--task", "one", "--allow", "money: at most 200 USD", "--wait", "rest"))

    def test_the_owner_can_take_back_all_permissions_at_once(self):
        self.run_it("start", "--task", "one", "--allow", "publish", "delete", "--wait", "rest")
        self.refused("permit")
        self.assertIn("Allowed: publish. ", self.run_it("permit", "--allow", "publish", "--wait", "rest"))
        self.assertIn("nothing extra", self.run_it("permit", "--wait", "rest"))

    def test_a_message_of_the_owner_wakes_a_run_that_rests(self):
        self.run_it("start", "--keep-going", "--wait", "rest", "--task", "one")
        self.assertIn("open task", self.refused("rest", "--note", "nothing useful"))
        self.run_it("done", "1", "--note", "ok")
        self.run_it("rest", "--note", "nothing useful")
        self.assertIsNone(self.hook("Stop"))
        self.hook("UserPromptSubmit")
        self.assertEqual([bool(self.hook("Stop")) for _ in range(4)], [True, True, True, False])
        self.hook("UserPromptSubmit")
        self.assertTrue(self.hook("Stop"))

    def test_only_a_run_that_keeps_going_can_rest(self):
        self.run_it("start", "--task", "one", "--wait", "rest")
        self.run_it("done", "1", "--note", "ok")
        self.assertIn("finish", self.refused("rest", "--note", "x"))

    def test_the_owner_can_change_the_end(self):
        self.run_it("start", "--task", "one", "--wait", "rest")
        self.refused("change")
        self.assertIn("keeps going", self.run_it("change", "--keep-going"))
        self.assertIn("min left", self.run_it("change", "--for", "2h"))
        self.assertIn("keeps going", self.run_it("check"))
        self.assertIn("no end time", self.run_it("change", "--no-end"))
        self.assertNotIn("keeps going", self.run_it("change", "--only-tasks"))
        self.run_it("done", "1", "--note", "ok")
        self.assertIn("no open task", self.hook("Stop")["reason"])
        self.assertIn("CONTINUE", self.run_it("change", "--keep-going"))
        self.assertIn("Find the next work", self.hook("Stop")["reason"])
