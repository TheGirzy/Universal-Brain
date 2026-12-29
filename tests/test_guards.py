import hashlib
import json
import re

from tests.base import Project

ALL = "3d-art,audio,design,unity"


class Settings(Project):
    def settings(self, **values):
        found = json.loads(self.text("Brain/project.json"))
        guards = {**found["guards"], **values.pop("guards", {})}
        self.put("Brain/project.json", json.dumps({**found, **values, "guards": guards}))

    def stage(self, **files):
        for name, text in files.items():
            self.put(name, text)
        self.git("add", "-A")


class LargeFiles(Settings):
    def pointer(self, text, stored=True):
        data = text.encode()
        name = hashlib.sha256(data).hexdigest()
        if stored:
            path = self.root / ".git/lfs/objects" / name[:2] / name[2:4] / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        return f"version https://git-lfs.github.com/spec/v1\noid sha256:{name}\nsize {len(data)}\n"

    def commit_pointer(self, name, text, stored=True):
        self.put(name, self.pointer(text, stored))
        self.git("add", "-A")
        self.put(name, text)

    def test_a_kept_line_in_a_large_file_is_seen(self):
        self.settings(keep=[{"id": "fast", "file": "data/world.asset", "pattern": "^fast: 1$", "why": "Faster"}])
        self.commit_pointer("data/world.asset", "fast: 1\nsize: 2\n")
        self.git("commit", "-qnm", "x")
        self.commit_pointer("data/world.asset", "fast: 1\nsize: 3\n")
        self.good("pre-commit")
        self.commit_pointer("data/world.asset", "fast: 0\nsize: 3\n")
        self.assertIn("[fast] is gone", self.bad("pre-commit"))

    def test_a_large_file_that_is_not_here_accuses_nobody(self):
        self.settings(keep=[{"id": "fast", "file": "data/world.asset", "pattern": "^fast: 1$", "why": "Faster"}])
        self.commit_pointer("data/world.asset", "fast: 1\n", stored=False)
        self.git("commit", "-qnm", "x")
        self.put("data/world.asset", self.pointer("fast: 1\nsize: 9\n", stored=False))
        self.git("add", "-A")
        self.good("pre-commit")

    def test_a_renamed_large_file_is_the_same_file(self):
        self.settings(guards={"tests": True})
        for stored in (True, False):
            with self.subTest(stored):
                old = "a = 1  # old\n" + "".join(f"b{n} = {n}\n" for n in range(8)) + "\n\ndef go():\n    return 1\n"
                self.commit_pointer(f"src/x{stored}.py", old, stored)
                self.git("commit", "-qnm", "x")
                self.git("rm", "-qf", f"src/x{stored}.py")
                self.commit_pointer(f"src/y{stored}.py", old.replace("b3 = 3", "b3 = 4"))
                self.good("pre-commit")
                self.git("commit", "-qnm", "x")

    def test_a_new_file_beside_a_deleted_large_one_is_judged(self):
        self.commit_pointer("src/old.py", "a = 1\n", False)
        self.git("commit", "-qnm", "x")
        self.git("rm", "-qf", "src/old.py")
        self.put("src/new.py", "b = 1  # hello\n")
        self.git("add", "-A")
        self.assertIn("added comment: # hello", self.bad("pre-commit"))

    def test_another_store_is_known(self):
        self.git("config", "lfs.storage", "big")
        data = "a = 1  # why\n"
        pointer = self.pointer(data)
        (self.root / ".git/lfs").rename(self.root / ".git/big")
        self.put("src/big.py", pointer)
        self.git("add", "-A")
        self.assertIn("added comment: # why", self.bad("pre-commit"))

    def test_comments_and_copies_in_large_files_are_seen(self):
        self.commit_pointer("src/big.py", "a = 1  # why\n")
        self.assertIn("added comment: # why", self.bad("pre-commit"))
        code = "".join(f"value_{n} = compute_the_value(first_{n}, second_{n})\n" for n in range(12))
        self.settings(guards={"tests": False})
        self.commit_pointer("src/big.py", code)
        self.git("commit", "-qnm", "x")
        self.commit_pointer("src/twin.py", code + "extra = 1\n")
        self.assertIn("is the same code as", self.bad("pre-commit"))


