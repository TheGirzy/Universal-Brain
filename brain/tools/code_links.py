import bisect
import math
import re
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path, PurePosixPath

import recall
from code_map import FUNCTIONS, role
from common import TOOL, git

WIDE = 4
SAME_NAME = 0.6
SAME_WORD = {"written": "write", "wrote": "write", "sent": "send", "built": "build", "drawn": "draw", "drew": "draw", "chosen": "choose", "chose": "choose", "kept": "keep", "held": "hold", "found": "find", "made": "make",
             "begun": "begin", "began": "begin", "ran": "run", "shown": "show", "hidden": "hide", "broken": "break", "spent": "spend", "bought": "buy", "sold": "sell", "paid": "pay", "taken": "take", "took": "take", "gets": "", "got": "", "get": ""}
ROUTE = 14
SHOWN = 160
SIGNS_PER_TOKEN = 3.6
BUDGET = 900
CHANGED = "90 days ago"
COMMITS = 1500
OUTSIDE = 0.25
FEW = 5
ASKING = set("where does how what which who when why are is was did can could should there here this that these those happen happens code file files function class method place places find show tell".split())
SPACES = ("namespace", "module", "mod")
PARTS = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+")
EVERYWHERE = set("""add remove clear contains get set update start stop run open close read write append push pop map filter reduce join split find format keys values items sort replace
    strip print insert delete create send load save copy count index match test call apply bind then catch init main next reset show hide exists equals tostring dispose invoke log warn error
    awake destroy enabled parse render setup extend where select first last any all min max""".split())


@lru_cache(200_000)
def stems(name):
    return frozenset(w for part in PARTS.findall(name) for w in recall.words(part))


