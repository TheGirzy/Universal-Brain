import argparse
import contextlib
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

from common import ROOT, config, locked, safe_name, state_dir, utf8, write
from common import TOOL as BRAIN_TOOL

STATE = state_dir() / "runs"
WORK = ROOT / "Brain/work"
SKILL = "Brain/skills/autonomous-mode/SKILL.md"
TOOL = f"{BRAIN_TOOL} run"
STALL_LIMIT = 3
PERMISSIONS = {
    "money": "spend money, up to an amount that the owner names",
    "publish": "push, merge, tag, release or put something online",
    "delete": "delete or overwrite something of this project that cannot be recovered",
    "dependencies": "add a new library, package or tool",
    "rules": "change a rule, guard or hook of the Brain",
}
REFUSAL = re.compile(r"(wait|ask|no|none|not|never|nothing|deny|don't|false)\b", re.I)
AMOUNT = re.compile(r"(?=.*[1-9])(?=.*(€|\$|£|\b(euros?|dollars?|pounds?|[A-Z]{3})\b))")
ANSWER = re.compile(r"(allow)(?::\s*(\S.*))?|(wait|ask)")


def answer_problem(name, value):
    found = ANSWER.fullmatch(value.strip()) if isinstance(value, str) else None
    if name not in PERMISSIONS:
        return f"no such permission: {name}. Choose from {', '.join(PERMISSIONS)}"
    if not found:
        return f"{name} is `ask`, `wait`, `allow` or `allow: <limit>`"
    if found[2] and REFUSAL.match(found[2]):
        return f"`{name}: {found[2]}` reads as a refusal. Use `wait` for that, or say what is allowed"
    if name == "money" and found[1] and not AMOUNT.search(found[2] or ""):
        return "money needs an amount with its currency as a word: `money: at most 20 euro`"
    return ""


def settings_problems(facts):
    given = facts.get("autonomous", {})
    if not isinstance(given, dict):
        return [f"`autonomous` is an object with {', '.join(PERMISSIONS)}"]
    return [f"`autonomous`: {bad}" for bad in (answer_problem(n, v) for n, v in given.items()) if bad]


def spoken(allow, wait):
    answers = {}
    for text in allow:
        name, colon, limit = (part.strip() for part in text.partition(":"))
        value = f"allow: {limit}" if colon else "allow"
        bad = answer_problem(name, value)
        if bad:
            raise ValueError(bad)
        answers[name] = value
    for name in wait:
        if name in answers:
            raise ValueError(f"{name} stands under both --allow and --wait")
        if name != "rest" and name not in PERMISSIONS:
            raise ValueError(answer_problem(name, "wait"))
    return {**answers, **{name: "wait" for name in wait if name != "rest"}}


def permissions(allow, wait, facts):
    given = facts.get("autonomous", {})
    known = {n: v.strip() for n, v in given.items() if not answer_problem(n, v) and v.strip() != "ask"} if isinstance(given, dict) else {}
    answers = {**known, **spoken(allow, wait)}
    missing = [name for name in PERMISSIONS if name not in answers]
    if missing and "rest" not in wait:
        lines = [f"  {name}: may the run {PERMISSIONS[name]}?" for name in missing]
        raise ValueError("\n".join([
            "nothing started: these permissions have no answer yet.", *lines,
            "Did the owner already answer one, in this conversation or in Brain/PROJECT.md? Use that answer. Ask the owner the others now, in one message, and offer to keep "
            "the answers in `autonomous` of Brain/project.json. Then start again with --allow <name> or --allow \"<name>: <limit>\", and --wait <name> "
            "for what waits. --wait rest covers all that the owner left open."]))
    return {name: answers.get(name, "wait") for name in PERMISSIONS}


def permission_line(run):
    may = {name: run.get("may", {}).get(name, "wait") for name in PERMISSIONS}
    limits = {name: value.partition(":")[2].strip() for name, value in may.items()}
    allowed = ", ".join(name + (f" ({limits[name]})" if limits[name] else "") for name in may if may[name] != "wait")
    waiting = ", ".join(name for name in may if may[name] == "wait")
    return f"Allowed: {allowed or 'nothing extra'}. Wait for the owner: {waiting or 'none of the five'}."


def parse_until(text, now):
    clock = re.fullmatch(r"(\d{1,2})[:.](\d{2})", text.strip())
    if clock:
        end = now.replace(hour=int(clock[1]), minute=int(clock[2]), second=0, microsecond=0)
        return end if end > now else end + timedelta(days=1)
    end = datetime.fromisoformat(text.strip())
    if end.tzinfo:
        end = end.astimezone().replace(tzinfo=None)
    if end <= now:
        raise ValueError(f"end time {end} is in the past")
    return end


