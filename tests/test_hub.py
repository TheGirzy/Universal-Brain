import json
import re
import shutil
import sys
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from tests.base import HOME, Project

sys.path.insert(0, str(HOME / "brain/tools"))
import hub
import options


class Page(Project):
    def setUp(self):
        super().setUp()
        self.said = self.good("hub", "--no-open")
        self.addCleanup(self.brain, "hub", "--stop")
        self.facts = json.loads(self.text("Brain/.state/hub/hub.json"))

    def ask(self, path, data=None, key=None, host=None):
        headers = {"X-Hub-Key": self.facts["key"] if key is None else key, **({"Host": host} if host else {})}
        request = urllib.request.Request(f"http://127.0.0.1:{self.facts['port']}{path}", json.dumps(data).encode() if data is not None else None, headers)
        try:
            with urllib.request.urlopen(request, timeout=20) as answer:
                return answer.status, answer.read().decode("utf-8")
        except urllib.error.HTTPError as error:
            with error:
                return error.code, error.read().decode("utf-8")

    def test_only_the_owner_of_the_key_on_this_computer_gets_in(self):
        for path, data in (("/api/state", None), ("/api/code", None), ("/", None), ("/api/setting", {"name": "share_live", "value": False}), ("/api/approve", {"ids": ["B001"]}), ("/api/stop", {})):
            self.assertEqual(self.ask(path, data, key="")[0], 403, path)
            self.assertEqual(self.ask(path, data, key="é")[0], 403, path)
            self.assertEqual(self.ask(path, data, host="evil.example")[0], 403, path)
        self.assertEqual(self.ask(f"/?key={self.facts['key']}", key="")[0], 200)
        self.assertEqual(self.ask(f"/?key={self.facts['key']}", host="evil.example")[0], 403)
        self.assertEqual(self.ask("/Brain/project.json")[0], 404)
        self.assertTrue(json.loads(self.text("Brain/project.json"))["share_live"])

    def test_the_map_answers_follows_new_code_and_refuses_unknown_parts(self):
        self.put("src/shop.py", "def sell(item):\n    return pay(item)\n\n\ndef pay(item):\n    return item\n")
        whole = json.loads(self.ask("/api/code")[1])
        self.assertEqual(whole["mark"], json.loads(self.ask("/api/code/mark")[1])["mark"])
        self.assertEqual(json.loads(self.ask("/api/code/find?q=sell")[1])["hits"][0]["file"], "src/shop.py")
        part = json.loads(self.ask("/api/code/part?path=src/shop.py&n=1")[1])
        self.assertEqual((part["title"], part["called"][0]["title"], part["code"]), ("pay", "sell", "def pay(item):\n    return item"))
        way = json.loads(self.ask("/api/code/way?a=sell&b=pay")[1])
        self.assertEqual([s["title"] for s in way["steps"]], ["sell", "pay"])
        for path, code in (("/part?path=../secret.py", 400), ("/part?path=src/shop.py&n=99", 400), ("/part?path=src/shop.py&n=x", 400), ("/way?a=sell&b=nowhere", 400), ("/other", 404)):
            self.assertEqual(self.ask(f"/api/code{path}")[0], code, path)
        self.put("src/later.py", "def refund():\n    return 1\n")
        deadline = time.time() + 15
        while json.loads(self.ask("/api/code/mark")[1])["mark"] == whole["mark"] and time.time() < deadline:
            time.sleep(0.5)
        self.assertIn("src/later.py", self.ask("/api/code")[1])

    def test_a_second_server_steps_aside_and_the_address_stays(self):
        self.good("hub", "--serve")
        self.assertEqual(json.loads(self.text("Brain/.state/hub/hub.json"))["port"], self.facts["port"])
        self.good("hub", "--stop")
        self.good("hub", "--no-open")
        self.assertEqual(json.loads(self.text("Brain/.state/hub/hub.json"))["port"], self.facts["port"])

    def test_a_setting_is_saved_and_a_wrong_one_is_refused(self):
        before = json.loads(self.text("Brain/project.json"))
        self.assertEqual(self.ask("/api/setting", {"name": "guards.duplicates", "value": False})[0], 200)
        self.assertEqual(self.ask("/api/setting", {"name": "autonomous.money", "value": "allow: at most 20 euro per run"})[0], 200)
        now = json.loads(self.text("Brain/project.json"))
        self.assertEqual({**before, "guards": {**before["guards"], "duplicates": False}, "autonomous": {**before["autonomous"], "money": "allow: at most 20 euro per run"}}, now)
        for name, value in (("autonomous.money", "allow"), ("best_practices_days", -1), ("best_practices_days", True), ("auto_update", 1), ("share_live", "yes"), ("checks", []), ("done_when", [""]), ("__class__", 1)):
            code, text = self.ask("/api/setting", {"name": name, "value": value})
            self.assertEqual(code, 400, name)
            self.assertIn("error", text)
        self.assertEqual(json.loads(self.text("Brain/project.json")), now)
        self.good("doctor")

    def test_it_shows_and_approves_work(self):
        item = self.add("<script>alert(1)</script> & a | pipe")
        state = json.loads(self.ask("/api/state")[1])
        self.assertEqual([(i["id"], i["status"]) for i in state["backlog"]["items"]], [(item, "open")])
        self.assertNotIn("<script>alert", self.ask(f"/?key={self.facts['key']}")[1])
        self.assertEqual(self.ask("/api/approve", {"ids": [item]})[0], 200)
        self.assertIn("approved", self.text("Brain/BACKLOG.md"))
        for ids in (["--help"], [], "B001", None):
            self.assertEqual(self.ask("/api/approve", {"ids": ids})[0], 400)
        self.assertIn("src/a.py", self.ask("/api/code")[1])

    def test_the_owner_changes_an_item(self):
        item = self.add("Change me")

        def now():
            return next(i for i in json.loads(self.ask("/api/state")[1])["backlog"]["items"] if i["id"] == item)

        for name, value in (("type", "feature"), ("priority", "high"), ("state", "approved"), ("state", "waits for owner"), ("state", "in progress"), ("state", "open")):
            code, text = self.ask("/api/item", {"id": item, name: value, "take_over": now()["agent"] == "owner"})
            self.assertEqual(code, 200, text)
            self.assertEqual(now()["status" if name == "state" else name], value)
        self.assertEqual(self.ask("/api/item", {"id": item, "state": "on hold", "reason": "--take-over\nlater (maybe)"})[0], 200)
        self.assertEqual((now()["status"], now()["reason"]), ("on hold", "--take-over later (maybe)"))
        before = self.text("Brain/BACKLOG.md")
        for wrong in ({"id": item}, {"id": "--help", "type": "bug"}, {"id": None, "type": "bug"}, {"id": item, "type": "x"}, {"id": item, "priority": ["high"]}, {"id": item, "state": "in progress (a, b, 2027-01-01 10:00)"}, {"id": item, "state": "on hold", "reason": 5}):
            code, text = self.ask("/api/item", wrong)
            self.assertEqual(code, 400, wrong)
            self.assertIn("error", text)
        self.assertEqual(self.text("Brain/BACKLOG.md"), before)
        self.assertEqual(self.ask("/api/item", {"id": item, "type": "bug"}, key="")[0], 403)
        self.good("start", item, "--agent", "codex", "--approved")
        code, text = self.ask("/api/item", {"id": item, "state": "approved"})
        self.assertEqual(code, 400)
        self.assertIn("codex", text)
        self.assertEqual(self.ask("/api/item", {"id": item, "state": "done", "take_over": True})[0], 200)
        state = json.loads(self.ask("/api/state")[1])["backlog"]
        self.assertEqual((state["items"], state["closed"][0]["id"], state["closed"][0]["type"]), ([], item, "feature"))
        self.good("check")

    def test_the_owner_adds_an_item(self):
        new = {"summary": "--state=x The save | button\nis broken", "type": "bug", "priority": "high", "where": "", "done_when": "It saves\n\nA test shows it", "approved": True}
        code, text = self.ask("/api/add", new)
        self.assertEqual(code, 200, text)
        made = json.loads(text)["state"]["backlog"]["items"][0]
        self.assertEqual({k: made[k] for k in ("type", "priority", "status", "summary", "by", "to", "done_when")},
                         {"type": "bug", "priority": "high", "status": "approved", "summary": "--state=x The save | button is broken", "by": "owner", "to": "anyone", "done_when": ["It saves", "A test shows it"]})
        code, text = self.ask("/api/add", {"summary": "The save button is broken again", "type": "bug", "priority": "low", "where": "src/a.py", "approved": False})
        self.assertIn(f"Looks like {made['id']}", json.loads(text)["said"])
        self.assertNotIn("--result", json.loads(text)["said"])
        self.assertEqual([i["status"] for i in json.loads(text)["state"]["backlog"]["items"]], ["approved", "open"])
        before = self.text("Brain/BACKLOG.md")
        for wrong in ({}, {**new, "summary": " \n"}, {**new, "summary": 5}, {**new, "type": "x"}, {**new, "priority": None}, {**new, "summary": "x" * 5000}, {**new, "where": ["a"]}):
            code, text = self.ask("/api/add", wrong)
            self.assertEqual(code, 400, str(wrong)[:80])
            self.assertIn("error", text)
        self.assertEqual(self.ask("/api/add", new, key="")[0], 403)
        self.assertEqual(self.text("Brain/BACKLOG.md"), before)
        self.good("check")

    def test_the_page_can_count_all_finished_items_per_category(self):
        done = self.text("Brain/BACKLOG-DONE.md").rstrip("\n")
        self.put("Brain/BACKLOG-DONE.md", done + "\n" + "".join(f"| B{n:03d} | {'bug' if n % 2 else 'feature'} | done | 2027-01-01 10:00 | Item {n} | x |\n" for n in range(1, 251)))
        state = json.loads(self.ask("/api/state")[1])["backlog"]
        self.assertEqual((state["closed_total"], sum(c["type"] == "bug" for c in state["closed"])), (250, 125))
        self.assertLess({"bug", "feature"}, set(state["choices"]["type"]))

    def test_the_owner_edits_orders_and_reopens_items(self):
        one, two, three = (self.add(name, "--approved") for name in ("One", "Two", "Three"))

        def order():
            return [i["id"] for i in json.loads(self.ask("/api/state")[1])["backlog"]["items"]]

        self.assertEqual(order(), [one, two, three])
        self.assertEqual(self.ask("/api/item", {"id": three, "above": one})[0], 200)
        self.assertEqual(order(), [three, one, two])
        self.assertEqual(self.ask("/api/item", {"id": three, "below": one})[0], 200)
        self.assertEqual(order(), [one, three, two])
        self.assertIn(one, self.good("next", "--agent", "a"))
        text = "A new | text <b>\nsecond line"
        self.assertEqual(self.ask("/api/item", {"id": one, "summary": text, "where": "src/a.py", "done_when": "It works\n\nA test passes", "to": "codex"})[0], 200)
        item = next(i for i in json.loads(self.ask("/api/state")[1])["backlog"]["items"] if i["id"] == one)
        self.assertEqual((item["text"], item["where"], item["done_when"], item["to"]), ("A new | text <b> second line", "src/a.py", ["It works", "A test passes"], "codex"))
        self.assertEqual(self.ask("/api/item", {"id": one, "done_when": ""})[0], 200)
        item = next(i for i in json.loads(self.ask("/api/state")[1])["backlog"]["items"] if i["id"] == one)
        self.assertEqual((item["text"], item["done_when"]), ("A new | text <b> second line", []))
        for wrong in ({"id": one, "summary": ""}, {"id": one, "above": "B999"}, {"id": one, "done_when": ["x"]}, {"id": one, "above": one}):
            self.assertEqual(self.ask("/api/item", wrong)[0], 400, wrong)
        self.assertEqual(self.ask("/api/item", {"id": two, "state": "done"})[0], 200)
        code, answer = self.ask("/api/again", {"id": two})
        self.assertEqual(code, 200)
        self.assertIn(f"Two (again, was {two})", answer)
        self.assertEqual(self.ask("/api/again", {"id": three})[0], 400)
        self.assertEqual([e["k"] for e in json.loads(self.ask(f"/api/history/{two}")[1])["events"]], ["change", "add"])
        self.assertEqual({e["x"] for e in json.loads(self.ask(f"/api/history/{three}")[1])["events"] if e["k"] == "change"}, {"the order"})

    def sent(self, path, **data):
        code, out = self.ask(path, data)
        self.assertEqual(code, 200, out)
        return json.loads(out)

    def test_the_lanes_go_from_a_yes_to_finished(self):
        code = self.text("Brain/tools/hub_page/board.js").split("];")[0]
        places = [code.index(f'["{stage}"') for stage in ("open", "approved", "on hold", "in progress")]
        self.assertEqual(places, sorted(places))

    def everywhere(self):
        return [p.relative_to(self.root).as_posix() for p in (self.root / "Brain").rglob("*") if p.is_file() and p.suffix not in (".py", ".pyc") and re.search("Secret (?:plan|busy|ready|news)", p.read_text(encoding="utf-8", errors="ignore"))]

    def test_a_deleted_item_is_gone_for_good(self):
        item, taken, closed = self.add("Secret plan", "--approved"), self.add("Secret busy", "--approved"), self.add("Secret ready", "--approved")
        self.good("start", taken, "--agent", "a")
        self.good("start", closed, "--agent", "a")
        self.good("done", closed, "--agent", "a", "--summary", "Secret news")
        self.put(f"Brain/work/{closed}-secret-ready/notes.md", "How the hidden thing was made\n")
        self.assertIn("hidden thing", self.good("recall", "hidden", "thing"))
        gone = self.sent("/api/delete", kind="item", name=item)
        self.assertNotIn(item, [i["id"] for i in gone["state"]["backlog"]["items"] + gone["state"]["backlog"]["closed"] + gone["state"]["backlog"]["dropped"]])
        self.assertEqual(gone["state"]["knowledge"]["deleted"], [])
        code, out = self.ask("/api/delete", {"kind": "item", "name": taken})
        self.assertEqual(code, 400)
        self.assertIn("taken by a", out)
        self.sent("/api/delete", kind="item", name=taken, take_over=True)
        self.assertIn("Nobody", self.good("active"))
        self.sent("/api/delete", kind="item", name=closed)
        self.assertEqual(self.everywhere(), [])
        self.assertNotIn("Secret", self.ask("/api/state")[1] + self.ask("/api/agents")[1] + self.ask(f"/api/history/{item}")[1])
        for asked in (("recall", "secret", "deleted"), ("recall", "hidden", "thing")):
            self.assertIn("nothing recorded", self.good(*asked))
        self.assertIn("Nothing", self.good("dropped"))
        self.good("check")
        self.assertEqual(self.ask("/api/delete", {"kind": "item", "name": closed})[0], 400)

    def test_a_deletion_by_mistake_is_undone_at_once(self):
        item = self.add("Keep me", "--approved", "--done-when", "it works")
        gone = self.sent("/api/delete", kind="item", name=item)
        back = self.sent("/api/restore", id=gone["said"]["undo"])["state"]["backlog"]["items"]
        self.assertEqual([(i["text"], i["status"], i["done_when"]) for i in back], [("Keep me", "approved", ["it works"])])
        self.assertEqual(self.ask("/api/restore", {"id": gone["said"]["undo"]})[0], 400)
        self.assertEqual(self.ask("/api/restore", {"id": "../../project"})[0], 400)

    def test_a_dropped_item_has_its_own_list_and_comes_back_whole(self):
        item, ready = self.add("Fishing with a net", "--done-when", "a fish is caught"), self.add("Ready", "--approved")
        self.sent("/api/item", id=item, where="the lake")
        self.good("start", ready, "--agent", "a")
        self.good("done", ready, "--agent", "a", "--summary", "It is made")
        log = self.sent("/api/item", id=item, state="dropped", reason="maybe next year")["state"]["backlog"]
        self.assertEqual(([c["id"] for c in log["closed"]], log["closed_total"], log["items"]), ([ready], 1, []))
        self.assertEqual([(d["id"], d["summary"], d["where"], d["done_when"], d["reason"]) for d in log["dropped"]], [(item, "Fishing with a net", "the lake", ["a fish is caught"], "maybe next year")])
        made = self.sent("/api/again", id=item)
        log = made["state"]["backlog"]
        self.assertEqual([(i["text"], i["where"], i["done_when"], i["status"]) for i in log["items"]], [("Fishing with a net", "the lake", ["a fish is caught"], "open")])
        self.assertEqual(log["dropped"], [])
        self.good("check")

    def test_the_code_map_shows_that_it_is_loading(self):
        pages, looks = (self.text(f"Brain/tools/hub_page/{name}") for name in ("code_map.js", "style.css"))
        self.assertRegex(pages, r"innerHTML = `<div class=\"loading\"[^`]*\$\{SPIN\}")
        self.assertRegex(looks, r"\.spin\{[^}]*animation:turn")
        self.assertIn("@keyframes turn{to{transform:rotate(1turn)}}", looks)

    def test_the_dropped_lane_is_hidden_until_it_is_asked_for(self):
        self.assertRegex(self.text("Brain/tools/hub_page/app.js"), r"const look = \{[^}]*dropped: false")
        self.assertIn("look.dropped ?", self.text("Brain/tools/hub_page/board.js"))

    def test_the_owner_deletes_knowledge_and_can_put_it_back(self):
        self.put("Brain/LESSONS.md", self.text("Brain/LESSONS.md").rstrip() + "\n| 2027-01-02 | New lesson | do a | 1 | x |\n| 2027-01-01 | Old \\| lesson | do b | 1 | y |\n")
        self.put("Brain/skills/our-way/SKILL.md", "---\nname: our-way\ndescription: How we do it here\n---\nText\n")
        self.put("Brain/skills/our-way/extra/more.md", "More\n")
        self.good("sync")
        before, known = self.text("Brain/LESSONS.md"), json.loads(self.ask("/api/state")[1])["knowledge"]
        lesson = self.sent("/api/delete", kind="lesson", name=known["lessons"][0]["key"])
        self.assertEqual([entry["date"] for entry in lesson["state"]["knowledge"]["lessons"]], ["2027-01-01"])
        skill = self.sent("/api/delete", kind="skill", name="our-way")
        self.assertFalse((self.root / "Brain/skills/our-way").exists())
        self.assertFalse((self.root / ".claude/skills/our-way").exists())
        self.assertEqual([d["title"] for d in skill["state"]["knowledge"]["deleted"]], ["our-way", "New lesson"])
        self.sent("/api/restore", id=lesson["said"]["undo"])
        self.assertEqual(self.text("Brain/LESSONS.md"), before)
        self.sent("/api/restore", id=skill["said"]["undo"])
        self.assertEqual(self.text("Brain/skills/our-way/extra/more.md"), "More\n")
        self.assertTrue((self.root / ".claude/skills/our-way/SKILL.md").is_file())
        for name in ("find-code", "../tools", "our-way/extra"):
            self.assertEqual(self.ask("/api/delete", {"kind": "skill", "name": name})[0], 400)
        self.assertTrue((self.root / "Brain/skills/find-code/SKILL.md").is_file())

    def test_a_skill_of_the_brain_is_switched_off_and_on(self):
        off = self.sent("/api/skill", name="find-code", on=False)["state"]["knowledge"]["skills"]
        self.assertTrue(next(s for s in off if s["name"] == "find-code")["off"])
        self.assertFalse((self.root / ".claude/skills/find-code").exists())
        self.sent("/api/skill", name="find-code", on=True)
        self.assertTrue((self.root / ".claude/skills/find-code/SKILL.md").is_file())
        self.assertEqual(json.loads(self.text("Brain/project.json"))["skills_off"], [])
        self.assertEqual(self.ask("/api/skill", {"name": "task-workflow", "on": False})[0], 400)

    def test_the_page_shows_the_agents(self):
        self.assertEqual(json.loads(self.ask("/api/agents")[1])["agents"], [])
        item = self.add("Shown", "--approved")
        self.good("start", item, "--agent", "gemini-docs", "--files", "src/a.py")
        seen = json.loads(self.ask("/api/agents")[1])["agents"]
        self.assertEqual([(a["name"], a["company"], a["state"], a["items"]) for a in seen], [("gemini-docs", "Google", "working", [item])])
        self.assertEqual(self.ask("/api/agents", key="")[0], 403)
        self.assertIn(item, [e.get("i") for e in json.loads(self.ask("/api/agents")[1])["feed"]])

    def test_work_that_the_owner_takes_belongs_to_no_session(self):
        item = self.add("Mine")
        with mock.patch.dict(hub.os.environ, {"CLAUDE_CODE_SESSION_ID": "of-an-agent"}):
            hub.change(self.root, {"id": item, "state": "in progress"})
        self.assertIsNone(json.loads(self.text("Brain/.state/claims.json"))["claims"][item]["session"])

    def test_each_project_has_its_own_page_also_a_copied_one(self):
        other = self.base / "other project"
        shutil.copytree(self.root, other)
        self.addCleanup(self.brain, "hub", "--stop", root=other)
        self.good("hub", "--no-open", root=other)
        facts = json.loads(self.text("Brain/.state/hub/hub.json", other))
        self.assertNotEqual(facts["port"], self.facts["port"])
        self.assertNotEqual(facts["key"], self.facts["key"])
        self.assertEqual(json.loads(self.ask("/api/state")[1])["name"], "my project")
        self.facts = facts
        self.assertEqual(json.loads(self.ask("/api/state")[1])["name"], "other project")
        self.assertIn("<title>", self.ask(f"/?key={facts['key']}")[1])

    def test_a_closed_tab_is_known_and_damaged_files_get_an_answer(self):
        self.ask("/api/state")
        self.assertTrue(json.loads(self.ask("/api/alive")[1])["open"])
        self.assertEqual(self.ask("/api/left", {})[0], 200)
        self.assertFalse(json.loads(self.ask("/api/alive")[1])["open"])
        for name, text in (("Brain/.installed.json", "{"), ("Brain/project.json", "[]"), ("Brain/project.json", "{")):
            self.put(name, text)
            self.assertEqual(self.ask("/api/state")[0], 200, name)
            self.assertIn(self.ask("/api/setting", {"name": "share_live", "value": False})[0], (200, 400))

    def test_a_worktree_shows_and_changes_the_main_folder(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "brain")
        tree = self.base / "tree"
        self.git("worktree", "add", "-q", str(tree))
        item = self.add("Only in the main folder")
        self.good("hub", "--stop")
        self.good("hub", "--no-open", root=tree)
        self.facts = json.loads(self.text("Brain/.state/hub/hub.json"))
        self.assertEqual(self.ask("/api/approve", {"ids": [item]})[0], 200)
        self.assertIn("approved", self.text("Brain/BACKLOG.md"))

    def test_stopping_is_always_answered(self):
        for _ in range(6):
            self.assertIn("stopped", self.good("hub", "--stop"))
            self.good("hub", "--no-open")

    def test_the_page_by_hand_and_one_server(self):
        self.assertIn(str(self.facts["port"]), self.said)
        for _ in range(100):
            if (self.root / "Brain/Hub.html").is_file():
                break
            time.sleep(0.1)
        self.assertIn("my project", self.text("Brain/Hub.html"))
        self.assertNotIn("Hub.html", self.git("status", "--short", "-uall"))
        self.assertEqual(self.good("hub", "--no-open"), self.said)
        self.assertIn("stopped", self.good("hub", "--stop"))
        self.assertIn("not running", self.good("hub", "--stop"))


