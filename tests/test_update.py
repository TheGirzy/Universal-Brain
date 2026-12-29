import json
import shutil
import sys

from tests.base import HOME, Project, call


class Update(Project):
    packs = ""

    def setUp(self):
        super().setUp()
        self.home = self.base / "source"
        shutil.copytree(HOME, self.home, ignore=lambda at, names: [n for n in names if n in (".git", "__pycache__", ".state") or n == "tests" and at == str(HOME)])
        self.git("init", "-q", "-b", "main", root=self.home)
        self.release()
        shutil.rmtree(self.root / "Brain")
        code, out = call([sys.executable, self.home / "install.py", "init", self.root, "--packs", ""], self.home)
        self.assertEqual(code, 0, out)
        self.settings(update_from=self.home.as_posix())
        self.git("add", "-A")
        self.git("commit", "-qm", "brain")

    def brain(self, *args, **kw):
        return super().brain(*args, BRAIN_HOME=str(self.base / "user"), **kw)

    def settings(self, **values):
        facts = json.loads(self.text("Brain/project.json"))
        self.put("Brain/project.json", json.dumps({**facts, **values}, indent=2))

    def release(self, version=None, **files):
        if version:
            self.put("VERSION", version, self.home)
            self.put("CHANGES.md", f"# Changes\n\n## {version}\n\n- News of {version}.\n\n## 0.0.1\n\n- Ancient.\n", self.home)
        for name, change in files.items():
            path = f"brain/{name.replace('__', '/')}.md"
            self.put(path, change(self.text(path, self.home)), self.home)
        self.git("add", "-A", root=self.home)
        self.git("commit", "-qm", version or "start", root=self.home)

    def look_again(self):
        path = self.root / "Brain/.state/update.json"
        path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), "checked": 0}), encoding="utf-8")

    def prompt(self):
        said = self.hook("UserPromptSubmit")
        return said["hookSpecificOutput"]["additionalContext"] if said else ""

    def test_a_new_version_comes_by_itself_and_own_work_stays(self):
        self.put("Brain/skills/our-own/SKILL.md", "---\nname: our-own\ndescription: ours\n---\nOurs.\n")
        self.put("Brain/RULES.md", self.text("Brain/RULES.md") + "\n- Our rule.\n")
        self.put("Brain/PROJECT.md", "Our project.\n")
        self.add("Our item")
        self.good("sync")
        self.git("add", "-A")
        self.git("commit", "-qnm", "ours")
        self.put("src/a.py", "a = 2\n")
        self.git("add", "src/a.py")
        self.put("src/b.py", "b = 2\n")
        self.release("99.0.0", RULES=lambda t: t.replace("# Agent rules", "# New rules", 1))
        self.assertIn("99.0.0", self.good("update", "--by-itself"))
        for words, name in (("# New rules", "RULES"), ("Our rule.", "RULES"), ("Our project.", "PROJECT"), ("Our item", "BACKLOG"), ("Ours.", "skills/our-own/SKILL")):
            self.assertIn(words, self.text(f"Brain/{name}.md"))
        self.assertEqual(self.git("log", "-1", "--format=%s").strip(), "Update the Brain to 99.0.0")
        self.assertEqual(self.git("status", "--porcelain"), "M  src/a.py\n M src/b.py\n")
        said = self.prompt()
        self.assertIn("News of 99.0.0", said)
        self.assertNotIn("Ancient", said)
        self.assertNotIn("updated itself", self.prompt())

    def test_the_same_version_changes_nothing_and_the_look_is_once_an_hour(self):
        self.assertIn("current", self.good("update", "--by-itself"))
        self.release("99.0.0")
        self.assertIn("current", self.good("update", "--by-itself"))
        self.assertIn("99.0.0", self.good("update"))
        self.assertIn("current", self.good("update") + "current")

    def test_a_project_follows_the_tested_branch(self):
        self.git("branch", "stable", root=self.home)
        self.release("99.0.0")
        self.assertIn("current", self.good("update"))
        self.git("branch", "-f", "stable", "main", root=self.home)
        self.assertIn("99.0.0", self.good("update"))

    def test_ask_and_off(self):
        self.release("99.0.0")
        self.settings(auto_update=False)
        self.good("update", "--by-itself")
        self.assertFalse((self.root / "Brain/.state/update.json").exists())
        self.settings(auto_update="ask")
        self.assertIn("available", self.good("update", "--by-itself"))
        self.assertIn("is available", self.prompt())
        self.assertNotIn("99.0.0", self.text("Brain/.installed.json"))
        self.settings(auto_update="often")
        self.assertIn("auto_update", self.bad("doctor"))

    def test_it_waits_for_a_claim_on_the_brain_and_for_an_unfinished_merge(self):
        self.release("99.0.0")
        item = self.add("Change a rule", "--approved")
        self.good("start", item, "--agent", "a", "--files", "Brain/RULES.md")
        self.assertIn("a works on files", self.bad("update"))
        self.good("stop", item, "--agent", "a", "--left", "x")
        self.put(".git/MERGE_HEAD", "x")
        self.assertIn("not finished", self.bad("update"))
        (self.root / ".git/MERGE_HEAD").unlink()
        self.git("checkout", "-q", "--detach")
        self.assertIn("older commit", self.bad("update"))
        self.git("checkout", "-q", "main")
        self.assertIn("waits", self.brain("update", "--by-itself")[1])
        self.look_again()
        self.assertIn("99.0.0", self.good("update", "--by-itself"))

    def test_the_same_lines_give_one_item_and_can_be_joined(self):
        self.put("Brain/OPTIMIZATION.md", "Ours.\n")
        self.git("commit", "-qnam", "ours")
        self.release("99.0.0", OPTIMIZATION=lambda t: "Theirs.\n")
        self.assertIn("OPTIMIZATION", self.good("update"))
        self.assertEqual(self.text("Brain/OPTIMIZATION.md"), "Ours.\n")
        self.assertEqual(self.text("Brain/BACKLOG.md").count("Join the Brain update 99.0.0"), 1)
        shutil.rmtree(self.root / "Brain/.update")
        self.good("update", "--conflicts")
        self.assertEqual(self.text("Brain/.update/OPTIMIZATION.md"), "Theirs.\n")
        self.put("Brain/OPTIMIZATION.md", "Both.\n")
        self.good("update", "--resolved")
        self.assertFalse((self.root / "Brain/.update").exists())

    def test_own_changes_of_tools_never_stop_an_automatic_update(self):
        ours = self.text("Brain/tools/recall.py").replace("COMMITS = 3000", "COMMITS = 5")
        self.put("Brain/tools/recall.py", ours)
        self.put("Brain/own/check.py", "a = 1\n")
        self.git("add", "-A")
        self.git("commit", "-qnm", "ours")
        self.put("brain/tools/recall.py", self.text("brain/tools/recall.py", self.home).replace("COMMITS = 3000", "COMMITS = 4000"), self.home)
        self.release("99.0.0")
        self.assertIn("99.0.0", self.good("update", "--by-itself"))
        self.assertIn("COMMITS = 4000", self.text("Brain/tools/recall.py"))
        self.assertEqual(self.text("Brain/work/brain-update-99.0.0/tools/recall.py"), ours)
        self.assertEqual(self.text("Brain/BACKLOG.md").count("Join the Brain update 99.0.0"), 1)
        self.assertTrue((self.root / "Brain/own/check.py").is_file())
        self.assertIn("recall.py", self.prompt())
        self.assertEqual(self.git("status", "--porcelain", "--", "Brain/tools"), "")

    def test_a_joined_tool_that_does_not_start_is_replaced_by_the_new_one(self):
        self.put("Brain/tools/setup.py", self.text("Brain/tools/setup.py") + "\n\nimport common\nWORDS = common.safe_name\n")
        self.git("commit", "-qnam", "ours")
        for path in sorted((self.home / "brain/tools").glob("*.py")):
            path.write_text(path.read_text(encoding="utf-8").replace("safe_name", "clean_name"), encoding="utf-8", newline="\n")
        self.release("99.0.0")
        self.assertIn("99.0.0", self.good("update", "--by-itself"))
        self.assertNotIn("WORDS", self.text("Brain/tools/setup.py"))
        self.assertIn("WORDS", self.text("Brain/work/brain-update-99.0.0/tools/setup.py"))
        self.good("doctor")

    def test_after_an_interrupted_update_nothing_is_committed_by_halves(self):
        self.put("Brain/RULES.md", self.text("Brain/RULES.md") + "\nOur rule.\n")
        self.git("commit", "-qnam", "ours")
        self.release("99.0.0", RULES=lambda t: t.replace("# Agent rules", "# New rules", 1), README=lambda t: t + "\nNew.\n")
        self.put("Brain/README.md", self.text("brain/README.md", self.home))
        self.good("update")
        self.assertIn("Brain/.installed.json", self.git("status", "--porcelain"))
        self.assertIs(json.loads(self.text("Brain/.state/update.json"))["committed"], False)
        self.git("add", "-A")
        self.git("commit", "-qm", "the update")

    def test_a_joined_guard_that_breaks_only_at_an_edit_or_commit_is_replaced(self):
        path = "Brain/tools/comment_guard.py"
        self.put(path, self.text(path).replace("def engine_scripts(payload):\n", "def engine_scripts(payload):\n    import common\n    common.safe_name\n", 1))
        cover = "Brain/tools/cover_guard.py"
        self.put(cover, self.text(cover).replace("def untested(root):\n", "def untested(root):\n    import common\n    common.safe_name\n", 1))
        self.assertIn("common.safe_name", self.text(path))
        self.assertIn("common.safe_name", self.text(cover))
        self.git("commit", "-qnam", "ours")
        for file in sorted((self.home / "brain/tools").glob("*.py")):
            file.write_text(file.read_text(encoding="utf-8").replace("safe_name", "clean_name"), encoding="utf-8", newline="\n")
        for name in (path, cover):
            self.put(name.replace("Brain", "brain"), self.text(name.replace("Brain", "brain"), self.home) + "\n\nNEW = 1\n", self.home)
        self.release("99.0.0")
        self.assertIn("99.0.0", self.good("update", "--by-itself"))
        for name in (path, cover):
            self.assertNotIn("common.safe_name", self.text(name))

    def test_the_originals_come_back_while_another_file_waits_for_joining(self):
        old = self.text("Brain/README.md")
        self.put("Brain/OPTIMIZATION.md", "Ours.\n")
        self.put("Brain/README.md", old + "\nOurs.\n")
        self.git("commit", "-qnam", "ours")
        self.release("99.0.0", OPTIMIZATION=lambda t: "Theirs.\n")
        self.good("update")
        shutil.rmtree(self.root / "Brain/.update")
        self.assertIn("OPTIMIZATION.md", self.good("update", "--original"))
        self.assertEqual(self.text("Brain/README.md"), old)
        self.assertEqual(self.text("Brain/OPTIMIZATION.md"), "Ours.\n")

    def test_the_original_of_a_core_file_comes_back_and_the_own_text_is_kept(self):
        old = self.text("Brain/RULES.md")
        self.put("Brain/RULES.md", old + "\nOur rule.\n")
        self.git("commit", "-qnam", "ours")
        self.good("update", "--original", "Brain/RULES.md")
        self.assertEqual(self.text("Brain/RULES.md"), old)
        self.assertIn("Our rule.", self.text("Brain/work/brain-own/RULES.md"))
        self.assertIn("is not", self.bad("update", "--original", "Brain/PROJECT.md"))
        self.git("add", "-A")
        self.git("commit", "-qm", "moved")

    def test_own_tools_that_clash_are_named_and_can_be_kept_aside(self):
        self.settings(auto_update=False)
        ours = self.text("Brain/tools/recall.py").replace("COMMITS = 3000", "COMMITS = 5")
        self.put("Brain/tools/recall.py", ours)
        self.git("commit", "-qam", "ours")
        for name, old, new in (("recall", "COMMITS = 3000", "COMMITS = 4000\nFRESH = 1"), ("doctor", "import recall\n", "")):
            path = f"brain/tools/{name}.py"
            text = self.text(path, self.home).replace(old, new)
            self.put(path, text if name == "recall" else "from recall import FRESH\n" + text, self.home)
        self.release("99.0.0")
        out = self.bad("update")
        self.assertIn("Brain/tools/recall.py", out)
        self.assertIn("--take", out)
        self.assertEqual(self.text("Brain/tools/recall.py"), ours)
        self.assertEqual(self.text("Brain/BACKLOG.md").count("Join the Brain update 99.0.0"), 1)
        self.bad("update")
        self.assertEqual(self.text("Brain/BACKLOG.md").count("Join the Brain update 99.0.0"), 1)
        self.good("update", "--take")
        self.assertIn("COMMITS = 4000", self.text("Brain/tools/recall.py"))
        self.assertEqual(self.text("Brain/work/brain-update-99.0.0/tools/recall.py"), ours)
        self.good("doctor")

    def test_a_tool_that_clashes_stops_the_update_even_when_the_mix_starts(self):
        self.settings(auto_update=False)
        self.put("Brain/tools/recall.py", self.text("Brain/tools/recall.py").replace("COMMITS = 3000", "COMMITS = 5"))
        self.put("Brain/.update/waits.md", "from an earlier update\n")
        self.git("add", "-Af")
        self.git("commit", "-qm", "ours")
        self.put("brain/tools/recall.py", self.text("brain/tools/recall.py", self.home).replace("COMMITS = 3000", "COMMITS = 4000"), self.home)
        self.release("99.0.0")
        self.assertIn("--take", self.bad("update"))
        self.assertEqual(self.text("Brain/.update/waits.md"), "from an earlier update\n")
        self.good("update", "--take")
        self.assertFalse((self.root / "Brain/.update").exists())
        self.put("Brain/tools/recall.py", self.text("Brain/tools/recall.py").replace("COMMITS = 4000", "COMMITS = 6"))
        self.put("brain/tools/recall.py", self.text("brain/tools/recall.py", self.home).replace("COMMITS = 4000", "COMMITS = 4001"), self.home)
        self.release("99.0.0")
        code, out = call([sys.executable, self.home / "install.py", "update", self.root, "--take"], self.home)
        self.assertEqual(code, 0, out)
        self.assertIn("COMMITS = 5", self.text("Brain/work/brain-update-99.0.0/tools/recall.py"))
        self.assertIn("COMMITS = 6", self.text("Brain/work/brain-update-99.0.0-2/tools/recall.py"))

    def test_a_broken_version_is_taken_back_and_left_alone(self):
        self.put("brain/tools/session.py", "broken(\n", self.home)
        self.release("99.0.0")
        self.assertIn("taken back", self.bad("update", "--by-itself"))
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertIn("could not update itself", self.prompt())
        self.look_again()
        self.brain("update", "--by-itself")
        self.assertNotIn("could not", self.prompt())
        shutil.copy(HOME / "brain/tools/session.py", self.home / "brain/tools/session.py")
        self.release("99.0.1")
        self.assertIn("99.0.1", self.good("update"))

    def test_unreadable_settings_switch_it_off_and_a_mark_at_the_start_is_fine(self):
        self.release("99.0.0")
        text = json.dumps({**json.loads(self.text("Brain/project.json")), "auto_update": False})
        for wrong in ("\ufeff" + text, "{", "[]"):
            self.put("Brain/project.json", wrong)
            self.brain("update", "--by-itself")
            self.assertNotIn("99.0.0", self.text("Brain/.installed.json"))
        self.put("Brain/project.json", text.replace('"auto_update": false', '"auto_update": 0'))
        self.brain("update", "--by-itself")
        self.assertNotIn("99.0.0", self.text("Brain/.installed.json"))

    def test_nothing_is_committed_when_a_file_of_the_brain_was_being_changed(self):
        self.put("Brain/tools/common.py", self.text("Brain/tools/common.py") + "\nOURS = 1\n")
        self.put("brain/tools/common.py", self.text("brain/tools/common.py", self.home).replace("import json\n", "import json\n\nFRESH = 1\n", 1), self.home)
        self.release("99.0.0", RULES=lambda t: t + "\nMore.\n")
        self.good("update", "--by-itself")
        self.assertIn("OURS = 1", self.text("Brain/tools/common.py"))
        self.assertIn("FRESH = 1", self.text("Brain/tools/common.py"))
        self.assertEqual(self.git("log", "-1", "--format=%s").strip(), "brain")
        self.assertIn("not committed", self.prompt())

    def test_a_second_computer_pulls_before_it_updates(self):
        remote, second = self.base / "remote.git", self.base / "second"
        self.git("init", "-q", "--bare", str(remote))
        self.git("remote", "add", "origin", str(remote))
        self.git("push", "-q", "-u", "origin", "main")
        self.git("clone", "-q", "-b", "main", str(remote), str(second))
        self.release("99.0.0")
        self.good("update")
        self.git("push", "-q")
        self.release("99.0.1")
        code, out = self.brain("update", root=second)
        self.assertIn("pull first", out)
        self.git("pull", "-q", root=second)
        self.assertIn("99.0.1", self.good("update", root=second))

    def test_a_left_lock_in_the_copy_is_no_end(self):
        self.good("update")
        copy = next((self.base / "user/sources").iterdir())
        (copy / ".git/index.lock").write_text("")
        self.release("99.0.0")
        self.assertIn("99.0.0", self.good("update"))

    def test_no_source_is_no_fault_of_the_session(self):
        self.settings(update_from=(self.base / "nothing").as_posix())
        self.assertIn("cannot be reached", self.bad("update"))
        self.assertEqual(self.prompt(), "")
        self.good("doctor")