class EngineTools(Settings):
    def use(self, tool, **data):
        out = self.hook("PreToolUse", "s1", tool_name=tool, tool_input=data)
        return out and out["hookSpecificOutput"]["permissionDecisionReason"]

    def test_a_script_made_through_an_engine_tool_has_no_comments(self):
        self.settings(guards={"skills": False})
        bad, good = "class A {\n  // why\n}\n", "class A {\n}\n"
        for tool, data in (("mcp__UnityMCP__create_script", {"path": "Assets/A.cs", "contents": bad}),
                           ("mcp__UnityMCP__manage_script", {"action": "create", "name": "A", "path": "Assets/Scripts", "contents": bad}),
                           ("mcp__UnityMCP__apply_text_edits", {"uri": "mcpforunity://path/Assets/A.cs", "edits": [{"startLine": 1, "newText": bad}]}),
                           ("mcp__UnityMCP__script_apply_edits", {"name": "A", "path": "Assets", "edits": [{"op": "replace_method", "replacement": bad}]}),
                           ("mcp__UnityMCP__manage_script", {"action": "create", "name": "A", "path": "Assets/Acme.Game", "contents": bad}),
                           ("mcp__UnityMCP__batch_execute", {"commands": [{"tool": "create_script", "params": {"path": "Assets/A.cs", "contents": bad}}]}),
                           ("mcp__UnityMCP__apply_text_edits", {"uri": "Assets/A.cs", "edits": json.dumps([{"newText": bad}])}),
                           ("mcp__UnityMCP__manage_shader", {"action": "create", "name": "A", "path": "Assets", "contents": bad}),
                           ("mcp__fs__write_file", {"path": "a.go", "content": bad}),
                           ("mcp__fs__write_file", {"path": "a.CS", "content": bad}),
                           ("mcp__godot__write_script", {"file_path": "res://player.gd", "content": "# why\n"})):
            with self.subTest(tool):
                self.assertIn("why", self.use(tool, **data) or "")
                clean = json.loads(json.dumps(data).replace(json.dumps(json.dumps(bad))[1:-1], json.dumps(json.dumps(good))[1:-1]).replace(json.dumps(bad)[1:-1], json.dumps(good)[1:-1]).replace("# why", "x = 1"))
                self.assertIsNone(self.use(tool, **clean))

    def test_a_tool_that_writes_no_script_passes(self):
        self.settings(guards={"skills": False})
        self.assertIsNone(self.use("mcp__UnityMCP__manage_script", action="read", name="A", path="Assets"))
        self.assertIsNone(self.use("mcp__chat__send", path="notes.md", text="# Title"))
        self.assertIsNone(self.use("mcp__x__run", code="// no file"))
        self.assertIsNone(self.use("mcp__fs__search_files", path="src/a.py", text="# why"))
        self.assertIsNone(self.use("mcp__sentry__getSource", file="src/a.py", code="# why"))
        self.assertIsNone(self.use("mcp__chat__post", file="src/a.py", text="# Title"))
        self.assertIsNone(self.use("mcp__github__create_or_update_file", owner="o", repo="other", path="src/a.py", content="# why"))

    def test_a_comment_that_was_there_already_is_not_new(self):
        self.settings(guards={"skills": False})
        self.put("Assets/A.cs", "class A {\n  // old\n}\n")
        self.assertIsNone(self.use("mcp__UnityMCP__apply_text_edits", uri="Assets/A.cs", edits=[{"newText": "  // old\n  int a;\n"}]))

    def test_a_claimed_script_is_closed_for_engine_tools_too(self):
        self.settings(guards={"skills": False}, approval_before_start=False)
        self.put("Assets/A.cs", "class A {\n}\n")
        ident = self.add()
        self.good("start", ident, "--task", "t", "--agent", "other", "--session", "s9", "--files", "Assets/A.cs")
        for tool, data in (("create_script", {"path": "Assets/A.cs", "contents": "class A {\n}\n"}), ("delete_script", {"uri": "mcpforunity://path/Assets/A.cs"}),
                           ("manage_script", {"action": "delete", "name": "A", "path": "Assets"}), ("move_file", {"source": "Assets/A.cs", "destination": "x/A.cs"}), ("move_file", {"source": "x/A.cs", "destination": "Assets/A.cs"}), ("delete_file", {"path": "Assets/A.cs"}), ("apply_text_edits", {"uri": f"file:///{self.root.as_posix().lstrip('/').replace(' ', '%20')}/Assets/A.cs", "edits": [{"newText": "x"}]}),
                           ("script_apply_edits", {"name": "A", "path": "Assets", "edits": [{"op": "delete_method", "methodName": "B"}]})):
            with self.subTest(tool):
                self.assertIn("is claimed by other", self.use(f"mcp__UnityMCP__{tool}", **data) or "")
        self.assertIsNone(self.use("mcp__UnityMCP__manage_script", action="read", name="A", path="Assets"))
        self.assertIsNone(self.use("mcp__UnityMCP__validate_script", uri="Assets/A.cs"))


