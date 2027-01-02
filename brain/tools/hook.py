import contextlib
import json
import re
import sys
from datetime import datetime

import activity
import autonomy
import brain_sync
import chat_images
import comment_guard
import core_guard
import delete_guard
import hub
import pipelines
import read_guard
import session as sessions
import share
import skill_guard
import updater
from backlog import Backlog, tidy
from common import ROOT, TOOL, guards as guards_of, locked, state_dir, utf8

EDITS = ("Edit", "Write", "MultiEdit", "NotebookEdit", "apply_patch")
SHELLS = ("Bash", "PowerShell")
LOOKS = ("Read", "Grep")
QUESTIONS = ("AskUserQuestion", "EnterPlanMode")
PATCH_FILE = re.compile(r"^\*\*\* (?:Add|Update|Delete) File: (.+)$|^\*\*\* Move to: (.+)$", re.M)
COMPACTIONS = 10
ROOM = 9000
LIVE_EDIT = 120
LIVE_PROMPT = 60


def edited(payload):
    data = payload.get("tool_input") or {}
    if payload.get("tool_name") == "apply_patch":
        patch = data.get("command") or data.get("patch") or data.get("input") or ""
        return [(a or b).strip() for a, b in PATCH_FILE.findall(patch if isinstance(patch, str) else "\n".join(map(str, patch)))]
    path = data.get("file_path") or data.get("notebook_path")
    return [str(path)] if path else []


def unclaimed(log, session, paths, state):
    memory = log.memory()
    if any(c["session"] == session for c in memory["claims"].values()) or not memory["claims"]:
        return None
    if all(tidy(p, log.root).startswith(("Brain/", ".claude/", "..", "/")) or ":" in tidy(p, log.root) for p in paths):
        return None
    mark = state / "nudged" / session
    if mark.exists():
        return None
    mark.parent.mkdir(parents=True, exist_ok=True)
    mark.touch()
    busy = ", ".join(f"{c['agent']} ({i})" for i, c in memory["claims"].items())
    return (f"Other agents work in this project now: {busy}. Claim your own work and files first, so that nobody does it twice: "
            f"`{TOOL} next --agent <you>` or `{TOOL} add ...`, then `{TOOL} start <id> --agent <you> --session {session} --files <paths>`. "
            "Then do this edit again. This check stops you only once.")


def before_tool(payload, root, state):
    tool, session = payload.get("tool_name", ""), payload.get("session_id") or ""
    if tool in QUESTIONS:
        return None
    if tool in LOOKS:
        return shorter(root, payload, state)
    try:
        deletes = delete_guard.refusal(root, payload)
    except Exception as error:
        deletes = None
        print(f"brain hook skipped: deletion: {error!r}", file=sys.stderr)
    if deletes:
        return deletes
    guards = guards_of(root)
    paths = edited(payload) if tool in EDITS else [path for path, _ in comment_guard.engine_scripts(payload)]
    core = core_guard.refusal(root, paths)
    if core:
        return core
    if paths and guards.get("claims", True):
        live = share.Share(root, session=session, patience=share.QUICK)
        live.refresh(LIVE_EDIT, told=False)
        log = Backlog(root, session=session, here=live.here)
        with locked(state) as held:
            if held:
                for path in paths:
                    reason = log.guard_edit(path, session)
                    if reason:
                        return reason
                reason = unclaimed(log, session, paths, state)
                if reason:
                    return reason
    if paths and guards.get("comments", False):
        found = comment_guard.hook_findings(payload, root)
        if found:
            return ("Scripts consist solely of code (Brain/RULES.md rule 1). Convey intent through descriptive naming, logical structure and clear control flow. "
                    "Take these out and do the edit again: " + "; ".join(c[:80] for c in found[:5]))
    if guards.get("skills", True):
        missing = skill_guard.missing_skill(payload, root, state / "skills")
        if missing:
            return missing
    return pipelines.nudge(root, payload, state) or shorter(root, payload, state)


def shorter(root, payload, state):
    try:
        return read_guard.refusal(root, payload, state)
    except Exception as error:
        print(f"brain hook skipped: reading: {error!r}", file=sys.stderr)
        return None


def compactions(payload):
    try:
        with open(payload.get("transcript_path") or "", encoding="utf-8", errors="ignore") as lines:
            return sum(1 for line in lines if '"compact_boundary"' in line)
    except OSError:
        return 0


def hand_over(payload, runs):
    run = autonomy.load(runs, payload.get("session_id") or "")
    count = compactions(payload)
    if count < COMPACTIONS or run and not autonomy.verdict(run, datetime.now()):
        return None
    return (f"This session has been compacted {count} times, and each time it lost detail. Tell the owner this in one line at the start of your "
            "next reply. Finish only the task in progress. Then write its STATE.md and end your reply with 1) every item still open (id, state, "
            "next step, owner decision needed) and 2) a prompt of at most 120 words in a fenced block with which a new session can continue.")


def said(event, text):
    if len(text) > ROOM:
        text = text[:ROOM] + f"\n\nThis message was too long. `{TOOL} active`, `{TOOL} due` and `git diff -- Brain` show the rest."
    return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}} if text else None


def handle(payload, client="claude", root=ROOT):
    if not isinstance(payload.get("transcript_path"), str):
        payload = {**payload, "transcript_path": ""}
    event, session, state = payload.get("hook_event_name"), payload.get("session_id") or "", state_dir(root)
    runs = state / "runs"
    if event == "PreToolUse":
        if payload.get("tool_name") in QUESTIONS:
            return autonomy.handle(payload, runs)
        reason = before_tool(payload, root, state)
        return {"hookSpecificOutput": {"hookEventName": event, "permissionDecision": "deny", "permissionDecisionReason": reason}} if reason else None
    if event == "PostToolUse":
        return autonomy.handle(payload, runs)
    if event == "Stop":
        with contextlib.suppress(Exception):
            chat_images.collect(root)
        answer = autonomy.handle(payload, runs)
        if answer or payload.get("stop_hook_active") or payload.get("background_tasks"):
            return answer
        with locked(state) as held:
            reason = Backlog(root, session=session).remind() if held else None
        return {"decision": "block", "reason": reason} if reason else None
    if event in activity.SILENT:
        return None
    parts = []
    if event == "SessionStart":
        again = payload.get("source") in ("resume", "compact")
        if not again and payload.get("source") != "clear":
            hub.in_background()
        versions = sessions.env_log.session_versions(payload, client)
        parts.append(sessions.welcome(root, sessions.agent_name(client, session), session, client, versions, fresh=not again or payload["source"] == "compact"))
        if again:
            parts.append(hand_over(payload, runs))
    elif event == "UserPromptSubmit":
        live = share.Share(root, session=session, patience=share.QUICK)
        parts += [*live.untold(), *live.refresh(LIVE_PROMPT)]
        parts.append(updater.notice(root))
        parts.append(sessions.model_switch(root, payload, client))
        parts.append(brain_sync.news(root, state / "sync", session) if session else None)
        with locked(state) as held:
            parts.append(Backlog(root, session=session).warn() if held else None)
    running = autonomy.handle(payload, runs)
    if running:
        parts.append(running["hookSpecificOutput"]["additionalContext"])
    return said(event, "\n\n".join(p for p in parts if p))


def main():
    utf8()
    try:
        payload, client = json.load(sys.stdin), sys.argv[1] if len(sys.argv) > 1 else "claude"
        activity.hook(ROOT, client, payload)
        out = handle(payload, client)
        if out:
            print(json.dumps(out))
    except Exception as error:
        print(f"brain hook skipped: {error!r}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