def parse_for(text, now):
    m = re.fullmatch(r"(?:(\d+(?:\.\d+)?)h)?\s*(?:(\d+)m)?", text.strip().lower())
    if not m or not any(m.groups()):
        raise ValueError(f"use a duration such as 3h, 90m or 1h30m, not {text!r}")
    end = now + timedelta(hours=float(m[1] or 0), minutes=int(m[2] or 0))
    if end <= now:
        raise ValueError("the duration must be longer than 0")
    return end


def path_for(state, session):
    return Path(state) / f"{safe_name(session)}.json"


def load(state, session):
    try:
        return json.loads(path_for(state, session).read_text(encoding="utf-8")) if session else None
    except (OSError, ValueError):
        return None


def save(state, session, run):
    write(path_for(state, session), json.dumps(run, indent=1, ensure_ascii=False))


def verdict(run, now):
    if run["until"] and now >= datetime.fromisoformat(run["until"]):
        return f"the end time {run['until']} has passed"
    if not run.get("keep_going") and not has_open(run):
        return "no open task is left"
    return ""


def has_open(run):
    return any(t["state"] in ("open", "active") for t in run["tasks"])


def next_step(run):
    if has_open(run):
        return "Continue with the next open task."
    return (f"The list is empty and this run keeps going. Find the next work: `{BRAIN_TOOL} next`, then what \"Keep going\" in {SKILL} names. "
            f"Put it in the list with `{TOOL} add`. Is nothing useful left? Then `{TOOL} rest --note \"<why>\"`.")


def describe(run, now):
    left = "no end time"
    if run["until"]:
        minutes = int((datetime.fromisoformat(run["until"]) - now).total_seconds() // 60)
        left = f"end time {run['until']}, {minutes} min left" if minutes >= 0 else f"end time {run['until']} has passed"
    if run.get("keep_going"):
        left += ", keeps going after the last task"
    lines = [f"Autonomous run {run['id']} ({left}).", f"  {permission_line(run)}"]
    lines += [f"  {t['id']}. [{t['state']}] {t['title']}" + (f" - {t['note']}" if t["note"] else "") for t in run["tasks"]]
    return "\n".join(lines)


def closing_order(run, why):
    return (f"Autonomous run {run['id']}: {why}. Start no new task. Bring the current step to a safe state, run "
            f"`{TOOL} finish`, complete the report and give the owner the short version.")


def on_stop(run, now, waiting):
    if waiting or run.get("resting"):
        return None
    why = verdict(run, now)
    if why:
        if run.get("closing"):
            return None
        run["closing"] = True
        return closing_order(run, why)
    mark = hashlib.sha1(json.dumps([run["tasks"], run["log"]], sort_keys=True).encode()).hexdigest()
    run["stalls"] = run.get("stalls", 0) + 1 if run.get("mark") == mark else 0
    run["mark"] = mark
    if run["stalls"] >= STALL_LIMIT:
        return None
    return (f"{describe(run, now)}\nThe run goes on, without questions to the owner. {next_step(run)} "
            f"Record progress with `{TOOL}` (`done`, `park`, `decide`); `park` what cannot go on. Rules: {SKILL}. "
            f"If the owner told you to stop, run `{finish_command(run)}`.")


def finish_command(run):
    return "finish --owner-stopped" if run.get("keep_going") else "finish"


def on_tool(run, now):
    why = verdict(run, now)
    if run.get("told") or not why.startswith("the end time"):
        return None
    run["told"] = True
    return closing_order(run, why)


def context(run, now):
    why = verdict(run, now)
    if why:
        return closing_order(run, why) + f" New work or another end from the owner? First `{TOOL} change`, then `{TOOL} add`."
    return (f"{describe(run, now)}\nAutonomous mode is active. Its rules are in {SKILL}; read it again if you no longer have it. Ask no "
            "questions. A message from the owner always wins: answer it, put new work in the list with `add`, a changed permission with `permit`, a changed end with `change`, and run "
            f"`{finish_command(run)}` if the owner wants to stop. {next_step(run)}")


def handle(data, state=STATE, now=None):
    session = data.get("session_id") or ""
    if not session or not path_for(state, session).is_file():
        return None
    with locked(state) as held:
        return answer(data, session, state, now or datetime.now(), held)


def answer(data, session, state, now, held):
    event = data.get("hook_event_name")
    run = load(state, session)
    if not run:
        return None
    if event == "Stop":
        reason = on_stop(run, now, bool(data.get("background_tasks") or data.get("session_crons")))
        if held:
            with contextlib.suppress(OSError):
                save(state, session, run)
        return {"decision": "block", "reason": reason} if reason else None
    if event == "PreToolUse":
        return {"hookSpecificOutput": {
            "hookEventName": event, "permissionDecision": "deny",
            "permissionDecisionReason": f"Autonomous run {run['id']} is active: ask nothing. Choose the best option that can be undone, "
                                        f"record it with `{TOOL} decide \"...\"` and continue. Rules: {SKILL}."}}
    if event == "PostToolUse":
        text = None if data.get("agent_id") or not held else on_tool(run, now)
        if text:
            save(state, session, run)
    else:
        text = context(run, now)
        if event == "UserPromptSubmit" and held:
            for key in ("stalls", "mark", "resting"):
                run.pop(key, None)
            save(state, session, run)
    return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}} if text else None


