import json
import os
import re
import sys
import tempfile
from pathlib import Path

from code_map import SKIP
from common import config, git, guards, main_root

SETTINGS = "Brain/project.json"
SHARE = 0.5
FEW = 10
LOOSE = 20
DEPTH = 5
MANY = 400
FILES = 30_000
UNSET, UNKNOWN = "\1", "\2"
FOLD = os.name == "nt" or sys.platform == "darwin"
SHELLS = ("Bash", "PowerShell")
WRAPPERS = {"sudo", "env", "nohup", "time", "command", "exec", "builtin", "nice", "npx", "bunx", "timeout", "doas", "stdbuf", "then", "do", "else", "if", "while", "until", "!", "&", ".", "call", "start",
            "export", "local", "declare", "readonly", "typeset"}
VALUES_OF = {"sudo": {"-u", "-g", "-h", "-p", "-C"}, "nice": {"-n"}, "env": {"-u", "-C"}, "timeout": {"-k", "-s"}, "npx": {"-p", "--package"}}
INNER = {"bash", "sh", "zsh", "dash", "powershell", "pwsh", "cmd", "wsl", "eval", "invoke-expression", "iex"}
CODERS = {"python", "python3", "py", "node", "ruby", "perl", "deno", "bun", "php"}
MANAGERS = {"npm", "pnpm", "yarn", "bun"}
DELETERS = {"rm", "rmdir", "rd", "del", "erase", "ri", "remove-item", "rimraf", "shred", "unlink"}
LISTERS = {"ls", "dir", "gci", "get-childitem", "tree"}
PLACED = {"realpath", "readlink", "resolve-path", "rvpa", "get-item", "gi", "convert-path", "cygpath"}
PASSING = {"sort", "tac", "sort-object", "tee", "cat", "uniq", "tr"}
WIPES = re.compile(r"mkfs(?:\..+)?|diskpart|format-volume|clear-disk|initialize-disk|wipefs")
NARROW = {"-name", "-iname", "-path", "-ipath", "-wholename", "-regex", "-iregex", "-empty", "-mtime", "-mmin", "-newer", "-size", "-user", "-perm", "-atime", "-ctime"}
FILTERS = {"-filter", "-include", "-attributes"}
VALUED = {"-erroraction", "-ea", "-stream", "-credential", "-exclude", *FILTERS}
POSITIVE = {"-eq", "-like", "-match", "-lt", "-gt", "-le", "-ge", "-in", "-contains", "-ceq", "-ieq"}
NARROWS = {"=", "==", "=~", "-s", "-L", "-h", "-nt", "-ot", "-lt", "-gt", "-le", "-ge", "-eq"}
NEGATIVE = {"-ne", "-notmatch", "-notlike", "-notin", "-notcontains", "-not", "-cne", "-ine"}
CONTROL = {"foreach", "if", "elseif", "while", "until", "switch", "for", "function", "param", "catch", "where-object", "foreach-object"}
SEPARATORS = {";", "&&", "||", "|", "&", "(", ")", "{", "}", "\n"}
HERE = re.compile(r"<<-?[ \t]*(['\"]?)(\w+)\1([^\n]*)\n(.*?)(?:\n[ \t]*\2[ \t]*(?=\n|\)|$)|\Z)", re.S)
CODE = re.compile(r"\b(?:rmtree|rmSync|rmdirSync|rm_rf|rm_r|removeSync|emptyDirSync|remove_tree|remove_dir_all|rimraf|Directory\]?(?:::|\.)Delete)\s*\(", re.I)
STARTS = re.compile(r"\b(?:os\.system|os\.popen|execSync|spawnSync|spawn|exec|subprocess\.\w+|child_process\.\w+|system|check_call|check_output|run|call|Popen)\s*\(")
STRINGS = re.compile(r"\"\"\".*?\"\"\"|\'\'\'.*?\'\'\'|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`", re.S)
CWD_CALL = r"os\.getcwd\(\)|os\.curdir|(?:pathlib\.)?Path\.cwd\(\)|process\.cwd\(\)|Dir\.pwd|(?:pathlib\.)?Path\(\)|\b__dirname\b"
PIECE = re.compile(rf"({CWD_CALL})|([rRuUbBfF]{{0,2}})({STRINGS.pattern})|(\w+)|([()+/,.\s])|(.)", re.S)
JOINS = {"Path", "PurePath", "pathlib", "str", "os", "path", "join", "resolve", "absolute", "abspath", "realpath", "fspath"}
LOOPS = re.compile(r"\bfor\s*\(?\s*(?:const\s+|let\s+|var\s+)?(\w+)\s+(?:in|of)\s+")
LOOKS = re.compile(r"(?:os\.listdir|os\.scandir|(?:fs\.)?readdirSync)\s*\(")
VARIABLE = re.compile(r"\$\{env:(\w+)\}|\$env:(\w+)|\$\{(\w+)[^}]*\}|\$(\w+)|%(\w+)%", re.I)
OWN_PATH = re.compile(r"\.(?:Path|FullName|ProviderPath)\b", re.I)
EACH = re.compile(r"\$\(?\$?(?:_|PSItem)\b\)?", re.I)
ONLY_EACH = re.compile(r"\$(?:_|PSItem)(?:\.\w+)?|\$\(\$(?:_|PSItem)(?:\.\w+)?\)", re.I)
TURNED = re.compile(r"deletion\W{1,12}(?:true\W[^\n]{0,40}?)?false|(?:\bpop\(|\bdel\b[^\n]{0,40})\W*deletion", re.I)
STORES = re.compile(r"(?:>|\btee\b(?:\s+-a)?|\b(?:Set-Content|Out-File|cp|mv|Copy-Item|Move-Item|sponge)\b[^\n;|]*?)\s*['\"]?[\w./\\$:{}~-]*project\.json", re.I)
WHO = ("Only a person deletes a whole project, its history or most of its files, by hand and outside the agents, also when the chat asks for it. "
       "Ask what the goal is, and offer what reaches it and can be undone: delete the named parts that are really unused, start again on a new branch, or put the project in an archive. "
       "Tell the owner what this command would have deleted. An owner who really wants it does it in the file manager, or switches `Protect the project from deletion` off in the Brain Hub")


