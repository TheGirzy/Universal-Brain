import argparse
import bisect
import hashlib
import json
import os
import re
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath

from common import ROOT, TOOL, config, git, state_dir, write

VERSION = 2
MAX_BYTES = 1_000_000
SPLIT = 40
SKIP = {"Brain", ".claude", ".agents", ".codex", ".git", "node_modules", "vendor", "third_party", "Plugins", "Library", "Temp", "Logs", "obj", "bin",
        "dist", "build", "target", "coverage", ".venv", "venv", "__pycache__", "Samples", "TextMesh Pro", "Packages", "addons", ".godot", ".next"}
GROUPS = {
    "py": ".py", "js": ".js .jsx .mjs .cjs .ts .tsx .mts .vue .svelte", "cs": ".cs", "jvm": ".java .kt .kts .scala .groovy", "go": ".go", "rs": ".rs",
    "php": ".php", "rb": ".rb", "swift": ".swift", "c": ".c .h .cc .cpp .cxx .hpp .hh .m .mm .ino", "dart": ".dart", "gd": ".gd", "lua": ".lua",
    "sh": ".sh .bash .ps1 .psm1", "shader": ".shader .hlsl .glsl .cginc .compute .gdshader .wgsl",
}
LANGUAGE = {ext: name for name, exts in GROUPS.items() for ext in exts.split()}
INDENTED = {"py", "gd"}
ENDED = {"rb", "lua"}
HASHED = {"py", "gd", "rb", "sh"}
STRINGS = r"\"\"\".*?\"\"\"|'''.*?'''|@\"(?:[^\"]|\"\")*\"|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'"
STRIP = {
    "hash": re.compile(STRINGS + r"|#[^\n]*", re.S),
    "slash": re.compile(STRINGS + r"|`(?:\\.|[^`\\])*`|//[^\n]*|/\*.*?\*/", re.S),
    "plain": re.compile(r"\"(?:\\.|[^\"\\\n])*\"|//[^\n]*|/\*.*?\*/|'(?:\\.|[^'\\\n])'", re.S),
    "lua": re.compile(r"--\[\[.*?\]\]|--[^\n]*|" + STRINGS, re.S),
}
WORD = re.compile(r"[A-Za-z_]\w{2,}")
TYPED = r"(?P<kind>class|struct|interface|enum|record|trait|protocol|extension|actor|object|mixin|union|module|namespace|type)"
NO_CALL = r"(?!(?:if|for|foreach|while|switch|catch|using|lock|return|function|else|new|do|try|with|fixed|await|throw|super|this|base|sizeof|typeof|when|elif|synchronized)\b)"
METHOD = (r"^[ \t]*(?:\[[^\]\n]*\][ \t]*)*(?!(?:return|else|new|throw|await|case|goto|yield|delete)\b)(?P<lead>(?:[\w<>\[\],.?*&:~@]+[ \t]+[*&]*)*)" + NO_CALL +
          r"(?P<name>~?[A-Za-z_]\w*(?:::~?\w+)?)[ \t]*(?:<[^<>\n]*>)?\([^;{}()]*(?:\([^()]*\)[^;{}()]*)*\)[^;{}()=]*(?:\{|=>)")
