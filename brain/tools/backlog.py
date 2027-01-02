import argparse
import contextlib
import functools
import hashlib
import json
import os
import posixpath
import re
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import activity
from common import ROOT, TOOL, config, git, locked, paths_of, read_json, reading, state_dir, utf8, write
from env_log import LOOKED_UP
from skills import for_item
from recall import words

OPEN = "Brain/BACKLOG.md"
DONE = "Brain/BACKLOG-DONE.md"
WORK = "Brain/work"
TYPES = ("bug", "security", "feature", "design", "content", "polish", "cleanup", "architecture", "research", "check")
PRIORITIES = ("high", "medium", "low")
RESULTS = ("done", "dropped", "kept as feature")
CHOICES = ("open", "waits for owner", "approved", "on hold", "in progress", "done", "dropped")
OWNER = "owner"
DELETED = ("dropped", "Deleted by the owner", "deleted")
QUIET = timedelta(days=2)
REMIND = timedelta(hours=1)
STAMP = "%Y-%m-%d %H:%M"
TIME = r"\d{4}-\d\d-\d\d \d\d:\d\d"
ROW = re.compile(r"^\| B\d+ \|[^\r\n]*", re.M)
HEADER = re.compile(r"^\| Id \|.*\r?\n\|[-| ]+\|", re.M)
TAKEN = re.compile(rf"in progress \(([^,()]+), ([^,()]+), ({TIME})\)")
STATE = re.compile(rf"open|waits for owner|approved \(\d{{4}}-\d\d-\d\d\)|on hold \(.+\)|{TAKEN.pattern}")
FOR = re.compile(r"([^()]+?)(?: \(([^()]+)\))?")
AFTER = re.compile(r" \*\*After:\*\* (B\d+(?:, B\d+)*)")
DONE_WHEN = re.compile(r" \*\*Done when:\*\* (.*?)(?= \*\*(?:After:|Stopped \d)|$)")
MARKS = re.compile(r"\*\*((?:After|Done when|Checked|Where|Why dropped):)\*\*|\*\*(?=Stopped \d)")
PARTS = re.compile(r" \*\*(Where|Done when|Why dropped|Checked):\*\* (.*?)(?= \*\*(?:Where|Done when|Why dropped|Checked):\*\*|$)")
DOUBLE = "double"
LOOK_UP = "Look up current best practices for the models and clients that work here"
ANYONE = "anyone"
NEW = "new"
PAUSE = 5
ALIKE = 0.5
CELLS = 9
IDENT, TYPE, PRIORITY, STATUS, SUMMARY, WHERE, WHO, ADDED, BY = range(CELLS)


def cells(line):
    return [c.strip() for c in re.split(r"(?<!\\)\|", line.strip())[1:-1]]


def rows(text):
    return [cells(line) for line in ROW.findall(text)]


def line(row):
    return "| " + " | ".join(row) + " |"


def identity(row):
    return [row[n] for n in (ADDED, BY, SUMMARY, WHERE)]


def fresh_file(root):
    return state_dir(root) / "share" / f"fresh-{hashlib.sha1(str(Path(root).resolve()).encode()).hexdigest()[:10]}.json"


def number(ident):
    return int(ident[1:])


def clean(text):
    return re.sub(r"(?<!\\)\|", r"\\|", " ".join(text.split()))


def is_time(text):
    try:
        datetime.strptime(text, STAMP)
        return True
    except ValueError:
        return False


def slug(text):
    return "-".join(re.findall(r"[a-z0-9]+", text.lower())[:5]) or "task"


def assigned(row):
    match = FOR.fullmatch(row[WHO])
    if not match:
        return ANYONE, []
    return match[1].strip(), [s.strip() for s in (match[2] or "").split(",") if s.strip()]


def awaited(summary):
    return [i for found in AFTER.findall(summary) for i in found.split(", ")]


def plain(text):
    return MARKS.sub(lambda m: m[1] or "", clean(text))


def bare(summary):
    return DONE_WHEN.sub("", AFTER.sub("", summary))


def rewritten(summary, text=None, wanted=None):
    first, *stops = re.split(r"(?= \*\*Stopped \d)", bare(summary))
    conditions = [c for found in DONE_WHEN.findall(summary) for c in found.split("; ")] if wanted is None else [c for c in map(plain, wanted) if c]
    done_when = f" **Done when:** {'; '.join(conditions)}" if conditions else ""
    return ordered((first if text is None else plain(text)) + "".join(stops) + done_when, awaited(summary))


def is_deleted(row):
    return len(row) == 6 and (row[2], row[5]) == (DELETED[0], DELETED[2])


def is_dropped(row):
    return len(row) == 6 and row[2] == DELETED[0] and not is_deleted(row)


def kept_idea(row, said):
    idea, points = bare(row[SUMMARY]), "; ".join(DONE_WHEN.findall(row[SUMMARY]))
    parts = (("Where", row[WHERE] if row[WHERE] != "not said" else ""), ("Done when", points), ("Why dropped", said if said.casefold() != idea.casefold() else ""))
    return idea + "".join(f" **{name}:** {text}" for name, text in parts if text)


def circle(ident, waits):
    seen, ahead = set(), list(waits.get(ident, []))
    while ahead:
        step = ahead.pop()
        if step == ident:
            return True
        if step not in seen:
            seen.add(step)
            ahead += waits.get(step, [])
    return False


def renumbered(a, moved):
    def new(value):
        return re.sub(r"B\d+", lambda m: moved.get(m[0], m[0]), value) if isinstance(value, str) else [new(v) for v in value]

    return argparse.Namespace(**{k: new(v) if k in ("id", "after", "above", "below") and v else v for k, v in vars(a).items()}) if moved else a