def on(root):
    return guards(root).get("deletion", True) is not False


class Said(str):
    pass


def grab(text, at):
    depth, quote, end = 0, "", at
    while end < len(text):
        sign = text[end]
        if quote:
            quote = "" if sign == quote else quote
        elif sign in "'\"":
            quote = sign
        else:
            depth += (sign == "(") - (sign == ")")
            if not depth:
                return end + 1
        end += 1
    return len(text)


def opened(tokens):
    line = []
    for token in reversed(tokens):
        if token in SEPARATORS and not isinstance(token, Said):
            break
        line.append(token)
    return bool(line) and line[-1].casefold() not in CONTROL


def lexed(text, powershell):
    tokens, word, quote, raw, at, size = [], None, "", False, 0, len(text)

    def close():
        nonlocal word, raw
        if word is not None:
            tokens.append(Said(word) if raw else word)
        word, raw = None, False

    while at < size:
        sign, rest = text[at], text[at + 1:at + 2]
        if quote != "'" and (sign == "$" and rest == "(" or sign == "@" and rest == "(" and powershell and not quote):
            end = grab(text, at + 1)
            word, at = (word or "") + text[at:end], end
            continue
        if quote != "'" and sign == "`" and not powershell:
            end = text.find("`", at + 1)
            end = size if end < 0 else end
            word, at = f"{word or ''}$({text[at + 1:end]})", end + 1
            continue
        if quote:
            if sign == quote:
                quote = ""
            elif quote == '"' and (sign == "\\" and not powershell and rest and rest in '"\\$`' or sign == "`" and powershell and rest):
                word += rest
                at += 1
            else:
                word += "\0" if sign == "$" and quote == "'" else sign
        elif sign in "'\"":
            quote, word, raw = sign, word or "", True
        elif sign == "`" and powershell and rest or sign == "\\" and not powershell and rest and (rest in " \t\n'\"\\$;&|()*" or rest.isalpha() and word is None):
            at += 1
            if rest != "\n":
                word = (word or "") + rest
        elif sign == "#" and word is None:
            while at + 1 < size and text[at + 1] != "\n":
                at += 1
        elif sign in " \t\r":
            close()
        elif text[at:at + 2] in ("&&", "||"):
            close()
            tokens.append(text[at:at + 2])
            at += 1
        elif sign == "!" and rest == "(" and not powershell and opened(tokens):
            word, at = (word or "") + "*", grab(text, at + 1)
            continue
        elif sign == "(" and not powershell and word is not None and re.fullmatch(r"\w+=", word):
            word, at = word + text[at:grab(text, at)], grab(text, at)
            continue
        elif sign == "(" and powershell and (word is None and opened(tokens) or word is not None and word.endswith("=")):
            end = grab(text, at)
            word, at = f"{word or ''}${text[at:end]}", end
            continue
        elif sign in ";|&()\n" or sign in "{}" and (word is None and (not rest or rest.isspace() or sign == "}" or powershell)):
            close()
            tokens.append(sign)
        else:
            word = (word or "") + sign
        at += 1
    close()
    return tokens


def commands(tokens):
    line, before = [], ""
    for token in [*tokens, "\n"]:
        if token in SEPARATORS and not isinstance(token, Said):
            if line:
                yield before, line
            if line or token not in ("\n", "(", "{"):
                before = token if line or token != ")" else before
            line = []
        else:
            line.append(token)


def braces(word):
    words = [word]
    while len(words) < MANY:
        spot = next((n for n, w in enumerate(words) if re.search(r"(?<!\$)\{[^{}]*,[^{}]*\}", w)), None)
        if spot is None:
            break
        found = re.search(r"(?<!\$)\{([^{}]*,[^{}]*)\}", words[spot])
        words[spot:spot + 1] = [words[spot][:found.start()] + part + words[spot][found.end():] for part in found[1].split(",")]
    return words[:MANY]


def program(word):
    return re.sub(r"\.(?:exe|cmd|bat|ps1)$", "", word.replace("\\", "/").rsplit("/", 1)[-1].casefold())


def absolute(path):
    return bool(re.match(r"[A-Za-z]:|/", path))


