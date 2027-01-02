import contextlib
import hashlib
import json
import os
import random
import re
import subprocess
import tempfile
import time
from pathlib import Path

import backlog
from backlog import ADDED, BY, CELLS, DONE, NEW, OPEN, PRIORITIES, PRIORITY, STATUS, SUMMARY, Backlog, cells, fresh_file, has_sign, identity, is_deleted, line, overlap, owner
from common import TOOL, config, git, locked, main_root, read_json, safe_name, state_dir, write

REF = "refs/brain/live"
FILE = "live.json"
TRIES = 12
ENDS = 6
PATIENCE = 20
QUICK = 6
RETRY_AFTER = 300
LOCK_WAIT = 45
LOCK_QUICK = 2
WHOLE = 90
WHOLE_QUICK = 12
HISTORY = 2000
DENIED = "may not write"
LOCK_STALE = 120
NOTES = 40
NOTE_AGE = 86400
MOVED_KEPT = 14 * 86400
SHARED = ("task", "agent", "session", "files", "since", "before", "computer")
READS = ("next", "waiting", "dropped", "active", "check")
RISKY = ("start", "files")


class Unreachable(Exception):
    pass


class Denied(Unreachable):
    pass


class Damaged(Unreachable):
    def __init__(self, text, stamp):
        super().__init__(text)
        self.stamp = stamp


class Rejected(Exception):
    pass


def folder(root):
    return state_dir(root) / "share"


def remote(root):
    wanted = config(root).get("share_live", True)
    if not wanted:
        return None
    names = git(root, "remote").split()
    if isinstance(wanted, str):
        return wanted if wanted in names else None
    return "origin" if "origin" in names else names[0] if len(names) == 1 else None


def computer(root):
    path = folder(root) / "computer"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(path, "x", encoding="utf-8") as new:
            new.write(os.urandom(4).hex())
    except FileExistsError:
        pass
    for _ in range(40):
        name = path.read_text(encoding="utf-8").strip()
        if name:
            return name
        time.sleep(0.05)
    write(path, os.urandom(4).hex())
    return path.read_text(encoding="utf-8").strip()


def talk(root, *args, patience=PATIENCE, stdin=None):
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never", "LC_ALL": "C",
           **{f"GIT_{who}_{what}": value for who in ("AUTHOR", "COMMITTER") for what, value in (("NAME", "brain"), ("EMAIL", "brain@localhost"))}}
    if "GIT_SSH_COMMAND" not in env and not git(root, "config", "core.sshCommand").strip():
        env["GIT_SSH_COMMAND"] = "ssh -o BatchMode=yes"
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err, tempfile.TemporaryFile() as given:
        given.write((stdin or "").encode("utf-8"))
        given.seek(0)
        try:
            code = subprocess.run(["git", *args], cwd=root, stdin=given, stdout=out, stderr=err, env=env, timeout=patience).returncode
        except subprocess.TimeoutExpired:
            raise Unreachable(f"no answer within {patience} seconds") from None
        except OSError as error:
            raise Unreachable(str(error)) from None
        out.seek(0)
        err.seek(0)
        return code, out.read().decode("utf-8", "replace"), err.read().decode("utf-8", "replace")


def told(root, *args, **more):
    code, out, err = talk(root, *args, **more)
    if code:
        lines = [text for text in err.splitlines() if text.strip()]
        raise Unreachable(re.sub(r"//[^/@\s]+@", "//", lines[0])[:200] if lines else f"git {args[0]} failed")
    return out


def empty():
    return {"rows": {}, "closed": {}, "claims": {}, "last": 0, "past": {}, "born": "", "order": []}


def texts(value, size=None):
    return isinstance(value, list) and all(isinstance(v, str) for v in value) and (size is None or len(value) == size)


def sound(state):
    return (isinstance(state, dict) and all(isinstance(state.get(k, {}), dict) for k in ("rows", "closed", "claims", "past")) and isinstance(state.get("last", 0), int)
            and isinstance(state.get("born", ""), str) and texts(state.get("order", []))
            and all(re.fullmatch(r"B\d+", i) for k in ("rows", "closed", "claims") for i in state.get(k, {}))
            and all(texts(row, CELLS) for row in state.get("rows", {}).values())
            and all(isinstance(c, dict) and texts(c.get("row"), ENDS) and (c.get("of") is None or texts(c["of"], 4)) for c in state.get("closed", {}).values())
            and all(isinstance(c, dict) and set(SHARED) <= set(c) and texts(c["files"]) and isinstance(c["agent"], str) and isinstance(c["task"], str)
                    and backlog.is_time(str(c["since"])) for c in state.get("claims", {}).values())
            and all(texts(p) for p in state.get("past", {}).values()))


def has(root, stamp):
    return git(root, "cat-file", "-t", stamp).strip() == "commit"


def fetch(root, where, patience):
    for _ in range(TRIES):
        found = told(root, "ls-remote", where, REF, patience=patience).split()
        if not found:
            return "", empty()
        stamp = found[0]
        if has(root, stamp):
            break
        told(root, "fetch", "-q", "--no-tags", "--no-write-fetch-head", "--no-recurse-submodules", where, REF, patience=patience)
        if has(root, stamp):
            break
    else:
        raise Unreachable("the live backlog changes faster than it can be read")
    code, text, _ = talk(root, "show", f"{stamp}:{FILE}")
    try:
        state = json.loads(text) if not code else None
    except ValueError:
        state = None
    if not sound(state):
        raise Damaged(f"the live backlog in {REF} is damaged. On the computer with the best backlog, run `{TOOL} live --repair`: it shares the backlog from there again", stamp)
    return stamp, {**empty(), **state}


