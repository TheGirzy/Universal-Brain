import datetime
import json
import re
import shutil
import unittest

from tests.base import HOME, Project


def day(ago=0):
    return (datetime.date.today() - datetime.timedelta(days=ago)).isoformat()


class NewModels(Project):
    def transcript(self, name, *models, side=False):
        folder = self.base / "chats"
        folder.mkdir(exist_ok=True)
        path = folder / f"{name}.jsonl"
        path.write_text("".join(json.dumps({"type": "assistant", "isSidechain": side, "message": {"model": m}, "version": "2.1.400"}, separators=(",", ":")) + "\n" for m in models), encoding="utf-8")
        return str(path)

    def said(self, event, **data):
        out = self.hook(event, **data)
        return out["hookSpecificOutput"]["additionalContext"] if out else ""

    def test_the_first_model_needs_no_check(self):
        self.said("SessionStart", source="startup", model="claude-one")
        self.assertNotIn("Fit check for", self.text("Brain/BACKLOG.md"))

    def test_a_switch_during_a_session_is_seen_once(self):
        chat = self.transcript("s1", "claude-one")
        self.said("SessionStart", source="startup", model="claude-one", transcript_path=chat)
        self.assertNotIn("claude-two", self.said("UserPromptSubmit", prompt="x", transcript_path=chat))
        chat = self.transcript("s1", "claude-one", "claude-two", "<synthetic>")
        self.assertIn("claude-one -> claude-two", self.said("UserPromptSubmit", prompt="x", transcript_path=chat))
        self.assertEqual(self.text("Brain/BACKLOG.md").count("Fit check for Claude model claude-two"), 1)
        self.assertNotIn("claude-two", self.said("UserPromptSubmit", prompt="x", transcript_path=chat))

    def test_models_of_other_recent_sessions_count_and_helpers_do_not(self):
        chat = self.transcript("s1")
        self.said("SessionStart", source="startup", model="claude-one", transcript_path=chat)
        self.transcript("s2", "claude-two")
        self.transcript("s3", "claude-helper", side=True)
        self.said("SessionStart", source="startup", session="s4", model="claude-one", transcript_path=chat)
        log = self.text("Brain/CHANGELOG-ENV.md")
        self.assertIn("claude-two", log)
        self.assertNotIn("claude-helper", log)

    def test_another_client_that_tells_its_model_is_seen(self):
        self.said("SessionStart", source="startup", model="claude-one")
        self.said("UserPromptSubmit", client="codex", session="c1", prompt="x", model="gpt-9")
        self.assertIn("Fit check for Codex model gpt-9", self.text("Brain/BACKLOG.md"))


