import json

from tests.base import Project, call

LINTER = "import sys\nbad = [f for f in sys.argv[1:] if not f.startswith('--') and 'eval(' in open(f, encoding='utf-8').read()]\nif '--fix' in sys.argv:\n    for f in bad:\n        text = open(f, encoding='utf-8').read().replace('eval(', 'int(')\n        open(f, 'w', encoding='utf-8').write(text)\n    bad = []\nprint('looked at', *sys.argv[1:])\nprint(*(f + ': no eval' for f in bad))\nsys.exit(bool(bad))\n"


class Lint(Project):
    before = {"tools/lint.py": LINTER, "tests/test_a.py": "import a\n"}

    def setUp(self):
        super().setUp()
        self.settings(lint=[{"name": "own linter", "files": ["src/**/*.py", "src/*.py"], "command": "python tools/lint.py {files}", "fix": "python tools/lint.py --fix {files}"}])
        self.git("add", "-A")
        self.git("commit", "-qnm", "brain")

    def settings(self, guards=None, **more):
        facts = json.loads(self.text("Brain/project.json"))
        facts["guards"] = {**facts["guards"], "tests": False, "duplicates": False, **(guards or {})}
        self.put("Brain/project.json", json.dumps({**facts, **more}, indent=2))

    def commit(self):
        self.git("add", "-A")
        return call(["git", "commit", "-qm", "work"], self.root)

    def test_a_commit_with_a_finding_is_refused_and_a_repaired_one_passes(self):
        self.put("src/a.py", "a = eval('1')\n")
        code, out = self.commit()
        self.assertNotEqual(code, 0)
        for words in ("src/a.py: no eval", "own linter", "--fix"):
            self.assertIn(words, out)
        self.assertNotIn("src/b.py", out)
        self.assertIn("no eval", self.bad("lint"))
        self.good("lint", "--fix")
        self.assertEqual(self.text("src/a.py"), "a = int('1')\n")
        code, out = self.commit()
        self.assertEqual(code, 0, out)

    def test_only_matching_files_that_still_exist_are_looked_at(self):
        self.put("docs/x.md", "eval(\n")
        (self.root / "src/b.py").unlink()
        code, out = self.commit()
        self.assertEqual(code, 0, out)
        self.assertNotIn("looked at", out)
        self.put("src/it's a & b.py", "c = 1\n")
        code, out = self.commit()
        self.assertEqual(code, 0, out)
        self.assertIn("it's a & b.py", out)
        self.assertIn("src/a.py", self.good("lint", "--all"))

    def test_many_files_go_in_more_than_one_call(self):
        for n in range(300):
            self.put(f"src/a_rather_long_folder_name/module_number_{n}.py", "x = 1\n")
        out = self.good("lint")
        self.assertGreater(out.count("looked at"), 1)
        self.assertIn("module_number_299.py", out)

    def test_work_of_others_is_left_out(self):
        self.settings(not_ours=["src/kit/**"])
        self.put("src/kit/x.py", "eval(\n")
        code, out = self.commit()
        self.assertEqual(code, 0, out)

    def test_a_file_that_is_staged_in_part_stops_the_commit(self):
        self.put("src/a.py", "a = eval('1')\n")
        self.git("add", "-A")
        self.put("src/a.py", "a = 1\n")
        code, out = call(["git", "commit", "-qm", "work"], self.root)
        self.assertNotEqual(code, 0)
        self.assertIn("part", out)

    def test_it_is_a_setting(self):
        self.settings(guards={"lint": False})
        self.put("src/a.py", "a = eval('1')\n")
        code, out = self.commit()
        self.assertEqual(code, 0, out)

    def test_a_linter_that_is_missing_says_so(self):
        self.settings(lint=[{"name": "gone", "files": ["src/*.py"], "command": "no-such-linter-here {files}"}])
        self.put("src/a.py", "a = 2\n")
        code, out = self.commit()
        self.assertNotEqual(code, 0)
        self.assertIn("installed", out)

    def test_wrong_settings_are_found(self):
        for wrong in ("ruff", [{"name": "a"}], [{"name": "a", "files": "src", "command": "x"}], [{"name": "a", "files": ["src/*"], "command": 3}]):
            with self.subTest(wrong):
                self.settings(lint=wrong)
                self.assertIn("lint", self.bad("doctor"))
                self.assertNotIn("Traceback", self.brain("lint")[1])

    def test_an_own_rule_proves_itself_with_examples(self):
        rule = {"id": "no-print", "files": ["src/**"], "pattern": r"\bprint\(", "use": "use the log", "bad": ["print(x)"], "good": ["log.info(x)", "sprint(x)"]}
        self.settings(instead=[rule])
        self.good("doctor")
        self.settings(instead=[{**rule, "pattern": r"print\("}])
        self.assertIn("sprint(x)", self.bad("doctor"))
        self.settings(instead=[{**rule, "bad": ["write(x)"]}])
        self.assertIn("write(x)", self.bad("doctor"))
        self.settings(instead=[{**rule, "pattern": "("}])
        self.assertIn("no-print", self.bad("doctor"))
        self.settings(instead=[rule])
        self.put("src/a.py", "print(1)\n")
        self.assertIn("use the log", self.bad("lint"))

    def test_the_audit_says_what_can_be_set_up(self):
        self.settings(lint=[])
        self.assertIn("Ruff", self.good("lint", "--audit"))
        self.put("ruff.toml", "")
        self.put("package.json", json.dumps({"scripts": {"test": "vitest"}}))
        out = self.good("lint", "--audit")
        for words in ("ruff check --force-exclude {files}", "tests.command", "npm test"):
            self.assertIn(words, out)
        self.assertIn("ruff", self.good("doctor").lower())
        self.settings(lint=[{"name": "Ruff", "files": ["**/*.py"], "command": "ruff check --force-exclude {files}"}])
        self.assertNotIn("Connect", self.good("lint", "--audit"))

    def test_tests_before_each_commit_can_be_enforced_from_the_hub(self):
        self.settings(lint=[], tests={"command": "python -c \"raise SystemExit(1)\" {files}", "on_commit": False})
        self.put("src/a.py", "a = 3\n")
        self.git("add", "-A")
        code, out = call(["python", "-c", "import sys; sys.path.insert(0,'Brain/tools'); import options; options.change('tests.on_commit', True)"], self.root)
        self.assertEqual(code, 0, out)
        self.assertEqual(json.loads(self.text("Brain/project.json"))["tests"]["command"][:9], "python -c")
        code, out = self.commit()
        self.assertNotEqual(code, 0)
        self.assertIn("do not pass", out)

    def test_the_core_of_the_brain_is_left_out(self):
        self.settings(lint=[{"name": "own linter", "files": ["src/*.py", "Brain/**/*.py"], "command": "python tools/lint.py {files}", "fix": "python tools/lint.py --fix {files}"}])
        self.put("Brain/own/check.py", "x = 1\n")
        out = self.good("lint", "--all", "--fix")
        self.assertNotIn("Brain/tools", out)
        self.assertIn("Brain/own/check.py", self.good("lint"))
        self.git("add", "-A")
        self.assertNotIn("Brain/tools", call(["git", "commit", "-qm", "x"], self.root)[1])

    def test_a_folder_means_its_files(self):
        self.put("src/a.py", "a = eval('1')\n")
        for place in ("src", "."):
            self.assertIn("no eval", self.bad("lint", place))

    def test_a_missing_package_is_no_fault_in_the_code(self):
        self.settings(lint=[{"name": "gone", "files": ["src/*.py"], "command": "python -m no_such_module_here {files}"}])
        self.put("src/a.py", "a = 2\n")
        self.assertIn("installed", self.bad("lint"))

    def test_a_linter_that_hangs_is_stopped(self):
        self.settings(lint=[{"name": "slow", "files": ["src/*.py"], "command": "python -c \"import time; time.sleep(60)\" {files}", "minutes": 0.02}])
        self.put("src/a.py", "a = 2\n")
        self.assertIn("no answer", self.bad("lint"))

    def test_a_file_that_leaves_git_and_stays_on_disk(self):
        self.put("src/old.py", "eval(\n")
        self.git("add", "-A")
        self.git("commit", "-qnm", "old")
        self.git("rm", "-q", "--cached", "src/old.py")
        code, out = call(["git", "commit", "-qm", "out"], self.root)
        self.assertEqual(code, 0, out)

    def test_a_folder_with_its_own_settings(self):
        self.settings(lint=[])
        self.put("web/ruff.toml", "")
        self.put("web/app.py", "x = 1\n")
        self.assertIn('"in": "web"', self.good("lint", "--audit"))
        self.put("web/look.py", LINTER)
        self.settings(lint=[{"name": "Ruff", "in": "web", "files": ["**/app.py"], "command": "python look.py {files}"}])
        self.put("web/app.py", "eval(\n")
        self.assertIn("app.py: no eval", self.bad("lint"))

    def test_hints_come_only_when_they_are_true(self):
        self.settings(lint=[])
        self.git("rm", "-rqf", "tests")
        for name in ("Cargo.toml", "go.mod", "Game.sln"):
            self.put(name, "")
            self.assertNotIn("tests.command", self.good("doctor"))
        self.put("eslint.config.js", "")
        self.assertIn("ESLint", self.good("doctor"))
        self.settings(checks=[{"name": "lint", "command": "npm run lint"}])
        self.assertNotIn("ESLint", self.good("doctor"))
        self.settings(checks=[], guards={"lint": False})
        self.assertNotIn("ESLint", self.good("doctor"))

    def test_more_wrong_settings(self):
        base = {"name": "a", "files": ["src/*.py"], "command": "x"}
        for wrong in ({"lint": [{**base, "files": ["src/*.{py,js}"]}]}, {"lint": [{**base, "name": ""}]}, {"lint": [{**base, "command": " "}]}, {"tests": {"command": 5, "on_commit": True}}, {"tests": {"command": "x", "on_commit": "false"}}, {"instead": 5}):
            with self.subTest(wrong):
                self.settings(**{"lint": [], "tests": {}, "instead": [], **wrong})
                self.bad("doctor")
                self.assertNotIn("Traceback", self.brain("lint", "--audit")[1])
                self.put("src/a.py", f"a = {len(str(wrong))}\n")
                self.assertNotIn("Traceback", self.commit()[1])

    def test_words_of_an_older_project_stay_words(self):
        self.settings(instead=[{"id": "l", "files": ["src/**"], "pattern": "load\\(", "use": "once", "bad": "loading each frame", "good": "load once"}])
        self.good("doctor")

    def test_a_moved_file_and_odd_names(self):
        self.settings(instead=[{"id": "no-print", "files": ["src/**"], "pattern": r"\bprint\(", "use": "use the log"}])
        self.put("src/p.py", "print(1)\nx = 1\ny = 2\nz = 3\n")
        self.git("add", "-A")
        self.git("commit", "-qnm", "p")
        self.git("mv", "src/p.py", "src/q.py")
        self.good("lint")
        self.put("src/%OS%.py", "x = 1\n")
        self.assertIn("%OS%", self.good("lint", "src/%OS%.py"))