class Reader:
    def __init__(self, cwd, powershell=False):
        self.cwd, self.powershell, self.found, self.wiped, self.git_cleans, self.synced = cwd, powershell, [], [], [], []
        self.names = {name: [UNKNOWN] for name in ("_", "psitem", "args", "input", *map(str, range(10)))}
        self.before, self.depth, self.done, self.turning, self.empty = cwd, 0, {}, set(), False

    def inner(self, text, array):
        key = (self.cwd, text)
        if key not in self.done:
            self.done[key] = None
            here, before = self.cwd, self.before
            self.done[key] = self.read(text)
            self.cwd, self.before = here, before
        given = self.done[key]
        if given is None and (array or self.powershell and re.match(r"\s*['\"$]", text)):
            given = [v for w in lexed(text, self.powershell) if isinstance(w, Said) or w not in SEPARATORS for v in self.listed_values(w)]
        return (given or [UNKNOWN])[:MANY]

    def listed_values(self, word):
        parts = [word] if "(" in word else [p for p in word.split(",") if p.strip()]
        return [v for part in parts for v in self.values(part.strip())]

    def values(self, word):
        words = [word]
        for _ in range(8):
            grown, more = [], False
            for text in words:
                at = min((i for i in (text.find("$("), text.find("@(") if self.powershell else -1) if i >= 0), default=-1)
                if at >= 0:
                    end = grab(text, at + 1)
                    given, tail = self.inner(text[at + 2:end - 1], text[at] == "@"), text[end:]
                    head = text[:at]
                else:
                    hit = VARIABLE.search(text)
                    if not hit:
                        grown.append(text)
                        continue
                    given, head, tail = self.named(next(filter(None, hit.groups()))), text[:hit.start()], text[hit.end():]
                more, tail = True, OWN_PATH.sub("", tail, count=1) if self.powershell and OWN_PATH.match(tail) else tail
                grown += [head + value + tail for value in given]
                if len(grown) > MANY:
                    break
            words = grown[:MANY]
            if not more:
                break
        return [w.replace("\0", "$") for text in words for w in braces(text)][:MANY]

    def named(self, name):
        low = name.casefold()
        if low in self.names:
            return self.names[low]
        if low in ("pwd", "cd") or low == "claude_project_dir" and not os.environ.get(name):
            return [self.cwd]
        return [os.environ.get(name) or os.environ.get(name.upper()) or (os.path.expanduser("~") if low in ("home", "userprofile") else UNSET)]

    def full(self, word):
        if UNKNOWN in word:
            return UNKNOWN
        path, unset = word.strip().replace(UNSET, "").replace("\\", "/"), UNSET in word
        if path.startswith("//?/"):
            path = path[4:]
        if re.match(r"~(?:/|$)", path):
            path = os.path.expanduser("~").replace("\\", "/") + path[1:]
        if os.name == "nt" and not unset and re.match(r"/[A-Za-z](?:/|$)", path):
            path = f"{path[1]}:/{path[3:]}"
        elif os.name == "nt" and re.match(r"/tmp(?:/|$)", path):
            path = tempfile.gettempdir().replace("\\", "/") + path[4:]
        elif os.name == "nt" and path.startswith("/"):
            path = self.cwd[:2] + path if self.powershell and UNKNOWN not in self.cwd else f"/{path.strip('/')}"
        if os.name == "nt" and re.fullmatch(r"[A-Za-z]:", path):
            path += "/"
        if not absolute(path):
            if UNKNOWN in self.cwd:
                return UNKNOWN
            path = f"{self.cwd}/{path}"
        ends = "/" if path.endswith("/") else ""
        return os.path.normpath(path).replace("\\", "/").rstrip("/") + ends or "/"

    def add(self, value, deep=True):
        if value.strip(f"{UNSET} \t\n") and UNKNOWN not in value:
            path = self.full(value)
            self.empty = self.empty or UNSET in value
            if path != UNKNOWN and len(self.found) < 20 * MANY:
                self.found.append((path, deep))

    def target(self, word, deep=True):
        for value in self.values(word):
            self.add(value, deep)

    def move(self, words):
        place = next((w for w in words if not w.startswith("-") and w.casefold() != "/d"), "-" if "-" in words else "~")
        old = self.cwd
        if place == "-":
            self.cwd = self.before
        else:
            given = (self.values(place) or [UNKNOWN])[0]
            path = self.full(given) if given.strip(f"{UNSET} ") else UNKNOWN
            self.cwd = path if path == UNKNOWN else path.rstrip("/") or "/"
            self.cwd += "/" if self.cwd.endswith(":") else ""
        self.before = old

    def read(self, text):
        if self.depth >= DEPTH or not isinstance(text, str):
            return None
        self.depth += 1
        try:
            return self.lines(text.replace("\r\n", "\n"))
        finally:
            self.depth -= 1

    def lines(self, text):
        for hit in list(HERE.finditer(text)):
            head = program((re.split(r"[\n;|&]", text[:hit.start()])[-1].split() or [""])[0])
            fed = [program(w) for w in re.findall(r"\|\s*(?:sudo\s+)?([\w./-]+)", hit[3])]
            if CODERS & {head, *fed}:
                self.code(hit[4])
            elif INNER & {head, *fed}:
                self.read(hit[4])
        text = HERE.sub(lambda m: f"{m[3]}\n", text)
        if self.powershell:
            for hit in re.finditer(r"@(['\"])\n(.*?)\n\1@\s*\|\s*([\w.]+)", text, re.S):
                if program(hit[3]) in CODERS:
                    self.code(hit[2])
            text = re.sub(r"@(['\"])\n.*?\n\1@", "''", text, flags=re.S)
            self.code(text, only="Directory")
            for hit in re.finditer(r"\(\s*(?:Get-Item|gi)\s+([^()]+)\)\.Delete\(", text, re.I):
                self.target(hit[1].strip().strip("'\""))
        listed = None
        for before, words in commands(lexed(text, self.powershell)):
            piped = before == "|" or before == "{" and listed is not None
            listed = self.one(words, listed if before in ("|", "{") else None, piped)
        return listed

    def assigned(self, words):
        found = re.match(r"\$(?:\w+:)?(\w+)(?:\+?=(.*))?$", words[0], re.S)
        if not found or found[2] is None and words[1:2] not in (["="], ["+="]):
            return False
        spaced = found[2] is None
        rest = words[2:] if spaced else [Said(found[2]) if isinstance(words[0], Said) else found[2], *words[1:]]
        rest = rest if rest and rest[0] else rest[1:]
        self.names[found[1].casefold()] = self.right(rest)
        return True

    def right(self, words):
        if not words:
            return [UNKNOWN]
        if isinstance(words[0], Said) or words[0][:1] in "$@%" or "," in words[0]:
            return [v for w in words for v in self.listed_values(w)][:MANY] or [UNKNOWN]
        return (self.one(words, None, False) or [UNKNOWN])[:MANY]

    def one(self, words, listed, piped):
        for word in words:
            if "$(" in word:
                self.values(word)
        if self.powershell and re.match(r"(?:\[[\w.]+\])+\$", words[0]):
            words = [type(words[0])(words[0][words[0].index("$"):]), *words[1:]]
        if self.powershell and words[0].startswith("$"):
            if re.fullmatch(r"\$(?:_|PSItem)\.Delete", words[0], re.I):
                for place in listed or []:
                    self.add(place)
                return None
            if EACH.match(words[0]) and len(words) > 1:
                return listed if excluding(words) else None
            if words[1:2] == ["in"]:
                self.names[words[0][1:].casefold()] = self.right(words[2:])
                return None
            if self.assigned(words):
                return None
        if words[0].casefold() == "for" and words[2:3] == ["in"]:
            self.turning.add(words[1].casefold())
            self.names[words[1].casefold()] = [v for w in words[3:] for v in self.values(w)][:MANY] or [UNKNOWN]
            return None
        while words:
            passed = re.match(r"(?:\d|&)?>{1,2}|<", words[0])
            if passed:
                words = words[1 if words[0] != passed[0] else 2:]
                continue
            name, sign, value = words[0].partition("=")
            if sign and re.fullmatch(r"\w+", name):
                items = [w for w in lexed(value[1:-1], False) if isinstance(w, Said) or w not in SEPARATORS] if value.startswith("(") else [value]
                self.names[name.casefold()] = [v for w in items for v in self.values(w)][:MANY] or [UNSET]
                words = words[1:]
                continue
            was = program(words[0])
            if was not in WRAPPERS or isinstance(words[0], Said) and self.powershell:
                break
            words = words[1:]
            while words and (words[0].startswith("-") or was == "timeout" and re.fullmatch(r"[\d.]+[smhd]?", words[0])):
                words = words[2 if words[0] in VALUES_OF.get(was, ()) else 1:]
        if not words:
            return listed
        name, rest = program(words[0]), words[1:]
        if name in ("[[", "[", "test", "case"):
            tested = {m.casefold() for w in rest for m in re.findall(r"\$\{?(\w+)", w)} & self.turning
            if name == "case" or NARROWS & set(rest) and not ("!" in rest and {"=", "=="} & set(rest)):
                self.names.update({m: [UNKNOWN] for m in tested})
            return None
        if name in MANAGERS and "rimraf" in rest[:3]:
            name, rest = "rimraf", rest[rest.index("rimraf") + 1:]
        if name in ("cd", "pushd", "chdir", "set-location", "sl", "push-location"):
            self.move(rest)
        elif name in INNER:
            self.inside(name, rest, listed if piped else None)
        elif name in CODERS:
            for flag, code in zip(rest, rest[1:]):
                if flag in ("-c", "-e", "--eval", "-r", "-p"):
                    self.code(code)
        elif WIPES.fullmatch(name) or name == "format" and any(re.fullmatch(r"[A-Za-z]:", w) for w in rest):
            self.wiped.append("a whole disk")
        elif name in ("gh", "glab") and rest[:2] == ["repo", "delete"]:
            self.wiped.append("the repository on the server")
        elif name == "git":
            return self.git(rest)
        elif name == "find":
            return self.find(rest)
        elif name in ("xargs", "foreach-object", "foreach", "%", "parallel"):
            return self.each(rest, listed, piped)
        elif name in DELETERS:
            self.delete(name, rest, listed)
        elif name in LISTERS:
            return self.listing(rest)
        elif name in ("pwd", "get-location", "gl"):
            return [self.cwd]
        elif name in PLACED:
            return [self.full(v) for w in rest if not w.startswith("-") for v in self.values(w)] or None
        elif name == "dirname":
            return [self.full(v).rstrip("/").rsplit("/", 1)[0] or "/" for w in rest[:1] for v in self.values(w)]
        elif name in ("join-path", "split-path"):
            return self.joined(name, rest)
        elif name in ("echo", "printf", "write-output"):
            return [v for w in rest if not w.startswith("-") for v in self.values(w)] or None
        elif name == "read" and listed:
            for word in rest:
                if not word.startswith("-"):
                    self.turning.add(word.casefold())
                    self.names[word.casefold()] = listed
        elif name in ("rsync", "robocopy"):
            self.sync(name, rest)
        elif listed and piped and (name in PASSING or name in ("grep", "egrep", "rg", "findstr", "select-string") and any(re.fullmatch(r"-[a-zA-Z]*v[a-zA-Z]*|--invert-match|/v|-notmatch", w) for w in rest)
                                   or name in ("where-object", "?", "where") and (not rest or excluding(rest))
                                   or name in ("select-object", "select") and not {"-first", "-last", "-skip", "-index"} & {w.casefold() for w in rest}):
            return listed
        elif self.powershell and (isinstance(words[0], Said) or words[0][:1] in "$@"):
            return [v for w in words for v in self.listed_values(w) if UNKNOWN not in v] or None
        return None

    def joined(self, name, rest):
        parts = [w for w in rest if not w.startswith("-")]
        if not parts:
            return None
        first = [self.full(v) for v in self.values(parts[0])]
        if name == "split-path":
            return [f.rstrip("/").rsplit("/", 1)[0] or "/" for f in first]
        return [self.full(f"{f}/{v}") if f != UNKNOWN else UNKNOWN for f in first for v in (self.values(parts[1]) if parts[1:] else [""])]

    def sync(self, name, rest):
        places = [w for w in rest if not w.startswith("-") and not re.fullmatch(r"/[A-Za-z]+(?::.*)?", w)]
        wipes = any(w.startswith("--delete") for w in rest) and not any(w == "--dry-run" or re.fullmatch(r"-[a-zA-Z]*n[a-zA-Z]*", w) for w in rest) if name == "rsync" else any(w.casefold() in ("/mir", "/purge") for w in rest) and "/l" not in [w.casefold() for w in rest]
        if wipes and len(places) > 1:
            for value in self.values(places[1] if name == "robocopy" else places[-1]):
                path = UNKNOWN if re.match(r"[\w.@-]{2,}:", value) else self.full(value)
                if path != UNKNOWN:
                    self.synced.append(path)

    def each(self, rest, listed, piped):
        inner = next((n for n, w in enumerate(rest) if program(w) in DELETERS), None)
        if inner is None:
            return listed
        words = rest[inner + 1:]
        holder = next((w[2:] or rest[n + 1] for n, w in enumerate(rest[:inner]) if w.startswith("-I") and (w[2:] or rest[n + 1:])), "")
        placed = [w for w in words if holder and holder in w or EACH.search(w)]
        if "git" in rest[:inner] and {"--cached", "-n", "--dry-run"} & set(words):
            return listed
        if listed and all(w.strip("./") == holder or ONLY_EACH.fullmatch(w) for w in placed):
            for place in listed:
                self.add(place)
        elif not listed and not piped:
            self.one(rest[inner:], None, False)
        return listed

    def inside(self, name, rest, fed):
        if name in ("eval", "invoke-expression", "iex"):
            return self.read(" ".join(v for w in rest for v in self.values(w)[:1]))
        kind = self.powershell
        for at, flag in enumerate(rest):
            sign = flag.casefold()
            if sign in ("-c", "/c", "//c", "/k", "//k", "-command", "-lc", "-ic") or name != "cmd" and re.fullmatch(r"-[a-z]*c", sign):
                self.powershell = name in ("powershell", "pwsh")
                inner = rest[at + 1:]
                self.read(inner[0] if len(inner) == 1 else " ".join(f'"{w}"' if " " in w else w for w in inner) if name in ("cmd", "powershell", "pwsh") else (inner or [""])[0])
                self.powershell = kind
                return None
        if fed and not [w for w in rest if not w.startswith("-")]:
            self.powershell = name in ("powershell", "pwsh")
            self.read(" ".join(fed))
            self.powershell = kind
        return self.read(" ".join(rest)) if name == "wsl" else None

    def place(self, text, names):
        text, depth = text.strip(), 0
        for at, sign in enumerate(STRINGS.sub(lambda m: "_" * len(m[0]), text)):
            depth += (sign in "([{") - (sign in ")]}")
            if depth < 0 or sign == "," and not depth:
                text = text[:at].strip()
                break
        if text in names:
            return names[text]
        parts = []
        for cwd, prefix, string, word, sign, other in PIECE.findall(text):
            if other or word and word not in JOINS and len(names.get(word, ())) != 1 or string and "f" in prefix.lower() and "{" in string:
                return None
            if cwd or string or word in names:
                part = self.cwd if cwd else string.strip("'\"`") if string else names[word][0]
                parts = [part] if absolute(part) and not (parts and part.startswith("/") and "+" in text) else [*parts, part]
        return ["/".join(parts)] if parts else None

    def code(self, text, only=""):
        plain = STRINGS.sub(lambda m: "_" * len(m[0]), text)
        if only:
            for hit in CODE.finditer(plain):
                if only.casefold() in hit[0].casefold():
                    given = text[hit.end():grab(text, hit.end() - 1) - 1].split(",")[0].strip()
                    given = f"${given}" if given.startswith("(") else given
                    self.target(given.strip("'\""))
            return
        names = {}
        for hit in re.finditer(r"(?:^|[;\n])[ \t]*(?:const\s+|let\s+|var\s+)?(\w+)\s*=(?!=)([^;\n]*)", plain):
            given = self.place(text[hit.start(2):hit.end(2)], names)
            if given:
                names[hit[1]] = given
        for hit in LOOPS.finditer(plain):
            looks, group = LOOKS.match(plain, hit.end()), plain[hit.end():hit.end() + 1]
            if looks:
                if not re.search(r"\bif\b(?!\s+(?:not\b|\w+\s*(?:!=|not in\b)))", plain[hit.end():]):
                    names[hit[1]] = self.place(text[looks.end():grab(text, looks.end() - 1) - 1], names) or [self.cwd]
            elif group in ("(", "["):
                end = re.search(r"[)\]]", plain[hit.end():])
                inside = text[hit.end():hit.end() + end.end() if end else None]
                names[hit[1]] = [m[0].strip("'\"") for m in STRINGS.finditer(inside)][:MANY] or [UNKNOWN]
            else:
                walk = re.match(r"([^\n:]*?)\.(?:iterdir\(\)|glob\()", plain[hit.end():])
                if walk:
                    names[hit[1]] = self.place(text[hit.end():hit.end() + walk.end(1)], names) or [UNKNOWN]
        for hit in CODE.finditer(plain):
            for value in self.place(text[hit.end():grab(text, hit.end() - 1) - 1], names) or []:
                self.add(value)
        for hit in STARTS.finditer(plain):
            given = text[hit.end():grab(text, hit.end() - 1) - 1].strip()
            strings = [m[0].strip("'\"") for m in STRINGS.finditer(given)]
            if given.startswith("[") and strings:
                self.one([Said(w) for w in strings], None, False)
            elif strings and STRINGS.match(given):
                self.read(strings[0])

    def listing(self, rest):
        places, skip, wanted = [], False, True
        for at, word in enumerate(rest):
            low = word.casefold()
            if skip:
                skip = False
            elif low in ("-depth", "-name", "-exclude", *FILTERS):
                skip = True
                wanted = wanted and (low not in FILTERS or rest[at + 1:at + 2] == ["*"])
            elif not word.startswith("-") and not re.fullmatch(r"/[a-z]", low):
                places.append(word)
        return [self.full(v) for w in places or ["."] for v in self.listed_values(w)] if wanted else None

    def find(self, rest):
        places = []
        for word in rest:
            if word.startswith(("-", "(", "!")):
                break
            places.append(word)
        for at, word in enumerate(rest):
            links = word in ("-type", "-xtype") and rest[at + 1:at + 2] == ["l"]
            if (word in NARROW or links) and rest[at - 1] not in ("!", "-not") and rest[at + 1:at + 2] != ["*"]:
                return None
        whole = [self.full(v) for w in places or ["."] for v in self.values(w) if v.strip(f"{UNSET} ")]
        exact = rest[rest.index("-exec") + 1:] if "-exec" in rest else rest[rest.index("-execdir") + 1:] if "-execdir" in rest else []
        if "-delete" in rest or exact and any(program(w) in DELETERS for w in exact[:4]):
            for place in whole:
                self.add(place)
        return whole

    def git(self, rest):
        place = self.cwd
        while rest and rest[0].startswith("-"):
            if rest[0] in ("-C", "-c", "--git-dir", "--work-tree") and len(rest) > 1:
                if rest[0] == "-C":
                    place = self.full((self.values(rest[1]) or [UNKNOWN])[0]).rstrip("/")
                rest = rest[2:]
            else:
                rest = rest[1:]
        if not rest:
            return None
        verb, words = rest[0], rest[1:]
        paths, flags = [w for w in words if not w.startswith("-")], [w for w in words if w.startswith("-")]
        here, self.cwd = self.cwd, place
        listed = None
        if verb == "rm" and "--cached" not in flags and "-n" not in flags and "--dry-run" not in flags:
            for word in paths:
                self.target(word.replace(":/", "./", 1) if word.startswith(":/") else word)
        elif verb == "clean" and not any(re.fullmatch(r"-[a-zA-Z]*[ni][a-zA-Z]*|--dry-run|--interactive", f) for f in flags) and any(re.fullmatch(r"-[a-zA-Z]*f[a-zA-Z]*|--force", f) for f in flags):
            ignored = any(re.fullmatch(r"-[a-zA-Z]*[xX][a-zA-Z]*", f) for f in flags)
            self.git_cleans += [(f, ignored) for w in paths or ["."] for f in map(self.full, self.values(w)) if f != UNKNOWN]
        elif verb == "ls-files" and not paths and not any(re.fullmatch(r"-[a-z]*[odim][a-z]*|--(?:others|deleted|ignored|modified)", f) for f in flags):
            listed = [place]
        elif verb == "rev-parse" and "--show-toplevel" in flags:
            listed = [home_of(place) or place]
        self.cwd = here
        return listed

    def delete(self, name, rest, listed):
        lowered = [w.casefold() for w in rest]
        if "-whatif" in lowered or "-wi" in lowered:
            return
        if name == "rm" and not self.powershell and any(re.fullmatch(r"-[a-zA-Z]*i[a-zA-Z]*", w) for w in rest) and not any(re.fullmatch(r"-[a-zA-Z]*f[a-zA-Z]*|--force", w) for w in rest):
            return
        shelled = self.powershell or name in ("remove-item", "ri")
        narrowed = any(w in FILTERS and lowered[n + 1:n + 2] != ["*"] for n, w in enumerate(lowered))
        deep = name == "rimraf" or any(re.fullmatch(r"-[a-z]*r[a-z]*|--recursive|-recurse|//?s", w, re.I) for w in rest)
        skip, ended = False, False
        for word in rest:
            low = word.casefold()
            if skip:
                skip = False
            elif word == "--" and not ended:
                ended = True
            elif word.startswith("-") and not ended:
                skip = shelled and low in VALUED
            elif re.fullmatch(r"//?[a-z]", low) and name in ("rd", "rmdir", "del", "erase"):
                continue
            elif EACH.search(word):
                listed = listed if ONLY_EACH.fullmatch(word) else None
            elif not re.match(r"\d?>", word) and not narrowed:
                for part in word.split(",") if shelled and "(" not in word else [word]:
                    self.target(part.strip(), deep)
        for place in (listed or []) if not narrowed else []:
            self.add(place)