def ordered(summary, idents):
    rest = AFTER.sub("", summary)
    return f"{rest} **After:** {', '.join(dict.fromkeys(idents))}" if idents else rest


def is_for(name, agent):
    name, agent = name.casefold(), agent.casefold()
    return name == ANYONE or agent == name or agent.startswith(name + "-")


def row_problems(row):
    if len(row) != CELLS or not all(row):
        return [f"{row[0]}: needs {CELLS} filled cells, has {sum(map(bool, row))}"]
    found = []
    if row[TYPE] not in TYPES:
        found.append(f"{row[0]}: unknown type `{row[TYPE]}`; use one of {', '.join(TYPES)}")
    if row[PRIORITY] not in PRIORITIES:
        found.append(f"{row[0]}: unknown priority `{row[PRIORITY]}`; use high, medium or low")
    taken = TAKEN.fullmatch(row[STATUS])
    if not STATE.fullmatch(row[STATUS]) or taken and not is_time(taken[3]):
        found.append(f"{row[0]}: unknown state `{row[STATUS]}`; see the table of states in {OPEN}")
    if not FOR.fullmatch(row[WHO]):
        found.append(f"{row[0]}: For must be a name, or a name with skills: `anyone (test-design)`")
    if not is_time(row[ADDED]):
        found.append(f"{row[0]}: Added needs a date and time, for example 2027-01-31 14:05")
    return found


def problems(open_text, done_text, before_open="", before_done=""):
    opened, closed = rows(open_text), rows(done_text)
    found = [p for row in opened for p in row_problems(row)]
    known = {r[0] for r in rows(before_done)}
    for row in closed:
        if row[0] not in known and (len(row) != 6 or not all(row) or row[2] not in RESULTS):
            found.append(f"{row[0]}: a closed row needs six filled cells and the result {', '.join(RESULTS)}")
    ids = [r[0] for r in opened + closed]
    found += [f"{i}: stands more than once in {OPEN} and {DONE}" for i in sorted({i for i in ids if ids.count(i) > 1})]
    highest = max(map(number, ids), default=0)
    found += [f"{r[0]}: waits for {i}, which is in neither {OPEN} nor {DONE}" for r in opened if len(r) == CELLS for i in awaited(r[SUMMARY]) if i not in ids and number(i) > highest]
    waits = {r[0]: awaited(r[SUMMARY]) for r in opened if len(r) == CELLS}
    found += [f"{i}: waits for itself, through the items that it waits for; `assign {i} --after none` opens the circle" for i in waits if circle(i, waits)]
    gone = {r[0] for r in rows(before_open)} - set(ids)
    found += [f"{i}: left {OPEN} without a row in {DONE}; commit both files together" for i in sorted(gone)]
    return found


def tidy(path, root):
    path, base = str(path).replace("\\", "/").strip(), Path(root).as_posix().rstrip("/")
    if os.path.isabs(path) and not path.casefold().startswith(base.casefold() + "/"):
        path, base = (os.path.realpath(p).replace("\\", "/").rstrip("/") for p in (path, base))
    if path.casefold().startswith(base.casefold() + "/"):
        path = path[len(base) + 1:]
    path = posixpath.normpath(path or ".")
    return "**" if path == "." or path.casefold() == base.casefold() else path


def home(path, root):
    root = Path(root).resolve()
    for folder in Path(path).parents if os.path.isabs(path) else ():
        with contextlib.suppress(OSError):
            if folder.resolve() == root:
                return root
            if (folder / ".git").is_file():
                place = Path(folder, (folder / ".git").read_text(encoding="utf-8").partition("gitdir:")[2].strip()).resolve()
                return folder if place.parent == root / ".git/worktrees" else root
    return root


def owner(claim):
    return claim.get("computer"), claim["task"]


def has_sign(pattern):
    return "*" in pattern or "?" in pattern


@functools.lru_cache(4096)
def matcher(pattern):
    parts = re.split(r"(\*\*/|\*\*|\*|\?)", pattern)
    signs = {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}
    regex = "".join(signs.get(p, re.escape(p)) for p in parts)
    return re.compile(regex + "(?:/.*)?", re.I)


def covers(pattern, path):
    if has_sign(pattern):
        return matcher(pattern).fullmatch(path) is not None
    pattern, path = pattern.casefold(), path.casefold()
    return path == pattern or path.startswith(pattern + "/")


@functools.lru_cache(256)
def covered(pattern, files):
    return [f for f in files if covers(pattern, f)]


def upward(path):
    parts = path.casefold().split("/")
    return ["/".join(parts[:n]) for n in range(len(parts), 0, -1)]


def not_ours(root, path):
    return any(covers(pattern, path) for pattern in paths_of(root, "not_ours"))


def overlap(ours, theirs, files):
    files, plain, above = tuple(files), set(), {}
    for b in theirs:
        if not has_sign(b):
            plain.add(b.casefold())
            for up in upward(b):
                above.setdefault(up, b)
    signed = [b for b in theirs if has_sign(b)]
    for a in ours:
        if not has_sign(a):
            if any(up in plain for up in upward(a)):
                return a
            if a.casefold() in above:
                return above[a.casefold()]
        for b in theirs if has_sign(a) else signed:
            if covers(a, b) or covers(b, a):
                return a if covers(b, a) else b
            few, other = (a, b) if has_sign(a) else (b, a)
            hit = next((f for f in covered(few, files) if covers(other, f)), None)
            if hit:
                return hit
    return None


class Busy(ValueError):
    pass


