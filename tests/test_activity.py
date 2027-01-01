import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone

from tests.base import HOME, Project

sys.path.insert(0, str(HOME / "brain/tools"))
import activity
from backlog import covers

CLAUDE, CODEX = "1a2b3c4d-0000-4000-8000-000000000001", "9f8e7d6c-0000-4000-8000-000000000002"


class Tracking(Project):
    def event(self, client, session, name, **more):
        payload = {"session_id": session, "cwd": str(self.root), "hook_event_name": name, **more}
        clean = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "CODEX"))}
        return subprocess.run([sys.executable, "Brain/tools/hook.py", client], cwd=self.root, env={**clean, "BRAIN_QUIET": "1"}, input=json.dumps(payload), capture_output=True, text=True, encoding="utf-8")

    def claim(self, agent, files=(), session=None, away=False):
        return {"agent": agent, "session": session, "files": list(files), "since": time.strftime("%Y-%m-%d %H:%M"), "sign": time.time(), "away": away}

    def look(self, claims=None, now=None, watch=None):
        return (watch or activity.Watch(self.root)).look(claims or {}, lambda client, session: f"{client or 'agent'}-{session[:6]}", covers, now)

    def states(self, **more):
        return {a["name"]: a["state"] for a in self.look(**more)["agents"]}

    def chat(self, *lines):
        path = self.base / "chat.jsonl"
        path.write_text("\n".join(json.dumps(line) for line in lines) + "\n", encoding="utf-8")
        return str(path)

    def now(self):
        return datetime.now(timezone.utc).isoformat()

    def test_agents_of_each_company_are_followed_without_a_word_to_the_agent(self):
        self.event("claude", CLAUDE, "SessionStart", source="startup", model="claude-opus-5-6")
        self.event("codex", CODEX, "SessionStart", source="startup", model="gpt-5.5-codex")
        self.assertEqual(set(self.states().values()), {"waiting"})
        self.event("claude", CLAUDE, "UserPromptSubmit", prompt="Fix the login")
        self.assertEqual(self.event("claude", CLAUDE, "PreToolUse", tool_name="Write", tool_input={"file_path": str(self.root / "src/new.py"), "content": "a = 1\n"}).stdout, "")
        for client, session, name, more in (("codex", CODEX, "PermissionRequest", {"tool_name": "Bash", "tool_input": {"command": "npm install secret-name --token=hush"}}), ("claude", CLAUDE, "SubagentStart", {"agent_id": "x", "agent_type": "Explore"}),
                                            ("claude", CLAUDE, "Notification", {"message": "Look"}), ("codex", CODEX, "Interrupt", {}), ("codex", CODEX, "PermissionRequest", {"tool_name": "Bash", "tool_input": {"command": "npm install"}})):
            done = self.event(client, session, name, **more)
            self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""), name)
        seen = {a["name"]: a for a in self.look()["agents"]}
        claude, codex = seen["claude-1a2b3c"], seen["codex-9f8e7d"]
        self.assertEqual((claude["company"], claude["asked"], claude["files"], claude["helpers"]), ("Anthropic", "Fix the login", ["src/new.py"], ["Explore"]))
        self.assertEqual((codex["company"], codex["state"], codex["needs"]), ("OpenAI", "needs", "Permission to run: npm install"))
        self.assertNotIn("hush", "".join(p.read_text(encoding="utf-8") for p in activity.folder(self.root).glob("*.jsonl")))
        self.event("codex", CODEX, "SessionEnd", reason="exit")
        self.assertEqual(self.states()["codex-9f8e7d"], "ended")

    def test_a_project_that_is_opened_through_a_link_shows_the_whole_path(self):
        link = self.base / "link"
        if os.name == "nt":
            subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(self.root)], capture_output=True, check=True)
            self.addCleanup(os.rmdir, link)
        else:
            link.symlink_to(self.root, target_is_directory=True)
        for root, opened in ((self.root, link), (link, self.root), (link, link)):
            self.assertEqual(activity.inside(str(opened / "src/new.py"), root), "src/new.py")
        self.assertEqual(activity.inside(str(self.base / "elsewhere/secret.py"), link), "secret.py")

    def test_the_transcript_gives_the_steps_the_model_and_a_stop(self):
        step = {"type": "assistant", "timestamp": self.now(), "message": {"model": "claude-opus-5-6", "usage": {"input_tokens": 1000, "cache_read_input_tokens": 9000}, "content": [{"type": "text", "text": "On it"}, {"type": "tool_use", "name": "Bash", "input": {"command": "pytest", "description": "Run the tests"}}]}}
        path = self.chat(step)
        self.event("claude", CLAUDE, "SessionStart", source="startup", transcript_path=path)
        self.event("claude", CLAUDE, "UserPromptSubmit", prompt="Go", transcript_path=path)
        agent = self.look()["agents"][0]
        self.assertEqual((agent["state"], agent["model"], agent["context"], agent["said"], agent["steps"][0][1:]), ("working", "claude-opus-5-6", 10000, "On it", ["run", "Run the tests"]))
        self.chat(step, {"type": "user", "timestamp": self.now(), "message": {"content": [{"type": "text", "text": "[Request interrupted by user]"}]}})
        agent = self.look()["agents"][0]
        self.assertEqual((agent["state"], agent["interrupted"]), ("waiting", True))

    def test_a_codex_transcript(self):
        path = self.chat({"type": "turn_context", "timestamp": self.now(), "payload": {"model": "gpt-5.5-codex"}}, {"type": "response_item", "timestamp": self.now(), "payload": {"type": "function_call", "name": "exec_command", "arguments": json.dumps({"cmd": "git status"})}}, "damaged", {"type": "event_msg", "timestamp": self.now(), "payload": None})
        found = activity.chat(path, self.root)
        self.assertEqual((found["model"], found["steps"][0][1:]), ("gpt-5.5-codex", ["run", "git status"]))

    def test_an_agent_without_hooks_shows_its_claim_and_its_last_changed_file(self):
        self.good("hello", "--agent", "gemini-docs", "--client", "gemini", "--model", "gemini-3-pro")
        item = self.add("Docs", "--approved")
        self.good("start", item, "--agent", "gemini-docs", "--files", "src/**")
        (self.root / "src/fresh.py").write_text("a = 1\n", encoding="utf-8")
        agents = self.look({item: self.claim("gemini-docs", ["src/**"])})["agents"]
        self.assertEqual([(a["name"], a["company"], a["state"], a["doing"][1:], a["hooks"]) for a in agents], [("gemini-docs", "Google", "working", ["edit", "src/fresh.py"], False)])
        self.assertEqual(self.look({item: self.claim("gemini-docs", ["docs/**"], away=True)}, now=time.time() + 90000)["agents"][0]["state"], "away")

    def test_one_agent_is_one_card_and_two_names_in_one_session_are_two(self):
        self.event("codex", CODEX, "UserPromptSubmit", prompt="Go")
        activity.put(self.root, {"a": "codex-9f8e7d", "k": "start", "i": "B001"})
        activity.put(self.root, {"s": CODEX, "a": "codex-9f8e7d", "k": "files", "i": "B001"})
        activity.put(self.root, {"s": CODEX, "a": "helper", "k": "start", "i": "B002"})
        agents = self.look({"B001": self.claim("codex-9f8e7d"), "B002": self.claim("helper", session=CODEX)})["agents"]
        self.assertEqual({a["name"]: a["items"] for a in agents}, {"codex-9f8e7d": ["B001"], "helper": ["B002"]})

    def test_a_quiet_agent_and_a_growing_log(self):
        watch = activity.Watch(self.root)
        self.event("claude", CLAUDE, "UserPromptSubmit", prompt="Go")
        self.assertEqual(self.states(watch=watch), {"claude-1a2b3c": "working"})
        self.assertEqual(self.states(watch=watch, now=time.time() + 3600), {"claude-1a2b3c": "quiet"})
        self.event("claude", CLAUDE, "Stop", last_assistant_message="Ready")
        agent = self.look(watch=watch)["agents"][0]
        self.assertEqual((agent["state"], agent["said"]), ("waiting", "Ready"))

    def test_the_switch_ends_it(self):
        path = self.root / "Brain/project.json"
        path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), "track_agents": False}), encoding="utf-8")
        self.event("claude", CLAUDE, "UserPromptSubmit", prompt="Go")
        self.add("Quiet")
        self.assertFalse(activity.folder(self.root).exists())
        self.assertFalse(self.look()["on"])