class Limits(Settings):
    code = "".join(f"value_{n} = compute_the_value(first_{n}, second_{n})\n" for n in range(12))

    def test_the_limits_of_the_duplicate_guard_can_be_set(self):
        self.settings(guards={"tests": False})
        self.stage(**{"src/one.py": self.code, "src/two.py": self.code})
        self.assertIn("is the same code as", self.bad("pre-commit"))
        for limits in ({"lines": 20}, {"characters": 5000}, {"skip": ["src/two.py"]}, {"only": ["app/**"]}):
            with self.subTest(limits):
                self.settings(duplicates=limits)
                self.git("add", "-A")
                self.good("pre-commit")
        self.settings(duplicates={"lines": 12, "only": ["src/**"]})
        self.git("add", "-A")
        self.bad("pre-commit")

    def test_a_wrong_limit_is_named(self):
        for wrong in ({"lines": 0}, {"lines": "ten"}, {"only": "src"}, {"line": 3}, []):
            with self.subTest(wrong):
                self.settings(duplicates=wrong)
                self.assertIn("duplicates", self.bad("doctor"))

    def test_work_of_others_can_be_named(self):
        self.stage(**{"kit/shop/one.py": "a = 1  # why\n" + self.code, "kit/shop/two.py": self.code + "def fresh():\n    return 1\n"})
        self.bad("pre-commit")
        self.settings(not_ours=["kit/**"])
        self.git("add", "-A")
        self.good("pre-commit")
        self.assertIsNone(self.hook("PreToolUse", "s1", tool_name="Write", tool_input={"file_path": str(self.root / "kit/new.py"), "content": "# why\n"}))


class SplitClasses(Settings):
    layers = {"core": {"folders": ["core"], "may_use": []}, "ui": {"folders": ["ui"], "may_use": ["core"]}}

    def test_a_class_in_three_or_more_files_is_seen(self):
        self.settings(layers=self.layers, guards={"tests": False})
        self.stage(**{f"ui/{n}/View{n}.cs": f"public partial class View {{\n  void Part{n}() {{ }}\n}}\n" for n in "ABC"})
        self.git("commit", "-qnm", "x")
        self.stage(**{"core/Base.cs": "public class Base {\n  View view;\n}\n"})
        self.assertIn("`View` is in layer ui", self.bad("pre-commit"))

    def test_each_way_to_use_a_split_class_is_seen(self):
        self.settings(layers=self.layers, guards={"tests": False})
        self.stage(**{f"ui/{n}/View{n}.cs": f"public partial class View {{\n  void Part{n}() {{ }}\n}}\n" for n in "ABC"})
        self.git("commit", "-qnm", "x")
        for body in ("Dictionary<int, View> l;", "bool Is(object o) { return o is View; }", "object As(object o) { return o as View; }"):
            with self.subTest(body):
                self.stage(**{"core/Base.cs": f"public class Base {{\n  {body}\n}}\n"})
                self.assertIn("`View` is in layer ui", self.bad("pre-commit"))
        self.stage(**{"core/Base.cs": "public class Base : IX, View {\n}\n"})
        self.assertIn("`View` is in layer ui", self.bad("pre-commit"))

    def test_other_things_with_the_same_name_accuse_nobody(self):
        self.settings(layers=self.layers, guards={"tests": False})
        self.stage(**{f"ui/{n}/View{n}.cs": f"public partial class View {{\n  void Part{n}() {{ }}\n}}\n" for n in "ABC"},
                   **{f"ui/{n}/Settings.cs": "public class Settings {\n}\n" for n in "abc"}, **{f"ui/{n}/Builder.java": "class Builder {\n}\n" for n in "abc"})
        self.git("commit", "-qnm", "x")
        self.stage(**{"core/Base.java": "import org.ext.Builder;\nclass Base {\n  Builder b;\n}\n", "core/Base.cs": "public class Base {\n  int View { get; set; }\n  Settings settings;\n}\n",
                      "core/Kind.cs": "public enum Kind { A, View }\n"})
        self.good("pre-commit")

    def test_a_name_that_is_also_allowed_accuses_nobody(self):
        self.settings(layers={**self.layers, "ui": {"folders": ["ui"], "may_use": []}}, guards={"tests": False})
        self.stage(**{f"{folder}/View.cs": "public class View {\n}\n" for folder in ("ui/a", "ui/b", "core/a")})
        self.git("commit", "-qnm", "x")
        self.stage(**{"core/b/Base.cs": "public class Base {\n  View view;\n}\n"})
        self.good("pre-commit")