def push(root, where, state, stamp, patience):
    if not sound(state):
        raise Unreachable("the backlog or Brain/.state/claims.json of this computer has a damaged part")
    text = json.dumps(state, ensure_ascii=False, sort_keys=True, indent=1)
    blob = told(root, "hash-object", "-w", "--stdin", stdin=text).strip()
    tree = told(root, "mktree", stdin=f"100644 blob {blob}\t{FILE}\n").strip()
    commit = told(root, "commit-tree", tree, "-m", f"Live backlog of the Brain {os.urandom(4).hex()}").strip()
    code, out, err = talk(root, "push", "--porcelain", "--no-verify", f"--force-with-lease={REF}:{stamp}", where, f"{commit}:{REF}", patience=patience)
    if not code:
        return commit
    now = told(root, "ls-remote", where, REF, patience=patience).split()
    if now and now[0] == commit:
        return commit
    if (now[0] if now else "") != stamp or re.search(r"stale info|cannot lock ref|failed to update ref|fetch first", out + err):
        raise Rejected
    lines = [text for text in err.splitlines() if text.strip()]
    raise Denied(f"this account {DENIED} there: " + (re.sub(r"//[^/@\s]+@", "//", lines[0])[:200] if lines else "the push was refused"))


def open_rows(text):
    found = {}
    for row in backlog.rows(text):
        found.setdefault(row[0], []).append(row)
    return found


def shared_claim(claim, here):
    return {**{key: claim.get(key) for key in SHARED}, "files": claim.get("files") or [], "computer": claim.get("computer") or here}


def local_state(root, log, here, known_claims):
    memory = log.memory()
    claims = {i: shared_claim(c, here) for i, c in memory["claims"].items()} if log.knows_claims() else known_claims
    return {"rows": open_rows(log.read(OPEN)), "done": open_rows(log.read(DONE)), "claims": claims, "last": memory["last"],
            **{"made": {}, "ended": {}, "lines": {}, **read_json(fresh_file(root), {})}}


def core(summary):
    return backlog.bare(summary).split(" **Stopped ")[0]


def reworded(one, two):
    mine, theirs = set(backlog.words(core(one))), set(backlog.words(core(two)))
    return len(mine & theirs) >= backlog.ALIKE * max(1, min(len(mine), len(theirs)))


def same_item(one, two):
    if one[:2] != two[:2]:
        return False
    return core(one[2]) == core(two[2]) or NEW not in one[4:] and one[3] == two[3] and reworded(one[2], two[2])


def mark(row):
    return hashlib.sha1(line(row).encode("utf-8")).hexdigest()[:10]


def remember(past, ident, row):
    marks = past.setdefault(ident, [])
    if mark(row) not in marks:
        marks.append(mark(row))


def history(root):
    past = {}
    for text in git(root, "log", "HEAD", f"-{HISTORY}", "-p", "--format=", "--", OPEN).splitlines():
        if re.match(r"[-+]\| B\d+ \|", text):
            row = cells(text[1:])
            remember(past, row[0], row)
    return past


class Branch:
    def __init__(self, root):
        self.root, self.files = root, {}

    def rows(self, name, ident):
        if name not in self.files:
            found = self.files[name] = open_rows(git(self.root, "show", f"HEAD:{name}"))
            for text in git(self.root, "log", "HEAD", f"-{HISTORY}", "-p", "--format=", "--", name).splitlines():
                if re.match(r"[-+]\| B\d+ \|", text):
                    row = cells(text[1:])
                    found.setdefault(row[0], []).append(row)
        return self.files[name].get(ident, [])

    def name(self):
        return git(self.root, "symbolic-ref", "-q", "HEAD").strip()

    def holds(self, name, row):
        return row in open_rows(git(self.root, "show", f"HEAD:{name}")).get(row[0], [])


def related(one, two):
    return one[:2] == two[:2] or core(one[2]) == core(two[2])


def join(ident, before, mine, theirs, notes):
    if before is None:
        return mine
    joined = []
    for old, ours, other in zip(before, mine, theirs):
        if ours == old or ours == other:
            joined.append(other)
        elif other == old:
            joined.append(ours)
        else:
            joined.append(other)
            notes.append(f"{ident}: `{ours}` was changed here, and to `{other}` on another computer first; the first one stays")
    return joined