def excluding(words):
    low = {w.casefold() for w in words}
    return bool(NEGATIVE & low) and not POSITIVE & low


def is_link(path):
    folder, _, name = path.rpartition("/")
    return bool(name) and os.path.lexists(path) and same(real(path)) != same(f"{real(folder or '/').rstrip('/')}/{name}")


def linked(root, base):
    try:
        text = (base / ".git").read_text(encoding="utf-8", errors="replace") if (base / ".git").is_file() else ""
    except OSError:
        return False
    place = text.partition("gitdir:")[2].strip().replace("\\", "/")
    return bool(place) and any(above(f"{real(home)}/.git/worktrees", real(place)) for home in bases(root))


def home_of(path):
    for folder in [Path(path), *Path(path).parents]:
        if (folder / ".git").exists():
            return folder.as_posix()
    return ""


def same(text):
    return text.casefold() if FOLD else text


def real(path):
    return os.path.realpath(path).replace("\\", "/")


def settled(target, mine):
    if not absolute(target) or any(above(place, target) for place in mine):
        return target
    folder, _, _ = re.split(r"[*?\[]", target)[0].rstrip("/" if not re.search(r"[*?\[]", target) else "").rpartition("/")
    return real(folder).rstrip("/") + target[len(folder):] if folder and not re.fullmatch(r"[A-Za-z]:", folder) and os.path.isdir(folder) else target