class Skills(Settings):
    packs = ALL

    def chosen(self, *words):
        return re.findall(r"^Brain/skills/([\w-]+)/SKILL\.md", self.good("skills", *words), re.M)

    def test_only_the_skills_that_fit_are_named(self):
        for task, wanted in (("Make a low-poly 3D model of a lantern with a texture", {"3d-art-direction", "asset-production"}),
                             ("The footsteps sound too loud", {"sound-design"}),
                             ("New settings screen for the app interface", {"interface-design"}),
                             ("The game stutters, loading each frame is slow", {"performance"}),
                             ("Write automated tests for the save system", {"test-design"}),
                             ("Set up a CI pipeline for builds after a push", {"delivery-pipeline"}),
                             ("The monster boss needs a new attack", {"encounter-design"}),
                             ("The lobby room looks empty and too dark", {"environment-art-review"}),
                             ("Add a poster for the summer sale", {"visual-design"}),
                             ("Refactor the inventory class into smaller parts", {"architecture"}),
                             ("Add volume slider to options menu", {"interface-design"}),
                             ("Music loops with a click", {"sound-design"}),
                             ("Rename a function that many files use", {"find-code"}),
                             ("Import the FBX with its rig", {"asset-production"}),
                             ("Zombie gets stuck behind doors", {"encounter-design"})):
            with self.subTest(task):
                found = self.chosen(*task.split())
                self.assertTrue(wanted <= set(found), found)
                self.assertLessEqual(len(found), 3)

    def test_everyday_words_choose_no_wrong_skill(self):
        for task in ("Add dark mode", "Maintenance mode for the shop", "Fix a crash when the CSV export has no rows", "User can upload a profile picture", "Merge the customer tables in the database",
                     "Speed limit is wrong in the traffic report", "Fix broken links on the about page", "Change the price of the product", "Prepare the maths test for class 4", "Print the menu card",
                     "Screen the candidates for the job", "Import customers from an Excel file", "Import a model from the ORM package", "The unit price in the import is wrong", "Compile the test results of the blood samples",
                     "Write the scene where Anna meets her brother", "Add new items to the invoice", "Noise in the sensor data"):
            with self.subTest(task):
                self.assertEqual(self.chosen(*task.split()), [])
        self.assertEqual(self.chosen("Create", "an", "interface", "for", "the", "storage", "backend"), ["architecture"])
        self.assertEqual(self.chosen("Menu", "does", "not", "close", "on", "mobile"), ["interface-design"])
        self.assertEqual(self.chosen("The", "app", "takes", "10", "seconds", "to", "start"), ["performance"])
        self.assertEqual(self.chosen("Push", "my", "branch"), ["git-integration"])

    def test_nothing_fits_gives_names_and_no_guess(self):
        out = self.good("skills", "Correct", "the", "opening", "hours")
        self.assertNotIn("/SKILL.md", out)
        self.assertIn("performance", out)

    def test_the_files_choose_too(self):
        self.put("Assets/Scripts/Door.cs", "class Door {\n}\n")
        for files in ("Assets/Scripts/Door.cs", "Assets/Scripts", "Assets/Scripts/**"):
            self.assertIn("unity-work", self.chosen("Repair", "the", "door", "--files", files))

    def test_a_start_names_the_few_skills(self):
        self.settings(approval_before_start=False)
        ident = self.add("The footsteps sound too loud")
        out = self.good("start", ident, "--task", "t", "--agent", "a")
        self.assertIn("Brain/skills/sound-design/SKILL.md", out)
        self.assertLessEqual(out.count("/SKILL.md"), 3)
        ident = self.add("Colours of the leaflet", "--skills", "visual-design")
        out = self.good("start", ident, "--task", "u", "--agent", "a")
        self.assertEqual(re.findall(r"skills/([\w-]+)/SKILL", out), ["visual-design"])

    def test_a_skill_can_be_switched_off(self):
        self.settings(skills_off=["encounter-design"])
        self.good("sync")
        self.assertFalse((self.root / ".claude/skills/encounter-design").exists())
        self.assertNotIn("encounter-design", self.text("Brain/skills/INDEX.md"))
        self.assertNotIn("encounter-design", self.chosen("The", "monster", "boss", "attack"))
        self.good("doctor")
        self.settings(skills_off=["no-such-skill"])
        self.assertIn("no-such-skill", self.bad("doctor"))

    def test_the_rules_send_nobody_to_the_whole_index(self):
        for name in ("AGENTS.md", "Brain/RULES.md"):
            self.assertIn("brain.py skills", self.text(name))
            self.assertNotIn("INDEX.md", self.text(name))

    def test_a_skill_may_say_why_it_has_no_trigger(self):
        self.put("Brain/skills/own/SKILL.md", "---\nname: own\ndescription: Our own way\n---\n# Own\n")
        self.put("Brain/skills/own/trigger.txt", "none;;Starts as text\n")
        self.good("sync")
        self.good("doctor")
        self.put("Brain/skills/own/trigger.txt", "none;;\n")
        self.assertIn("needs a reason", self.bad("doctor"))