class Merge:
    def __init__(self, base, claims_base, local, live, committed, files, taken=None, branch=None):
        self.first, self.base = base is None, base or {"rows": {}, "closed": {}}
        self.claims_base, self.local, self.live, self.committed, self.files = claims_base, local, live, committed, files
        self.taken, self.branch = taken or {"rows": {}, "done": {}}, branch
        self.out, self.notes, self.moved, self.moved_done = json.loads(json.dumps(live)), [], {}, {}
        self.kept, self.first_number, self.known = {}, {}, None
        self.out["last"] = max([live["last"], local["last"], *(backlog.number(i) for i in [*live["rows"], *live["closed"], *local["rows"], *local["done"]])])
        for ident, found in local["rows"].items():
            self.open_item(ident, [r for r in found if len(r) == CELLS])
        for ident, found in local["done"].items():
            self.done_items(ident, [r for r in found if len(r) == ENDS and r not in self.taken["done"].get(ident, []) and not self.was_seen(ident, r)])
        for ident in self.out["closed"]:
            self.out["rows"].pop(ident, None)
        self.reorder()
        self.open_circles()
        self.claims()
        for ident in sorted(set(self.base["rows"]) & set(live["rows"]) & set(committed) - set(local["rows"]) - set(local["done"]), key=backlog.number):
            self.notes.append(f"{ident} was removed from {OPEN} by hand and is back. Close it with `done --result dropped`, so that every computer knows")

    def is_old(self, ident, row):
        return self.was_seen(ident, row) and (self.first or row in self.committed.get(ident, []))

    def was_seen(self, ident, row):
        return mark(row) in self.live["past"].get(ident, [])

    def shared_as(self, ident):
        rows = [r for r in (self.base["rows"].get(ident), self.live["rows"].get(ident)) if r]
        return rows, [identity(r) for r in rows] + [c["of"] for c in (self.base["closed"].get(ident), self.live["closed"].get(ident)) if c and c.get("of")]

    def on_branch(self, ident, known, row=None):
        rows = [r for r in self.branch.rows(OPEN, ident) if len(r) == CELLS and not (row and core(r[SUMMARY]) == core(row[SUMMARY]))]
        return any(identity(r)[:2] == who[:2] and (core(identity(r)[2]) == core(who[2]) or self.was_seen(ident, r)) for r in rows for who in known)

    def last_open(self, ident):
        return next((identity(r) for r in self.branch.rows(OPEN, ident) if len(r) == CELLS), None)

    def foreign(self, ident, row):
        rows, known = self.shared_as(ident)
        if ident not in {**self.base["rows"], **self.base["closed"]} or row in rows or self.was_seen(ident, row) or row in self.taken["rows"].get(ident, []):
            return False
        who = identity(row)
        if known:
            if any(core(who[2]) == core(k[2]) for k in known):
                return False
            if not any(related(who, k) for k in known) or self.twin(ident, who) or self.closed_twin(ident, who):
                return True
            return self.branch.holds(OPEN, row) and not self.on_branch(ident, known, row)
        return ident in self.local["done"] or self.branch.holds(OPEN, row) and self.base["closed"][ident]["row"] not in self.branch.rows(DONE, ident)

    def closes_another(self, ident, row):
        return self.branch.holds(DONE, row) and not self.on_branch(ident, self.shared_as(ident)[1])

    def is_edit(self, ident, row, before, theirs):
        if row in (before, theirs) or row in self.taken["rows"].get(ident, []) or self.is_old(ident, row):
            return False
        return before is None or same_item(identity(row), identity(before)) or identity(row)[:2] == identity(before)[:2]

    def twin(self, ident, who):
        same = [i for i, r in self.out["rows"].items() if [*identity(r)[:2], core(r[backlog.SUMMARY])] == [*who[:2], core(who[2])]]
        return next((i for i in same if i != ident and (i in self.live["rows"] or i not in self.local["rows"])), None)

    def closed_twin(self, ident, who):
        ends = {i: c["of"] for i, c in self.out["closed"].items() if c["of"]}
        return next((i for i, of in ends.items() if i != ident and [*of[:2], core(of[2])] == [*who[:2], core(who[2])]), None)

    def keep(self, ident, row, chosen):
        known = [identity(r) for r in (chosen, self.live["rows"].get(ident), self.base["rows"].get(ident)) if r]
        known += [self.live["closed"][ident]["of"]] if self.live["closed"].get(ident, {}).get("of") else []
        anew = not self.live["rows"] and not self.live["closed"]
        old = not anew and mark(row) in self.live["past"].get(ident, [])
        if old or row in self.taken["rows"].get(ident, []) or any(same_item([*identity(row), NEW], who) for who in known):
            return
        if self.twin(ident, identity(row)) or self.closed_twin(ident, identity(row)):
            remember(self.out["past"], ident, row)
            return
        new = self.renumber(ident, row)
        self.kept[ident] = (new, self.made_here(ident, row))
        self.first_number[new] = ident
        self.out["rows"][new] = [new, *row[1:STATUS], "open" if backlog.TAKEN.fullmatch(row[STATUS]) else row[STATUS], *row[STATUS + 1:]]

    def made_here(self, ident, row):
        made = self.local["made"].get(ident)
        return bool(made) and same_item([*made, NEW], identity(row))

    def renumber(self, ident, row):
        twin = self.twin(ident, identity(row)) or self.closed_twin(ident, identity(row))
        if not twin:
            self.out["last"] += 1
        new = twin or f"B{self.out['last']:03d}"
        remember(self.out["past"], ident, row)
        self.notes.append(f"{ident} of this computer is now {new}: another computer used that number first")
        return new

    def open_item(self, ident, found):
        if not found:
            return
        theirs, closed, before = self.live["rows"].get(ident), self.live["closed"].get(ident), self.base["rows"].get(ident)
        head, made = self.committed.get(ident, []), any(related(self.local["made"].get(ident, []), identity(r)) for r in found if ident in self.local["made"])
        own = next((r for r in found if made and same_item([*self.local["made"][ident], NEW], identity(r))), None)
        known = before or theirs
        strict = [NEW] if known in found else []
        edits = [r for r in found if self.is_edit(ident, r, before, theirs) and (len(found) == 1 or not known or same_item([*identity(r), *strict], identity(known)))]
        mine = own or next(iter(edits), theirs if theirs in found else found[0])
        for other in found:
            if other != mine:
                self.keep(ident, other, mine)
        planned = self.planned_there(ident, mine)
        if planned:
            remember(self.out["past"], ident, mine)
            if planned != ident:
                self.moved[ident] = planned
                self.notes.append(f"{ident} of this computer is now {planned}: another computer planned the same check first")
            return
        other = identity(theirs) if theirs else closed["of"] if closed else None
        if self.foreign(ident, mine):
            self.keep(ident, mine, before)
            return
        same = other and (same_item([*identity(mine), *([NEW] if made else [])], other) or self.first and not made and mine in head and identity(mine)[:2] == other[:2]
                          and self.on_branch(ident, [other], mine) and not self.twin(ident, identity(mine)) and not self.closed_twin(ident, identity(mine)))
        if (theirs or closed) and before is None and ident not in self.base["closed"] and (made or not self.is_old(ident, mine)) and (not same if other else made):
            self.moved[ident] = self.renumber(ident, mine)
            if self.moved[ident] not in self.out["closed"]:
                self.out["rows"][self.moved[ident]] = [self.moved[ident], *mine[1:]]
        elif not theirs and not closed:
            self.out["rows"][ident] = mine
        elif closed:
            if ident in self.base["closed"] and ident not in self.local["done"] and mine not in self.taken["rows"].get(ident, []) and not self.is_old(ident, mine):
                if self.was_seen(ident, mine):
                    self.notes.append(f"{ident} stays closed: an old row of it came back, and it is removed. To open the item again, give that row a new state")
                    return
                if closed["row"] not in self.branch.rows(DONE, ident) and (self.branch.holds(OPEN, mine) or self.base.get("branch", self.branch.name()) != self.branch.name()):
                    remember(self.out["past"], ident, mine)
                    self.notes.append(f"{ident} stays closed: it was closed elsewhere while this branch still had it open")
                    return
                del self.out["closed"][ident]
                self.out["rows"][ident] = mine
                remember(self.out["past"], ident, closed["row"])
                self.notes.append(f"{ident} is open again")
        elif self.is_edit(ident, mine, before, theirs):
            joined = join(ident, before or next((r for r in head if r != mine), None), mine, theirs, self.notes)
            claim = self.live["claims"].get(ident)
            released = ident not in self.local["claims"] and self.claims_base.get(ident) == claim
            if claim and not released and self.local["claims"].get(ident) in (None, claim):
                joined[STATUS] = theirs[STATUS]
            self.out["rows"][ident] = joined

    def done_items(self, ident, found):
        shared, ended = self.live["closed"].get(ident), self.local["ended"].get(ident)
        if shared and shared["row"] in found and ended and shared["of"] and not same_item(ended, shared["of"]) and self.local["lines"].get(ident) == shared["row"]:
            own = shared["row"]
        elif shared and shared["row"] in found:
            found = [r for r in found if r != shared["row"]]
            if ended and shared["of"] and same_item(ended, shared["of"]) and self.local["lines"].get(ident) in found:
                remember(self.out["past"], ident, self.local["lines"][ident])
                found.remove(self.local["lines"][ident])
            fixed = [r for r in found if r[4] == shared["row"][4]]
            own = fixed[-1] if fixed and not ended else None
        elif len(found) > 1:
            line = self.local["lines"].get(ident, [])
            own = next((r for r in found if r[1:] == line[1:]), found[-1])
        else:
            own = found[0] if found else None
        if own:
            self.done_item(ident, own)
        for row in found:
            if row != own:
                remember(self.out["past"], ident, row)
                self.out["last"] += 1
                new = f"B{self.out['last']:03d}"
                self.out["closed"][new] = {"row": [new, *row[1:]], "of": None}
                self.notes.append(f"{ident}, `{row[4][:80]}`, is now {new}: two closed items had one number")

    def done_item(self, ident, row):
        closed, theirs, ended = self.live["closed"].get(ident), self.live["rows"].get(ident), self.local["ended"].get(ident)
        if ident in self.base["closed"] and not ended:
            if closed and row != closed["row"] and (is_deleted(row) or row[4] == closed["row"][4] or row[3] == closed["row"][3] and reworded(row[4], closed["row"][4])) and closed["row"] == self.base["closed"][ident]["row"]:
                remember(self.out["past"], ident, closed["row"])
                self.out["closed"][ident] = {**closed, "row": row}
            return
        other = closed["of"] if closed else identity(theirs) if theirs else None
        if closed and (not ended or (same_item(ended, other) if other else row == closed["row"])):
            if ended and row != closed["row"]:
                remember(self.out["past"], ident, row)
                self.notes.append(f"{ident} was closed on another computer first ({closed['row'][4][:80]}); that row stays, and the text from here goes: {row[4]}")
            return
        if theirs and not closed and not ended and ident in self.base["rows"] and self.closes_another(ident, row):
            remember(self.out["past"], ident, row)
            who = self.last_open(ident)
            if not (who and self.closed_twin(ident, who)):
                self.out["last"] += 1
                new = f"B{self.out['last']:03d}"
                self.out["closed"][new] = {"row": [new, *row[1:]], "of": who}
                self.notes.append(f"{ident}, `{row[4][:80]}`, closed on another branch, is now {new}: {ident} is another item, and it stays open")
            return
        kept = self.out["rows"].get(ident)
        if not closed and not theirs and kept and (ident in self.local["made"] or ended and not same_item(ended, identity(kept))):
            self.moved[ident] = self.renumber(ident, kept)
            self.out["rows"][self.moved[ident]] = [self.moved[ident], *self.out["rows"].pop(ident)[1:]]
        if not closed and not theirs:
            self.out["closed"][ident] = {"row": row, "of": ended[:4] if ended else self.last_open(ident)}
        elif theirs and (same_item(ended, other) if ended else ident not in self.local["rows"] and (ident in self.base["rows"] or self.first and row[3] >= theirs[ADDED])):
            self.out["closed"][ident] = {"row": row, "of": other}
            claim = self.live["claims"].get(ident)
            if claim and claim != self.claims_base.get(ident) and claim != self.local["claims"].get(ident):
                self.notes.append(f"{ident} was closed here while {claim['agent']} worked on it on another computer; tell the owner")
        elif ended and self.closed_twin(ident, ended):
            remember(self.out["past"], ident, row)
        elif ended:
            new = self.twin(ident, ended)
            if not new:
                self.out["last"] += 1
                new = f"B{self.out['last']:03d}"
            remember(self.out["past"], ident, row)
            claim = self.live["claims"].get(new)
            if claim and claim != self.local["claims"].get(new):
                self.notes.append(f"{ident}, closed on this computer, is {new} and stays open: {claim['agent']} works on it on another computer")
                return
            self.moved_done[ident] = new
            self.out["closed"][new] = {"row": [new, *row[1:]], "of": ended[:4]}
            self.notes.append(f"{ident}, closed on this computer, is now {new}: another computer used that number first")

    def renamed(self, ident, row):
        origin = {new: old for old, new in self.moved.items()}.get(ident, self.first_number.get(ident, ident))
        ours, shared = self.made_here(origin, row), ident in self.live["rows"]
        if shared and not ours and set(self.kept) & set(backlog.awaited(row[SUMMARY])):
            self.notes.append(f"{ident} waits for an item whose number was used twice; check its order, and correct it with `{TOOL} assign {ident} --after <id>`")
        return {**(self.moved if ours or shared else {}), **(self.moved_done if ours or shared else {}), **{old: new for old, (new, made) in self.kept.items() if made == ours}}

    def reorder(self):
        for ident, row in list(self.out["rows"].items()) if self.moved or self.moved_done or self.kept else ():
            waits, shared = backlog.awaited(row[SUMMARY]), self.live["rows"].get(ident)
            if waits and (not shared or waits != backlog.awaited(shared[SUMMARY])):
                remember(self.out["past"], ident, row)
                names = self.renamed(ident, row)
                summary = backlog.ordered(row[SUMMARY], [names.get(i, i) for i in waits])
                self.out["rows"][ident] = [*row[:SUMMARY], summary, *row[SUMMARY + 1:]]

    def open_circles(self):
        waits = {i: backlog.awaited(r[SUMMARY]) for i, r in self.out["rows"].items()}
        for ident, row in list(self.out["rows"].items()):
            shared = self.live["rows"].get(ident)
            before = backlog.awaited(shared[SUMMARY]) if shared else []
            wrong = [i for i in waits[ident] if i not in before and backlog.circle(ident, {**waits, ident: [i]})]
            if wrong:
                left = [i for i in waits[ident] if i not in wrong]
                remember(self.out["past"], ident, row)
                self.out["rows"][ident] = [*row[:SUMMARY], backlog.ordered(row[SUMMARY], left), *row[SUMMARY + 1:]]
                self.notes.append(f"{ident} no longer waits for {', '.join(wrong)}: with an order from another computer that made a circle")
                waits[ident] = left

    def planned_there(self, ident, row):
        known = ident in self.base["rows"] and row not in self.taken["rows"].get(ident, [])
        if row[BY] != "brain" or known or row == self.live["rows"].get(ident) or ident in self.local["claims"]:
            return None

        def plan(found):
            return [found[STATUS].startswith(("approved", "in progress")), *(c for n, c in enumerate(found) if n not in (0, STATUS, ADDED))]

        return next((i for i, r in self.live["rows"].items() if plan(r) == plan(row) and row[STATUS].startswith("approved")), None)

    def elsewhere(self, ident):
        made, here = self.local["made"].get(ident), [identity(r) for r in [*self.local["rows"].get(ident, []), self.live["rows"].get(ident)] if r and len(r) == CELLS]
        return bool(made) and bool(here) and ident not in self.moved and not any(related(made, who) for who in here)

    def claims(self):
        out, ours = self.out, {self.moved.get(i, i): c for i, c in self.local["claims"].items() if c == self.claims_base.get(i) or not self.elsewhere(i)}
        for ident in {**self.claims_base, **ours}:
            mine, theirs, before = ours.get(ident), out["claims"].get(ident), self.claims_base.get(ident)
            if mine == theirs or mine == before:
                continue
            if mine is None:
                if theirs == before:
                    out["claims"].pop(ident, None)
            elif theirs != before:
                if ident in out["rows"]:
                    self.notes.append(f"{ident} is no longer claimed by {mine['agent']}: {theirs['agent'] + ' on another computer has it' if theirs else 'it was released'}")
                    if ident in self.live["rows"]:
                        out["rows"][ident] = self.live["rows"][ident]
            else:
                self.claim(ident, mine, theirs)
        for ident in [i for i in out["claims"] if i not in out["rows"]]:
            del out["claims"][ident]
        for ident, row in out["rows"].items():
            shared, claim, busy = self.live["rows"].get(ident), out["claims"].get(ident), backlog.TAKEN.fullmatch(row[STATUS])
            status = row[STATUS]
            if claim and not busy:
                status = f"in progress ({claim['task']}, {claim['agent']}, {claim['since']})"
            elif busy and not claim and not self.first and not (shared and backlog.TAKEN.fullmatch(shared[STATUS])):
                status = shared[STATUS] if shared else "open"
            out["rows"][ident] = [*row[:STATUS], status, *row[STATUS + 1:]]

    def claim(self, ident, mine, theirs):
        out = self.out
        others = {i: c for i, c in out["claims"].items() if i != ident and c["files"] and owner(c) != owner(mine)}
        if mine["files"] and self.known is None and any(map(has_sign, [*mine["files"], *(f for c in others.values() for f in c["files"])])):
            self.known = self.files()
        hit = next(((both, i, c) for i, c in others.items() if (both := overlap(mine["files"], c["files"], self.known or ()))), None)
        if not hit:
            out["claims"][ident] = mine
            return
        why = f"{hit[0]} was claimed by {hit[2]['agent']} for {hit[1]} on another computer first"
        if theirs:
            self.notes.append(f"{ident} keeps only its earlier files ({', '.join(theirs['files']) or 'none'}): {why}")
            return
        self.notes.append(f"{ident} lost its claim: {why}")
        if ident in out["rows"]:
            out["rows"][ident][STATUS] = mine["before"] or "open"