class Backlog:
    def __init__(self, root=ROOT, now=None, session=None, here=""):
        self.root, self.now, self.session = Path(root), now or datetime.now(), session
        self.state = state_dir(root)
        self.file = self.state / "claims.json"
        self.here = here

    def read(self, name):
        return (self.root / name).read_bytes().decode("utf-8")

    def known(self):
        try:
            return read_json(self.file, {})
        except ValueError:
            if not (self.state / "share/claims.json").is_file():
                raise
            return {}

    def knows_claims(self):
        return "claims" in self.known()

    def memory(self):
        return {"claims": {}, "closed": {}, "last": 0, **self.known()}

    def put(self, name, text):
        write(self.root / name, text)

    def remember(self, memory):
        write(self.file, json.dumps(memory, indent=1, ensure_ascii=False))

    def unshared(self, kind, ident, row, end=None):
        value = {"made": {}, "ended": {}, "lines": {}, **read_json(fresh_file(self.root), {})}
        new = value["made"].pop(ident, None) and kind == "ended"
        value[kind][ident] = identity(row) + ([NEW] if new else [])
        if end:
            value["lines"][ident] = end
        write(fresh_file(self.root), json.dumps(value, ensure_ascii=False))

    def find(self, ident):
        for text in ROW.findall(self.read(OPEN)):
            row = cells(text)
            if row[0] == ident:
                bad = row_problems(row)
                if bad:
                    raise ValueError("; ".join(bad))
                return text, row
        raise ValueError(f"{ident} is not in {OPEN}; closed items are in {DONE}")

    def replace(self, text, row):
        self.put(OPEN, self.read(OPEN).replace(text, line(row), 1))

    def project_files(self):
        listed = git(self.root, "ls-files", "-co", "--exclude-standard", "-z")
        return [f for f in listed.split("\0") if f]

    def clash(self, ident, claim, files, memory):
        if not files:
            return None
        others = {i: c for i, c in memory["claims"].items() if i != ident and c["files"] and owner(c) != owner(claim)}
        known = self.project_files() if any(map(has_sign, [*files, *(f for c in others.values() for f in c["files"])])) else []
        for other, held in others.items():
            hit = overlap(files, held["files"], known)
            if hit:
                return f"{hit} is claimed by {held['agent']}{self.away(held)} for {other} (since {held['since']})"
        return None

    def claimable(self, paths):
        found = [tidy(p, self.root) for p in paths]
        outside = [p for p in found if p.startswith("../") or os.path.isabs(p)]
        if outside:
            raise ValueError(f"outside the project: {', '.join(outside)}")
        return list(dict.fromkeys(found))

    def who(self, a):
        skills = ", ".join(s.strip() for s in (a.skills or "").split(",") if s.strip())
        unknown = [s for s in skills.split(", ") if s and not (self.root / "Brain/skills" / s / "SKILL.md").is_file()]
        if unknown:
            raise ValueError(f"no such skill: {', '.join(unknown)}; see Brain/skills/INDEX.md")
        name = clean(a.to or ANYONE)
        return f"{name} ({skills})" if skills else name

    def order(self, ident, wanted):
        wanted = [i for text in wanted for i in text.replace(",", " ").split()]
        if wanted == ["none"]:
            return []
        opened = {r[0]: r for r in rows(self.read(OPEN)) if len(r) == CELLS}
        known = {*opened, *(r[0] for r in rows(self.read(DONE)))}
        unknown = [i for i in wanted if i not in known]
        if unknown:
            raise ValueError(f"no such item: {', '.join(unknown)}")
        if circle(ident, {**{i: awaited(r[SUMMARY]) for i, r in opened.items()}, ident: wanted}):
            raise ValueError(f"{ident} would wait for itself: the order makes a circle")
        return wanted

    def blockers(self, row, memory):
        still_open = {r[0] for r in rows(self.read(OPEN))} - set(memory["closed"])
        return [i for i in awaited(row[SUMMARY]) if i in still_open]

    def may_start(self, row):
        return row[STATUS].startswith("approved") or row[STATUS] == "open" and not config(self.root).get("approval_before_start", True)

    def conditions(self, row):
        general = config(self.root).get("done_when", [])
        return DONE_WHEN.findall(row[SUMMARY]) + [c.strip() for c in (general if isinstance(general, list) else []) if isinstance(c, str) and c.strip()]

    def add(self, a):
        opened, closed, memory = self.read(OPEN), self.read(DONE), self.memory()
        last = max([number(r[0]) for r in rows(opened) + rows(closed)] + [memory["last"]])
        ident = a.made = f"B{last + 1:03d}"
        state = f"approved ({self.now:%Y-%m-%d})" if a.approved else clean(a.state)
        wanted = [c for c in map(plain, a.done_when) if c]
        summary = plain(a.summary) + (f" **Done when:** {'; '.join(wanted)}" if wanted else "")
        summary = ordered(summary, self.order(ident, a.after)) if a.after else summary
        row = [ident, a.type, a.priority, state, summary, clean(a.where), self.who(a), self.now.strftime(STAMP), clean(a.by)]
        bad = row_problems(row)
        if bad or state.startswith("in progress"):
            raise ValueError("; ".join(bad) or "add the row first, then use start")
        rank = PRIORITIES.index(a.priority)
        spot = None
        for match in ROW.finditer(opened):
            if cells(match[0])[PRIORITY] in PRIORITIES[: rank + 1]:
                spot = match.end()
        if spot is None:
            header = HEADER.search(opened)
            if not header:
                raise ValueError(f"{OPEN} has no table of open items")
            spot = header.end()
        newline = "\r\n" if "\r\n" in opened else "\n"
        self.unshared("made", ident, row)
        self.put(OPEN, opened[:spot] + newline + line(row) + opened[spot:])
        memory["last"] = last + 1
        self.remember(memory)
        return "\n".join([f"{ident} added", *self.alike(row, opened, closed)])

    def alike(self, row, opened, closed):
        mine, found = set(words(bare(row[SUMMARY]))), []
        known = [(r[0], r[STATUS], r[SUMMARY]) for r in rows(opened) if len(r) == CELLS]
        known += [(r[0], r[2], r[4]) for r in rows(closed) if len(r) == 6 and r[2] == "kept as feature"]
        known += [(r[0], f"dropped, because: {r[5]}", PARTS.sub("", r[4])) for r in rows(closed) if is_dropped(r) and r[5].casefold() != DOUBLE]
        for ident, state, summary in known:
            theirs = set(words(bare(summary)))
            if len(mine & theirs) > 1 and len(mine & theirs) >= ALIKE * min(len(mine), len(theirs)):
                found.append(f"Looks like {ident} ({state}): {summary[:160]}. When it is the same, close the new one: "
                             f"`{TOOL} done {row[0]} --agent <you> --result dropped --summary 'same as {ident}' --reason {DOUBLE}`")
        return found[:3]

    def approve(self, a):
        found = [(ident, *self.find(ident)) for ident in dict.fromkeys(a.id)]
        busy = [ident for ident, _, row in found if row[STATUS].startswith("in progress")]
        if busy:
            raise ValueError(f"{', '.join(busy)} is already in progress")
        for _, text, row in found:
            row[STATUS] = f"approved ({self.now:%Y-%m-%d})"
            self.replace(text, row)
        return f"{', '.join(ident for ident, *_ in found)} {'is' if len(found) == 1 else 'are'} approved"

    def turn(self, row, memory):
        order = memory.get("order") or []
        return PRIORITIES.index(row[PRIORITY]) if row[PRIORITY] in PRIORITIES else len(PRIORITIES), order.index(row[0]) if row[0] in order else len(order), number(row[0])

    def move(self, ident, above, below):
        memory, other = self.memory(), above or below
        opened = {r[0]: r for r in rows(self.read(OPEN)) if len(r) == CELLS}
        if other not in opened or other == ident:
            raise ValueError(f"{other} is not another open item")
        if opened[other][PRIORITY] != opened[ident][PRIORITY]:
            raise ValueError(f"{ident} is {opened[ident][PRIORITY]} and {other} is {opened[other][PRIORITY]}: the order holds within one priority")
        order = [i for i in sorted(opened, key=lambda i: self.turn(opened[i], memory)) if i != ident]
        order.insert(order.index(other) + bool(below), ident)
        memory.update(order=order, order_fresh=True)
        self.remember(memory)

    def change(self, a):
        texts = a.summary is not None or a.where is not None or a.done_when is not None
        if not (a.type or a.priority or a.state or a.to or a.above or a.below or texts):
            raise ValueError("say what changes: --type, --priority, --state, --summary, --where, --done-when, --to, --above or --below")
        if a.summary is not None and not plain(a.summary):
            raise ValueError("the summary needs a text")
        text, row = self.find(a.id)
        memory, taken = self.memory(), TAKEN.fullmatch(row[STATUS])
        claim = memory["claims"].get(a.id)
        holder = claim["agent"] if claim else taken[2] if taken else None
        if a.state and holder and holder != OWNER and not a.take_over:
            raise ValueError(f"{a.id} is taken by {holder}{self.away(claim)}. Only the owner takes it away (--take-over)")
        if a.state == "in progress":
            self.start(argparse.Namespace(id=a.id, agent=OWNER, task=None, files=[], approved=True, take_over=True))
            memory = self.memory()
            memory["claims"][a.id]["files"] = []
            self.remember(memory)
        elif a.state and memory["claims"].pop(a.id, None):
            self.remember(memory)
        text, row = self.find(a.id)
        row[TYPE], row[PRIORITY] = a.type or row[TYPE], a.priority or row[PRIORITY]
        if texts:
            row[SUMMARY], row[WHERE] = rewritten(row[SUMMARY], a.summary, a.done_when), clean(a.where) or "not said" if a.where is not None else row[WHERE]
        if a.to:
            row[WHO] = self.who(argparse.Namespace(to=a.to, skills=", ".join(assigned(row)[1])))
        if a.state in ("open", "waits for owner"):
            row[STATUS] = a.state
        elif a.state == "approved" and not row[STATUS].startswith("approved"):
            row[STATUS] = f"approved ({self.now:%Y-%m-%d})"
        elif a.state == "on hold":
            row[STATUS] = f"on hold ({clean(a.reason or '') or 'by the owner'})"
        bad = row_problems(row)
        if bad:
            raise ValueError("; ".join(bad))
        self.replace(text, row)
        if (a.above or a.below) and a.state not in ("done", "dropped"):
            self.move(a.id, a.above, a.below)
        if a.state in ("done", "dropped"):
            return self.done(argparse.Namespace(id=a.id, agent=holder or OWNER, result=a.state, summary=bare(row[SUMMARY]), reason=a.reason or f"{'dropped' if a.state == 'dropped' else 'closed'} by the owner", checked="the owner closed it" if a.state == "done" and self.conditions(row) else None))
        lost = f". {holder} worked on it: tell that agent to stop" if a.state and holder and holder != OWNER else ""
        return f"{a.id} is now {row[TYPE]}, {row[PRIORITY]}, {row[STATUS]}{lost}"

    def delete(self, a):
        memory, said = self.memory(), []
        for ident in dict.fromkeys(a.id):
            old = next((text for text in ROW.findall(self.read(DONE)) if cells(text)[0] == ident), None)
            if old:
                row = cells(old)
                self.put(DONE, self.read(DONE).replace(old, line([ident, row[1], DELETED[0], row[3], *DELETED[1:]]), 1))
                self.unnoted(ident)
                continue
            _, row = self.find(ident)
            claim, taken = memory["claims"].get(ident), TAKEN.fullmatch(row[STATUS])
            holder = claim["agent"] if claim else taken[2] if taken else None
            if holder and holder != OWNER and not a.take_over:
                raise ValueError(f"{ident} is taken by {holder}{self.away(claim)}. Only the owner takes it away (--take-over)")
            if memory["claims"].pop(ident, None):
                self.remember(memory)
            said.append(self.done(argparse.Namespace(id=ident, agent=holder or OWNER, result=DELETED[0], summary=DELETED[1], reason=DELETED[2], checked=None)).partition("; its files are free")[2])
            self.unnoted(ident)
            memory = self.memory()
        return f"{', '.join(dict.fromkeys(a.id))} deleted; the number stays used, so that no computer brings it back{''.join(said)}"

    def unnoted(self, ident):
        import share
        if share.remote(self.root):
            return
        value = read_json(fresh_file(self.root), {})
        for known in value.values():
            known.pop(ident, None)
        write(fresh_file(self.root), json.dumps(value, ensure_ascii=False))

    def dropped(self, a):
        found = [r for r in rows(self.read(DONE)) if is_dropped(r) and set(words(" ".join(a.words))) <= set(words(" ".join(r)))]
        return "\n".join(f"{r[0]} [{r[1]}] {r[3][:10]}: {plain(r[4])} | reason: {r[5]}" for r in found[:a.count]) or "Nothing was dropped" + (" about this." if a.words else ".")

    def waiting(self, a):
        found = [r for r in rows(self.read(OPEN)) if len(r) == CELLS and r[STATUS] in ("open", "waits for owner")]
        found.sort(key=lambda r: (PRIORITIES.index(r[PRIORITY]) if r[PRIORITY] in PRIORITIES else len(PRIORITIES), number(r[0])))
        return "\n".join(f"{r[0]} [{r[PRIORITY]} {r[TYPE]}] {r[SUMMARY][:200]} | from: {r[BY]}" for r in found) or "Nothing waits for the owner's approval."

    def mixed(self, paths):
        owners = {}
        for ident, claim in self.memory()["claims"].items():
            hit = [p for p in paths if any(covers(f, p) for f in claim["files"])]
            if hit:
                owners.setdefault((claim["agent"], self.away(claim)), []).append((ident, hit[0]))
        found = [f"{path} is claimed by {agent}{away} for {ident}: leave it out of this commit" for (agent, away), held in owners.items() if away for ident, path in held]
        here = sorted(agent for agent, away in owners if not away)
        if len(here) > 1:
            found.append(f"this commit holds claimed files of {', '.join(here)}: each agent commits its own files, with `git commit --only -- <paths>`")
        return found

    def assign(self, a):
        text, row = self.find(a.id)
        name, skills = assigned(row)
        a.to = a.to or name
        a.skills = ", ".join(skills) if a.skills is None else a.skills
        row[WHO] = self.who(a)
        if a.after:
            row[SUMMARY] = ordered(row[SUMMARY], self.order(a.id, a.after))
        self.replace(text, row)
        waits = awaited(row[SUMMARY])
        return f"{a.id} is for {row[WHO]}" + (f", after {', '.join(waits)}" if waits else "")

    def start(self, a):
        text, row = self.find(a.id)
        memory = self.memory()
        agent, claim = clean(a.agent), memory["claims"].get(a.id)
        task = clean(a.task or (claim or {}).get("task") or f"{a.id}-{slug(row[SUMMARY])}")
        if a.id in memory["closed"]:
            raise ValueError(f"{a.id} was closed in another checkout ({memory['closed'][a.id]}) and waits for its merge")
        taken = TAKEN.fullmatch(row[STATUS])
        holder = (claim["agent"], claim["task"]) if claim else (taken[2], taken[1]) if taken else None
        if holder and (holder != (agent, task) or self.away(claim)) and not a.take_over:
            raise ValueError(f"{a.id} is taken by {holder[0]}{self.away(claim)} (task {holder[1]}). Leave it alone; only the owner gives it to another agent (--take-over)")
        name, skills = assigned(row)
        if not is_for(name, agent) and not a.take_over:
            raise ValueError(f"{a.id} is assigned to {name}. Take another item, or ask the owner")
        needs_yes = config(self.root).get("approval_before_start", True)
        if not holder and needs_yes and not row[STATUS].startswith("approved") and not a.approved:
            raise ValueError(f"{a.id} is `{row[STATUS]}`: the owner has not approved it. Did the owner ask for it in this conversation? Then add --approved")
        blockers = [] if holder else self.blockers(row, memory)
        if blockers:
            raise ValueError(f"{a.id} waits for {', '.join(blockers)}, which must be closed first. Take other work. When the order is wrong: `{TOOL} assign {a.id} --after none`")
        files = self.claimable(a.files) or (claim or {}).get("files", [])
        clash = self.clash(a.id, {"computer": self.here, "task": task}, files, memory)
        if clash:
            raise Busy(f"nothing started: {clash}. Choose other files or other work")
        since = claim["since"] if claim else taken[3] if taken else self.now.strftime(STAMP)
        before = claim["before"] if claim else "open" if taken or a.approved else row[STATUS]
        row[STATUS] = f"in progress ({task}, {agent}, {since})"
        if not TAKEN.fullmatch(row[STATUS]):
            raise ValueError("task and agent may not hold a comma or brackets")
        memory["claims"][a.id] = {"task": task, "agent": agent, "session": self.session, "files": files,
                                  "since": since, "before": before, "computer": self.here, "asked": self.now.strftime(STAMP)}
        self.remember(memory)
        self.replace(text, row)
        out = [f"{a.id} is yours: {row[STATUS]}", f"Task folder: {WORK}/{task}/"]
        out.append(f"Files: {', '.join(files)}" if files else f"No files claimed yet. Before you edit: `{TOOL} files {a.id} --agent {agent} <paths>`")
        conditions = self.conditions(row)
        if conditions:
            out.append(f"Done when: {'; '.join(conditions)}. Close it with --checked '<what you saw for each>'")
        chosen = skills or for_item(self.root, f"{bare(row[SUMMARY])} {row[WHERE]}", files)
        if chosen:
            out.append(f"Read first: {', '.join(path for s in chosen for path in reading(self.root, 'skills', s))}. Leave the other skills closed until the work turns to them")
        import pipelines
        ready = pipelines.hint(self.root, bare(row[SUMMARY]))
        if ready:
            out.append(ready)
        return "\n".join(out)

    def away(self, claim):
        return " on another computer" if self.here and claim and claim.get("computer") and claim["computer"] != self.here else ""

    def held(self, a, memory):
        text, row = self.find(a.id)
        claim = memory["claims"].get(a.id)
        taken = TAKEN.fullmatch(row[STATUS])
        holder = claim["agent"] if claim else taken[2] if taken else None
        if holder and (holder != clean(a.agent) or self.away(claim)):
            raise ValueError(f"{a.id} is held by {holder}{self.away(claim)}, not by you ({a.agent})")
        return text, row, claim

    def files(self, a):
        memory = self.memory()
        _, row, claim = self.held(a, memory)
        if not claim:
            raise ValueError(f"{a.id} has no claim on this computer; use start first")
        added = self.claimable(a.paths)
        clash = self.clash(a.id, claim, added, memory)
        if clash:
            raise Busy(f"nothing claimed: {clash}")
        claim["files"] = list(dict.fromkeys(claim["files"] + added))
        claim["session"] = self.session or claim["session"]
        self.remember(memory)
        return f"{a.id} holds: {', '.join(claim['files'])}"

    def stop(self, a):
        memory = self.memory()
        text, row, claim = self.held(a, memory)
        if not row[STATUS].startswith("in progress"):
            raise ValueError(f"{a.id} is not in progress")
        memory["claims"].pop(a.id, None)
        row[STATUS] = claim["before"] if claim else "open"
        row[SUMMARY] += f" **Stopped {self.now.strftime(STAMP)}, left to do:** {plain(a.left)}"
        self.replace(text, row)
        self.remember(memory)
        return f"{a.id} is {row[STATUS]} again and its files are free"

    def done(self, a):
        memory = self.memory()
        text, row, claim = self.held(a, memory)
        taken = TAKEN.fullmatch(row[STATUS])
        reason = clean(a.reason or (taken[1] if taken else ""))
        if not reason:
            raise ValueError("give the task or the reason with --reason")
        conditions = self.conditions(row) if a.result == "done" else []
        if conditions and not (a.checked or "").strip():
            raise ValueError(f"{a.id} is done when: {'; '.join(conditions)}. Look at each one, then add --checked '<what you saw>'. "
                             f"When one does not hold yet, go on, or use `{TOOL} stop {a.id} --agent {clean(a.agent)} --left '...'`")
        closed = re.sub(rf"^\| {a.id} \|[^\r\n]*\r?\n?", "", self.read(DONE), flags=re.M)
        header = HEADER.search(closed)
        if not header:
            raise ValueError(f"{DONE} has no table")
        newline = "\r\n" if "\r\n" in closed else "\n"
        summary = clean(a.summary)
        if a.result == DELETED[0] and (summary, reason) != DELETED[1:] and LOOK_UP not in row[SUMMARY]:
            summary = kept_idea(row, plain(a.summary))
        if LOOK_UP in row[SUMMARY] and not summary.casefold().startswith(LOOKED_UP.casefold()):
            summary = f"{LOOKED_UP}: {summary}"
        new = [a.id, row[TYPE], a.result, self.now.strftime(STAMP), summary + (f" **Checked:** {clean(a.checked)}" if a.checked else ""), reason]
        self.unshared("ended", a.id, row, new)
        self.put(DONE, closed[: header.end()] + newline + line(new) + closed[header.end():])
        self.put(OPEN, re.sub(re.escape(text) + r"\r?\n?", "", self.read(OPEN), count=1))
        memory["claims"].pop(a.id, None)
        if self.root.resolve() != self.state.parents[1].resolve():
            memory["closed"][a.id] = f"{a.result}, {self.now.strftime(STAMP)}"
        self.remember(memory)
        left = [r for r in rows(self.read(OPEN)) if len(r) == CELLS and a.id in awaited(r[SUMMARY]) and self.may_start(r) and not self.blockers(r, memory)]
        after = f". {', '.join(r[0] for r in left)} waited for it and can start now" + ("; check if that still makes sense" if a.result != "done" else "") if left else ""
        return f"{a.id} closed as {a.result}; its files are free{after}"

    def active(self):
        memory = self.memory()
        found = {i: dict(c) for i, c in memory["claims"].items()}
        for row in rows(self.read(OPEN)):
            taken = TAKEN.fullmatch(row[STATUS]) if len(row) == CELLS else None
            if taken and row[0] not in found:
                found[row[0]] = {"task": taken[1], "agent": taken[2], "since": taken[3], "files": [], "session": None}
        for claim in found.values():
            claim["sign"] = self.last_sign(claim)
        return found

    def last_sign(self, claim):
        times = [datetime.strptime(claim["since"], STAMP)]
        for folder in (self.root / place / claim["task"] for place in (WORK, *paths_of(self.root, "work_folders"))):
            times += [datetime.fromtimestamp(p.stat().st_mtime) for p in folder.rglob("*") if p.is_file()]
        return max(times)

    def next(self, a):
        busy, memory = self.active(), self.memory()
        ready, waiting, later = [], 0, []
        for row in rows(self.read(OPEN)):
            if len(row) != CELLS or row[0] in busy or row[0] in memory["closed"]:
                continue
            name, _ = assigned(row)
            if self.may_start(row):
                blockers = self.blockers(row, memory)
                if blockers and is_for(name, clean(a.agent)):
                    later.append(f"{row[0]} waits for {', '.join(blockers)}")
                elif is_for(name, clean(a.agent)):
                    ready.append((name.casefold() == ANYONE, self.turn(row, memory), row))
            elif row[STATUS] in ("open", "waits for owner"):
                waiting += 1
        out = [f"{r[0]} [{r[PRIORITY]} {r[TYPE]}] {bare(r[SUMMARY])[:200]} | where: {r[WHERE][:120]} | for: {r[WHO]}" for *_, r in sorted(ready)[: a.count]]
        if not out:
            out.append("Nothing is ready for you.")
        if later:
            out.append(f"Not yet: {'; '.join(later[:a.count])}.")
        if waiting:
            out.append(f"{waiting} more item(s) wait for the owner's approval (`waiting` lists them).")
        return "\n".join(out)

    def guard_edit(self, path, session):
        path = tidy(path, home(path, self.root))
        memory = self.memory()
        for ident, claim in memory["claims"].items():
            if claim["session"] == session and session:
                continue
            if any(covers(p, path) for p in claim["files"]):
                return (f"{path} is claimed by {claim['agent']}{self.away(claim)} for {ident} (task {claim['task']}, since {claim['since']}). Only that agent changes it, "
                        f"by any route, the shell included. If this is your own claim from an earlier session, continue it with "
                        f"`{TOOL} start {ident} --agent {claim['agent']} --session {session}`. Otherwise do other work or tell the owner.")
        return None

    def mine(self):
        return [i for i, c in self.memory()["claims"].items() if self.session and c["session"] == self.session]

    def remind(self):
        memory = self.memory()
        due = [i for i in self.mine() if self.now - datetime.strptime(memory["claims"][i]["asked"], STAMP) >= REMIND]
        if not due:
            return None
        for ident in due:
            memory["claims"][ident]["asked"] = self.now.strftime(STAMP)
        self.remember(memory)
        return (f"Backlog check: {', '.join(due)} still in progress in your name. Finished: `{TOOL} done <id> --agent <you> --summary '...'`. "
                f"Given up: `{TOOL} stop <id> --agent <you> --left '...'`. Still busy, paused or waiting for the owner: leave it as it is. "
                "Then end your turn at once; the owner already has your answer.")

    def warn(self):
        memory, today = self.memory(), self.now.strftime("%Y-%m-%d")
        if memory.get("warned") == today:
            return None
        quiet = [f"{i}: {c['agent']} (task {c['task']}), last sign of work {c['sign'].strftime(STAMP)}"
                 for i, c in self.active().items() if self.now - c["sign"] >= QUIET]
        if not quiet:
            return None
        self.remember({**memory, "warned": today})
        return (f"Backlog items in progress without a sign of work for {QUIET.days} days or more:\n" + "\n".join(quiet) +
                "\nTell the owner in one line. If one is yours, continue or stop it; take over an item of another agent only when the owner says so.")

    def forget_merged(self):
        memory = self.memory()
        if self.root.resolve() != self.state.parents[1].resolve() or not memory["closed"]:
            return
        still_open = {r[0] for r in rows(self.read(OPEN))}
        left = {i: v for i, v in memory["closed"].items() if i in still_open}
        if left != memory["closed"]:
            self.remember({**memory, "closed": left})

    def staged_paths(self):
        paths = [p for p in git(self.root, "diff", "--cached", "--name-only", "--no-renames", "-z").split("\0") if p]
        if git(self.root, "rev-parse", "-q", "--verify", "MERGE_HEAD"):
            own = set(git(self.root, "diff", "--cached", "--name-only", "--no-renames", "-z", "MERGE_HEAD").split("\0"))
            paths = [p for p in paths if p in own]
        return paths

    def staged(self):
        if not set(git(self.root, "diff", "--cached", "--name-only").splitlines()) & {OPEN, DONE}:
            return []
        return problems(*(git(self.root, "show", f"{at}:{name}") for at, name in ((":0", OPEN), (":0", DONE), ("HEAD", OPEN), ("HEAD", DONE))))


