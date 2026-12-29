import json
import re
from collections import Counter
from pathlib import Path
from urllib.parse import unquote

from backlog import not_ours, tidy
from common import content, is_pointer
from project_guard import staged_pairs

C_LIKE = {".cs", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".java", ".kt", ".swift", ".go", ".rs", ".c", ".h", ".cpp", ".hpp", ".php", ".dart",
          ".scss", ".shader", ".hlsl", ".cginc", ".compute", ".glsl"}
HASH = {".py", ".rb", ".sh", ".ps1", ".gd"}
SKIP_PARTS = {"Plugins", "vendor", "third_party", "Samples", "node_modules", ".venv", "dist", "build"}
PLACE = ("file_path", "path", "uri", "file", "filename", "script_path")
NEW_TEXT = {"contents", "content", "code", "text", "newtext", "new_text", "new_string", "replacement", "source"}
WRITES = {"create", "write", "delete", "remove", "replace", "insert", "update", "edit", "edits", "modify", "rename", "move", "append"}
READS = {"search", "find", "get", "read", "list", "post", "send", "validate", "check"}
MOVES = ("source", "destination", "old_path", "new_path", "from", "to")
DRIVE = re.compile(r"^/(?=[A-Za-z]:/)")
SCHEME = re.compile(r"^\w+://(?:path/)?")

C_RE = re.compile(
    r'(?P<s>\$*("{3,})(?:.|\n)*?\2|\$@"(?:[^"]|"")*"|@\$"(?:[^"]|"")*"|@"(?:[^"]|"")*"|\$?"(?:\\.|[^"\\\n])*"'
    r"|'(?:\\.|[^'\\\n])+'|`(?:\\.|[^`\\])*`)|(?P<c>//[^\n]*|/\*.*?\*/)",
    re.S,
)
PY_RE = re.compile(
    r'(?P<s>[rRbBuUfF]{0,2}(?:"""(?:\\.|[^\\])*?"""|\'\'\'(?:\\.|[^\\])*?\'\'\'|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'))'
    r"|(?P<c>#[^\n]*)",
    re.S,
)


def comments(text, ext):
    ext = ext.lower()
    if ext in C_LIKE:
        pattern = C_RE
    elif ext in HASH:
        pattern = PY_RE
    else:
        return []
    found = []
    for m in pattern.finditer(text or ""):
        c = m.group("c")
        if c is None or (m.start() == 0 and c.startswith("#!")):
            continue
        found.append(c.rstrip())
    return found


def added(old, new, ext):
    return list((Counter(comments(new, ext)) - Counter(comments(old, ext))).elements())


def checked(path, root):
    p = Path(str(path).replace("\\", "/"))
    return not not_ours(root, tidy(path, root)) and p.suffix.lower() in C_LIKE | HASH and not SKIP_PARTS.intersection(p.parts)


def read(path):
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def opened(value):
    if isinstance(value, str) and value.lstrip()[:1] in ("[", "{"):
        try:
            return json.loads(value)
        except ValueError:
            return value
    return value


def texts_in(value, wanted=False):
    if isinstance(value, dict):
        return [t for key, part in value.items() for t in texts_in(part, key.lower() in NEW_TEXT)]
    if isinstance(value, list):
        return [t for part in value for t in texts_in(part, wanted)]
    if isinstance(value, str) and wanted:
        return [value]
    return texts_in(opened(value)) if isinstance(value, str) and opened(value) is not value else []


def script_path(data, label):
    path = next((data[key] for key in PLACE if isinstance(data.get(key), str) and data[key].strip()), "")
    path = DRIVE.sub("", SCHEME.sub("", unquote(path) if "://" in path else path)).replace("\\", "/")
    name = data.get("name")
    if isinstance(name, str) and name.strip() and Path(path).suffix.lower() not in C_LIKE | HASH:
        path = f"{path.rstrip('/')}/{name}".lstrip("/") if path else name
    if path and "unity" in label and Path(path).suffix.lower() not in C_LIKE | HASH and ("script" in label or "shader" in label):
        path += ".shader" if "shader" in label else ".cs"
    return path if Path(path).suffix.lower() in C_LIKE | HASH else ""


def scripts_in(data, label):
    data = opened(data)
    if isinstance(data, list):
        return [found for part in data for found in scripts_in(part, label)]
    if not isinstance(data, dict):
        return []
    label = " ".join([label, *(data[key].lower() for key in ("tool", "action", "op", "operation", "type") if isinstance(data.get(key), str))])
    verbs = set(re.split(r"[^a-z]+", label.split("__")[-1]))
    if verbs & READS and not verbs & WRITES:
        return []
    ends = [str(data[key]).replace("\\", "/") for key in MOVES if verbs & {"move", "rename"} and isinstance(data.get(key), str)]
    moved = [(place, []) for place in ends if Path(place).suffix.lower() in C_LIKE | HASH]
    if moved:
        return moved
    path = script_path(data, label)
    if not path:
        return [found for part in data.values() for found in scripts_in(part, label)]
    texts = texts_in(data)
    return [(path, texts)] if texts or verbs & WRITES else []


def engine_scripts(payload):
    tool, data = payload.get("tool_name", ""), payload.get("tool_input")
    if not tool.startswith("mcp__") or not isinstance(data, dict) or "repo" in data:
        return []
    return scripts_in(data, re.sub(r"(?<=[a-z])(?=[A-Z])", "_", tool).lower())


def hook_findings(payload, root):
    tool = payload.get("tool_name", "")
    data = payload.get("tool_input") or {}
    if tool.startswith("mcp__"):
        return [c for path, texts in engine_scripts(payload) if checked(path, root) for c in added(read(Path(root, path)), "\n".join(texts), Path(path).suffix)]
    path = str(data.get("file_path", ""))
    if not path or not checked(path, root):
        return []
    ext = Path(path).suffix
    if tool == "Edit":
        return added(data.get("old_string", ""), data.get("new_string", ""), ext)
    if tool == "MultiEdit":
        found = []
        for e in data.get("edits") or []:
            found += added(e.get("old_string", ""), e.get("new_string", ""), ext)
        return found
    if tool == "Write":
        return added(read(path), data.get("content", ""), ext)
    return []


def staged_findings(repo):
    findings = []
    for before, path in staged_pairs(repo):
        if path and checked(path, repo):
            old = content(repo, "HEAD", before) if before else ""
            if not is_pointer(old):
                findings += [(path, c) for c in added(old, content(repo, "", path), Path(path).suffix)]
    return findings


def path_findings(repo, paths):
    findings = []
    for path in paths:
        try:
            rel = Path(path).resolve().relative_to(Path(repo).resolve()).as_posix() if Path(path).is_absolute() else path.replace("\\", "/")
        except ValueError:
            continue
        if checked(rel, repo):
            for c in added(content(repo, "HEAD", rel), read(Path(repo, rel)), Path(rel).suffix):
                findings.append((rel, c))
    return findings
