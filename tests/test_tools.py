import base64
import json
import re
import subprocess
import sys
import time
import unittest

from tests.base import ENV, HOME, Project

sys.path.insert(0, str(HOME / "brain/tools"))
import code_map

SAMPLES = {
    ".py": ("class Shop:\n    def buy(self):\n        return 1\n\n\ndef total(a):\n    return a\n", ["class Shop 1-3", "def buy 2-3", "def total 6-7"]),
    ".ts": ("export class Shop {\n  buy(a: number): number {\n    if (a) {\n      return 1\n    }\n    return a\n  }\n}\nexport const total = (a) => {\n  return a\n}\nexport function sum() {\n  return 1\n}\ninterface Item { id: string }\n",
            ["class Shop 1-8", "method buy 2-7", "function total 9-11", "function sum 12-14", "interface Item 15-15"]),
    ".cs": ("namespace A {\n  public sealed class Shop : Base {\n    // class No\n    public int Buy(int a) {\n      foreach (var x in y) { }\n      return 1;\n    }\n    int Two() => 2;\n  }\n  enum Kind { One }\n}\n",
            ["class Shop 2-9", "method Buy 4-7", "method Two 8-8", "enum Kind 10-10"]),
    ".go": ("package a\n\ntype Shop struct {\n\tx int\n}\n\nfunc (s *Shop) Buy() int {\n\treturn 1\n}\n\nfunc Total() int {\n\treturn 1\n}\n", ["type Shop 3-5", "method Buy 7-9", "function Total 11-13"]),
    ".rs": ("pub struct Shop {\n    x: i32,\n}\n\nimpl Shop {\n    pub fn buy(&self) -> i32 {\n        1\n    }\n}\n", ["struct Shop 1-3", "fn buy 6-8"]),
    ".java": ("public class Shop {\n  private int buy(int a) {\n    return 1;\n  }\n}\n", ["class Shop 1-5", "method buy 2-4"]),
    ".tsx": ("export const Card = ({ a }: P) => {\n  return a\n}\nconst Box: React.FC<P> = ({ a }) => a\nclass Form {\n  handler = () => {\n    go()\n  }\n}\nexport const SIZE = 3\n",
             ["function Card 1-3", "function Box 4-4", "class Form 5-9", "function handler 6-8", "constant SIZE 10-10"]),
    ".kt": ("data class User(val a: Int)\nclass Repo {\n  fun find(): Int {\n    return 1\n  }\n}\n", ["class User 1-1", "class Repo 2-6", "fun find 3-5"]),
    ".gd": ("class_name Shop\n\nfunc buy():\n\treturn 1\n", ["class_name Shop 1-1", "func buy 3-4"]),
    ".cpp": ("struct Shop;\nclass Shop {\n  int x;\n};\ntemplate <typename T> class Vec {\n};\nint Shop::buy(int a) {\n  return 1;\n}\n", ["class Shop 2-4", "class Vec 5-6", "method Shop::buy 7-9"]),
    ".rb": ("class Shop\n  def buy\n    1\n  end\nend\n", ["class Shop 1-5", "def buy 2-4"]),
    ".php": ("<?php\nclass Shop {\n  public function buy() {\n    return 1;\n  }\n}\n", ["class Shop 2-6", "function buy 3-5"]),
}


class Parser(unittest.TestCase):
    def test_each_language_gives_its_definitions_with_their_lines(self):
        for extension, (text, wanted) in SAMPLES.items():
            found = [f"{d[1]} {d[0]} {d[2]}-{d[3]}" for d in code_map.parsed(text, extension)["defs"]]
            self.assertEqual(found, wanted, extension)

    def test_a_long_odd_line_does_not_hang(self):
        start = time.time()
        for extension in SAMPLES:
            for text in ("a " * 20000, "x" * 50000 + "(", "(" * 5000, "public " * 5000 + "(a" * 500, "foo<" * 5000):
                code_map.parsed(text, extension)
        self.assertLess(time.time() - start, 30)