class Links:
    def __init__(self, the_map):
        self.map, self.files = the_map, the_map.files
        self.index, self.starts = defaultdict(list), {}
        for name, value in self.files.items():
            self.starts[name] = [d[2] for d in value["defs"]]
            for n, d in enumerate(value["defs"]):
                if d[1] not in SPACES:
                    self.index[d[0]].append((name, n))
        self.out, self.into, self.foreign = defaultdict(dict), defaultdict(dict), set()
        self.foreign = self.outside()
        for name, value in self.files.items():
            for word, lines in value["calls"].items():
                found, sure = self.target(name, word)
                for line in lines:
                    user = (name, self.inner(name, line))
                    for maker in found:
                        if maker != user:
                            self.out[user].setdefault(maker, (line, sure))
                            self.into[maker].setdefault(user, (line, sure))

    def outside(self):
        callers = defaultdict(list)
        for name, value in self.files.items():
            for word in value["calls"]:
                if len(self.index.get(word, ())) == 1:
                    callers[word].append(name)
        found = set()
        for word, names in callers.items():
            maker = self.index[word][0][0]
            others = [n for n in names if n != maker]
            if len(others) >= FEW and sum(maker in self.map.uses[n] for n in others) < OUTSIDE * len(others):
                found.add(word)
        return found

    def fact(self, node):
        name, n = node
        return self.files[name]["defs"][n] if n >= 0 else [PurePosixPath(name).name, "script", 1, self.files[name]["loc"], [], False]

    def inner(self, name, line):
        defs = self.files[name]["defs"]
        for n in range(bisect.bisect_right(self.starts[name], line) - 1, -1, -1):
            if defs[n][3] >= line and defs[n][1] not in SPACES:
                return n
        return -1

    def holder(self, node):
        name, n = node
        if n < 0:
            return None
        defs = self.files[name]["defs"]
        return next(((name, o) for o in range(n - 1, -1, -1) if defs[o][3] >= defs[n][3] and defs[o][1] not in SPACES), None)

    def held(self, node):
        name, n = node
        if n < 0:
            return [(name, o) for o in range(len(self.files[name]["defs"]))]
        defs = self.files[name]["defs"]
        return [(name, o) for o in range(n + 1, len(defs)) if defs[o][2] <= defs[n][3] and defs[o][3] <= defs[n][3]]

    def target(self, name, word):
        family = [m for m in self.index.get(word, ()) if self.files[m[0]]["language"] == self.files[name]["language"]]
        own = [m for m in family if m[0] == name]
        if own:
            return own[:1], len(family) == 1
        linked = [m for m in family if m[0] in self.map.uses[name]]
        if len(family) == 1 and (linked or word.casefold() not in EVERYWHERE and word not in self.foreign):
            return family, bool(linked)
        return (linked, False) if linked and len(linked) < WIDE else ([], False)

    def title(self, node):
        above = self.holder(node)
        name = self.fact(node)[0]
        return f"{self.fact(above)[0]}.{name}" if above else name

    def place(self, node, line=None):
        d = self.fact(node)
        return f"{node[0]}:{line}" if line else f"{node[0]}:{d[2]}-{d[3]}"

    def users(self, node):
        return len(self.into.get(node, ()))

    def find(self, asked):
        asked = asked.replace("\\", "/").strip().strip("`()")
        file, _, name = asked.rpartition(":")
        if file and name.isdigit():
            hits = [n for n in self.files if n == file or n.endswith("/" + file)]
            return [(h, self.inner(h, int(name))) for h in hits[:1]]
        if asked in self.files:
            return [(asked, -1)]
        above, _, last = (name if file else asked).replace("::", ".").rpartition(".")
        last, above = last.casefold(), above.rpartition(".")[2].casefold()
        hits = [m for word, makers in self.index.items() if word.casefold() == last for m in makers if not file or m[0].endswith(file)]
        if above:
            hits = [m for m in hits if any(d and self.fact(d)[0].casefold() == above for d in [self.holder(m)]) or PurePosixPath(m[0]).stem.casefold() == above]
        if not hits:
            hits = [(n, -1) for n in self.files if n.casefold().endswith("/" + asked.casefold()) or PurePosixPath(n).name.casefold() == asked.casefold()]
        return sorted(hits, key=lambda m: (role("class", m[0]) == "Test", -self.users(m), m))

    def line(self, pairs, limit, here=""):
        order = sorted(pairs.items(), key=lambda p: (not p[1][1], role("class", p[0][0]) == "Test", p[0][0] != here, p[0]))
        shown = [f"{'' if sure else '~'}{self.title(node)} {node[0] if node[0] != here else ''}:{line}".replace(" :", ":") for node, (line, sure) in order[:limit]]
        return "; ".join(shown) + (f"; and {len(order) - limit} more" if len(order) > limit else "")

    def near(self, node, limit=8):
        inside = [node, *self.held(node)]
        calls, called = {}, {}
        for one in inside:
            for maker, how in self.out.get(one, {}).items():
                if maker not in inside:
                    calls.setdefault(maker, how)
            for user, how in self.into.get(one, {}).items():
                if user not in inside:
                    called.setdefault(user, how)
        return calls, called

    def around(self, node, limit=8):
        calls, called = self.near(node)
        out = [f"  calls: {self.line({m: (self.fact(m)[2], how[1]) for m, how in calls.items()}, limit, node[0])}"] if calls else []
        if called:
            out.append(f"  called by: {self.line(called, limit, node[0])}")
        return out

    def walk(self, starts, ends, step):
        before, edge = {s: None for s in starts}, list(starts)
        for _ in range(ROUTE):
            following = []
            for node in edge:
                for near in step(node):
                    if near in before:
                        continue
                    before[near] = node
                    if near in ends:
                        found = [near]
                        while before[found[-1]] is not None:
                            found.append(before[found[-1]])
                        return found[::-1]
                    following.append(near)
            edge = following
        return []

    def route(self, one, two):
        starts, ends = [one, *self.held(one)], {two, *self.held(two)}
        calls = self.walk(starts, ends, lambda n: self.out.get(n, ()))
        if calls:
            return "calls", calls
        back = self.walk(list(ends), set(starts), lambda n: self.out.get(n, ()))
        if back:
            return "called by", back[::-1]
        uses = self.map.uses
        for kind, step in (("uses", lambda n: [(u, -1) for u in sorted(uses[n[0]])]), ("used by", lambda n: [(u, -1) for u in sorted(self.map.used_by[n[0]])]),
                           ("linked", lambda n: [(u, -1) for u in sorted(uses[n[0]] | self.map.used_by[n[0]])])):
            found = self.walk([(one[0], -1)], {(two[0], -1)}, step)
            if found:
                return kind, found
        return "", []

    def told_route(self, asked):
        ends = []
        for name in asked:
            hits = self.find(name)
            if not hits:
                return f"the map does not know {name}"
            ends.append(hits[0])
        if ends[0] == ends[1]:
            return "That is the same thing."
        kind, found = self.route(*ends)
        if not found:
            return f"The map sees no way between {asked[0]} and {asked[1]}. A link through configuration, events or an engine is outside the map."
        out = [f"{self.title(found[0])} ({self.place(found[0])})"]
        for one, two in zip(found, found[1:]):
            line, sure = (self.out[one].get(two) or (None, True)) if kind == "calls" else (self.out[two].get(one) or (None, True)) if kind == "called by" else (None, True)
            out.append(f"  {'' if sure else '~'}{kind} {self.title(two)} ({self.place(two)})" + (f", line {line}" if line else ""))
        return "\n".join(out)

    def ranked(self, question, count=40):
        question = " ".join(SAME_WORD.get(w.casefold(), w) for w in re.findall(r"\w+", question))
        wanted = {w for text in re.findall(r"\w+", question) for w in (stems(text) or recall.words(text))} - recall.SMALL - ASKING
        if not wanted:
            return []
        exact = {t.casefold() for t in re.findall(r"\w{3,}", question)}
        found, seen = [], Counter()
        for name, value in self.files.items():
            folder = stems(re.sub(r"[/_.-]", " ", name)) & wanted
            bodies = defaultdict(set)
            for word, lines in value["calls"].items():
                hit = stems(word) & wanted
                if hit:
                    for line in lines:
                        bodies[self.inner(name, line)] |= hit
            for n, d in enumerate(value["defs"]):
                if d[1] in SPACES or d[5] and self.fact(self.holder((name, n)) or (name, n))[0] == d[0] and self.holder((name, n)):
                    continue
                title, inside = stems(d[0]) & wanted, bodies.get(n, set())
                if title or inside or folder and not d[5]:
                    found.append(((name, n), title, inside, folder))
                    seen.update(title | inside | folder)
        worth = {w: math.log(1 + len(found) / seen[w]) for w in wanted if seen[w]}
        out = []
        for node, title, inside, folder in found:
            above = self.holder(node)
            over = stems(self.fact(above)[0]) & wanted if above else frozenset()
            value = sum(worth[w] * max(2.2 * (w in title), 1.1 * (w in over), 0.8 * (w in inside), 0.7 * (w in folder)) for w in title | inside | folder | over)
            value *= (0.4 + 0.6 * len(title | inside | folder | over) / len(wanted)) * (1 + 0.12 * math.log(1 + self.users(node)))
            value *= 2.5 if self.fact(node)[0].casefold() in exact and len(self.fact(node)[0]) > 4 else 1
            value *= 0.15 if role("class", node[0]) == "Test" and not {"test", "spec"} & wanted else 1
            out.append((value, node))
        best, same = [], Counter()
        for value, node in sorted(out, key=lambda v: (-v[0], v[1])):
            name = self.fact(node)[0]
            best.append((value * SAME_NAME ** same[name], node))
            same[name] += 1
        return [node for _, node in sorted(best, key=lambda v: (-v[0], v[1]))[:count]]

    def answer(self, question, budget=BUDGET):
        room, out = int(budget * SIGNS_PER_TOKEN), []
        found = self.ranked(question)
        for node in found:
            calls, called = self.near(node)
            text = f"{self.place(node)} {self.fact(node)[1]} {self.title(node)}"
            for title, pairs in (("calls", calls), ("called by", called)):
                if pairs:
                    order = sorted(pairs, key=lambda m: (not pairs[m][1], -self.users(m), m))
                    text += f" | {title} {', '.join(dict.fromkeys(self.title(m) for m in order[:3]))}" + (f" +{len(order) - 3}" if len(order) > 3 else "")
            if sum(map(len, out)) + len(text) > room * 0.8 and out:
                break
            out.append(text)
        known = recall.recall(self.map.root, question, 3)
        for where, text in known:
            text = f"recorded, {where}: {text}"
            if sum(map(len, out)) + len(text) < room:
                out.append(text)
        if not out:
            return "the map finds nothing for this; try other words, or a text search for a literal string"
        return "\n".join([*out, f"Read a part with `{TOOL} map --show <Name>`; a way between two with `{TOOL} map --path <A> <B>`."])

    def source(self, node):
        d = self.fact(node)
        lines = (Path(self.map.root) / node[0]).read_text(encoding="utf-8", errors="replace").splitlines()
        return d[2], lines[d[2] - 1:d[3]]

    def shown(self, asked):
        hits = self.find(asked)
        if not hits:
            return f"the map does not know {asked}"
        out = []
        for node in hits[:2]:
            first, lines = self.source(node)
            rest = len(lines) - SHOWN
            out.append("\n".join([f"{self.fact(node)[1]} {self.title(node)} {self.place(node)}", *(f"{first + n}\t{text}" for n, text in enumerate(lines[:SHOWN]))] +
                                 ([f"and {rest} more lines: `sed -n '{first + SHOWN},{first + len(lines) - 1}p' {node[0]}`"] if rest > 0 else [])))
        if len(hits) > 2:
            out.append(f"and {len(hits) - 2} more with this name: " + "; ".join(self.place(h) for h in hits[2:8]))
        return "\n\n".join(out)

    def most_used(self, count=10):
        found = [m for m in self.into if self.fact(m)[1] in FUNCTIONS and role("class", m[0]) != "Test"]
        return sorted(found, key=lambda m: (-self.users(m), m))[:count]


