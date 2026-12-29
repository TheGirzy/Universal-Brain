import json
import shutil
import sys

from tests.base import Project, call

OWN = "Brain/skills/our-style/SKILL.md"
CORE = "Brain/skills/test-design/SKILL.md"


class Core(Project):
    def setUp(self):
        super().setUp()
        self.git("add", "-A")
        self.git("commit", "-qnm", "brain")

    def settings(self, **values):
        self.put("Brain/project.json", json.dumps({**json.loads(self.text("Brain/project.json")), **values}, indent=2))

    def commit(self):
        self.git("add", "-A")
        return call(["git", "commit", "-qm", "x"], self.root)

    def test_an_edit_of_the_core_is_refused_and_names_the_own_place(self):
        for path, place in ((CORE, "Brain/skills/test-design/THIS-PROJECT.md"), ("Brain/skills/test-design/trigger.txt", "Brain/skills/test-design/trigger.own.txt"),
                            ("Brain/roles/reviewer.md", "Brain/roles/this-project/reviewer.md"), ("Brain/RULES.md", "Brain/PROJECT.md"), ("Brain/tools/recall.py", "Brain/own/"),
                            ("Brain/tools/new_tool.py", "Brain/own/"), ("Brain/.installed.json", "only the installer"), ("brain/rules.md", "Brain/PROJECT.md")):
            with self.subTest(path):
                self.assertIn(place, self.edit(path) or "")
        said = self.hook("PreToolUse", client="codex", tool_name="apply_patch", tool_input={"command": "*** Update File: Brain/RULES.md\n"})
        self.assertIn("Brain/PROJECT.md", said["hookSpecificOutput"]["permissionDecisionReason"])

    def test_everything_of_the_project_stays_open(self):
        for path in ("Brain/PROJECT.md", "Brain/project.json", "Brain/LESSONS.md", "Brain/decisions/DECISIONS.md", "Brain/WORKAROUNDS.md", OWN, "Brain/skills/test-design/THIS-PROJECT.md",
                     "Brain/skills/test-design/trigger.own.txt", "Brain/roles/painter.md", "Brain/roles/this-project/reviewer.md", "Brain/own/check.py", "Brain/work/x/STATE.md", "src/a.py"):
            with self.subTest(path):
                self.assertIsNone(self.edit(path))

    def test_without_updates_the_core_is_open(self):
        self.settings(auto_update=False)
        self.assertIsNone(self.edit("Brain/RULES.md"))
        self.put("Brain/RULES.md", self.text("Brain/RULES.md") + "\nOurs.\n")
        code, out = self.commit()
        self.assertEqual(code, 0, out)

    def test_ask_first_still_protects_the_core(self):
        self.settings(auto_update="ask")
        self.assertIn("Brain/PROJECT.md", self.edit("Brain/RULES.md"))

    def test_a_commit_that_changes_the_core_is_stopped_for_every_agent(self):
        text = self.text(CORE)
        for change in (lambda: self.put(CORE, text + "\nOurs.\n"), (self.root / CORE).unlink, lambda: self.put("Brain/tools/ours.py", "a = 1\n")):
            change()
            code, out = self.commit()
            self.assertNotEqual(code, 0)
            self.assertIn("update", out)
            self.git("reset", "-q", "--hard")
        self.put("src/a.py", "a = 2\n")
        self.put(OWN, "---\nname: our-style\ndescription: How we draw.\n---\n# Style\n")
        self.put("Brain/skills/our-style/trigger.txt", "task;;draw\n")
        self.put("Brain/own/check.py", "a = 1\n")
        self.good("sync")
        self.put("tests/test_a.py", "import a\n")
        code, out = self.commit()
        self.assertEqual(code, 0, out)

    def test_an_older_change_of_the_core_stops_no_other_commit_and_can_go_back(self):
        text = self.text(CORE)
        self.put(CORE, text + "\nOurs.\n")
        self.git("commit", "-qnam", "earlier")
        self.put("Brain/PROJECT.md", "Our project.\n")
        code, out = self.commit()
        self.assertEqual(code, 0, out)
        self.put(CORE, text)
        code, out = self.commit()
        self.assertEqual(code, 0, out)

    def test_an_update_that_somebody_commits_by_hand_passes(self):
        facts = json.loads(self.text("Brain/.installed.json"))
        self.put(CORE, self.text(CORE) + "\nJoined.\n")
        facts["files"][CORE] = "0" * 16
        self.put("Brain/.installed.json", json.dumps(facts))
        code, out = self.commit()
        self.assertEqual(code, 0, out)

    def test_a_file_that_waits_for_joining_is_open(self):
        self.put("Brain/.update/RULES.md", "new\n")
        self.assertIsNone(self.edit("Brain/RULES.md"))
        self.assertIsNotNone(self.edit("Brain/README.md"))

    def test_a_merge_is_not_stopped(self):
        self.git("switch", "-qc", "other")
        self.put(CORE, self.text(CORE) + "\nTheirs.\n")
        self.git("commit", "-qnam", "x")
        self.git("switch", "-q", "main")
        self.put("src/a.py", "a = 3\n")
        self.git("commit", "-qnam", "y")
        self.git("merge", "-q", "--no-commit", "--no-ff", "other")
        code, out = call(["git", "commit", "-qm", "merge"], self.root)
        self.assertEqual(code, 0, out)

    def test_agents_are_sent_to_what_the_project_added_to_a_skill(self):
        self.put("Brain/skills/test-design/THIS-PROJECT.md", "# Here\n\nTests stand in `checks/`.\n")
        self.put("Brain/skills/test-design/trigger.own.txt", "task;;zebra\nfile;checks/;checks/.*\n")
        self.put("Brain/roles/this-project/reviewer.md", "# Here\n\nLook at the colours.\n")
        self.good("sync")
        extra = "Brain/skills/test-design/THIS-PROJECT.md"
        self.assertIn(extra, self.text(".claude/skills/test-design/SKILL.md"))
        self.assertIn("Brain/roles/this-project/reviewer.md", self.text(".claude/agents/reviewer.md"))
        self.assertNotIn("this-project", self.text("Brain/skills/INDEX.md"))
        self.assertIn(extra, self.good("skills", "zebra"))
        self.put("../log.jsonl", "")
        said = self.hook("PreToolUse", tool_name="Write", tool_input={"file_path": str(self.root / "checks/a.py"), "content": "a = 1\n"}, transcript_path=str(self.base / "log.jsonl"))
        self.assertIn(extra, said["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertIn(extra, self.good("start", self.add("Paint the zebra"), "--agent", "x", "--approved"))
        self.good("doctor")
        shutil.rmtree(self.root / "Brain/roles/this-project")
        self.good("sync")
        self.assertNotIn("this-project", self.text(".claude/agents/reviewer.md"))

    def test_own_prices_go_before_the_general_ones(self):
        look = [sys.executable, "-c", "import sys; sys.path.insert(0, 'Brain/tools'); import process_report as p; print(p.PRICES['new-model'], len(p.PRICES) > 3)"]
        self.put("Brain/own/prices.json", '{"new-model": {"input": 1}}')
        self.assertEqual(call(look, self.root), (0, "{'input': 1} True\n"))
        self.put("Brain/own/prices.json", "broken")
        self.assertIn("KeyError", call(look, self.root)[1])

    def test_older_changes_of_the_core_get_one_item(self):
        self.assertNotIn("core of the Brain", self.good("hello", "--agent", "a"))
        self.put(CORE, self.text(CORE) + "\nOurs.\n")
        self.assertIn(CORE, self.good("doctor"))
        for _ in range(2):
            self.good("hello", "--agent", "a")
        self.assertEqual(self.text("Brain/BACKLOG.md").count("out of the core of the Brain"), 1)

    def conflict(self):
        self.git("switch", "-qc", "other")
        self.put("Brain/RULES.md", "Theirs.\n")
        self.git("commit", "-qnam", "theirs")
        self.git("switch", "-q", "main")
        self.put("Brain/RULES.md", "Ours.\n")
        self.git("commit", "-qnam", "ours")

    def test_a_conflict_in_the_core_can_be_solved(self):
        self.conflict()
        for command in ("merge", "cherry-pick"):
            with self.subTest(command):
                self.assertNotEqual(call(["git", command, "other"], self.root)[0], 0)
                self.assertIsNone(self.edit("Brain/RULES.md"))
                self.assertIsNotNone(self.edit("Brain/README.md"))
                self.put("Brain/RULES.md", f"Both by {command}.\n")
                code, out = self.commit()
                self.assertEqual(code, 0, out)
                self.assertIsNotNone(self.edit("Brain/RULES.md"))
                self.git("reset", "-q", "--hard", "HEAD~1")

    def test_the_list_of_the_core_cannot_be_broken_or_lost(self):
        path = self.root / "Brain/.installed.json"
        for change in (path.unlink, lambda: path.write_text("{", encoding="utf-8")):
            change()
            self.assertIn("Brain/PROJECT.md", self.edit("Brain/RULES.md") or "")
            code, out = self.commit()
            self.assertNotEqual(code, 0)
            self.assertIn("Brain/.installed.json", out)
            self.assertNotIn("Traceback", self.brain("doctor")[1])
            self.git("reset", "-q", "--hard")

    def test_own_scripts_that_were_among_the_tools_stay_open_and_are_named(self):
        self.put("Brain/tools/ours.py", "a = 1\n")
        self.git("add", "-A")
        self.git("commit", "-qnm", "earlier")
        self.assertIsNone(self.edit("Brain/tools/ours.py"))
        self.assertIn("Brain/tools/ours.py", self.good("doctor"))

    def test_a_faulty_own_trigger_stops_no_other_check(self):
        self.put("Brain/skills/test-design/trigger.own.txt", "file;x;[\n")
        self.assertIsNotNone(self.edit("Brain/RULES.md"))
        self.put("../log.jsonl", "")
        said = self.hook("PreToolUse", tool_name="Bash", tool_input={"command": "git commit -m x"}, transcript_path=str(self.base / "log.jsonl"))
        self.assertIn("git-integration", said["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertIn("trigger.own.txt", self.bad("doctor"))

    def test_an_own_text_that_nobody_reads_is_named(self):
        self.put("Brain/roles/this-project/reviwer.md", "# Here\n")
        self.put("Brain/skills/tset-design/THIS-PROJECT.md", "# Here\n")
        out = self.good("doctor")
        self.assertIn("reviwer.md", out)
        self.assertIn("tset-design", out)