def split(target):
    star = re.search(r"[*?\[]", target)
    if not star:
        return target.rstrip("/") or "/", False
    folder, _, start = target[:star.start()].rpartition("/")
    last = re.sub(r"\[(?:[!^][^\]]*|[^\]]*[aA]-[zZ][^\]]*)\]", "?", target[star.start():])
    whole = not start.strip(".") and re.fullmatch(r"[*.?/]+", last)
    return (folder or "/", True) if whole else (target, None)


def above(folder, place):
    folder, place = same(folder).rstrip("/"), same(place).rstrip("/")
    return place == folder or place.startswith(folder + "/")


def temporary(path):
    return any(above(real(place), path) and same(real(place)).rstrip("/") != same(path).rstrip("/") for place in {tempfile.gettempdir(), "/tmp"} if os.path.isdir(place))


def bases(root):
    main = main_root(root)
    return list(dict.fromkeys(place for path in (root, main) for place in (Path(path).as_posix(), real(path))))


def critical(root, target, deep=True):
    folder, inside = split(target)
    if inside is None or not deep and not inside and is_link(folder):
        return ""
    mine = bases(root)
    tops = dict.fromkeys([*mine, *filter(None, (home_of(place) for place in mine))])
    for path in dict.fromkeys((folder, real(folder)) if deep or inside else (folder,)):
        if re.fullmatch(r"/|[A-Za-z]:/?", path):
            return "a whole drive"
        if above(path, real(os.path.expanduser("~"))) or above(path, os.path.expanduser("~").replace("\\", "/")):
            return "the home folder of the user"
        if any(above(path, place) for place in mine):
            return "this whole project"
        for place in tops:
            if above(f"{place}/.git", path) and not above(f"{place}/.git/worktrees", path) and (os.path.isdir(path) or same(path) == same(f"{place}/.git")):
                return "the history of this project"
        if any(same(path) == same(f"{place}/Brain") for place in mine):
            return "the Brain of this project, with its backlog, decisions and lessons"
        if os.path.isdir(path) and not temporary(real(path)) and not any(above(place, path) for place in mine):
            if os.path.isdir(f"{path}/.git"):
                return f"another whole project ({path})"
            if same(path).endswith("/.git"):
                return f"the history of another project ({path})"
            if path.casefold().endswith("/brain") and os.path.isfile(f"{path}/RULES.md"):
                return f"the Brain of another project ({path})"
    return ""