def evolved(live, state):
    for ident, row in live["rows"].items():
        if state["rows"].get(ident) != row:
            remember(state["past"], ident, row)
    return state


def placed(text, row):
    rank, spot = PRIORITIES.index(row[PRIORITY]) if row[PRIORITY] in PRIORITIES else len(PRIORITIES), None
    for match in backlog.ROW.finditer(text):
        found = cells(match[0])
        if len(found) == CELLS and found[PRIORITY] in PRIORITIES[: rank + 1]:
            spot = match.end()
    if spot is None:
        spot = backlog.HEADER.search(text).end()
    return text[:spot] + ("\r\n" if "\r\n" in text else "\n") + line(row) + text[spot:]


def rendered(state, opened, closed):
    if not backlog.HEADER.search(opened) or not backlog.HEADER.search(closed):
        raise ValueError(f"{OPEN} or {DONE} has no table")
    seen = set()
    broken = {row[0] for row in backlog.rows(opened) if len(row) != CELLS} - {row[0] for row in backlog.rows(opened) if len(row) == CELLS}

    def renew(match):
        row = cells(match[0])
        if len(row) != CELLS:
            return match[0]
        wanted = state["rows"].get(row[0])
        if wanted is None or row[0] in seen:
            return ""
        seen.add(row[0])
        return match[0] if wanted == row else line(wanted) + match["end"]

    each = re.compile(r"^\| B\d+ \|[^\r\n]*(?P<end>\r?\n|\Z)", re.M)
    opened = each.sub(renew, opened)
    for ident in sorted(set(state["rows"]) - seen - broken, key=backlog.number):
        opened = placed(opened, state["rows"][ident])
    have, once = set(), set()

    def single(match):
        row = cells(match[0])
        if row[0] in state["rows"] and mark(row) in state["past"].get(row[0], []) or row[0] in state["closed"] and mark(row) in state["past"].get(row[0], []) and row != state["closed"][row[0]]["row"]:
            return ""
        have.add(row[0])
        if match[0].strip() in once:
            return ""
        once.add(match[0].strip())
        return match[0]

    closed = each.sub(single, closed)
    for ident in sorted(set(state["closed"]) - have, key=backlog.number):
        spot = backlog.HEADER.search(closed).end()
        closed = closed[:spot] + ("\r\n" if "\r\n" in closed else "\n") + line(state["closed"][ident]["row"]) + closed[spot:]
    return opened, closed


