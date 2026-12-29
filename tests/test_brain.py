import json
import re
import shutil
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from tests.base import HOME, Project, call, install


class Backlog(Project):
    def test_a_claimed_item_and_its_files_are_closed_to_others(self):
        one, two = self.add("One", "--approved"), self.add("Two", "--approved")
        self.good("start", one, "--agent", "claude-1", "--files", "src/**")
        self.assertIn("taken by claude-1", self.bad("start", one, "--agent", "codex-1"))
        for files in ("src/a.py", "src", "src/new/x.py", "**/*.py", str(self.root / "src" / "b.py")):
            self.assertIn("claimed by claude-1", self.bad("start", two, "--agent", "codex-1", "--files", files), files)
        self.good("start", two, "--agent", "codex-1", "--files", "docs/**")
        self.assertIn("claimed by claude-1", self.bad("files", two, "src/a.py", "--agent", "codex-1"))
        self.assertIn("held by claude-1", self.bad("done", one, "--agent", "codex-1", "--summary", "x"))
        self.good("done", one, "--agent", "claude-1", "--summary", "ready")
        self.good("files", two, "src/a.py", "--agent", "codex-1")

    def test_patterns_that_meet_in_a_real_file_clash_and_others_do_not(self):
        self.put("web/x.css", "")
        self.put("web/x.ts", "")
        one, two, three = (self.add(n, "--approved") for n in "abc")
        self.good("start", one, "--agent", "a", "--files", "web/*.css")
        self.good("start", two, "--agent", "b", "--files", "web/*.ts")
        self.assertIn("web/x.css", self.bad("start", three, "--agent", "c", "--files", "**/x.*"))

    def test_ten_agents_that_race_for_one_item_give_one_winner_and_ids_stay_unique(self):
        item = self.add("Race", "--approved")
        with ThreadPoolExecutor(10) as pool:
            codes = [c for c, _ in pool.map(lambda n: self.brain("start", item, "--agent", f"agent-{n}"), range(10))]
            made = [o for _, o in pool.map(lambda n: self.brain("add", "--type", "bug", "--priority", "low", "--summary", f"n{n}", "--where", "x", "--by", "t"), range(10))]
        self.assertEqual(codes.count(0), 1)
        self.assertEqual(len({re.search(r"B\d+", o)[0] for o in made}), 10)
        self.good("check")

    def test_only_approved_work_starts(self):
        item = self.add()
        self.assertIn("not approved", self.bad("start", item, "--agent", "a"))
        self.assertIn("1 more item(s) wait", self.good("next", "--agent", "a"))
        self.good("approve", item)
        self.assertIn(item, self.good("next", "--agent", "a"))
        self.good("start", item, "--agent", "a")

    def test_work_and_skills_can_be_assigned(self):
        item = self.add("Tests", "--approved")
        self.assertIn("no such skill", self.bad("assign", item, "--to", "codex", "--skills", "nonsense"))
        self.good("assign", item, "--to", "codex", "--skills", "test-design")
        self.assertNotIn(item, self.good("next", "--agent", "claude-1"))
        self.assertIn("assigned to codex", self.bad("start", item, "--agent", "claude-1"))
        self.assertIn(item, self.good("next", "--agent", "codex-2"))
        self.assertIn("Brain/skills/test-design/SKILL.md", self.good("start", item, "--agent", "codex-2"))

    def test_stop_gives_back_and_take_over_needs_the_owner(self):
        item = self.add("Odd | text", "--approved")
        self.good("start", item, "--agent", "a", "--files", "src")
        self.good("start", item, "--agent", "b", "--take-over")
        self.assertIn("b, task", self.good("active"))
        self.good("stop", item, "--agent", "b", "--left", "the rest")
        self.assertIn("left to do:** the rest", self.text("Brain/BACKLOG.md"))
        self.assertIn("approved (", self.text("Brain/BACKLOG.md").split("## Open items")[1])
        self.assertIn("Nobody", self.good("active"))

    def test_a_damaged_claims_file_is_reported_and_not_overwritten(self):
        item = self.add("x", "--approved")
        self.put("Brain/.state/claims.json", "{broken")
        self.assertIn("damaged", self.bad("start", item, "--agent", "a"))
        self.assertEqual(self.text("Brain/.state/claims.json"), "{broken")

    def test_worktrees_share_claims_ids_and_closed_items(self):
        item = self.add("Shared", "--approved")
        self.git("add", "-A")
        self.git("commit", "-qm", "brain")
        other = self.base / "tree"
        self.git("worktree", "add", "-q", str(other), "-b", "side")
        self.good("start", item, "--agent", "a", "--files", "src", root=other)
        self.assertIn("taken by a", self.bad("start", item, "--agent", "b"))
        self.assertIn("claimed by a", self.edit("src/a.py", "s9"))
        self.good("done", item, "--agent", "a", "--summary", "ready", root=other)
        self.assertIn("closed in another checkout", self.bad("start", item, "--agent", "b"))
        self.assertEqual(self.add("Next"), "B002")
        self.git("add", "-A")
        self.git("commit", "-qm", "main")
        self.git("add", "-A", root=other)
        self.git("commit", "-qm", "side", root=other)