def add_commands(sub):
    add = sub.add_parser("add", help="put an item on the backlog")
    add.add_argument("--type", required=True, choices=TYPES)
    add.add_argument("--priority", required=True, choices=PRIORITIES)
    add.add_argument("--state", default="open")
    for name in ("--summary", "--where", "--by"):
        add.add_argument(name, required=True)
    add.add_argument("--to", help="agent that must do it; default anyone")
    add.add_argument("--skills", help="skills to read first, with commas")
    add.add_argument("--approved", action="store_true", help="the owner asked for it")
    add.add_argument("--done-when", action="append", default=[], metavar="TEXT", help="what must be seen before it may close; repeat it for more")
    add.add_argument("--after", nargs="+", default=[], metavar="ID", help="items that must be closed first")
    approve = sub.add_parser("approve", help="record the owner's yes")
    approve.add_argument("id", nargs="+")
    change = sub.add_parser("change", help="change an item as the owner wants it: type, priority, state, text, place or order")
    change.add_argument("id")
    change.add_argument("--type", choices=TYPES)
    change.add_argument("--priority", choices=PRIORITIES)
    change.add_argument("--state", choices=CHOICES, help="`in progress` means that the owner does it")
    change.add_argument("--reason", help="why it is on hold or closed")
    change.add_argument("--summary", help="new text")
    change.add_argument("--where", help="new place")
    change.add_argument("--done-when", action="append", metavar="TEXT", help="new conditions instead of the old ones; an empty text removes them")
    change.add_argument("--to", help="agent that must do it, or anyone")
    near = change.add_mutually_exclusive_group()
    near.add_argument("--above", metavar="ID", help="agents take it before this item of the same priority")
    near.add_argument("--below", metavar="ID", help="agents take it after this item of the same priority")
    change.add_argument("--take-over", action="store_true", help="the owner takes it from the agent that works on it")
    delete = sub.add_parser("delete", help="remove an item and its text for good, open or closed, because the owner asked for it; `done --result dropped` keeps the idea")
    delete.add_argument("id", nargs="+")
    delete.add_argument("--take-over", action="store_true", help="the owner takes it from the agent that works on it")
    sub.add_parser("waiting", help="what waits for the owner's approval")
    dropped = sub.add_parser("dropped", help="ideas that were dropped, and why")
    dropped.add_argument("words", nargs="*", help="only those with these words")
    dropped.add_argument("--count", type=int, default=20)
    assign = sub.add_parser("assign", help="give an item to an agent, with skills")
    assign.add_argument("id")
    assign.add_argument("--to")
    assign.add_argument("--skills")
    assign.add_argument("--after", nargs="+", default=[], metavar="ID", help="items that must be closed first, or none")
    start = sub.add_parser("start", help="claim an item and its files before you work on it")
    start.add_argument("id")
    start.add_argument("--agent", required=True)
    start.add_argument("--task", help="task folder in Brain/work; made from the summary by default")
    start.add_argument("--files", nargs="+", default=[], help="files, folders or patterns that you will change")
    start.add_argument("--approved", action="store_true", help="the owner asked for it in this conversation")
    start.add_argument("--take-over", action="store_true", help="the owner gave you this item of another agent")
    files = sub.add_parser("files", help="claim more files for your item")
    files.add_argument("id")
    files.add_argument("paths", nargs="+")
    files.add_argument("--agent", required=True)
    stop = sub.add_parser("stop", help="give an item back")
    stop.add_argument("id")
    stop.add_argument("--agent", required=True)
    stop.add_argument("--left", required=True)
    done = sub.add_parser("done", help="close an item")
    done.add_argument("id")
    done.add_argument("--agent", required=True)
    done.add_argument("--summary", required=True)
    done.add_argument("--result", default="done", choices=RESULTS)
    done.add_argument("--reason")
    done.add_argument("--checked", help="what you saw for each point of 'Done when'")
    following = sub.add_parser("next", help="what you can take now")
    following.add_argument("--agent", required=True)
    following.add_argument("--count", type=int, default=5)
    for command in (start, files):
        command.add_argument("--wait", type=int, default=0, metavar="SECONDS", help="when another agent has it, wait so long for it")
        command.add_argument("--offline", action="store_true", help="claim on this computer only, when the shared remote cannot be reached")
    for command in (start, files, stop, done):
        command.add_argument("--session", help="your session id, as the hook at the session start gave it")
    sub.add_parser("active", help="who works on what")
    sub.add_parser("check", help="check the rows of the backlog")


