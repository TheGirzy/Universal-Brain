import sys

from tests.base import HOME, Project

sys.path.insert(0, str(HOME / "brain/tools"))
import read_guard

LONG = "\n".join(f"def part{n}(value):\n    total = value + {n}\n    return total\n\n" for n in range(260))
CODE = {
    "src/health.py": "class Health:\n    def take(self, amount):\n        self.left = amount\n        publish(self.left)\n\n    def heal(self):\n        return self.take(-1)\n\n\ndef publish(value):\n    return value\n",
    "src/enemy.py": "from src.health import Health\n\n\ndef attack(target):\n    health = Health()\n    health.take(3)\n    return aim(target)\n\n\ndef aim(target):\n    return target\n",
    "src/level.py": "from src.enemy import attack\n\n\ndef begin_level():\n    attack(None)\n",
    "src/menu.py": "def draw_menu():\n    return 1\n",
    "src/long.py": LONG,
    "tests/test_health.py": "from src.health import Health\n\n\ndef test_take():\n    Health().take(1)\n",
}


class Links(Project):
    before = CODE

    def test_a_name_shows_what_it_calls_and_who_calls_it(self):
        out = self.good("map", "take")
        self.assertIn("method take", out.replace("def take", "method take"))
        self.assertIn("calls: publish :10".replace(" :", ":"), out.replace(" :", ":"))
        self.assertIn("attack src/enemy.py:6", out)
        self.assertIn("Health.heal", out)

    def test_a_way_between_two_parts(self):
        out = self.good("map", "--path", "begin_level", "publish")
        self.assertEqual([line.split(" (")[0].split()[-1] for line in out.splitlines()], ["begin_level", "attack", "Health.take", "publish"])
        self.assertIn("called by attack", self.good("map", "--path", "aim", "begin_level"))
        self.assertIn("no way between", self.good("map", "--path", "draw_menu", "publish"))
        self.assertIn("does not know Nowhere", self.good("map", "--path", "Nowhere", "publish"))

    def test_a_question_gives_the_best_places_within_its_budget(self):
        out = self.good("map", "--ask", "where", "does", "an", "enemy", "attack")
        self.assertTrue(out.startswith("src/enemy.py:4-7 def attack"), out)
        self.assertIn("called by begin_level", out)
        self.assertLess(len(self.good("map", "--ask", "part", "value", "--budget", "200")), 1100)
        self.assertIn("finds nothing", self.good("map", "--ask", "zebra"))

    def test_only_the_asked_part_is_shown(self):
        out = self.good("map", "--show", "Health.take", "src/enemy.py:11")
        self.assertIn("2\t    def take(self, amount):", out)
        self.assertIn("def aim(target)", out)
        self.assertNotIn("heal", out.split("def aim")[0].split("\n", 1)[1])

    def test_a_name_of_a_library_is_no_link(self):
        for n in range(8):
            self.put(f"src/other{n}.py", f"import tool\n\n\ndef run{n}():\n    return tool.aim(1)\n")
        self.assertNotIn("run1", self.good("map", "aim"))


class Reading(Project):
    before = CODE

    def look(self, command, session="s1", tool="Bash", **data):
        out = self.hook("PreToolUse", session, tool_name=tool, tool_input=data or {"command": command})
        return out and out["hookSpecificOutput"]["permissionDecisionReason"]

    def test_a_whole_long_file_gives_its_parts_first_and_once(self):
        said = self.look("cat src/long.py")
        self.assertIn("def part0", said)
        self.assertLess(len(said), 3600)
        self.assertIsNone(self.look("cat src/long.py"))
        self.assertIn("def part0", self.look("", "s2", "Read", file_path=str(self.root / "src/long.py")))
        self.assertIsNone(self.look("", "s3", "Read", file_path=str(self.root / "src/long.py"), limit=40))
        for command in ("cat src/health.py", "cat src/long.py | head -20", "sed -n '1,20p' src/long.py", "cat > src/long.py <<'E'\nx\nE", "cat src/long.py > copy.py", "cat missing.py"):
            self.assertIsNone(self.look(command, "s4"), command)

    def test_many_short_lines_are_no_reason_to_step_in(self):
        self.put("src/thin.py", "x = 1\n" * 900)
        self.assertIsNone(self.look("cat src/thin.py"))
        self.assertIsNone(self.look("", "s2", "Read", file_path=str(self.root / "src/thin.py")))

    def test_a_search_through_the_project_gets_the_answer_of_the_map(self):
        said = self.look("grep -rn \"Health\" src")
        self.assertIn("class Health: src/health.py:1-7", said)
        self.assertIsNone(self.look("grep -rn \"Health\" src"))
        self.assertIn("class Health", self.look("", "s2", "Grep", pattern="Health", output_mode="content"))
        for command in ("grep -rln Health src", "grep -rn Health src | head", "grep -rn 'some words' src", "grep -n Health src/health.py", "git log | grep Health", "rg Zebra"):
            self.assertIsNone(self.look(command, "s5"), command)

    def test_it_ends_after_some_times_and_can_be_switched_off(self):
        for name in ("Health", "attack", "take"):
            self.look(f"git grep -n {name}")
        self.assertIsNone(self.look("git grep -n publish"))
        self.good("check")
        self.put("Brain/project.json", self.text("Brain/project.json").replace('"reading": true', '"reading": false'))
        self.assertIsNone(self.look("cat src/long.py", "s9"))
        self.assertTrue((self.root / "Brain/.state/reading/s9.full").is_file())

    def test_patterns_are_understood(self):
        def asked(command):
            return read_guard.searched({"tool_name": "Bash", "tool_input": {"command": command}})
        self.assertEqual(asked("cd x && grep -rn 'Health' src"), ["Health"])
        self.assertEqual(asked("rg -n Health src"), ["Health"])
        self.assertEqual(asked("grep -rn 'One\\|Two' src"), ["One\\|Two"])
        self.assertEqual(read_guard.known_names(".", "Alpha\\|\\bBravo\\b|a b"), ["Alpha", "Bravo"])
