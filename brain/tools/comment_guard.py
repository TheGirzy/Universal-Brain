import re
from collections import Counter
from pathlib import Path

from common import git

C_LIKE = {".cs", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".java", ".kt", ".swift", ".go", ".rs", ".c", ".h", ".cpp", ".hpp", ".php", ".dart",
          ".scss", ".shader", ".hlsl", ".cginc", ".compute", ".glsl"}
HASH = {".py", ".rb", ".sh", ".ps1", ".gd"}
SKIP_PARTS = {"Plugins", "vendor", "third_party", "Samples", "node_modules", ".venv", "dist", "build"}
UNITY_CREATE_TOOLS = {"mcp__UnityMCP__create_script", "mcp__UnityMCP__manage_script"}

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


def checked(path):
    p = Path(str(path).replace("\\", "/"))
    return p.suffix.lower() in C_LIKE | HASH and not SKIP_PARTS.intersection(p.parts)


def read(path):
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def hook_findings(payload):
    tool = payload.get("tool_name", "")
    data = payload.get("tool_input") or {}
    if tool in UNITY_CREATE_TOOLS:
        contents = data.get("contents")
        if not isinstance(contents, str):
            return []
        path = str(data.get("path") or data.get("name") or "Script.cs")
        if not path.lower().endswith(".cs"):
            path += ".cs"
        return added("", contents, ".cs") if checked(path) else []
    path = str(data.get("file_path", ""))
    if not path or not checked(path):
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
    fields = git(repo, "diff", "--cached", "--name-status", "-z", "-M", "--diff-filter=ACMR").split("\0")
    i = 0
    while i < len(fields) - 1:
        status = fields[i]
        if status[:1] in "RC":
            old_path, path = fields[i + 1], fields[i + 2]
            i += 3
        else:
            old_path = path = fields[i + 1]
            i += 2
        if checked(path):
            for c in added(git(repo, "show", f"HEAD:{old_path}"), git(repo, "show", f":{path}"), Path(path).suffix):
                findings.append((path, c))
    return findings


def path_findings(repo, paths):
    findings = []
    for path in paths:
        try:
            rel = Path(path).resolve().relative_to(Path(repo).resolve()).as_posix() if Path(path).is_absolute() else path.replace("\\", "/")
        except ValueError:
            continue
        if checked(rel):
            for c in added(git(repo, "show", f"HEAD:{rel}"), read(Path(repo, rel)), Path(rel).suffix):
                findings.append((rel, c))
    return findings