ARROW = r"(?:\((?:[^()]|\([^()]*\))*\)[^;{}=\n]*=>|[\w$]+[ \t]*=>)"
DEFINITIONS = {
    "py": [r"^[ \t]*(?:async[ \t]+)?(?P<kind>class|def)[ \t]+(?P<name>\w+)", r"^(?P<constant>[A-Z][A-Z0-9_]{2,})[ \t]*(?::[^=\n]+)?=(?!=)"],
    "gd": [r"^[ \t]*(?:static[ \t]+)?(?P<kind>class_name|class|func|enum)[ \t]+(?P<name>\w+)"],
    "js": [r"^[ \t]*(?:export[ \t]+)?(?:default[ \t]+)?(?:declare[ \t]+)?(?:abstract[ \t]+)?(?:async[ \t]+)?(?P<kind>class|interface|enum|type|namespace|function)\*?[ \t]+(?P<name>[\w$]+)",
           r"^(?:export[ \t]+)?(?:default[ \t]+)?(?:const|let|var)[ \t]+(?P<name>[\w$]+)[^=\n;]*=[ \t]*(?:async[ \t]*)?(?:function\b|" + ARROW + r"|\w+(?:\.\w+)*\()",
           r"^[ \t]+(?:(?:public|private|protected|readonly|static)[ \t]+)*(?P<name>[\w$]+)[ \t]*(?::[^=\n]+)?=[ \t]*(?:async[ \t]*)?" + ARROW, METHOD,
           r"^export[ \t]+(?:const|let|var)[ \t]+(?P<constant>[\w$]+)"],
    "go": [r"^func[ \t]+(?:\((?P<owner>[^)]*)\)[ \t]*)?(?P<name>\w+)", r"^type[ \t]+(?P<name>\w+)", r"^\t(?P<name>[A-Za-z]\w*)[ \t]+(?:struct|interface)[ \t]*\{"],
    "rs": [r"^[ \t]*(?:pub(?:\([^)]*\))?[ \t]+)?(?:(?:async|unsafe|const|extern)[ \t]+)*(?P<kind>fn|struct|enum|trait|type|mod|union)[ \t]+(?P<name>\w+)"],
    "rb": [r"^[ \t]*(?P<kind>class|module|def)[ \t]+(?:self\.)?(?P<name>\w+[?!]?)"],
    "lua": [r"^[ \t]*(?:local[ \t]+)?(?P<kind>function)[ \t]+(?P<name>[\w.:]+)", r"^[ \t]*(?:local[ \t]+)?(?P<name>[\w.]+)[ \t]*=[ \t]*function\b"],
    "sh": [r"^[ \t]*(?:(?P<kind>function)[ \t]+)(?P<name>[\w-]+)", r"^[ \t]*(?P<name>[\w-]+)[ \t]*\(\)[ \t]*\{"],
    "php": [r"^[ \t]*(?:(?:abstract|final|readonly|public|private|protected|static)[ \t]+)*(?P<kind>class|interface|trait|enum|function)[ \t]+&?(?P<name>\w+)"],
    "swift": [r"^[ \t]*(?:(?:@\w+|public|private|internal|open|final|static|override|fileprivate|mutating)[ \t]+)*(?P<kind>class|struct|enum|protocol|extension|actor|func)[ \t]+(?P<name>\w+)"],
    "jvm": [r"^[ \t]*(?:[\w@()]+[ \t]+)*?" + TYPED + r"[ \t]+(?P<name>\w+)", r"^[ \t]*(?:\w+[ \t]+)*?(?P<kind>fun|def)[ \t]+(?:<[^>]*>[ \t]*)?(?:\w+\.)?(?P<name>\w+)", METHOD],
}
COMMON = [r"^[ \t]*(?:template[ \t]*<[^\n]*>[ \t]*)?(?:[\w\[\]()]+[ \t]+)*?(?P<kind>class|struct|interface|enum|record|union|mixin|extension)[ \t]+(?:(?:class|struct)[ \t]+)?(?P<name>[A-Za-z_]\w*)\b(?![ \t]*[;(*])", METHOD]
DEFINITIONS["cs"] = [r"^[ \t]*(?:\w+[ \t]+)*?(?P<kind>record)[ \t]+(?:(?:class|struct)[ \t]+)?(?P<name>[A-Za-z_]\w*)", *COMMON]
PATTERNS = {name: [re.compile(p, re.M) for p in DEFINITIONS.get(name, COMMON)] for name in GROUPS}
FUNCTIONS = {"def", "func", "function", "fn", "fun", "method"}
IMPORTS = re.compile(r"^[ \t]*(?:from[ \t]+([.\w]+)[ \t]+import[ \t]*(?:\(([^)]*)\)|([^\n]+))|import[ \t]+([^\n]+))", re.M)
PASSES_ON = {"__init__", "index", "mod"}
GOES_ON = re.compile(r"\s*(?:\{|:|,|=>|->|where\b|extends\b|implements\b|throws\b|with\b|permits\b|noexcept\b|const\b|override\b)")
JS_IMPORTS = re.compile(r"""(?:\bfrom|\bimport|\brequire\(|\bimport\()\s*["']([^"'\n]+)["']""")
BASES = re.compile(r"\b(?:extends|implements|with)\s+([\w<>, .]+)|\((?P<py>[\w., ]+)\)\s*:|[\w>)]\s*:\s*(?P<colon>[A-Z][\w<>, .]*)\s*(?:\{|where|$)")
GUID = re.compile(r"^guid:\s*([0-9a-f]{32})", re.M)
HOLDS = re.compile(rb"m_Script: \{fileID: 11500000, guid: ([0-9a-f]{32})")
HOLDERS = (".prefab", ".unity", ".asset")