class Draft(Backlog):
    def __init__(self, root, now, session, texts, memory, here):
        super().__init__(root, now, session, here)
        self.texts, self.draft, self.moved = texts, memory, {}

    def read(self, name):
        return self.texts[name]

    def put(self, name, text):
        self.texts[name] = text

    def memory(self):
        return json.loads(json.dumps(self.draft))

    def remember(self, memory):
        self.draft = memory

    def unshared(self, kind, ident, row, end=None):
        return None


def handled(kind, ident, taken, live):
    shared, ended = live["closed"].get(ident) or {"row": None, "of": None}, taken["ended"].get(ident)
    closed = any(r != shared["row"] or r == taken["lines"].get(ident) for r in taken["done"].get(ident, [])) or bool(ended and shared["of"] and same_item(ended, shared["of"]))
    if kind != "made":
        return closed
    return closed or any(related(taken["made"][ident], identity(r)) for r in taken["rows"].get(ident, []) if len(r) == CELLS)


class Share:
    def __init__(self, root, now=None, session=None, patience=PATIENCE):
        self.root, self.now, self.session, self.patience = Path(root), now, session, patience
        self.where = remote(root)
        self.dir = folder(root)
        self.here = computer(root) if self.where else ""
        self.rows_file = self.dir / f"rows-{hashlib.sha1(str(self.root.resolve()).encode()).hexdigest()[:10]}.json"
        self.claims_file = self.dir / "claims.json"
        self.contact_file = self.dir / "contact.json"
        self.quick = patience <= QUICK
        self.until = 0
        self.moved, self.told = {}, []

    def bases(self, live, anew, memory):
        rows = read_json(self.rows_file, {})
        if anew:
            return None, {}
        if rows and rows.get("born", "") != live["born"]:
            return None, {i: shared_claim(c, self.here) for i, c in memory["claims"].items() if c.get("computer") not in (None, "", self.here)}
        return rows or None, read_json(self.claims_file, {})

    def committed(self):
        return open_rows(git(self.root, "show", f"HEAD:{OPEN}"))

    def patient(self):
        return max(1, min(self.patience, self.until - time.time()))

    def merged(self, live, anew):
        log = Backlog(self.root, self.now, self.session, self.here)
        with locked(log.state) as held:
            if not held:
                raise ValueError("the backlog is busy, try again")
            opened, closed, memory = log.read(OPEN), log.read(DONE), log.memory()
            base, claims = self.bases(live, anew, memory)
            local = local_state(self.root, log, self.here, claims)
        return Merge(base, claims, local, live, self.committed(), log.project_files, None, Branch(self.root)), opened, closed, memory

    def memory_with(self, memory, state):
        old = memory["claims"]
        asked = f"{Backlog(self.root, self.now).now:{backlog.STAMP}}"
        claims = {i: {**c, "asked": old[i]["asked"] if i in old and "asked" in old[i] else asked} for i, c in state["claims"].items()}
        waiting = {i: c for i, c in old.items() if i not in state["rows"] and i not in state["closed"] and c.get("computer") in (None, "", self.here)}
        ahead = bool(memory.get("order_fresh")) and memory.get("order") != state["order"]
        order = {"order": memory["order"] if ahead else state["order"], "order_fresh": ahead} if ahead or state["order"] or memory.get("order") else {}
        return {**memory, "claims": {**waiting, **claims}, "last": max(memory["last"], state["last"]), **order}

    def settle(self, live, taken=None, anew=False):
        log = Backlog(self.root, self.now, self.session, self.here)
        with locked(log.state) as held:
            if not held:
                raise ValueError("the backlog is busy, try again")
            base, claims = self.bases(live, anew, log.memory())
            if taken:
                base, claims = {"rows": {i: found[0] for i, found in taken["rows"].items()}, "closed": live["closed"]}, taken["claims"]
            local = local_state(self.root, log, self.here, claims)
            done = Merge(base, claims, local, live, self.committed(), log.project_files, taken, Branch(self.root))
            opened, closed = log.read(OPEN), log.read(DONE)
            for name, old, new in zip((OPEN, DONE), (opened, closed), rendered(done.out, opened, closed)):
                if new != old:
                    log.put(name, new)
            memory = log.memory()
            fresh = self.memory_with(memory, done.out)
            if fresh != memory:
                log.remember(fresh)
            for kind, moved in (("made", done.moved), ("ended", done.moved_done), ("lines", done.moved_done)):
                local[kind] = {moved.get(i, i): v for i, v in local[kind].items() if not taken or i not in taken[kind] or not handled(kind, i, taken, live)}
            write(fresh_file(self.root), json.dumps({k: local[k] for k in ("made", "ended", "lines")}, ensure_ascii=False))
            write(self.rows_file, json.dumps({**{k: live[k] for k in ("rows", "closed", "born", "past")}, "branch": done.branch.name()}, ensure_ascii=False))
            write(self.claims_file, json.dumps(live["claims"], ensure_ascii=False))
            self.moved = {**done.moved, **done.moved_done, **self.moved}
            keep_moved(self.root, self.moved)
        return done.notes

    def contact(self, reason=""):
        old = self.last_contact()
        now = time.time()
        write(self.contact_file, json.dumps({"tried": now, "good": old.get("good", 0) if reason else now, "reason": reason}))

    def last_contact(self):
        last = read_json(self.contact_file, {})
        return last if isinstance(last.get("tried", 0), (int, float)) and isinstance(last.get("reason", ""), str) else {}

    def read(self, repair):
        try:
            stamp, live = fetch(self.root, self.where, self.patient())
        except Damaged as error:
            if not repair:
                raise
            stamp, live = error.stamp, empty()
        anew = not live["rows"] and not live["closed"]
        if anew:
            known = read_json(self.rows_file, {}).get("past", {})
            for ident, marks in (known if sound({"past": known}) else {}).items():
                live["past"][ident] = list(dict.fromkeys([*live["past"].get(ident, []), *marks]))
            for ident, marks in history(self.root).items():
                live["past"][ident] = list(dict.fromkeys([*live["past"].get(ident, []), *marks]))
            live["born"] = live["born"] or os.urandom(4).hex()
        return stamp, live, anew

    def transact(self, work=None, repair=False):
        self.until = time.time() + (WHOLE_QUICK if self.quick else WHOLE)
        with line_up(self.dir, LOCK_QUICK if self.quick else LOCK_WAIT) as held:
            if not held:
                raise ValueError("another agent on this computer uses the live backlog now; run this again")
            for turn in range(TRIES):
                if turn and time.time() > self.until:
                    raise Unreachable("other computers changed the backlog all the time")
                stamp, live, anew = self.read(repair)
                merge, opened, closed, memory = self.merged(live, anew)
                state, answer, refusal = merge.out, None, None
                if memory.get("order_fresh"):
                    state["order"] = memory["order"]
                if work:
                    draft = Draft(self.root, self.now, self.session, dict(zip((OPEN, DONE), rendered(state, opened, closed))), self.memory_with(memory, state), self.here)
                    draft.moved = {**merge.moved, **merge.moved_done}
                    try:
                        answer = work(draft)
                        state = self.after(state, draft)
                    except ValueError as error:
                        refusal = error
                state = evolved(live, state)
                try:
                    if repair or state != live:
                        push(self.root, self.where, state, stamp, self.patient())
                except Rejected:
                    time.sleep(random.uniform(0.05, 0.3) * (turn + 1))
                    continue
                except Unreachable:
                    if stamp and not anew:
                        self.told = self.settle(live)
                    if refusal:
                        raise type(refusal)("\n".join([str(refusal), *self.told])) from None
                    raise
                self.moved = {**merge.moved, **merge.moved_done}
                notes = merge.notes + self.settle(state, merge.local)
                keep_moved(self.root, {old: new for old, (new, _) in merge.kept.items()})
                self.contact()
                if refusal:
                    raise type(refusal)("\n".join(dict.fromkeys([str(refusal), *notes])))
                return answer, list(dict.fromkeys(notes))
            raise ValueError("many computers claim at this moment; run this again")

    def after(self, state, draft):
        rows = {i: found[0] for i, found in open_rows(draft.read(OPEN)).items() if len(found[0]) == CELLS}
        done = {r[0]: r for r in backlog.rows(draft.read(DONE))}
        closed = dict(state["closed"])
        for ident, row in state["rows"].items():
            if ident not in rows and ident in done:
                closed[ident] = {"row": done[ident], "of": identity(row)}
        for ident in [i for i in closed if i not in state["rows"] and is_deleted(done.get(i, [])) and closed[i]["row"] != done[i]]:
            remember(state["past"], ident, closed[ident]["row"])
            closed[ident] = {**closed[ident], "row": done[ident]}
        memory = draft.memory()
        return {"rows": rows, "closed": closed, "claims": {i: shared_claim(c, self.here) for i, c in memory["claims"].items() if i in rows}, "last": memory["last"], "past": state["past"], "born": state["born"], "order": memory.get("order") or []}

    def recent(self):
        notes = [n for n in read_json(self.dir / "notes.json", []) if isinstance(n, dict) and isinstance(n.get("text"), str) and isinstance(n.get("when"), (int, float)) and isinstance(n.get("told"), list)]
        return [n for n in notes if time.time() - n["when"] < NOTE_AGE]

    def noted(self, notes, told):
        path, now, kept = self.dir / "notes.json", time.time(), self.recent()
        if notes:
            write(path, json.dumps([*kept, *({"text": n, "when": now, "told": [self.session] if told else []} for n in notes)][-NOTES:], ensure_ascii=False))
        return notes

    def untold(self):
        notes = self.recent()
        fresh = [n for n in notes if self.session not in n["told"]]
        for note in fresh:
            note["told"].append(self.session)
        if fresh:
            write(self.dir / "notes.json", json.dumps(notes, ensure_ascii=False))
        return [n["text"] for n in fresh]

    def refresh(self, age=0, told=True):
        if not self.where:
            return []
        last = self.last_contact()
        wait = max(age, RETRY_AFTER if last.get("reason") and age else 0)
        if wait and time.time() - last.get("tried", 0) < wait:
            return []
        try:
            return self.noted(self.transact()[1], told)
        except Unreachable as error:
            self.contact(str(error))
            return self.noted(self.told, told)
        except (ValueError, OSError):
            with contextlib.suppress(OSError):
                write(self.contact_file, json.dumps({**last, "tried": time.time()}))
            return []

    def problem(self):
        return self.last_contact().get("reason", "") if self.where else ""