COMMANDS = ("add", "approve", "change", "delete", "assign", "start", "files", "stop", "done", "next", "waiting", "dropped", "active", "check")


def describe(ident, claim, where=""):
    held = f", files: {', '.join(claim['files'])}" if claim["files"] else ", no files claimed"
    return f"{ident}: {claim['agent']}{where}, task {claim['task']}, since {claim['since']}, last sign of work {claim['sign'].strftime(STAMP)}{held}"


def run(a, root=ROOT, now=None, session=None):
    import share
    old = share.old_number(a, root)
    if old:
        print(old, file=sys.stderr)
        return 1
    deadline = time.time() + (getattr(a, "wait", 0) or 0)
    while True:
        try:
            code = attempt(a, root, now, session)
            if not code:
                if a.command == "delete":
                    activity.erase(root, a.id)
                activity.command(root, a, getattr(a, "session", None) or session or os.environ.get("CLAUDE_CODE_SESSION_ID"))
            return code
        except Busy as error:
            if time.time() + PAUSE > deadline:
                print(error, file=sys.stderr)
                return 1
            time.sleep(PAUSE)


def attempt(a, root, now, session):
    session = getattr(a, "session", None) or session or os.environ.get("CLAUDE_CODE_SESSION_ID")
    log = Backlog(root, now, session)
    try:
        import share
        answer = share.run(a, root, now, session, lambda draft: getattr(draft, a.command)(renumbered(a, draft.moved)))
        if answer is not None:
            print(answer)
            return 0
        if share.remote(root):
            log.here = share.computer(root)
        with locked(log.state) as held:
            if not held:
                raise ValueError("the backlog is busy, try again")
            log.forget_merged()
            if a.command == "check":
                found = problems(log.read(OPEN), log.read(DONE), "", log.read(DONE))
                print("\n".join(found) or "backlog: ok", file=sys.stderr if found else sys.stdout)
                return 1 if found else 0
            if a.command == "active":
                print("\n".join(describe(i, c, log.away(c)) for i, c in log.active().items()) or "Nobody has an item in progress.")
                return 0
            print(getattr(log, a.command)(a))
        return 0
    except Busy:
        raise
    except (OSError, ValueError) as error:
        print(f"nothing finished: {error}" if isinstance(error, OSError) else error, file=sys.stderr)
        return 1


def main(argv=None, root=ROOT, now=None, session=None):
    top = argparse.ArgumentParser(prog="backlog.py")
    add_commands(top.add_subparsers(dest="command", required=True))
    return run(top.parse_args(argv), root, now, session)


if __name__ == "__main__":
    utf8()
    sys.exit(main())