def own(name):
    return not name.startswith(("Brain/", ".claude/", ".agents/", ".codex/"))


def listed_files(root):
    names = git(root, "ls-files", "-z", "-c", "-o", "--exclude-standard").split("\0")
    if names != [""]:
        return [n for n in names if n]
    found = []
    for folder, inner, files in os.walk(root):
        inner[:] = [i for i in inner if i not in SKIP or i == "Brain" and Path(folder) == Path(root)]
        found += [(Path(folder) / f).relative_to(root).as_posix() for f in files]
        if len(found) > FILES:
            break
    return found


def unsaved(root):
    if not git(root, "rev-parse", "--git-dir"):
        return {}
    start = git(root, "rev-parse", "--show-prefix").strip()
    fields = git(root, "status", "--porcelain", "-z", "--no-renames", "--untracked-files=all").split("\0")
    return {f[3 + len(start):]: f[:2] for f in fields if f and f[:2].strip() != "D" and f[3:].startswith(start)}


def pattern_of(target, deep):
    out = "".join("(?:.*/)?" if piece == "**/" else ".*" if piece == "**" else "[^/]*" if piece == "*" else "[^/]" if piece == "?"
                  else f"[{'^' if piece[1] in '!^' else ''}{re.escape(piece[1:-1].lstrip('!^')).replace(chr(92) + '-', '-')}]" if re.fullmatch(r"\[[^\]]+\]", piece) else re.escape(piece)
                  for piece in re.split(r"(\*\*/|\*\*|\*|\?|\[[^\]]+\])", target))
    return (out + "(?:/.*)?" if out else ".*") if deep else out