@contextlib.contextmanager
def line_up(where, patience):
    path, deadline, held = Path(where) / "lock", time.time() + patience, False
    path.parent.mkdir(parents=True, exist_ok=True)
    while not held and time.time() < deadline:
        try:
            os.close(os.open(path, os.O_CREAT | os.O_EXCL))
            held = True
        except OSError:
            with contextlib.suppress(OSError):
                if time.time() - path.stat().st_mtime > LOCK_STALE:
                    path.unlink()
            time.sleep(0.05)
    try:
        yield held
    finally:
        if held:
            path.unlink(missing_ok=True)


def moved_file(root):
    return folder(root) / "moved.json"


def keep_moved(root, moved):
    if moved:
        now = time.time()
        kept = {i: m for i, m in read_json(moved_file(root), {}).items() if now - m["on"] < MOVED_KEPT}
        write(moved_file(root), json.dumps({**kept, **{old: {"now": new, "on": now, "told": []} for old, new in moved.items()}}))


def old_number(a, root):
    given = [getattr(a, "id", None) or [], getattr(a, "after", None) or []]
    used = set(re.findall(r"B\d+", " ".join(" ".join(g) if isinstance(g, list) else g for g in given)))
    moved, who = read_json(moved_file(root), {}) if used else {}, getattr(a, "agent", None) or ""
    asked = [i for i in sorted(used & set(moved)) if who not in moved[i]["told"] and time.time() - moved[i]["on"] < MOVED_KEPT]
    if not asked:
        return None
    log = Backlog(root)
    names = {r[0]: r[SUMMARY] for r in backlog.rows(log.read(OPEN)) if len(r) == CELLS}
    names = {**{r[0]: r[4] for r in backlog.rows(log.read(DONE)) if len(r) == 6}, **names}
    for ident in asked:
        moved[ident]["told"].append(who)
    write(moved_file(root), json.dumps(moved))
    lines = [f"{i} got a new number on this computer: it is now {moved[i]['now']} ({names.get(moved[i]['now'], 'closed')[:100]}). {i} is now: {names.get(i, 'no item here')[:100]}" for i in asked]
    return "\n".join(["Nothing changed yet.", *lines, "Run the command again with the number that you mean."])