class Opening(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.settings, self.open = {}, False
        for name, value in {"state_dir": lambda r: self.root, "config": lambda r: self.settings, "ensure": lambda r: {"open": self.open}, "ask": lambda *a: {"open": self.open},
                            "has_screen": lambda *a: True, "address": lambda r: "x", "CONTACT": 0, "quiet": lambda *a: False}.items():
            patch = mock.patch.object(hub, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def times(self, sessions=3):
        with mock.patch.object(hub.webbrowser, "open") as opened:
            for _ in range(sessions):
                hub.ready(self.root)
        return opened.call_count

    def test_many_sessions_open_one_page(self):
        self.assertEqual(self.times(), 1)
        self.assertEqual(self.times(), 0)

    def test_two_projects_open_two_pages(self):
        with TemporaryDirectory() as second, mock.patch.object(hub, "state_dir", lambda r: Path(r)), mock.patch.object(hub.webbrowser, "open") as opened:
            for root in (self.root, Path(second)) * 2:
                hub.ready(root)
        self.assertEqual(opened.call_count, 2)

    def test_an_open_page_or_the_setting_keeps_it_closed(self):
        self.open = True
        self.assertEqual(self.times(), 0)
        self.open, self.settings = False, {"open_hub": False}
        self.assertEqual(self.times(), 0)

    def test_a_quiet_computer_gets_no_page(self):
        with mock.patch.object(hub, "quiet", lambda *a: True):
            self.assertEqual(self.times(), 0)

    def test_a_tab_from_yesterday_gets_time_to_come_back(self):
        hub.remember(self.root, opened="2020-01-01")
        answers = iter([{"open": False}, {"open": True}])
        with mock.patch.object(hub, "CONTACT", 9), mock.patch.object(hub, "ask", lambda *a: next(answers)), mock.patch.object(hub.time, "sleep"):
            self.assertEqual(self.times(1), 0)
        hub.remember(self.root, left=True)
        with mock.patch.object(hub, "CONTACT", 9), mock.patch.object(hub, "ask", lambda *a: self.fail("it waited")):
            self.assertEqual(self.times(1), 1)

    def test_the_next_day_it_opens_again(self):
        hub.remember(self.root, opened="2020-01-01")
        self.assertEqual(self.times(), 1)


class Guide(unittest.TestCase):
    def test_the_server_starts_without_asking_the_network_for_a_name(self):
        with TemporaryDirectory() as folder, mock.patch("socket.getfqdn", side_effect=AssertionError("slow")), mock.patch.object(hub, "stamp", lambda r: "x"):
            server = hub.Server(Path(folder), 0)
            self.assertGreater(server.server_port, 0)
            server.server_close()

    def test_a_server_without_a_screen(self):
        self.assertFalse(hub.has_screen({"SSH_CONNECTION": "x"}))
        self.assertTrue(hub.quiet({"CI": "true"}))

    def test_every_switch_is_explained_in_the_settings_guide(self):
        text = (HOME / "brain/SETTINGS.md").read_text(encoding="utf-8")
        for name in options.KNOWN:
            self.assertIn(f"`{name.split('.')[0] if name.startswith('autonomous') else name}`", text)

    def test_the_defaults_on_the_page_are_the_defaults_of_a_new_project(self):
        facts = json.loads((HOME / "brain/project.json").read_text(encoding="utf-8"))
        for name, entry in options.KNOWN.items():
            self.assertEqual(options.found(facts, name, entry[2]), entry[2], name)