class WrongSettings(Settings):
    def test_wrong_settings_are_named_and_stop_no_work(self):
        good = self.text("Brain/project.json")
        for name, value in (("guards", None), ("guards", []), ("map_skip", 3), ("map_skip", [3]), ("recall", ["C:/some/folder"]), ("recall", ["../x"]), ("work_folders", "x"), ("not_ours", 3), ("skills_off", {}), ("duplicates", None)):
            with self.subTest(name=name, value=value):
                self.put("Brain/project.json", json.dumps({**json.loads(good), name: value}))
                self.assertIn(name, self.bad("doctor"))
                self.good("recall", "door")
                self.hook("SessionStart", source="startup")
                self.edit("src/a.py")
                self.git("add", "-A")
                self.assertNotIn("Traceback", self.brain("pre-commit")[1])


class OwnPlaces(Settings):
    def test_older_work_folders_count_as_work_and_are_searched(self):
        self.settings(approval_before_start=False, work_folders=["old/work"], recall=["docs/lessons.md"])
        ident = self.add()
        self.good("start", ident, "--task", "old-task", "--agent", "a")
        claims = json.loads(self.text("Brain/.state/claims.json"))
        claims["claims"][ident]["since"] = "2020-01-01 10:00"
        self.put("Brain/.state/claims.json", json.dumps(claims))
        self.assertIn("last sign of work 2020-01-01", self.good("active"))
        self.put("old/work/old-task/STATE.md", "The zebra crossing is repaired.\n")
        self.put("docs/lessons.md", "A giraffe needs a high door.\n")
        self.assertNotIn("last sign of work 2020-01-01", self.good("active"))
        self.assertIn("old/work/old-task/STATE.md", self.good("recall", "zebra"))
        self.assertIn("docs/lessons.md", self.good("recall", "giraffe"))

    def test_the_project_adds_its_own_questions(self):
        self.put("Brain/tests/cases.json", json.dumps({"choice": [{"id": "P01", "answer": "A", "question": "Ours?", "options": {"A": "Yes", "B": "No"}}]}))
        self.good("eval", "prepare", self.base / "try")
        self.assertIn("**P01** Ours?", (self.base / "try/eval/TASKS.md").read_text(encoding="utf-8"))