def warning(where, reason):
    reason = str(reason)
    if DENIED in reason:
        return (f"Live sharing can read {where}, and {reason}. Claims of other computers are shown here, and theirs do not show yours. "
                "Ask the owner for write access to the remote.")
    if "--repair" in reason:
        return f"Live sharing is off for now: {reason}."
    return (f"Live sharing cannot reach {where} ({reason}). Until the next contact, other computers do not see new claims from here, and theirs do not "
            f"show here. `{TOOL} live` tries again.")


def run(a, root, now, session, work):
    share = Share(root, now, session)
    if not share.where:
        return None
    if a.command in READS:
        for note in [*share.untold(), *share.refresh()]:
            print(note)
        if share.problem():
            print(warning(share.where, share.problem()))
        return None
    missed = share.untold()
    try:
        answer, notes = share.transact(work)
        share.noted(notes, True)
    except Unreachable as error:
        share.contact(str(error))
        if a.command in RISKY and not a.offline:
            if isinstance(error, (Denied, Damaged)):
                raise ValueError(f"nothing claimed. {warning(share.where, error)} With the owner's yes, --offline claims it on this computer only") from None
            raise ValueError(f"nothing claimed: this computer cannot reach {share.where} ({error}), so another computer may already have this work. "
                             "Run it again with network access. When that is impossible, add --offline: the claim then holds only on this computer "
                             "until the next contact, and a claim that another computer made first wins") from None
        print("\n".join([warning(share.where, error), *missed, *share.told]))
        return None
    finally:
        vars(a).update(vars(backlog.renumbered(a, share.moved)))
    return "\n".join([answer, *missed, *notes])


def show(root, repair=False):
    share = Share(root, session=os.environ.get("CLAUDE_CODE_SESSION_ID"))
    if not share.where:
        return "Live sharing is off: " + ("this project has no Git remote" if config(root).get("share_live", True) is True else "see share_live in Brain/project.json"), False
    try:
        notes = [*share.untold(), *share.noted(share.transact(repair=repair)[1], True)]
    except Unreachable as error:
        share.contact(str(error))
        return "\n".join([warning(share.where, error), *share.told]), True
    except (OSError, ValueError) as error:
        return f"nothing finished, repeat the command: {error}", True
    claims = Backlog(root).memory()["claims"].values()
    away = sum(c.get("computer") != share.here for c in claims)
    return "\n".join([f"Live sharing works through {share.where}: {len(claims)} claim(s), {away} from other computers.", *notes]), False