def blank(match):
    return re.sub(r"[^\n]", " ", match[0])


def cleaned(text, language):
    if language in ("vue", "svelte"):
        language = "js"
    kind = "hash" if language in HASHED else "lua" if language == "lua" else "slash" if language in ("js", "cs", "go", "php", "swift", "dart", "jvm") else "plain"
    return STRIP[kind].sub(blank, text)


def closing(code):
    pairs, stack = {}, []
    for match in re.finditer(r"[{}]", code):
        if match[0] == "{":
            stack.append(match.start())
        elif stack:
            pairs[stack.pop()] = match.start()
    return pairs


def expression_end(code, at):
    depth, begun = 0, False
    for match in re.compile(r"[(\[{]|[)\]}]|;|\n|[^\s()\[\]{};]+").finditer(code, at):
        sign = match[0]
        if sign in "([{":
            depth += 1
        elif sign in ")]}":
            depth -= 1
            if depth < 0:
                return match.start()
        elif not depth and (sign == ";" or sign == "\n" and begun):
            return match.start()
        begun = begun or sign != "\n"
    return len(code)


def body(code, at):
    depth = 0
    for match in re.compile(r"[()\[\]{};\n]").finditer(code, at):
        sign = match[0]
        if sign in "([":
            depth += 1
        elif sign in ")]":
            depth -= 1
        elif depth > 0:
            continue
        elif sign == "{":
            return match.start(), None
        elif sign in ";}" or sign == "\n" and not GOES_ON.match(code, match.start()) and code[at:match.start()].rstrip()[-1:] not in (",", ":", "="):
            return None, match.start()
    return None, len(code) - 1


def last_line(language, lines, start, code, match, at, pairs, line_of):
    if language in INDENTED or language in ENDED:
        depth, end = len(lines[start]) - len(lines[start].lstrip()), start
        for number in range(start + 1, len(lines)):
            text = lines[number]
            if not text.strip():
                continue
            if len(text) - len(text.lstrip()) <= depth and not text.lstrip().startswith((")", "]", "}")):
                return number + 1 if language in ENDED and text.strip().startswith("end") else end + 1
            end = number
        return end + 1
    if match[0].endswith("=>"):
        return line_of(expression_end(code, match.end()))
    opened, stop = (match.end() - 1, None) if match[0].endswith("{") else body(code, at)
    return line_of(stop if opened is None else pairs.get(opened, opened))


def parsed(text, extension):
    language = LANGUAGE[extension]
    code = cleaned(text, language)
    lines = code.split("\n")
    starts = [0]
    for text_line in lines:
        starts.append(starts[-1] + len(text_line) + 1)

    def line_of(at):
        return bisect.bisect_right(starts, at)

    pairs = {} if language in INDENTED | ENDED else closing(code)
    found = {}
    for pattern in PATTERNS[language]:
        for match in pattern.finditer(code):
            groups = match.groupdict()
            which = "name" if groups.get("name") else "constant"
            groups["name"], at = groups[which], match.start(which)
            line = line_of(at)
            if line in found or groups["name"] in ("if", "for", "while", "switch", "catch"):
                continue
            kind = groups.get("kind") or ("constant" if which == "constant" else "method" if groups.get("owner") or "lead" in groups else "type" if match[0].startswith("type") else "function")
            end = last_line(language, lines, line - 1, code, match, match.end(which), pairs, line_of)
            bases = BASES.search(code[match.end(which):starts[min(line, len(starts) - 1)]]) if kind not in FUNCTIONS | {"constant"} else None
            named = WORD.findall(next((g for g in bases.groups() if g), "")) if bases else []
            found[line] = [groups["name"], kind, line, max(end, line), named]
    defs, open_until = [], []
    for line in sorted(found):
        item = found[line]
        open_until = [e for e in open_until if e >= line]
        nested = bool(open_until) or item[1] == "method" and language in ("go", "jvm", "cs")
        if item[1] not in ("namespace", "module", "mod"):
            open_until.append(item[3])
        defs.append([*item, nested])
    used = {}
    for match in WORD.finditer(code):
        used[match[0]] = used.get(match[0], 0) + 1
    brought = set()
    if language == "py":
        for module, many, names, plain in IMPORTS.findall(code):
            parts = [re.split(r"\s+as\s+", n.strip())[0].strip(" \\") for n in (many or names or plain).split(",")]
            brought |= {module} | {f"{module}{'' if module.endswith('.') else '.'}{n}" for n in parts if n.isidentifier()} if module else {n for n in parts if n}
    elif language == "js":
        brought |= set(JS_IMPORTS.findall(text))
    return {"language": language, "defs": defs, "used": used, "imports": sorted(brought), "loc": len(lines)}


