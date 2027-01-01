import argparse
import sys
from pathlib import Path

import activity
import affected
import autonomy
import backlog
import brain_eval
import chat_images
import code_map
import comment_guard
import doctor
import dup_guard
import env_log
import hub
import lint
import pipelines
import process_report
import project_guard
import recall
import session
import setup
import share
import skill_guard
import skills
import updater
from common import ROOT, git, locked, state_dir, utf8


def show(found, good):
    print("\n".join(found) if found else good, file=sys.stderr if found else sys.stdout)
    return 1 if found else 0


def hello(a):
    client = a.client or a.agent.split("-")[0]
    versions = {}
    if a.model:
        versions[env_log.MODEL if client.lower().startswith("claude") else f"{client} model"] = a.model
    if a.version:
        versions[client] = a.version
    activity.hello(ROOT, a.agent, client, a.model, a.session)
    hub.in_background()
    print(session.welcome(ROOT, a.agent, a.session, client, versions))
    print()
    return backlog.main(["next", "--agent", a.agent])


def seen(a):
    with locked(state_dir()) as held:
        if not held:
            return show(["the log is in use; run this again"], "")
        rows = env_log.record(ROOT, {a.component: a.version})
        session.fit_check_rows(ROOT, rows)
    print("added" if rows else "already known")
    return 0


def guard(a):
    found = [f"{path}: added comment: {c[:100]}" for path, c in comment_guard.path_findings(ROOT, a.paths)] if a.which == "comments" else []
    if a.which == "project":
        paths = affected.named(ROOT, a.paths) or affected.changed(ROOT)
        return show(project_guard.problems(ROOT, [(p, p) for p in paths]), "layers, kept lines and better ways: ok")
    return dup_guard.main([]) if a.which == "duplicates" else show(found, "no added comments")


def parser():
    top = argparse.ArgumentParser(prog="brain.py", description="The Brain of this project: start with Brain/README.md")
    sub = top.add_subparsers(dest="command", required=True)
    first = sub.add_parser("hello", help="register at the start of a task (clients without hooks)")
    first.add_argument("--agent", required=True, help="your own fixed name, for example gemini-1")
    first.add_argument("--client", help="for example Codex, Gemini, Cursor")
    first.add_argument("--version", help="version of the client")
    first.add_argument("--model", help="exact model name")
    first.add_argument("--session")
    backlog.add_commands(sub)
    sub.add_parser("run", help="autonomous run: start, begin, done, park, add, permit, change, rest, decide, check, finish", add_help=False)
    sub.add_parser("skills", help="the few skills that fit a task: skills <words> --files <paths>", add_help=False)
    sub.add_parser("pipeline", help="work that comes back, as fixed steps with inputs and a check: run, show, new, check", add_help=False)
    sub.add_parser("sync", help="after a change of a skill or role: renew index and stubs")
    sub.add_parser("doctor", help="find faults in the Brain itself")
    sub.add_parser("test", help="run the project's own checks from project.json")
    sub.add_parser("map", help="where code is and what uses it, without reading files", add_help=False)
    sub.add_parser("recall", help="search what was done, decided and learned here", add_help=False)
    sub.add_parser("tests", help="find and run the tests that your changes can affect", add_help=False)
    sub.add_parser("lint", help="run the linters and own rules on your changes; --fix repairs, --audit says what can be set up", add_help=False)
    sub.add_parser("setup", help="what this computer needs for the project; --install installs it", add_help=False)
    sub.add_parser("images", help="save the pictures of the chats in the project (when switched on)", add_help=False)
    live = sub.add_parser("live", help="share claims and backlog with the other computers now, and show if that works")
    live.add_argument("--repair", action="store_true", help="replace a damaged live backlog by the one of this computer")
    sub.add_parser("hub", help="open the page for people: work, code, knowledge and settings", add_help=False)
    sub.add_parser("update", help="bring this Brain to the newest version; what the project changed stays", add_help=False)
    sub.add_parser("due", help="what must be tested again after a model or tool change")
    known = sub.add_parser("seen", help="record a new model or tool version")
    known.add_argument("component")
    known.add_argument("version")
    checks = sub.add_parser("guard", help="run one guard by hand")
    checks.add_argument("which", choices=("comments", "duplicates", "project"))
    checks.add_argument("paths", nargs="*")
    sub.add_parser("report", help="cost and time of Claude Code sessions", add_help=False)
    sub.add_parser("eval", help="test how well a model works with the Brain", add_help=False)
    sub.add_parser("skill-report", help="how often agents had to be sent to a skill")
    sub.add_parser("install-hook", help="install the commit check in this clone")
    sub.add_parser("pre-commit")
    return top


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    passed_on = {"run": autonomy.main, "report": process_report.main, "eval": brain_eval.main, "map": code_map.main, "recall": recall.main,
                 "tests": affected.main, "setup": setup.main, "images": chat_images.main, "update": updater.main, "hub": hub.main, "skills": skills.main, "pipeline": pipelines.main, "lint": lint.main}
    if argv and argv[0] in passed_on:
        return passed_on[argv[0]](argv[1:])
    a = parser().parse_args(argv)
    if a.command in backlog.COMMANDS:
        return backlog.run(a)
    if a.command in ("hello", "seen", "guard"):
        return {"hello": hello, "seen": seen, "guard": guard}[a.command](a)
    if a.command == "live":
        text, failed = share.show(ROOT, a.repair)
        print(text)
        return int(failed)
    if a.command == "due":
        print("\n".join(env_log.due(ROOT)) or "nothing is due")
        return 0
    if a.command == "pre-commit":
        found = doctor.pre_commit(Path(git(Path.cwd(), "rev-parse", "--show-toplevel").strip() or ROOT))
        return show(["Commit stopped by the Brain:", *found] if found else [], "brain: ok")
    if a.command == "doctor":
        for line in doctor.wording(ROOT):
            print(f"Wording, {line}")
        print("".join(f"{line}\n" for line in doctor.weight(ROOT)), end="")
        return show(doctor.doctor(ROOT), "The Brain is in order.")
    if a.command == "test":
        return show(doctor.run_checks(ROOT), "all checks passed")
    out = {"sync": lambda: skills.sync(ROOT), "install-hook": lambda: [doctor.install_hook(ROOT)],
           "skill-report": lambda: skill_guard.report(state_dir() / "skills") or ["nothing recorded yet"]}[a.command]()
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    utf8()
    sys.exit(main())