class BestPractices(Project):
    def seen(self, ago):
        self.put("Brain/CHANGELOG-ENV.md", self.text("Brain/CHANGELOG-ENV.md") + f"| {day(ago)} | Claude Code | - | 2.1.1 |\n")

    def asked(self):
        self.good("hello", "--agent", "gemini-1")
        return self.text("Brain/BACKLOG.md").count("Look up current best practices")

    def test_a_new_brain_waits_a_month(self):
        self.seen(29)
        self.assertEqual(self.asked(), 0)

    def test_an_old_one_asks_once_a_month(self):
        self.seen(31)
        self.assertEqual(self.asked(), 1)
        self.assertEqual(self.asked(), 1)
        ident = re.search(r"\| (B\d+) \|[^\n]*Look up current", self.text("Brain/BACKLOG.md"))[1]
        self.good("start", ident, "--agent", "gemini-1")
        self.good("done", ident, "--agent", "gemini-1", "--summary", "Best practices: nothing new")
        self.assertEqual(self.asked(), 0)

    def test_a_search_on_another_computer_counts(self):
        self.seen(31)
        done = self.text("Brain/BACKLOG-DONE.md").rstrip("\n")
        self.put("Brain/BACKLOG-DONE.md", f"{done}\n| B001 | check | done | {day(3)} 10:00 | Best practices: one rule changed | B001-look |\n")
        self.assertEqual(self.asked(), 0)

    def test_the_owner_can_switch_it_off(self):
        self.seen(400)
        settings = json.loads(self.text("Brain/project.json"))
        self.put("Brain/project.json", json.dumps({**settings, "best_practices_days": 0}))
        self.assertEqual(self.asked(), 0)


    def test_a_brain_without_hooks_starts_to_count(self):
        self.assertEqual(self.asked(), 0)
        log = self.text("Brain/CHANGELOG-ENV.md")
        self.assertIn("Best practices", log)
        shutil.rmtree(self.root / "Brain/.state")
        self.put("Brain/CHANGELOG-ENV.md", log.replace(day(), day(31)))
        self.assertEqual(self.asked(), 1)

    def test_worktrees_ask_once_together(self):
        self.seen(31)
        self.git("add", "-A")
        self.git("commit", "-qm", "x")
        self.git("worktree", "add", "-q", str(self.base / "two"))
        self.assertEqual(self.asked(), 1)
        self.good("hello", "--agent", "gemini-2", root=self.base / "two")
        self.assertNotIn("Look up current", self.text("Brain/BACKLOG.md", self.base / "two"))

    def test_a_dropped_search_counts_too(self):
        self.seen(31)
        self.asked()
        self.good("done", "B001", "--agent", "a", "--summary", "not now", "--result", "dropped", "--reason", "owner")
        self.assertIn("| Best practices: not now |", self.text("Brain/BACKLOG-DONE.md"))

    def test_a_missing_log_and_an_odd_chat_path_stop_nothing(self):
        (self.root / "Brain/CHANGELOG-ENV.md").unlink()
        self.asked()
        for path in (5, ["x"], None):
            self.assertIn("Brain: you are", str(self.hook("SessionStart", source="startup", transcript_path=path)))


class Order(Project):
    def test_an_item_waits_until_the_other_is_closed(self):
        one = self.add("Make the till", "--approved")
        two = self.add("Paint the till", "--approved", "--after", one)
        self.assertNotIn(two + " [", self.good("next", "--agent", "a"))
        self.assertIn(f"waits for {one}", self.good("next", "--agent", "a"))
        self.assertIn(one, self.bad("start", two, "--agent", "a"))
        self.good("start", one, "--agent", "a")
        self.good("done", one, "--agent", "a", "--summary", "made")
        self.assertIn(two + " [", self.good("next", "--agent", "a"))
        self.good("start", two, "--agent", "a")

    def test_the_order_can_change_and_a_circle_or_unknown_item_is_refused(self):
        one, two, three = (self.add(f"{word} work", "--approved") for word in ("First", "Second", "Third"))
        self.good("assign", two, "--after", one)
        self.good("assign", three, "--after", two)
        self.assertIn("circle", self.bad("assign", one, "--after", three))
        self.assertIn("circle", self.bad("assign", one, "--after", one))
        self.assertIn("B999", self.bad("assign", one, "--after", "B999"))
        self.good("assign", three, "--to", "codex")
        self.assertIn(two, self.bad("start", three, "--agent", "codex"))
        self.good("assign", three, "--after", "none")
        self.good("start", three, "--agent", "codex")

    def test_a_stopped_item_keeps_its_order(self):
        one, two = self.add("First work", "--approved"), self.add("Second work", "--approved")
        self.good("start", two, "--agent", "a")
        self.good("assign", two, "--after", one)
        self.good("stop", two, "--agent", "a", "--left", "all of it, see B777")
        self.assertIn(one, self.bad("start", two, "--agent", "a"))
        self.good("check")


    def test_words_of_the_user_are_no_marks(self):
        one = self.add("Docs say **After:** B777 is a mark", "--approved", "--done-when", "Works **After:** lunch", "--done-when", " ")
        self.good("check")
        self.assertIn("Works After: lunch.", self.good("start", one, "--agent", "a"))
        self.good("stop", one, "--agent", "a", "--left", f"the note **After:** {one} **Done when:** x")
        self.good("start", one, "--agent", "a")

    def test_closing_names_only_what_can_start(self):
        one = self.add("First work", "--approved")
        two, three = self.add("Second paint", "--after", one), self.add("Third wall", "--approved", "--after", one)
        out = self.good("done", one, "--agent", "a", "--summary", "x", "--reason", "r")
        self.assertIn(three, out)
        self.assertNotIn(two, out)
        self.good("add", "--type", "bug", "--priority", "low", "--summary", "**Stopped the pump** works", "--where", "x", "--by", "t")
        self.assertIn("**Stopped the pump** works", self.text("Brain/BACKLOG.md"))

    def test_marks_do_not_make_items_alike(self):
        one = self.add("First work", "--approved")
        self.add("Fix login", "--done-when", "it is seen", "--after", one)
        out = self.good("add", "--type", "bug", "--priority", "low", "--summary", "Paint wall", "--where", "x", "--by", "t", "--done-when", "it is seen", "--after", one)
        self.assertNotIn("Looks like", out)

    def test_closing_names_what_is_free_and_archived_rows_are_fine(self):
        one = self.add("First work", "--approved")
        two = self.add("Second work", "--approved", "--after", one)
        self.assertIn(two, self.good("done", one, "--agent", "a", "--summary", "x", "--reason", "r"))
        done = self.text("Brain/BACKLOG-DONE.md")
        self.put("Brain/BACKLOG-DONE.md", "".join(row for row in done.splitlines(True) if not row.startswith(f"| {one} ")))
        self.good("check")