def listed(root):
    named = git(root, "ls-files", "-co", "--exclude-standard", "-z")
    if named:
        found = [f for f in named.split("\0") if f]
    else:
        found = []
        for folder, below, files in os.walk(root):
            below[:] = [b for b in below if b not in SKIP and not b.startswith(".")]
            found += [(Path(folder) / f).relative_to(root).as_posix() for f in files]
    extra = set(config(root).get("map_skip", []))
    return [f for f in found if not (SKIP | extra).intersection(f.split("/")[:-1]) and not any(f.startswith(e.rstrip("/") + "/") for e in extra)]


def cache_file(root):
    return state_dir(root) / "map" / f"{hashlib.sha1(str(Path(root).resolve()).encode()).hexdigest()[:10]}.json"


def load(root):
    try:
        data = json.loads(cache_file(root).read_text(encoding="utf-8"))
        return data["files"] if data["version"] == VERSION else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def scan(root):
    root, old = Path(root), load(root)
    names = listed(root)
    unity = (root / "ProjectSettings/ProjectVersion.txt").is_file()

    def read(name):
        extension = os.path.splitext(name)[1].lower()
        holder = unity and extension in HOLDERS
        if not holder and (extension not in LANGUAGE or name.endswith((".min.js", ".d.ts", ".g.cs", ".Designer.cs", ".pb.go"))):
            return None
        try:
            facts = (root / name).stat()
            stamp = [facts.st_mtime_ns, facts.st_size]
            before = old.get(name)
            if before and before[0] == stamp:
                return before
            if holder:
                value = {"holds": sorted({g.decode() for g in HOLDS.findall((root / name).read_bytes())})}
            elif facts.st_size > MAX_BYTES:
                return None
            else:
                value = parsed((root / name).read_text(encoding="utf-8", errors="replace"), extension)
        except OSError:
            return None
        return [stamp, value]

    with ThreadPoolExecutor(8) as pool:
        new = {name: value for name, value in zip(names, pool.map(read, names)) if value}
    if new != old:
        write(cache_file(root), json.dumps({"version": VERSION, "files": new}, ensure_ascii=False, separators=(",", ":")))
    return {n: v for n, (_, v) in new.items()}


def systems(names):
    folders = {n: n.split("/")[:-1] for n in names}
    shared = os.path.commonprefix([p for p in folders.values()]) if folders else []
    found, todo = {}, [(len(shared), list(names))]
    while todo:
        depth, members = todo.pop()
        groups = defaultdict(list)
        for name in members:
            groups["/".join(folders[name][: depth + 1])].append(name)
        for key, inside in groups.items():
            if len(inside) > SPLIT and any(len(folders[n]) > depth + 1 for n in inside) and depth < len(shared) + 3:
                todo.append((depth + 1, inside))
            else:
                found.update({n: key or "(root)" for n in inside})
    return found