def report(run, now, ended):
    lines = [f"# Autonomous run {run['id']}", "", f"Started {run['started']}, ended {now.isoformat(timespec='minutes')}. "
             f"End time given: {run['until'] or 'none'}. Reason for the end: {ended}.", "", permission_line(run), ""]
    for name, title in (("done", "Done"), ("parked", "Parked"), ("active", "Not finished"), ("open", "Not started")):
        rows = [t for t in run["tasks"] if t["state"] == name]
        if rows:
            lines += [f"## {title}", ""] + [f"- {t['title']}" + (f": {t['note']}" if t["note"] else "") for t in rows] + [""]
    lines += ["## Decisions made without the owner", ""] + ([f"- {e['at']}: {e['text']}" for e in run["log"]] or ["- none"])
    return "\n".join(lines + ["", "## For the owner to approve or check", "", ""])


def build_parser():
    parser = argparse.ArgumentParser(prog="autonomy")
    parser.add_argument("--session", default=os.environ.get("CLAUDE_CODE_SESSION_ID") or "manual")
    sub = parser.add_subparsers(dest="cmd", required=True)
    start = sub.add_parser("start")
    end = start.add_mutually_exclusive_group()
    end.add_argument("--until")
    end.add_argument("--for", dest="duration")
    start.add_argument("--task", action="append", default=[])
    start.add_argument("--keep-going", action="store_true", help="find new work after the last task, until the owner stops it or the time has passed")
    for p in (start, sub.add_parser("permit")):
        p.add_argument("--allow", nargs="+", action="extend", default=[], help="money, publish, delete, dependencies, rules, or \"name: limit\"")
        p.add_argument("--wait", nargs="+", action="extend", default=[], help="the same names. rest: all that has no answer; with permit, all that you do not name")
    for name in ("add", "decide"):
        sub.add_parser(name).add_argument("text")
    sub.add_parser("begin").add_argument("task", type=int)
    for name in ("done", "park"):
        p = sub.add_parser(name)
        p.add_argument("task", type=int)
        p.add_argument("--note", required=True)
    change = sub.add_parser("change")
    when = change.add_mutually_exclusive_group()
    when.add_argument("--until")
    when.add_argument("--for", dest="duration")
    when.add_argument("--no-end", action="store_true")
    after = change.add_mutually_exclusive_group()
    after.add_argument("--keep-going", action="store_true")
    after.add_argument("--only-tasks", action="store_true")
    sub.add_parser("rest").add_argument("--note", required=True)
    for name in ("check", "list"):
        sub.add_parser(name)
    sub.add_parser("finish").add_argument("--owner-stopped", action="store_true")
    sub.add_parser("resume").add_argument("run")
    return parser


def end_time(args, now):
    until = parse_until(args.until, now) if args.until else parse_for(args.duration, now) if args.duration else None
    return until.isoformat(timespec="minutes") if until else None


def permit(run, args):
    if not args.allow and not args.wait:
        raise ValueError("say what changes: --allow <name> or --wait <name>")
    kept = {} if "rest" in args.wait else run.get("may", {})
    run["may"] = {**kept, **spoken(args.allow, args.wait)}


def change(run, args, now):
    if not (args.until or args.duration or args.no_end or args.keep_going or args.only_tasks):
        raise ValueError("say what changes: --until, --for, --no-end, --keep-going or --only-tasks")
    if args.until or args.duration or args.no_end:
        run["until"] = end_time(args, now)
    if args.keep_going or args.only_tasks:
        run["keep_going"] = args.keep_going
    for key in ("closing", "told", "stalls", "mark", "resting"):
        run.pop(key, None)