def changes(root):
    times, last, when = Counter(), {}, 0
    for line in git(root, "-c", "core.quotepath=off", "log", f"-{COMMITS}", f"--since={CHANGED}", "--relative", "--name-only", "--format=%x00%ct").splitlines():
        if line.startswith("\0"):
            when = int(line[1:] or 0)
        elif line:
            times[line] += 1
            last.setdefault(line, when)
    return times, last


def atlas(links):
    the_map = links.map
    names = sorted(the_map.files)
    spot, areas = {n: i for i, n in enumerate(names)}, sorted(set(the_map.system.values()))
    times, last = changes(the_map.root)
    files = [[n, areas.index(the_map.system[n]), the_map.files[n]["loc"], len(the_map.used_by[n]), int(role("class", n) == "Test" or bool(re.search(r"(^|/)editor/", n, re.I))), times[n], last.get(n, 0),
              [[d[0], d[1], d[2], links.users((n, k))] for k, d in enumerate(the_map.files[n]["defs"]) if not d[5] and d[1] not in SPACES][:12], len(the_map.files[n]["defs"])] for n in names]
    edges = [[spot[a], spot[b], sum(words.values())] for (a, b), words in sorted(the_map.why.items())]
    return {"name": Path(the_map.root).resolve().name, "areas": areas, "files": files, "links": edges, "definitions": sum(f[8] for f in files),
            "most": [[links.title(m), spot[m[0]], links.fact(m)[2], links.users(m)] for m in links.most_used(8)]}