def hits(root, targets, names):
    plain, globs = {}, set()
    for target, deep in targets:
        for place in {Path(root).as_posix(), real(root)}:
            if above(place, target):
                inside = same(target[len(place):].strip("/"))
                if re.search(r"[*?\[]", inside) or not inside:
                    globs.add(pattern_of(inside, deep))
                else:
                    plain[inside] = plain.get(inside, False) or deep
            elif above(target, place) and deep:
                globs.add(".*")
    try:
        glob = re.compile("|".join(f"(?:{g})" for g in sorted(globs)[:MANY]), re.S) if globs else None
    except re.error:
        glob = None
    found = set()
    for name in names:
        low = same(name)
        parents = [low[:n] for n, sign in enumerate(low) if sign == "/"] if plain else []
        if low in plain or any(plain.get(p) for p in parents) or glob and glob.fullmatch(low):
            found.add(name)
    return found


def owners(root, targets):
    found, mine = {}, bases(root)
    for folder in list(dict.fromkeys(re.split(r"[*?\[]", t)[0].rpartition("/")[0] for t in targets))[:20]:
        if folder and not any(above(place, folder) for place in mine) and not temporary(real(folder)):
            home = home_of(folder)
            if home and not above(home, mine[0]):
                found[home] = True
    return [Path(home) for home in found][:3]


def counted(root, base, targets):
    names = listed_files(base)
    gone, mine = hits(base, targets, names), sum(map(own, names))
    if not gone:
        return None
    count, whose = sum(map(own, gone)), "this project" if base == root else f"the project {base.as_posix()}"
    if count >= FEW and count >= SHARE * mine and not (base != root and linked(root, base)):
        return f"This would delete {count} of the {mine} files of {whose}. {WHO}."
    lost = gone & set(unsaved(base))
    if len(lost) >= LOOSE:
        return (f"This would delete {len(lost)} files with work that Git does not hold, so nobody could bring them back ({', '.join(sorted(lost)[:3])} ...). "
                "Commit them first and delete them after that. When they are made by a tool and come back by themselves, put them in .gitignore.")
    return None


def cleaned(base, cleans):
    for target, ignored in cleans:
        folder, _ = split(target)
        whole = above(folder, base.as_posix()) or above(folder, real(base))
        if ignored and whole:
            return ("This would also delete all ignored files, such as local settings with keys (.env) and the state of the Brain, and Git cannot bring them back. "
                    "Name the folders that may go, for example `git clean -fdx build`.")
        fresh = [n for n, state in unsaved(base).items() if state == "??"] if whole or above(real(base), real(folder)) else []
        lost = fresh if whole else hits(base, [(folder, True)], fresh)
        if len(lost) >= LOOSE:
            return f"This would delete {len(lost)} new files that Git does not hold, so nobody could bring them back. Commit them first, or name the ones that may go."
    return None


def judged(root, reader):
    for what in reader.wiped:
        return f"This would delete {what}. {WHO}."
    mine = bases(root)
    reader.found = list(dict.fromkeys((settled(t, mine), deep) for t, deep in reader.found))
    reader.synced = [settled(t, mine) for t in reader.synced]
    reader.git_cleans = [(real(t) if os.path.isdir(t) else settled(t, mine), ignored) for t, ignored in reader.git_cleans]
    for target, deep in [*reader.found, *((path, True) for path in reader.synced)]:
        what = critical(root, target, deep)
        if what and not ((target, deep) not in reader.found and "another" in what):
            return f"This would delete {what}. {WHO}." + (" A variable in this command is empty or unknown here, and that decides what goes: give it a value in the same command." if reader.empty else "")
    targets = [t for t, _ in reader.found] + [t for t, _ in reader.git_cleans]
    if not targets:
        return None
    main = Path(main_root(root))
    for base in dict.fromkeys([root, *([main] if any(above(main.as_posix(), t) or above(real(main), t) for t in targets) else []), *owners(root, [f"{t}/x" for t in targets])]):
        reason = (counted(root, base, reader.found) if reader.found else None) or (cleaned(base, reader.git_cleans) if reader.git_cleans else None)
        if reason:
            return reason
    return None


OFF = "The protection against deletion is switched by the owner, in the Brain Hub under Settings or by hand in Brain/project.json. Tell the owner where, and go on with it on."


def edits_of(data):
    edits = data.get("edits")
    return [e for e in edits if isinstance(e, dict)] if isinstance(edits, list) else [data]