class Paths(Project):
    def test_a_project_behind_a_link_keeps_its_guard(self):
        link = self.base / "link"
        try:
            link.symlink_to(self.root, target_is_directory=True)
        except OSError:
            made = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(self.root)], capture_output=True)
            self.assertEqual(made.returncode, 0, made.stderr)
        self.good("start", self.add("One", "--approved"), "--agent", "a", "--files", str(link / "src/a.py"))
        for path in (link / "src/a.py", self.root / "src/a.py"):
            said = self.hook("PreToolUse", session="s2", tool_name="Edit", tool_input={"file_path": str(path), "new_string": "a = 2"})
            self.assertIn("claimed by a", str(said))


class Texts(unittest.TestCase):
    def test_every_setting_is_explained_with_its_reason(self):
        settings = json.loads((HOME / "brain/project.json").read_text(encoding="utf-8"))
        switches = {k for k, v in settings.items() if isinstance(v, bool)} | {f"guards.{k}" for k in settings["guards"]}
        guide, page = ((HOME / f).read_text(encoding="utf-8") for f in ("brain/SETTINGS.md", "README.md"))
        code = "".join(p.read_text(encoding="utf-8") for p in (HOME / "brain/tools").glob("*.py"))
        read = set(re.findall(r"config\(root\)\.get\(\"(\w+)\"", code)) - {"guards"}
        for name in switches | (set(settings) - {"guards"}) | read:
            self.assertIn(f"| `{name}` |", guide)
        for name in switches:
            self.assertIn(f"`{name}`", page)
        self.assertIs(settings["guards"]["comments"], True)
        self.assertIs(settings["approval_before_start"], True)
        self.assertIs(settings["share_live"], True)