class DoneWhen(Project):
    def test_an_item_with_a_condition_closes_only_with_what_was_seen(self):
        ident = self.add("Make the till", "--approved", "--done-when", "It adds two prices", "--done-when", "It prints")
        self.assertIn("It adds two prices", self.good("start", ident, "--agent", "a"))
        self.assertIn("It prints", self.bad("done", ident, "--agent", "a", "--summary", "made"))
        self.good("done", ident, "--agent", "a", "--summary", "made", "--checked", "2 + 3 gave 5, and paper came out")
        self.assertIn("gave 5", self.text("Brain/BACKLOG-DONE.md"))

    def test_a_dropped_item_needs_no_proof(self):
        ident = self.add("Make the till", "--done-when", "It prints")
        self.good("done", ident, "--agent", "a", "--summary", "not needed", "--result", "dropped", "--reason", "owner")

    def test_the_project_can_have_conditions_for_every_item(self):
        settings = json.loads(self.text("Brain/project.json"))
        self.put("Brain/project.json", json.dumps({**settings, "done_when": ["The build passes"]}))
        ident = self.add("Make the till", "--approved")
        self.assertIn("The build passes", self.good("start", ident, "--agent", "a"))
        self.assertIn("The build passes", self.bad("done", ident, "--agent", "a", "--summary", "made"))
        self.good("done", ident, "--agent", "a", "--summary", "made", "--checked", "build ok")

    def test_an_item_without_conditions_closes_as_before(self):
        ident = self.add("Make the till", "--approved")
        self.good("start", ident, "--agent", "a")
        self.good("done", ident, "--agent", "a", "--summary", "made")


    def test_wrong_conditions_in_the_settings_stop_no_work(self):
        settings = json.loads(self.text("Brain/project.json"))
        self.put("Brain/project.json", json.dumps({**settings, "done_when": [1, " "]}))
        ident = self.add("Make the till", "--approved")
        self.good("start", ident, "--agent", "a")
        self.good("done", ident, "--agent", "a", "--summary", "made")
        self.assertIn("done_when", self.bad("doctor"))


class Size(Project):
    def test_rules_that_grow_too_long_give_a_hint_that_stops_nothing(self):
        self.assertNotIn("Every session loads", self.good("doctor"))
        self.put("Brain/PROJECT.md", self.text("Brain/PROJECT.md") + "\nThe shop sells bread.\n" * 1000)
        self.assertIn("Every session loads", self.good("doctor"))


class Dated(unittest.TestCase):
    def test_no_text_fixes_what_models_cannot_do(self):
        fixed = re.compile(r"\b(agents?|models?|AI|LLMs?)\s+(cannot|can't|can not|are unable to|will never)\b", re.I)
        texts = [p for folder in ("brain", "packs", "entry") for p in (HOME / folder).rglob("*.md")] + [HOME / "README.md"]
        self.assertEqual([f"{p.name}: {m[0]}" for p in texts for m in fixed.finditer(p.read_text(encoding="utf-8"))], [])