def rest(run, args, now):
    if not run.get("keep_going") or verdict(run, now):
        raise ValueError("only a run that keeps going can rest; use `finish`")
    if has_open(run):
        raise ValueError("an open task is left: do it or park it first")
    run["resting"] = True
    run["log"].append({"at": now.isoformat(timespec="minutes"), "text": f"Rested: {args.note}"})


def start_run(args, state, work, now):
    if load(state, args.session):
        raise ValueError("this session already has a run: use `add` for more tasks, `permit` for a permission, or `finish`")
    if not args.task and not args.keep_going:
        raise ValueError("give each task with --task, or --keep-going when the owner wants you to find the work yourself")
    may = permissions(args.allow, args.wait, config())
    until = end_time(args, now)
    base = now.strftime("%Y-%m-%d-autonomous-%H%M%S")
    taken = {r["id"] for _, r in active(state)} | {p.name for p in Path(work).glob("*-autonomous-*")}
    run_id = next(i for i in [base] + [f"{base}-{n}" for n in range(2, 99)] if i not in taken)
    return {"id": run_id, "started": now.isoformat(timespec="minutes"), "until": until,
            "keep_going": args.keep_going, "may": may, "log": [], "tasks": [{"id": i, "title": t, "state": "open", "note": ""} for i, t in enumerate(args.task, 1)]}


def active(state):
    found = [(p, load(state, p.stem)) for p in sorted(Path(state).glob("*.json"))]
    return [(p, r) for p, r in found if r]


def execute(args, state, work, now):
    old = None
    if args.cmd == "list":
        print("\n".join(describe(r, now) for _, r in active(state)) or "no active run")
        return 0
    if args.cmd == "start":
        run = start_run(args, state, work, now)
    elif args.cmd == "resume":
        if load(state, args.session):
            raise ValueError("this session already has a run")
        old, run = next(((p, r) for p, r in active(state) if r["id"] == args.run), (None, None))
        if not run:
            raise ValueError(f"no active run {args.run}; see `list`")
        for key in ("stalls", "mark", "closing", "told", "resting"):
            run.pop(key, None)
    else:
        run = load(state, args.session)
        if not run:
            raise ValueError("this session has no active run; see `list`")
    if args.cmd in ("begin", "done", "park"):
        task = next((t for t in run["tasks"] if t["id"] == args.task), None)
        if not task:
            raise ValueError(f"the run has no task {args.task}")
        task["state"] = {"begin": "active", "done": "done", "park": "parked"}[args.cmd]
        task["note"] = getattr(args, "note", None) or task["note"]
    elif args.cmd == "add":
        run["tasks"].append({"id": len(run["tasks"]) + 1, "title": args.text, "state": "open", "note": ""})
        run.pop("closing", None)
        run.pop("resting", None)
    elif args.cmd == "permit":
        permit(run, args)
    elif args.cmd == "change":
        change(run, args, now)
    elif args.cmd == "rest":
        rest(run, args, now)
    elif args.cmd == "decide":
        run["log"].append({"at": now.isoformat(timespec="minutes"), "text": args.text})
    why = verdict(run, now)
    if args.cmd == "finish" and args.owner_stopped:
        why = "the owner stopped it"
    if args.cmd == "finish":
        if run.get("keep_going") and not why:
            raise ValueError(f"this run goes on until the owner stops it or its time has passed. {next_step(run)} Did the owner stop it? Then `finish --owner-stopped`")
        path = Path(work) / run["id"] / "REPORT.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(report(run, now, why or "ended before all tasks were done"), encoding="utf-8", newline="\n")
        path_for(state, args.session).unlink()
        print(f"Run ended. Complete the report: {path}")
        return 0
    if args.cmd != "check":
        save(state, args.session, run)
        if old:
            old.unlink()
    print(describe(run, now))
    if args.cmd in ("start", "resume") and args.session == "manual":
        print("No session id: no hook helps this run. Run `check` before each new task and before each final answer.")
    if run.get("resting"):
        print("REST: end your turn. The next message of the owner wakes this run.")
        return 0
    print(f"FINISH: {why}" if why else "CONTINUE" if has_open(run) else f"CONTINUE: {next_step(run)}")
    return 0


def main(argv=None, state=STATE, work=WORK, now=None):
    args = build_parser().parse_args(argv)
    try:
        with locked(state) as held:
            if not held:
                raise ValueError("the state is in use, try again")
            return execute(args, state, work, now or datetime.now())
    except (OSError, ValueError) as error:
        print(f"autonomy: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    utf8()
    sys.exit(main())