class Search(Project):
    before = {"src/shop.py": "class Shop:\n    def buy(self):\n        return 1\n", "src/till.py": "from shop import Shop\n\n\ndef pay():\n    return Shop().buy()\n",
              "tests/test_till.py": "from till import pay\n\n\ndef test_pay():\n    assert pay() == 1\n", "tests/test_other.py": "def test_x():\n    assert 1\n"}

    def test_a_name_a_file_and_the_overview(self):
        self.assertIn("class Shop: src/shop.py:1-3", self.good("map", "Shop"))
        self.assertIn("src/till.py", self.good("map", "Shop"))
        self.assertIn("used by: src/till.py (Shop, import)", self.good("map", "src/shop.py"))
        self.assertIn("src", self.good("map"))
        self.assertIn("does not know", self.good("map", "Nothing123"))

    def test_a_double_item_is_pointed_out_and_the_owner_sees_what_waits(self):
        first = self.add("Login page shows an error after a wrong password")
        self.assertIn(f"Looks like {first} (open)", self.good("add", "--type", "bug", "--priority", "high", "--summary", "Wrong password gives error on login page", "--where", "x", "--by", "t"))
        self.assertNotIn("Looks like", self.good("add", "--type", "bug", "--priority", "low", "--summary", "The shop page loads slowly", "--where", "x", "--by", "t"))
        self.assertEqual([r[:4] for r in self.good("waiting").splitlines()], ["B002", "B001", "B003"])
        self.assertIn("B001, B003 are approved", self.good("approve", "B001", "B003"))
        self.assertIn("B002", self.good("waiting"))
        self.assertNotIn("B001", self.good("waiting"))

    def test_a_newer_brain_is_reported_and_a_long_message_is_cut(self):
        home = self.base / "source"
        home.mkdir()
        (home / "VERSION").write_text("999.0.0", encoding="utf-8")
        start = lambda: self.hook("SessionStart", source="startup", model="m")["hookSpecificOutput"]["additionalContext"]
        self.assertNotIn("A newer Universal Brain", start())
        self.put("Brain/.state/source", home.as_posix())
        self.assertIn("-> 999.0.0", start())
        for n in range(3):
            self.good("start", self.add(f"Item{n}", "--approved"), "--agent", f"a{n}", "--files", *(f"src/{n}/{'x' * 100}{m}.py" for m in range(60)))
        self.assertLess(len(start()), 10000)

    def test_the_map_is_never_old(self):
        self.good("map")
        self.put("src/shop.py", "\n\nclass Shop:\n    pass\n\n\nclass Fresh:\n    pass\n")
        self.assertIn("src/shop.py:3-4", self.good("map", "Shop"))
        self.assertIn("src/shop.py:7-8", self.good("map", "Fresh"))
        (self.root / "src/shop.py").unlink()
        self.assertIn("does not know", self.good("map", "Fresh"))

    def test_the_page_for_people_holds_the_data(self):
        self.good("map", "--view")
        page = next((self.root / "Brain/.state/map").glob("index.html")).read_text(encoding="utf-8")
        self.assertIn('"src/shop.py"', page)
        self.assertNotIn("__DATA__", page)
        self.assertNotIn("Brain/.state", self.git("status", "--short", "-uall"))

    def test_recall_finds_decisions_work_and_commits(self):
        self.put("Brain/decisions/DECISIONS.md", self.text("Brain/decisions/DECISIONS.md") + "| 2027-01-01 | Prices are shown with tax included | All | chat |\n")
        self.put("Brain/work/B001-till/STATE.md", "# State\n\n## Result\n\nThe rounding error came from floats; cents are whole numbers now.\n")
        self.git("commit", "-qm", "Till prints a receipt", "--allow-empty")
        self.assertIn("Brain/decisions/DECISIONS.md:", self.good("recall", "tax", "price").splitlines()[0])
        self.assertIn("Brain/work/B001-till/STATE.md:5", self.good("recall", "rounding"))
        self.assertIn("commit ", self.good("recall", "receipt"))
        self.assertIn("nothing recorded", self.good("recall", "zebra"))

    def test_only_the_tests_that_can_be_affected_run_and_a_pass_is_remembered(self):
        self.settings(tests={"command": f'"{sys.executable}" -c "import sys; print(sys.argv[1:])" {{files}}'})
        out = self.good("tests", "src/shop.py")
        self.assertIn("test_till.py", out)
        self.assertNotIn("test_other.py", out)
        self.assertIn("passed already", self.good("tests", "src/shop.py"))
        self.put("src/shop.py", "class Shop:\n    def buy(self):\n        return 2\n")
        self.assertNotIn("passed already", self.good("tests", "src/shop.py"))

    def test_a_break_deeper_down_or_from_outside_is_not_hidden_by_an_old_pass(self):
        self.put("src/deep.py", "def low():\n    return 1\n")
        self.put("src/shop.py", "from deep import low\n\n\nclass Shop:\n    def buy(self):\n        return low()\n")
        self.settings(tests={"command": f'"{sys.executable}" -c "raise SystemExit(\'return 1\' not in open(\'src/deep.py\').read())"'})
        self.good("tests", "src/till.py")
        self.assertIn("passed already", self.good("tests", "src/till.py"))
        self.put("src/deep.py", "def low():\n    return 2\n")
        self.assertIn("FAILED", self.bad("tests", "src/till.py"))
        self.git("add", "-A")
        self.git("commit", "-qm", "x")
        self.assertIn("FAILED", self.bad("tests", "src/till.py"))

    def test_a_partly_staged_file_stops_the_tests_of_a_commit(self):
        self.settings(tests={"command": f'"{sys.executable}" -c "pass"', "on_commit": True})
        self.commit(good=True)
        self.put("src/shop.py", "class Shop:\n    bad = 1\n")
        self.git("add", "-A")
        self.put("src/shop.py", "class Shop:\n    good = 1\n")
        done = subprocess.run(["git", "commit", "-qm", "x"], cwd=self.root, capture_output=True, text=True, env=ENV)
        self.assertIn("only a part of src/shop.py", done.stdout + done.stderr)

    def test_imports_link_files_in_every_form(self):
        self.put("lib/core/limits.py", "LIMIT = 3\n")
        self.put("lib/pkg/__init__.py", "from .alpha import alpha\n")
        self.put("lib/pkg/alpha.py", "def alpha():\n    return 1\n")
        self.put("lib/pkg/beta.py", "def beta():\n    return 1\n")
        self.put("web/button.ts", "export const Button = ({ a }: P) => {\n  return a\n}\n")
        self.put("web/index.ts", "export * from './button'\n")
        self.put("tests/test_limits.py", "from lib.core.limits import LIMIT\n")
        self.put("tests/test_many.py", "from lib.pkg import (\n    alpha,\n    beta,\n)\n")
        self.put("tests/button.test.ts", "import { Button } from '../web'\nButton()\n")
        for source, test in (("lib/core/limits.py", "test_limits.py"), ("lib/pkg/alpha.py", "test_many.py"), ("lib/pkg/beta.py", "test_many.py"), ("web/button.ts", "button.test.ts")):
            out = self.good("tests", "--list", source)
            self.assertIn(test, out, source)
            self.assertNotIn("test_till", out)

    def test_helpers_are_no_tests_and_wrong_paths_are_named(self):
        self.put("tests/conftest.py", "a = 1\n")
        self.put("tests/helpers.py", "def help_me():\n    return 1\n")
        self.assertIn("none found", self.good("tests", "--list", "tests/helpers.py"))
        out = self.good("tests", "--list", "tests/conftest.py")
        self.assertIn("tests/test_till.py", out)
        self.assertNotIn("conftest.py,", out)
        self.assertIn("test_till", self.good("tests", "--list", "./src/shop.py"))
        self.assertIn("no such file", self.bad("tests", "nothing.py"))
        self.assertIn("no such file", self.bad("guard", "project", "nothing.py"))

    def test_a_wrong_setting_is_named_and_stops_no_session(self):
        for wrong in ({"needs": ["Node"]}, {"needs": [{"name": "Node"}]}, {"layers": ["a"]}, {"instead": ["a"]}, {"tests": "pytest"}, {"keep": {}}):
            self.settings(**{"needs": [], "layers": {}, "instead": [], "tests": {}, "keep": [], **wrong})
            self.assertIn("SETTINGS.md", self.bad("doctor"))
            self.assertIn("SETTINGS.md", self.commit())
            self.assertIn("you are `claude-s1`", self.hook("SessionStart", source="startup", model="m")["hookSpecificOutput"]["additionalContext"])

    def test_a_failing_affected_test_stops_the_commit(self):
        self.settings(tests={"command": f'"{sys.executable}" -c "raise SystemExit(1)"', "on_commit": True})
        self.put("src/shop.py", "class Shop:\n    pass\n")
        self.assertIn("do not pass", self.commit())

    def settings(self, **more):
        self.put("Brain/project.json", json.dumps({**json.loads(self.text("Brain/project.json")), **more}))

    def commit(self, good=False):
        self.git("add", "-A")
        done = subprocess.run(["git", "commit", "-qm", "x"], cwd=self.root, capture_output=True, text=True, encoding="utf-8", env=ENV)
        self.assertEqual(done.returncode == 0, good, done.stdout + done.stderr)
        return done.stdout + done.stderr

    def test_layers_kept_lines_and_better_ways(self):
        self.put("core/base.py", "FAST = True\n\n\nclass Base:\n    pass\n")
        self.put("ui/view.py", "class View:\n    def Update(self):\n        return 1\n")
        self.settings(layers={"core": {"folders": ["core"], "may_use": []}, "ui": {"folders": ["ui"], "may_use": ["core"]}},
                      keep=[{"id": "fast", "file": "core/base.py", "pattern": "^FAST = True$", "why": "Twice as fast"}],
                      instead=[{"id": "search", "files": ["ui/**"], "inside": ["Update"], "pattern": r"find_all\(", "use": "search once"}])
        self.commit(good=True)
        self.put("ui/view.py", "from base import Base\n\n\nclass View(Base):\n    def start(self):\n        find_all()\n\n    def Update(self):\n        return 1\n")
        self.commit(good=True)
        self.put("ui/view.py", "class View:\n    def Update(self):\n        return find_all()\n")
        self.assertIn("[search] search once", self.commit())
        self.git("checkout", "-q", "HEAD", "--", "ui/view.py")
        self.put("core/base.py", "from view import View\n\n\nclass Base(View):\n    pass\n")
        said = self.commit()
        self.assertIn("[fast] is gone", said)
        self.assertIn("`View` is in layer ui", said)
        self.put("ui/theme.py", "colour = 1\n")
        self.put("core/base.py", "FAST = True\nfrom ui.theme import colour\n\n\nclass Base:\n    pass\n")
        self.assertIn("it imports ui/theme.py of layer ui", self.commit())

    def test_a_forgotten_file_is_found_by_a_clean_check(self):
        self.settings(checks=[{"name": "alone", "command": f'"{sys.executable}" -c "import pathlib; raise SystemExit(not pathlib.Path(\'src/needed.py\').exists())"', "on_commit": True, "clean": True}])
        self.put("src/needed.py", "")
        self.git("add", "Brain/project.json")
        done = subprocess.run(["git", "commit", "-qm", "x"], cwd=self.root, capture_output=True, text=True, env=ENV)
        self.assertIn("check failed: alone", done.stdout + done.stderr)
        self.commit(good=True)

    def test_a_new_computer_hears_what_is_missing(self):
        self.settings(needs=[{"name": "Tool", "why": "It builds.", "check": f'"{sys.executable}" -c "import pathlib; raise SystemExit(not pathlib.Path(\'tool\').exists())"',
                              "install": f'"{sys.executable}" -c "open(\'tool\', \'w\')"'}])
        said = self.hook("SessionStart", source="startup", model="m")["hookSpecificOutput"]["additionalContext"]
        self.assertIn("Missing on this computer: Tool", said)
        self.assertIn("missing: Tool. It builds.", self.bad("setup"))
        self.assertFalse((self.root / "tool").exists())
        self.assertIn("installed", self.good("setup", "--install"))
        self.assertNotIn("Missing", self.hook("SessionStart", source="startup", model="m")["hookSpecificOutput"]["additionalContext"])

    def test_an_agent_can_wait_for_a_tool(self):
        one, two = self.add("a", "--approved"), self.add("b", "--approved")
        self.good("start", one, "--agent", "a", "--files", "tool:editor")
        self.good("start", two, "--agent", "b")
        waiting = subprocess.Popen([sys.executable, "Brain/tools/brain.py", "files", two, "tool:editor", "--agent", "b", "--wait", "40"], cwd=self.root, stdout=subprocess.PIPE, text=True, env=ENV)
        time.sleep(1.5)
        self.assertIsNone(waiting.poll())
        self.good("done", one, "--agent", "a", "--summary", "x")
        self.assertIn("tool:editor", waiting.communicate(timeout=30)[0])

    def test_pictures_of_a_chat_are_saved_once_when_switched_on(self):
        sys.path.insert(0, str(self.root))
        import chat_images
        logs = self.base / "logs"
        place = logs / "".join(c if c.isalnum() and c.isascii() else "-" for c in str(self.root.resolve()))
        place.mkdir(parents=True)
        picture = {"type": "image", "source": {"media_type": "image/png", "data": base64.b64encode(b"picture").decode()}}
        odd = json.dumps({"message": "image"}) + "\n" + json.dumps({"message": {"content": [{"type": "tool_use", "input": "image"}]}}).replace("image", '"image"'.replace('"', '\\"'))
        line = odd + "\n" + json.dumps({"type": "user", "timestamp": "2027-01-01T10:00:00Z", "message": {"content": [picture, picture]}})
        (place / "abcdef1234.jsonl").write_text(line + "\n" + line + "\n", encoding="utf-8")
        self.assertEqual(chat_images.collect(self.root, logs), 0)
        self.settings(save_images=True)
        self.assertEqual(chat_images.collect(self.root, logs), 1)
        self.assertEqual(chat_images.collect(self.root, logs), 0)
        self.assertEqual(len(list((self.root / "ChatImages").rglob("*.png"))), 1)


if __name__ == "__main__":
    unittest.main()