def role(kind, path):
    if re.search(r"(^|/)(tests?|__tests__|spec)(/|$)|(^|/)test_|[._-](test|spec)\.|Tests?\.\w+$", path):
        return "Test"
    return {"interface": "Interface", "trait": "Interface", "protocol": "Interface", "enum": "Enum", "struct": "Struct", "script": "Script", "constant": "Constant"}.get(
        kind, "Function" if kind in FUNCTIONS else "Class")


class Map:
    def __init__(self, root=ROOT):
        self.root = Path(root)
        scanned = scan(self.root)
        self.files = {n: v for n, v in scanned.items() if "defs" in v}
        self.holders = {n: v["holds"] for n, v in scanned.items() if v.get("holds")}
        self.system = systems(self.files)
        self.places = defaultdict(set)
        for name in self.files:
            if self.files[name]["language"] in ("py", "js"):
                parts = PurePosixPath(name).with_suffix("").parts
                parts = parts[:-1] if parts[-1] in PASSES_ON and len(parts) > 1 else parts
                for spot in range(len(parts)):
                    self.places["/".join(parts[spot:])].add(name)
        self.brought = {n: self.resolve(n, v) for n, v in self.files.items()}
        self.main = {n: [d for d in v["defs"] if not d[5]] or [[PurePosixPath(n).name, "script", 1, v["loc"], [], False]] for n, v in self.files.items()}
        self.links()

    def resolve(self, name, value):
        found, here = set(), PurePosixPath(name).parent
        for text in value["imports"]:
            near = None
            if value["language"] == "py":
                dots = len(text) - len(text.lstrip("."))
                key = text.lstrip(".").replace(".", "/")
                near = [*here.parts[:len(here.parts) - dots + 1], *([key] if key else [])] if dots else None
            else:
                key = re.sub(r"^[@~]?/", "", re.sub(r"\.(?:[mc]?[jt]sx?|vue|svelte)$", "", text))
                if text.startswith("."):
                    near = os.path.normpath((here / key).as_posix()).replace("\\", "/").split("/")
                elif "/" not in text:
                    continue
            if near is not None:
                key = "/".join(near)
                key = key[:-6] if key.endswith("/index") else key
                hits = {m for m in self.places.get(key, ()) if PurePosixPath(m).with_suffix("").as_posix() in (key, *(f"{key}/{p}" for p in PASSES_ON))}
            else:
                hits = set(self.places.get(key, ()))
            hits = {m for m in hits if self.files[m]["language"] == value["language"]} - {name}
            if len(hits) > 1:
                shared = {m: len(os.path.commonprefix([PurePosixPath(m).parts, PurePosixPath(name).parts])) for m in hits}
                hits = {m for m in hits if shared[m] == max(shared.values())}
            found |= hits if len(hits) <= 3 else set()
        return found

    def reachable(self, brought):
        seen, edge = set(brought), set(brought)
        while edge:
            edge = {m for e in edge if PurePosixPath(e).stem in PASSES_ON for m in self.brought[e]} - seen
            seen |= edge
        return seen

    def links(self):
        makers = defaultdict(set)
        for name, defs in self.main.items():
            for d in defs:
                if d[1] != "script":
                    makers[d[0]].add(name)
        self.uses, self.used_by, self.why = defaultdict(set), defaultdict(set), defaultdict(Counter)
        for name, value in self.files.items():
            for maker in self.brought[name]:
                self.uses[name].add(maker)
                self.used_by[maker].add(name)
                self.why[(name, maker)]["import"] += 1
            own = {d[0] for d in value["defs"]}
            for word, count in value["used"].items():
                if word in own:
                    continue
                for maker in self.choose(name, value, word, makers.get(word, ())):
                    self.uses[name].add(maker)
                    self.used_by[maker].add(name)
                    self.why[(name, maker)][word] += count

    def choose(self, name, value, word, makers):
        family = [m for m in makers if self.files[m]["language"] == value["language"]]
        if value["language"] in ("py", "js"):
            within = self.reachable(self.resolve(name, value))
            family = [m for m in family if m in within]
        if len(family) > 1:
            near = [m for m in family if PurePosixPath(m).parent == PurePosixPath(name).parent] or [m for m in family if self.system[m] == self.system[name]]
            family = near if len(near) == 1 else family if len(family) <= 2 else []
        return family

    def assets(self, name):
        if not self.holders or not name.endswith(".cs"):
            return []
        try:
            found = GUID.search((self.root / f"{name}.meta").read_text(encoding="utf-8", errors="replace"))
        except OSError:
            return []
        return [h for h, guids in self.holders.items() if found and found[1] in guids]

    def total(self):
        return f"{len(self.files)} files, {sum(len(v['defs']) for v in self.files.values())} definitions, {sum(map(len, self.uses.values()))} links"

    def overview(self, limit=40):
        groups = defaultdict(list)
        for name, system in self.system.items():
            groups[system].append(name)
        out = [f"Code map: {self.total()}. One part: `{TOOL} map <name, file or folder>`.", ""]
        order = sorted(groups, key=lambda s: -len(groups[s]))
        for system in sorted(order[:limit]):
            members = groups[system]
            main = sorted(members, key=lambda n: (-len(self.used_by[n]), n))[:3]
            needs = Counter(self.system[t] for n in members for t in self.uses[n] if self.system[t] != system)
            out.append(f"{system} ({len(members)}): {', '.join(self.main[n][0][0] for n in main)}" + (f" -> {', '.join(k for k, _ in needs.most_common(4))}" if needs else ""))
        if len(order) > limit:
            out.append(f"and {len(order) - limit} smaller folders")
        top = [n for n in sorted(self.files, key=lambda n: (-len(self.used_by[n]), n))[:12] if self.used_by[n]]
        if top:
            out += ["", "Used most: " + "; ".join(f"{n} ({len(self.used_by[n])})" for n in top)]
        return "\n".join(out)

    def about(self, asked, limit=12):
        asked = asked.replace("\\", "/").strip().rstrip("/")
        base = self.root.as_posix() + "/"
        asked = asked[len(base):] if asked.casefold().startswith(base.casefold()) else asked
        if asked in self.files:
            return self.of_file(asked, limit)
        below = [n for n in self.files if n.startswith(asked + "/")]
        if below:
            return self.of_folder(asked, below)
        ends = [n for n in self.files if n.casefold().endswith("/" + asked.casefold()) or n.casefold() == asked.casefold()]
        if ends:
            return "\n\n".join(self.of_file(n, limit) for n in ends[:3])
        return self.of_name(asked, limit)

    def of_file(self, name, limit):
        value = self.files[name]
        out = [f"{name} ({value['loc']} lines)"]
        shown = value["defs"][:80]
        out += [f"{'    ' if d[5] else '  '}{d[2]}-{d[3]} {d[1]} {d[0]}" for d in shown]
        if len(value["defs"]) > len(shown):
            out.append(f"  and {len(value['defs']) - len(shown)} more")
        return "\n".join(out + self.around(name, limit))

    def around(self, name, limit):
        out = []
        for title, names, pair in (("uses", self.uses[name], lambda o: (name, o)), ("used by", self.used_by[name], lambda o: (o, name))):
            if names:
                order = sorted(names, key=lambda o: (-sum(self.why[pair(o)].values()), o))
                out.append(f"  {title}: " + "; ".join(f"{o} ({', '.join(w for w, _ in self.why[pair(o)].most_common(2))})" for o in order[:limit]) + more(order, limit))
        held = self.assets(name)
        if held:
            out.append("  in assets: " + "; ".join(held[:limit]) + more(held, limit))
        return out

    def of_folder(self, folder, names):
        out = [f"{folder}/ ({len(names)} files)"]
        for name in sorted(names, key=lambda n: (-len(self.used_by[n]), n))[:40]:
            out.append(f"  {name[len(folder) + 1:]}: {', '.join(d[0] for d in self.main[name][:5])}" + (f" (used by {len(self.used_by[name])})" if self.used_by[name] else ""))
        return "\n".join(out) + more(names, 40)

    def of_name(self, asked, limit):
        low = asked.casefold()
        every = [(d, n) for n, v in self.files.items() for d in v["defs"]]
        hits = [(d, n) for d, n in every if d[0].casefold() == low] or [(d, n) for d, n in every if low in d[0].casefold()]
        hits.sort(key=lambda h: (h[0][5], len(h[0][0]), -len(self.used_by[h[1]]), h[1]))
        out = []
        for d, n in hits[:8]:
            out.append(f"{d[1]} {d[0]}: {n}:{d[2]}-{d[3]}" + (f" (based on {', '.join(d[4])})" if d[4] else ""))
        if len(hits) > 8:
            out.append(f"and {len(hits) - 8} more; ask for a longer name")
        exact = {d[0] for d, _ in hits if d[0].casefold() == low} or {asked}
        made = {n for d, n in hits if d[0] in exact}
        named = sorted((n for n, v in self.files.items() if exact & set(v["used"]) and n not in made), key=lambda n: (-sum(self.files[n]["used"].get(e, 0) for e in exact), n))
        if named:
            out.append(f"named in {len(named)} other file(s): " + "; ".join(named[:limit]) + more(named, limit))
        held = [h for n in sorted(made) for h in self.assets(n)]
        if held:
            out.append("in assets: " + "; ".join(held[:limit]) + more(held, limit))
        return "\n".join(out) or f"the map does not know {asked}; use a text search (strings, configuration and data are outside the map)"

    def view(self):
        types, files, edges, first = [], [], [], {}
        for name in sorted(self.files):
            ids = []
            for d in self.main[name]:
                ident = f"{name}#{d[0]}:{d[2]}"
                ids.append(ident)
                types.append({"id": ident, "name": d[0], "ns": "", "kind": d[1], "role": role(d[1], name), "system": self.system[name], "file": name, "line": d[2], "bases": d[4]})
            first[name] = {d[0]: i for d, i in zip(self.main[name], ids)}
            files.append({"path": name, "system": self.system[name], "loc": self.files[name]["loc"], "types": ids, "assets": self.assets(name)})
        start = {f["path"]: f["types"][0] for f in files}
        for (user, maker), words in sorted(self.why.items()):
            for word, count in sorted(words.items()):
                if word in first[maker]:
                    edges.append({"from": start[user], "to": first[maker][word], "kind": "uses", "weight": count})
        data = {"name": self.root.resolve().name, "systems": self.grouped(types, files), "files": files, "types": types, "edges": edges}
        inline = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
        path = state_dir(self.root) / "map" / "index.html"
        write(path, Path(__file__).with_name("code_map.html").read_text(encoding="utf-8").replace("__DATA__", inline))
        return path

    def grouped(self, types, files):
        out = {}
        for f in files:
            s = out.setdefault(f["system"], {"name": f["system"], "files": 0, "loc": 0, "types": 0, "assets": set(), "depends": Counter(), "usedBy": Counter(), "top": []})
            s["files"] += 1
            s["loc"] += f["loc"]
            s["types"] += len(f["types"])
            s["assets"].update(f["assets"])
            s["top"].append((-len(self.used_by[f["path"]]), f["types"][0]))
        for (user, maker), words in self.why.items():
            a, b = self.system[user], self.system[maker]
            if a != b:
                out[a]["depends"][b] += sum(words.values())
                out[b]["usedBy"][a] += sum(words.values())
        return [{**s, "assets": len(s["assets"]), "depends": s["depends"].most_common(), "usedBy": s["usedBy"].most_common(), "top": [i for _, i in sorted(s["top"])[:6]]}
                for _, s in sorted(out.items())]


def more(found, limit):
    return f"; and {len(found) - limit} more" if len(found) > limit else ""


def has_code(root):
    return any(os.path.splitext(n)[1].lower() in LANGUAGE for n in listed(Path(root)))


def main(argv=None, root=ROOT):
    top = argparse.ArgumentParser(prog="brain.py map", description="Where code is and what uses it. Renews itself: only changed files are read again")
    top.add_argument("asked", nargs="*", help="names, files or folders; nothing gives the overview")
    top.add_argument("--view", action="store_true", help="make the page for people")
    a = top.parse_args(argv)
    code = Map(root)
    if not code.files:
        print("This project has no code that the map knows.")
    elif a.view:
        print(f"Open in a browser: {code.view()}")
    else:
        print("\n\n".join(code.about(x) for x in a.asked) if a.asked else code.overview())
    return 0


if __name__ == "__main__":
    sys.exit(main())