class Hooks(Project):
    def test_an_edit_that_adds_a_comment_is_sent_back(self):
        data = {"tool_name": "Edit", "tool_input": {"file_path": str(self.root / "src/a.py"), "old_string": "a = 1", "new_string": "a = 1  # one"}}
        self.assertIn("solely of code", self.hook("PreToolUse", **data)["hookSpecificOutput"]["permissionDecisionReason"])

    def test_an_edit_in_a_claimed_file_is_refused_for_claude_and_codex(self):
        item = self.add("x", "--approved")
        self.good("start", item, "--agent", "gemini-1", "--files", "src/a.py")
        self.assertIn("gemini-1", self.edit("src/a.py"))
        patch = "*** Begin Patch\n*** Update File: src/a.py\n@@\n-a\n+b\n*** End Patch"
        out = self.hook("PreToolUse", "c1", "codex", tool_name="apply_patch", tool_input={"command": patch})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_the_holder_may_edit_and_others_are_sent_to_claim_once(self):
        item = self.add("x", "--approved")
        self.good("start", item, "--agent", "a", "--session", "s1", "--files", "src/a.py")
        self.assertIsNone(self.edit("src/a.py", "s1"))
        self.assertIn("Claim your own work", self.edit("src/b.py", "s2"))
        self.assertIsNone(self.edit("src/b.py", "s2"))

    def test_nothing_is_asked_when_nobody_else_works(self):
        self.assertIsNone(self.edit("src/a.py"))

    def test_the_start_tells_who_you_are_and_what_others_do(self):
        item = self.add("x", "--approved")
        self.good("start", item, "--agent", "gemini-1", "--files", "src")
        said = self.hook("SessionStart", "abcdef99", source="startup", model="claude-new-9")["hookSpecificOutput"]["additionalContext"]
        for part in ("claude-abcdef", "gemini-1", "First run"):
            self.assertIn(part, said)
        said = self.hook("SessionStart", "123456zz", "codex", source="startup", model="gpt-9")["hookSpecificOutput"]["additionalContext"]
        self.assertIn("--session 123456zz", said)
        self.assertIn("Fit check for Codex model gpt-9", self.text("Brain/BACKLOG.md"))
        self.assertIn("| Claude model | - | claude-new-9 |", self.text("Brain/CHANGELOG-ENV.md"))

    def test_a_changed_rule_reaches_a_running_session_once(self):
        self.hook("SessionStart", source="startup")
        self.assertIsNone(self.hook("UserPromptSubmit"))
        self.put("Brain/RULES.md", self.text("Brain/RULES.md") + "\nNew rule: be kind.\n")
        self.assertIn("be kind", self.hook("UserPromptSubmit")["hookSpecificOutput"]["additionalContext"])
        self.assertIsNone(self.hook("UserPromptSubmit"))

    def test_the_skill_is_asked_for_once(self):
        self.put("../log.jsonl", "")
        data = {"tool_name": "Bash", "tool_input": {"command": "git commit -m x"}, "transcript_path": str(self.base / "log.jsonl")}
        self.assertIn("git-integration", self.hook("PreToolUse", **data)["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertIsNone(self.hook("PreToolUse", **data))
        self.assertIsNone(self.hook("PreToolUse", tool_name="Bash", tool_input={"command": "ls"}))

    def test_an_autonomous_run_refuses_questions_and_an_early_stop(self):
        self.good("run", "--session", "s1", "start", "--task", "one", "--wait", "rest")
        self.assertEqual(self.hook("PreToolUse", tool_name="AskUserQuestion")["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(self.hook("Stop")["decision"], "block")
        self.assertIsNone(self.hook("Stop", "s2"))
        self.good("run", "--session", "s1", "done", "1", "--note", "ok")
        self.good("run", "--session", "s1", "finish")
        self.assertIsNone(self.hook("Stop"))
        self.assertEqual(len(list((self.root / "Brain/work").glob("*/REPORT.md"))), 1)

    def test_a_client_without_hooks_gets_the_same_from_hello(self):
        self.good("hello", "--agent", "gemini-1", "--client", "Gemini", "--model", "gemini-9")
        self.put("Brain/RULES.md", self.text("Brain/RULES.md") + "\nNew rule: be kind.\n")
        self.assertIn("be kind", self.good("hello", "--agent", "gemini-1"))
        self.assertIn("Gemini model", self.text("Brain/CHANGELOG-ENV.md"))


class Commit(Project):
    def test_scripts_consist_solely_of_code(self):
        line = ("When writing, updating, modifying or creating scripts and code. Produce exclusively the code required to implement the requested "
                "functionality. Every script must consist solely of code. Convey intent entirely through descriptive naming, logical structure, and "
                "clear control flow.")
        self.assertIn(line, self.text("Brain/RULES.md"))
        self.git("add", "-A")
        self.git("commit", "-qm", "brain")
        self.put("src/a.py", "a = 1  # one\n")
        self.git("add", "-A")
        code, out = call(["git", "commit", "-qm", "x"], self.root)
        self.assertNotEqual(code, 0)
        self.assertIn("added comment: # one", out)

    def test_the_first_commit_passes_and_a_lost_row_is_stopped(self):
        self.add()
        self.git("add", "-A")
        self.git("commit", "-qm", "brain")
        self.put("Brain/BACKLOG.md", re.sub(r"\| B001 .*\n", "", self.text("Brain/BACKLOG.md")))
        self.git("add", "-A")
        code, out = call(["git", "commit", "-qm", "x"], self.root)
        self.assertNotEqual(code, 0)
        self.assertIn("B001: left Brain/BACKLOG.md", out)

    def test_a_copy_of_code_is_stopped(self):
        body = "".join(f"def function_number_{n}(value, other):\n    return value * {n} + other\n" for n in range(9))
        self.put("src/one.py", body)
        self.git("add", "-A")
        self.git("commit", "-qm", "one")
        self.put("src/two.py", body)
        self.git("add", "-A")
        code, out = call(["git", "commit", "-qm", "two"], self.root)
        self.assertNotEqual(code, 0)
        self.assertIn("same code as src/one.py", out)

    def test_a_new_skill_gets_an_index_and_stubs(self):
        self.put("Brain/skills/our-style/SKILL.md", "---\nname: our-style\ndescription: How we draw.\n---\n# Style\n")
        self.assertIn("out of date", self.bad("doctor"))
        self.good("sync")
        self.good("doctor")
        for name in (".claude/skills/our-style/SKILL.md", ".agents/skills/our-style/SKILL.md"):
            self.assertIn("Brain/skills/our-style/SKILL.md", self.text(name))
        shutil.rmtree(self.root / "Brain/skills/our-style")
        self.good("sync")
        self.assertFalse((self.root / ".agents/skills/our-style").exists())


class Existing(Project):
    packs = "design"
    before = {"CLAUDE.md": "# Mine\n", ".claude/settings.json": '{"model": "x", "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "mine"}]}]}}',
              ".claude/skills/design-review/SKILL.md": "---\nname: design-review\ndescription: my own\n---\nmine\n"}

    def test_what_the_project_had_stays(self):
        self.assertIn("# Mine", self.text("CLAUDE.md"))
        found = json.loads(self.text(".claude/settings.json"))
        self.assertEqual(found["model"], "x")
        self.assertEqual(found["hooks"]["Stop"][0]["hooks"][0]["command"], "mine")
        self.assertIn("mine", self.text(".claude/skills/design-review/SKILL.md"))

    def test_an_update_twice_changes_nothing(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "brain")
        self.assertEqual(install("update", self.root)[0], 0)
        self.assertEqual(self.git("status", "--short"), "")


class Update(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.base, True)
        self.home, self.root = self.base / "home", self.base / "p"
        shutil.copytree(HOME, self.home, ignore=shutil.ignore_patterns(".git", "tests", "__pycache__", ".state"))
        self.root.mkdir()
        self.run_("init", "--packs", "")

    def run_(self, command, *args):
        code, out = call([sys.executable, self.home / "install.py", command, self.root, *args], self.base)
        self.assertEqual(code, 0, out)
        return out

    def test_own_changes_stay_and_double_changes_wait(self):
        ours, theirs = self.root / "Brain", self.home / "brain"
        for base, names in ((ours, ("RULES.md", "OPTIMIZATION.md")), (theirs, ("RULES.md", "README.md"))):
            for name in names:
                path = base / name
                path.write_text(path.read_text(encoding="utf-8") + f"\nFrom {base.name}.\n", encoding="utf-8")
        (ours / "PROJECT.md").write_text("mine", encoding="utf-8")
        out = self.run_("update")
        self.assertIn("From brain", (ours / "README.md").read_text(encoding="utf-8"))
        self.assertIn("From Brain", (ours / "RULES.md").read_text(encoding="utf-8"))
        self.assertIn("From Brain", (ours / "OPTIMIZATION.md").read_text(encoding="utf-8"))
        self.assertIn("From brain", (ours / ".update/RULES.md").read_text(encoding="utf-8"))
        self.assertEqual((ours / "PROJECT.md").read_text(encoding="utf-8"), "mine")
        self.assertIn("changed here and in the new version", out.lower())
        self.run_("resolved")
        self.assertFalse((ours / ".update").exists())
        self.assertNotIn("changed here and", self.run_("update").lower())
        self.assertIn("Brain/RULES.md", self.run_("learned"))

    def test_a_pack_can_be_added_later_with_what_it_needs(self):
        self.run_("add-pack", "unity")
        for name in ("unity-work", "game-content", "test-design"):
            self.assertTrue((self.root / f"Brain/skills/{name}/SKILL.md").is_file())
        self.assertEqual(json.loads((self.root / "Brain/project.json").read_text(encoding="utf-8"))["watch"][0]["name"], "Unity")

    def test_a_foreign_brain_or_broken_settings_are_not_touched(self):
        for name, text in (("Brain/x.md", "old"), (".claude/settings.json", "{ // no")):
            root = self.base / name.split("/")[0]
            (root / name).parent.mkdir(parents=True)
            (root / name).write_text(text, encoding="utf-8")
            code, _ = call([sys.executable, self.home / "install.py", "init", root], self.base)
            self.assertEqual(code, 1)
            self.assertEqual([p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()], [name])


class Everything(Project):
    packs = "3d-art,audio,coding,design,game,unity"

    def test_all_packs_together_are_in_order_and_worded_positively(self):
        self.assertNotIn("Wording", self.good("doctor"))

    def test_a_prohibition_gives_a_hint_that_stops_nothing(self):
        for line in ("- Never push.", "Do not guess.", "Ask first; do not guess.", "You must not push."):
            self.put("Brain/skills/x-y/SKILL.md", f"---\nname: x-y\ndescription: d\n---\n{line}\n")
            self.good("sync")
            self.assertIn("Brain/skills/x-y/SKILL.md:5", self.good("doctor"), line)
        self.put("Brain/skills/x-y/SKILL.md", "---\nname: x-y\ndescription: d\n---\nAsk when it cannot be undone or they do not answer.\n")
        self.assertNotIn("Wording", self.good("doctor"))

    def test_the_test_set_can_be_prepared_and_scored(self):
        target = self.base / "eval"
        self.good("eval", "prepare", str(target))
        self.assertFalse((target / "Brain/tools/cases.json").exists())
        key = json.loads(self.text("Brain/tools/cases.json"))
        answers = {c["id"]: c["answer"] for c in key["choice"]} | {c["id"]: c["need"] for c in key["documents"]}
        self.put("eval/answers.json", json.dumps(answers), target)
        self.put("eval/target.py", self.text("eval/target.py", target).replace("sales >", "sales >=").replace("return sales // sellers", "return sales // sellers if sellers else 0"), target)
        self.assertIn("score 100", self.good("eval", "score", str(target)))
        self.good("eval", "record", str(target), "--model", "m-1", "--client", "c")
        self.assertIn("| m-1 | c |", self.text("Brain/tests/MODEL-RESULTS.md"))


if __name__ == "__main__":
    unittest.main()
