import contextlib
from pathlib import Path
from types import SimpleNamespace

import brain_sync
import code_map
import doctor
import env_log
import setup
import share
from backlog import DONE, LOOK_UP, OPEN, Backlog, describe
from backlog import rows as table_rows
from common import TOOL, locked, read_json, state_dir

NOT_SET_UP = "Setup status: NEW"


def newer(root):
    try:
        home = (state_dir(root) / "source").read_text(encoding="utf-8").strip()
        there, here = Path(home, "VERSION").read_text(encoding="utf-8").strip(), read_json(root / "Brain/.installed.json", {}).get("version", "")
        here = here.split()[0]
        if tuple(map(int, there.split("."))) > tuple(map(int, here.split("."))):
            return f"A newer Universal Brain is on this computer ({here} -> {there}). Tell the owner in one line; on a yes: `python \"{home}/install.py\" update \"{root}\"`."
    except (OSError, ValueError, IndexError):
        pass
    return None


def agent_name(client, session):
    return f"{client}-{session[:6]}" if session else client


def plan(log, summary, where):
    return log.add(SimpleNamespace(type="check", priority="low", state="open", summary=summary, where=where, to=None, skills=None, approved=True, by="brain", after=[], done_when=[]))


def practice_rows(root, now=None):
    log = Backlog(root)
    if not env_log.practice_days(root) or not (root / env_log.LOG).is_file():
        return []
    known = env_log.history(root)
    if not known or LOOK_UP not in log.read(OPEN) and env_log.practices_due(root, table_rows(log.read(DONE)), now):
        made = []
        with contextlib.suppress(ValueError):
            made = [plan(log, f"{LOOK_UP}, and propose what the Brain should change", "Brain/OPTIMIZATION.md, section Outside news")] if known else []
        if made or not known:
            env_log.practices_asked(root, now)
        return made
    return []


def model_switch(root, payload, client):
    if not env_log.model_now(root, payload, client):
        return None
    with locked(state_dir(root)) as held:
        if not held:
            return None
        rows = env_log.record(root, env_log.model_now(root, payload, client))
        added = fit_check_rows(root, rows)
        return "\n\n".join(t for t in (planned(added), env_log.due_notice(root, state_dir(root), rows)) if t) or None


def planned(added):
    return f"A model that is new here was added to the backlog for a fit check ({', '.join(a.split()[0] for a in added)})." if added else None


def fit_check_rows(root, rows, now=None):
    known = {n: v for n, v in env_log.history(root).items() if env_log.is_model(n)}
    fresh = [(n, b, v) for _, n, b, v in rows if env_log.is_model(n)]
    if not fresh or sum(map(len, known.values())) == len(fresh):
        return []
    log = Backlog(root, now)
    text = log.read("Brain/BACKLOG.md")
    made = []
    for name, _, value in fresh:
        summary = f"Fit check for {name} {value}: does the Brain still suit it?"
        if summary not in text:
            made.append(plan(log, summary, "Brain/WORKAROUNDS.md, section When something is due"))
    return made


def welcome(root, agent, session, client, versions, fresh=True):
    state = state_dir(root)
    out = []
    live = share.Share(root, session=session, patience=share.QUICK)
    news = live.refresh()
    with locked(state) as held:
        if not held:
            return "The Brain is busy; run the command again."
        rows = env_log.record(root, versions)
        added, search = fit_check_rows(root, rows), practice_rows(root)
        notice = env_log.due_notice(root, state, rows)
        log = Backlog(root, session=session)
        log.here = live.here
        log.forget_merged()
        busy = log.active()
    ident = f"--agent {agent}" + (f" --session {session}" if session and client != "claude" else "")
    out.append(f"Brain: you are `{agent}`. Use `{ident}` with `{TOOL}` ({TOOL} -h).")
    mine = {i: c for i, c in busy.items() if not log.away(c) and (c["agent"] == agent or session and c["session"] == session)}
    out.append(f"Before you open files: `{TOOL} recall <words>` finds what was done and decided here" +
               (f", `{TOOL} map <name>` gives the lines of code and their users." if code_map.has_code(root) else "."))
    if mine:
        out.append("Yours, in progress:\n" + "\n".join(describe(i, c) for i, c in mine.items()))
    others = {i: c for i, c in busy.items() if i not in mine}
    if others:
        out.append("Other agents work on this now; leave these items and files alone:\n" + "\n".join(describe(i, c, log.away(c)) for i, c in others.items()))
    out += news
    if live.problem():
        out.append(share.warning(live.where, live.problem()))
    project = root / "Brain/PROJECT.md"
    if project.is_file() and NOT_SET_UP in project.read_text(encoding="utf-8"):
        out.append("This Brain is new in this project. Before the first real task, follow Brain/skills/grow-the-brain/SKILL.md, section First run.")
    if doctor.install_hook(root) == "commit check: installed":
        out.append("The commit check of the Brain is now installed in this clone.")
    out += [text for text in (setup.notice(root), newer(root)) if text]
    if added:
        out.append(planned(added))
    if search:
        out.append(f"It is time to look up current best practices: {search[0].split()[0]} is on the backlog for it. Tell the owner in one line; your task goes first.")
    if notice:
        out.append(notice)
    if not session:
        changed = brain_sync.news(root, state / "sync", f"agent-{agent}")
        if changed:
            out.append(changed)
    elif fresh:
        brain_sync.news(root, state / "sync", session, fresh=True)
    return "\n\n".join(out)
