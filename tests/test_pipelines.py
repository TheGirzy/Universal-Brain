import json
import os
import re
import unittest

from tests.base import Project

STEP = "import sys\nfrom pathlib import Path\nPath('out').mkdir(exist_ok=True)\nPath('out', sys.argv[1] + '.txt').write_text(sys.argv[2])\n"
CHECK = "import sys\nfrom pathlib import Path\nsys.exit(Path('out', sys.argv[1] + '.txt').read_text() != sys.argv[2])\n"


class Pipelines(Project):
    def pipeline(self, name="write-label", **more):
        facts = {"description": "Write a label file for a product. Use when a product needs a new label.",
                 "inputs": {"name": {"about": "name of the product", "example": "lamp"}, "text": {"about": "what it says", "default": "new", "example": "new"}},
                 "steps": [{"name": "write", "run": ["python", "{here}/write.py", "{name}", "{text}"]}], "makes": ["out/{name}.txt"],
                 "checks": [{"name": "text is right", "run": ["python", "{here}/check.py", "{name}", "{text}"]}], **more}
        self.put(f"Brain/pipelines/{name}/pipeline.json", json.dumps(facts, indent=2))
        self.put(f"Brain/pipelines/{name}/write.py", STEP)
        self.put(f"Brain/pipelines/{name}/check.py", CHECK)

    def test_a_run_makes_and_checks_the_result(self):
        self.pipeline()
        out = self.good("pipeline", "run", "write-label", "name=big lamp", "text=a \"b\" $c & d")
        self.assertEqual(self.text("out/big lamp.txt"), 'a "b" $c & d')
        self.assertLess(len(out), 600)
        self.assertIn("write-label", self.good("pipeline"))
        self.assertIn("name of the product", self.good("pipeline", "show", "write-label"))

    def test_a_dry_run_changes_nothing(self):
        self.pipeline()
        out = self.good("pipeline", "run", "write-label", "name=lamp", "--dry")
        self.assertIn("write.py lamp new", out)
        self.assertFalse((self.root / "out").exists())

    def test_wrong_input_is_refused_before_anything_runs(self):
        self.pipeline(inputs={"name": {"about": "n", "pattern": "[a-z]+", "example": "lamp"}, "text": {"about": "t", "choices": ["new", "old"], "example": "new"}})
        for given, words in ((["name=lamp"], "text"), (["name=LAMP", "text=new"], "[a-z]+"), (["name=lamp", "text=x"], "old"), (["name=lamp", "text=new", "size=3"], "size"), (["lamp"], "name=value")):
            with self.subTest(given):
                self.assertIn(words, self.bad("pipeline", "run", "write-label", *given))
        self.assertIn("no pipeline", self.bad("pipeline", "run", "other"))
        self.assertFalse((self.root / "out").exists())
        self.pipeline("second", inputs={"name": {"about": "n", "example": "a"}, "text": {"about": "t", "example": "b"}, "file": {"about": "f", "path": True, "example": "src/a.py"}})
        self.assertIn("file", self.bad("pipeline", "run", "second", "name=a", "text=b", "file=none.txt"))
        self.assertIn("outside", self.bad("pipeline", "run", "second", "name=a", "text=b", "file=../x"))
        self.assertIn("starts with", self.bad("pipeline", "run", "second", "name=--all", "text=b", "file=src/a.py"))

    def test_it_stops_at_the_first_fault_and_can_go_on_from_there(self):
        self.pipeline(steps=[{"name": "first", "run": ["python", "-c", "open('count','a').write('x')"]}, {"name": "second", "run": ["python", "-c", "import os,sys; print('the reason'); sys.exit(not os.path.exists('ready'))"]},
                             {"name": "third", "run": ["python", "{here}/write.py", "{name}", "{text}"]}])
        out = self.bad("pipeline", "run", "write-label", "name=lamp")
        for words in ("second", "the reason", "--from second"):
            self.assertIn(words, out)
        self.assertFalse((self.root / "out").exists())
        self.put("ready", "")
        self.good("pipeline", "run", "write-label", "name=lamp", "--from", "second")
        self.assertEqual(self.text("count"), "x")

    def test_a_missing_result_a_failed_check_and_a_step_that_hangs_are_faults(self):
        self.pipeline(makes=["other/{name}.txt"])
        self.assertIn("other/lamp.txt", self.bad("pipeline", "run", "write-label", "name=lamp"))
        self.pipeline(checks=[{"name": "impossible", "run": ["python", "-c", "raise SystemExit(2)"]}])
        self.assertIn("impossible", self.bad("pipeline", "run", "write-label", "name=lamp"))
        self.pipeline(steps=[{"name": "slow", "run": ["python", "-c", "import time; time.sleep(60)"], "minutes": 0.02}])
        self.assertIn("slow", self.bad("pipeline", "run", "write-label", "name=lamp"))
        self.pipeline(steps=[{"name": "gone", "run": ["no-such-program-here"]}])
        self.assertIn("no-such-program-here", self.bad("pipeline", "run", "write-label", "name=lamp"))

    def test_an_old_result_is_no_result(self):
        self.pipeline(steps=[{"name": "nothing", "run": ["python", "-c", "pass"]}], checks=[])
        self.put("out/lamp.txt", "old")
        os.utime(self.root / "out/lamp.txt", (1000, 1000))
        self.assertIn("not renewed", self.bad("pipeline", "run", "write-label", "name=lamp"))

    def test_an_input_with_more_values(self):
        self.pipeline(inputs={"files": {"about": "files", "many": True, "example": "src/a.py"}}, makes=["list"], checks=[], steps=[{"name": "list", "run": ["python", "-c", "import sys; open('list','w').write('|'.join(sys.argv[1:]))", "{files}"]}])
        self.good("pipeline", "run", "write-label", "files=src/a.py", "files=src/b.py")
        self.assertEqual(self.text("list"), "src/a.py|src/b.py")

    def test_what_cannot_be_undone_needs_a_yes(self):
        self.pipeline(needs_yes="puts the label online")
        self.assertIn("puts the label online", self.bad("pipeline", "run", "write-label", "name=lamp"))
        self.assertFalse((self.root / "out").exists())
        self.good("pipeline", "run", "write-label", "name=lamp", "--yes")

    def test_a_pipeline_cannot_delete_the_project(self):
        self.pipeline(steps=[{"name": "clean", "run": ["rm", "-rf", "{text}"]}])
        out = self.bad("pipeline", "run", "write-label", "name=lamp", "text=.")
        self.assertIn("Only a person", out)
        self.assertTrue((self.root / "src/a.py").is_file())

    def test_faults_in_a_pipeline_are_found(self):
        for more, words in (({"description": ""}, "description"), ({"steps": []}, "steps"), ({"steps": [{"name": "a", "run": "rm x"}]}, "list"), ({"steps": [{"name": "a", "run": ["python", "{here}/none.py"]}]}, "none.py"),
                            ({"steps": [{"name": "a", "run": ["python", "{unknown}"]}]}, "unknown"), ({"inputs": {"name": {}}}, "about"), ({"makes": [], "checks": []}, "makes"), ({"inputs": {"name": {"about": "x", "pattern": "[", "example": "a"}, "text": {"about": "t", "example": "a"}}}, "pattern")):
            with self.subTest(words):
                self.pipeline(**more)
                self.assertIn(words, self.bad("doctor"))
                self.assertIn(words, self.bad("pipeline", "check"))
        self.pipeline()
        self.good("doctor")
        self.good("pipeline", "check")
        self.put("Brain/pipelines/write-label/pipeline.json", "{")
        self.assertIn("write-label", self.bad("doctor"))
        self.assertNotIn("Traceback", self.brain("pipeline")[1])

    def test_a_new_one_starts_from_an_example_that_runs(self):
        self.good("pipeline", "new", "make-thumbs", "--about", "Make small pictures. Use when pictures are added.")
        self.assertIn("make-thumbs", self.good("pipeline"))
        self.good("pipeline", "check", "make-thumbs")
        self.assertIn("exists", self.bad("pipeline", "new", "make-thumbs", "--about", "x"))
        self.assertIn("lowercase", self.bad("pipeline", "new", "../x", "--about", "x"))

    def test_agents_hear_about_a_pipeline_that_fits(self):
        self.assertNotIn("ipeline", self.good("start", self.add("Write a label for the new product"), "--agent", "a", "--approved"))
        self.pipeline()
        self.assertIn("pipeline run write-label", self.good("start", self.add("Write a label for the red product"), "--agent", "a", "--approved"))
        self.assertNotIn("write-label", self.good("start", self.add("Repair the login screen"), "--agent", "a", "--approved"))
        self.assertIn("write-label", self.good("hello", "--agent", "b"))

    def script(self, path, body, session="s1"):
        out = self.hook("PreToolUse", session, tool_name="Write", tool_input={"file_path": str(path), "content": body})
        return out["hookSpecificOutput"]["permissionDecisionReason"] if out else ""

    def test_the_third_script_for_the_same_work_asks_for_a_pipeline_once(self):
        body = "import json\nfrom pathlib import Path\nrows = []\nfor picture in Path('{}').glob('*.png'):\n    size = picture.stat().st_size\n    rows.append(dict(name=picture.name, size=size, folder=picture.parent.name))\nPath('{}').write_text(json.dumps(rows, indent=2))\n"
        temp = self.base / "scratch"
        self.assertEqual(self.script(temp / "list_a.py", body.format("art", "a.json")), "")
        self.assertEqual(self.script(temp / "list_a.py", body.format("art", "a2.json")), "")
        self.assertEqual(self.script(temp / "other.py", "import socket\nserver = socket.socket()\nserver.bind(('localhost', 80))\nserver.listen()\nclient, address = server.accept()\nclient.sendall(b'hello')\nclient.close()\nserver.close()\n"), "")
        self.assertEqual(self.script(temp / "list_b.py", body.format("icons", "b.json"), "s2"), "")
        said = self.script(temp / "list_c.py", body.format("maps", "c.json"), "s3")
        for words in ("pipeline", "list_a.py", "list_b.py"):
            self.assertIn(words, said)
        self.assertEqual(self.script(temp / "list_c.py", body.format("maps", "c.json"), "s3"), "")
        self.assertEqual(self.script("src/list_d.py", body.format("maps", "d.json"), "s4"), "")

    def test_a_script_for_which_a_pipeline_exists_is_sent_there_once(self):
        self.pipeline()
        said = self.script(self.base / "scratch/write_product_label.py", "print('x')\n")
        self.assertIn("pipeline run write-label", said)
        self.assertEqual(self.script(self.base / "scratch/write_product_label.py", "print('x')\n"), "")

    def test_code_typed_in_a_command_counts_too(self):
        body = "python - <<'E'\nimport json\nfrom pathlib import Path\nrows = []\nfor picture in Path('{}').glob('*.png'):\n    size = picture.stat().st_size\n    rows.append(dict(name=picture.name, size=size, folder=picture.parent.name))\nPath('{}').write_text(json.dumps(rows, indent=2))\nE"
        said = [self.hook("PreToolUse", f"s{n}", tool_name="Bash", tool_input={"command": body.format(n, n)}) for n in range(3)]
        self.assertEqual(said[:2], [None, None])
        self.assertIn("pipeline", said[2]["hookSpecificOutput"]["permissionDecisionReason"])

    def test_the_advice_is_a_setting(self):
        facts = json.loads(self.text("Brain/project.json"))
        self.assertIs(facts["guards"]["pipelines"], True)
        facts["guards"]["pipelines"] = False
        self.put("Brain/project.json", json.dumps(facts))
        self.pipeline()
        self.assertEqual(self.script(self.base / "scratch/write_product_label.py", "print('x')\n"), "")

    def test_the_hub_shows_them(self):
        self.pipeline()
        self.good("hub", "--make") if re.search(r"--make", self.brain("hub", "-h")[1]) else None
        code = "import sys; sys.path.insert(0,'Brain/tools'); import hub; print([p['name'] for p in hub.knowledge(hub.ROOT)['pipelines']])"
        import sys as system
        from tests.base import call
        self.assertIn("write-label", call([system.executable, "-c", code], self.root)[1])

    def test_one_faulty_pipeline_leaves_the_others_and_the_work_alone(self):
        self.pipeline()
        number = self.add("Export the widget report again")
        for inputs in ([1], None, 5, "x", True, {"a": 1}, {"a": None}):
            self.put("Brain/pipelines/widget-report/pipeline.json", json.dumps({"description": "Export the widget report. Use when needed.", "inputs": inputs, "steps": []}))
            with self.subTest(inputs):
                self.assertIn("write-label", self.good("pipeline"))
                self.assertNotIn("Traceback", self.bad("pipeline", "show", "widget-report"))
        self.assertNotIn("Traceback", self.good("start", number, "--agent", "a", "--approved"))
        self.put("Brain/pipelines/write-label/pipeline.json", "\ufeff" + self.text("Brain/pipelines/write-label/pipeline.json"))
        self.good("pipeline", "check", "write-label")

    def test_more_faults_are_found_before_a_run(self):
        ok = {"name": {"about": "n", "example": "a"}, "text": {"about": "t", "example": "b"}}
        for more, words in (({"inputs": {**ok, "text": {"about": "t", "choices": 5}}}, "choices"), ({"inputs": {**ok, "text": {"about": "t", "choices": ["a"], "default": "b"}}}, "default"),
                            ({"inputs": {**ok, "text": {"about": "t", "path": True, "default": "../x"}}}, "outside"), ({"makes": ["{other}.txt"]}, "other"), ({"makes": ["src/**x/*"]}, "**"),
                            ({"steps": [{"name": "a", "run": ["python"], "minutes": 1e308}]}, "minutes")):
            with self.subTest(words):
                self.pipeline(**more)
                self.assertIn(words, self.bad("pipeline", "check"))

    def test_going_on_after_a_repair_still_wants_a_new_result(self):
        self.pipeline(steps=[{"name": "one", "run": ["python", "-c", "pass"]}, {"name": "two →", "run": ["python", "-c", "import os,sys; sys.exit(not os.path.exists('ready'))"]}], checks=[])
        self.put("out/lamp.txt", "old")
        os.utime(self.root / "out/lamp.txt", (1000, 1000))
        out = self.bad("pipeline", "run", "write-label", "name=lamp", "text=http://a?x=1&y=2")
        self.assertIn("'text=http://a?x=1&y=2' --from 'two →'", out)
        self.put("ready", "")
        self.assertIn("not renewed", self.bad("pipeline", "run", "write-label", "name=lamp", "--from", "two →"))

    @unittest.skipUnless(os.name == "nt", "batch files are of Windows")
    def test_a_batch_file_starts_and_its_input_stays_an_input(self):
        self.pipeline(steps=[{"name": "show", "run": ["{here}/show.cmd", "{text}"]}], makes=["out.txt"], checks=[])
        self.put("Brain/pipelines/write-label/show.cmd", "@echo %1> out.txt\r\n")
        self.good("pipeline", "run", "write-label", "name=a", "text=hello")
        self.assertIn("batch", self.bad("pipeline", "run", "write-label", "name=a", "text=a&echo.INJECTED"))

    def test_different_work_in_the_same_frame_is_left_alone(self):
        frame = "import argparse\nimport json\nfrom pathlib import Path\nparser = argparse.ArgumentParser()\nparser.add_argument('file')\nargs = parser.parse_args()\ndata = json.loads(Path(args.file).read_text(encoding='utf-8'))\n{}\n"
        for name, rest in (("prices", "total = sum(item['price'] * item['amount'] for item in data)\nprint(total)"), ("users", "active = {user['mail'] for user in data if user['active']}\nprint(len(active))"), ("errors", "found = [line for line in data if 'error' in line.lower()]\nprint(found)")):
            self.assertEqual(self.script(self.base / f"scratch/{name}.py", frame.format(rest), name), "")
        body = "export class {0} {{\n  private items = new Map();\n  render(target) {{ target.append(this.build()); this.bind(target); this.refresh(); }}\n  refresh() {{ this.items.forEach(item => item.update()); this.notify(); }}\n}}\n"
        for name in ("Login", "Cart", "Menu"):
            self.assertEqual(self.script(f"src/scripts/{name}.ts", body.format(name)), "")

    def test_the_same_code_typed_again_in_one_session_counts(self):
        body = "python - <<'E'\nfrom PIL import Image\npicture = Image.open('{0}.png')\nwidth, height = picture.size\nsmall = picture.resize((width // 2, height // 2), Image.LANCZOS)\ncanvas = Image.new('RGBA', (256, 256))\ncanvas.paste(small, (10, 10))\ncanvas.save('{0}_small.png')\nE"
        said = [self.hook("PreToolUse", tool_name="Bash", tool_input={"command": body.format(n)}) for n in ("a", "b", "c")]
        self.assertEqual(said[:2], [None, None])
        self.assertIn("pipeline", said[2]["hookSpecificOutput"]["permissionDecisionReason"])