def detail(links, name, number=None):
    the_map = links.map
    if name not in the_map.files:
        raise ValueError(f"the map does not know {name}")
    value = the_map.files[name]

    def rows(pairs, mine):
        order = sorted(pairs.items(), key=lambda p: (not p[1][1], p[0]))
        return [{"file": m[0], "title": links.title(m), "line": line if mine else links.fact(m)[2], "start": links.fact(m)[2], "sure": sure} for m, (line, sure) in order[:80]]

    if number is not None:
        node = (name, number)
        if not 0 <= number < len(value["defs"]):
            raise ValueError("this part is gone; the map renews itself")
        calls, called = links.near(node)
        first, lines = links.source(node)
        return {"file": name, "title": links.title(node), "kind": links.fact(node)[1], "line": first, "end": links.fact(node)[3], "calls": rows(calls, False), "called": rows(called, True), "code": "\n".join(lines[:SHOWN]), "cut": max(0, len(lines) - SHOWN)}

    def files(names, pair):
        return [{"file": o, "words": [w for w, _ in the_map.why[pair(o)].most_common(4)]} for o in sorted(names, key=lambda o: (-sum(the_map.why[pair(o)].values()), o))]

    return {"file": name, "loc": value["loc"], "system": the_map.system[name], "assets": the_map.assets(name)[:40],
            "parts": [{"n": n, "name": d[0], "kind": d[1], "line": d[2], "end": d[3], "nested": d[5], "users": len(links.near((name, n))[1])} for n, d in enumerate(value["defs"]) if d[1] not in SPACES][:400],
            "uses": files(the_map.uses[name], lambda o: (name, o)), "used": files(the_map.used_by[name], lambda o: (o, name))}


def search(links, text):
    text = text.strip()
    low = text.casefold()
    names = [(n, -1) for n in links.files if low in n.casefold().rsplit("/", 1)[-1]]
    parts = [m for word, makers in links.index.items() if low in word.casefold() for m in makers]
    near = sorted([*names, *parts], key=lambda m: (not links.fact(m)[0].casefold().startswith(low), len(links.fact(m)[0]), -links.users(m), m)) if low else []
    hits = list(dict.fromkeys([*near[:14], *links.ranked(text, 20)]))[:24]
    return [{"file": m[0], "n": m[1], "title": links.title(m), "kind": links.fact(m)[1] if m[1] >= 0 else "file", "line": links.fact(m)[2], "users": links.users(m) if m[1] >= 0 else len(links.map.used_by[m[0]])} for m in hits]


def way(links, one, two):
    ends = [links.find(name) for name in (one, two)]
    if not all(ends):
        raise ValueError(f"the map does not know {one if not ends[0] else two}")
    kind, found = links.route(ends[0][0], ends[1][0])
    return {"kind": kind, "steps": [{"file": m[0], "n": m[1], "title": links.title(m), "line": links.fact(m)[2]} for m in found]}