def ends_off(text):
    for line in text.split("\n"):
        words = re.findall(r"\b(?:true|false|not)\b", line, re.I) if "deletion" in line else []
        if words and words[-1].casefold() != "true":
            return True
    return False


def shell_turns_off(text):
    if "deletion" not in text:
        return False
    if re.search(r"options\.change|/api/setting", text) and re.search(r"\bfalse\b", text, re.I):
        return True

    def kept(hit):
        line = text[text.rfind("\n", 0, hit.start()) + 1:hit.start()] + hit[3]
        if re.search(r"\bgit\s+apply\b|\bpatch\b", line):
            return "\n".join(f"{row} > project.json" for row in hit[4].split("\n") if row.startswith("+"))
        return hit[0] if "project.json" in line or (CODERS | INNER) & {program(w) for w in line.split()} else hit[3]

    text = HERE.sub(kept, text)
    if "project.json" not in text:
        return False
    for script in re.findall(r"\bsed\b[^\n]*?\s-\w*i[^\n]*", text):
        if "deletion" in script and any(re.search(r"\bfalse\b", new, re.I) for _, _, new in re.findall(r"s([/|#,])(.*?)\1(.*?)\1", script)):
            return True
    if STORES.search(text) and ends_off(text):
        return True
    coded = re.search(r"\b(?:python3?|py|node|ruby|perl|deno|bun)\b", text) and re.search(r"write|dump", text, re.I)
    return bool(coded and re.search(r"\bfalse\b", text, re.I) and re.search(r"project\.json", text))


def switched(root, payload):
    tool, data = payload.get("tool_name", ""), payload["tool_input"]
    if tool in SHELLS:
        command = data.get("command") or ""
        return OFF if shell_turns_off(" ".join(map(str, command)) if isinstance(command, list) else str(command)) else None
    if tool.startswith("mcp__"):
        text = json.dumps(data, ensure_ascii=False).replace('\\"', '"')
        return OFF if TURNED.search(text) and any(re.search(r"(?:^|[\\/])project\.json$", v.strip()) for v in aimed("fs", data)) else None
    if tool == "apply_patch":
        patch = data.get("command") or data.get("patch") or data.get("input") or ""
        parts = re.split(r"^\*\*\* (?:Add|Update) File: ", patch if isinstance(patch, str) else "\n".join(map(str, patch)), flags=re.M)[1:]
        added = "\n".join(row for part in parts if "project.json" in part.split("\n")[0] for row in part.split("\n") if row.startswith("+"))
        return OFF if ends_off(added) else None
    path = os.path.normpath(str(data.get("file_path") or "").replace("\\", "/")).replace("\\", "/")
    if not path.casefold().endswith(SETTINGS.casefold()):
        return None
    after = data.get("content")
    if not isinstance(after, str):
        try:
            after = Path(path if absolute(path) else Path(root) / path).read_text(encoding="utf-8-sig")
        except OSError:
            after = ""
        for edit in edits_of(data):
            old, new = str(edit.get("old_string") or ""), str(edit.get("new_string") or "")
            after = after.replace(old, new, -1 if edit.get("replace_all") else 1) if old and old in after else f"{after}\n{new}"
    try:
        found = json.loads(after)
        found = found.get("guards") if isinstance(found, dict) else None
        off = not isinstance(found, dict) and found is not None or isinstance(found, dict) and found.get("deletion", True) is False
    except ValueError:
        off = re.search(r'"deletion"\s*:\s*false', after)
    return OFF if off else None


def aimed(tool, data):
    found = []
    for key, value in data.items():
        if isinstance(value, dict):
            found += aimed(tool, value)
        elif re.search(r"path|file|dir|folder|target|uri|source", str(key), re.I) and not re.search(r"root|project|cwd|workspace|repo|base", str(key), re.I):
            found += [v for v in (value if isinstance(value, list) else [value]) if isinstance(v, str) and 0 < len(v) < 500 and "\n" not in v]
    return [v for v in found if v.strip("/") or re.search(r"dir|folder|fs|filesystem", tool, re.I)]


def refusal(root, payload):
    root = Path(root)
    if not on(root):
        return None
    payload = {**payload, "tool_input": payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}}
    tool, data = payload.get("tool_name", ""), payload["tool_input"]
    cwd = str(payload.get("cwd") or root).replace("\\", "/").rstrip("/") or "/"
    if tool in SHELLS:
        command = data.get("command") or ""
        reader = Reader(cwd, tool == "PowerShell")
        if isinstance(command, list) and command:
            reader.one([Said(str(w).replace("$", "\0")) for w in command], None, False)
        else:
            reader.read(command)
        return switched(root, payload) or judged(root, reader)
    reader = Reader(root.as_posix())
    if tool == "apply_patch":
        patch = data.get("command") or data.get("patch") or data.get("input") or ""
        for path in re.findall(r"^\*\*\* Delete File: (.+)$", patch if isinstance(patch, str) else "\n".join(map(str, patch)), re.M):
            reader.found.append((reader.full(path), False))
        return switched(root, payload) or judged(root, reader)
    if tool.startswith("mcp__") and re.search(r"delete|remove|rmdir|unlink|trash", f"{tool.split('__')[-1]} {data.get('action', '')}", re.I):
        reader.found = [(reader.full(text), True) for text in aimed(tool, data)]
        return judged(root, reader)
    return switched(root, payload)


def arguments(root, words):
    if not on(root):
        return None
    reader = Reader(Path(root).as_posix())
    reader.one([Said(w.replace("$", "\0")) for w in words], None, False)
    return judged(Path(root), reader)


def staged(root):
    if not on(root) or not git(root, "rev-parse", "-q", "--verify", "HEAD"):
        return []
    before = [n for n in git(root, "ls-tree", "-r", "--name-only", "-z", "HEAD").split("\0") if n and own(n)]
    gone = [n for n in git(root, "diff", "--cached", "--name-only", "--diff-filter=D", "-M", "-z", "HEAD").split("\0") if n and own(n)]
    if len(gone) >= FEW and len(gone) >= SHARE * len(before):
        return [f"this commit deletes {len(gone)} of the {len(before)} files of this project. {WHO}"]
    return []
