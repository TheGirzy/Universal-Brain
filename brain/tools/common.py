import contextlib
import functools
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOL = "python Brain/tools/brain.py"
POINTER = re.compile(r"version https://git-lfs\.github\.com/spec/v1\r?\n(?:ext-.*\n)*oid sha256:([0-9a-f]{64})\r?\nsize \d+\s*")
LOCK_WAIT = 5
LOCK_STALE = 30
WAITS = (0.05, 0.1, 0.3, 0.6, 1)


def utf8():
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def git(root, *args):
    try:
        result = subprocess.run(["git", *args], cwd=root, capture_output=True, encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return result.stdout if result.returncode == 0 else ""


def is_pointer(text):
    return bool(text and POINTER.fullmatch(text))


@functools.lru_cache(maxsize=None)
def large_files(root):
    shared = Path(git(root, "rev-parse", "--path-format=absolute", "--git-common-dir").strip())
    return shared / (git(root, "config", "--get", "lfs.storage").strip() or "lfs") / "objects"


def guards(root):
    found = config(root).get("guards", {})
    return found if isinstance(found, dict) else {}


def resolved(root, text):
    found = POINTER.fullmatch(text)
    if not found:
        return text
    name = found[1]
    try:
        return (large_files(Path(root)) / name[:2] / name[2:4] / name).read_bytes().decode("utf-8", "replace").replace("\r\n", "\n")
    except OSError:
        return text


def content(root, revision, path):
    text = resolved(root, git(root, "show", f"{revision}:{path}"))
    if is_pointer(text):
        with contextlib.suppress(OSError):
            return (Path(root) / path).read_text(encoding="utf-8", errors="replace")
    return text


def main_root(root):
    root = Path(root)
    if not (root / ".git").is_file():
        return root
    common = git(root, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()
    main = Path(common).parent if common else root
    return main if Path(common).name == ".git" and (main / "Brain").is_dir() else root


def state_dir(root=ROOT):
    return main_root(root) / "Brain/.state"


def config(root=ROOT):
    try:
        found = json.loads((Path(root) / "Brain/project.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def paths_of(root, name):
    found = config(root).get(name, [])
    return [entry for entry in found if isinstance(entry, str) and entry.strip()] if isinstance(found, list) else []


def reading(root, kind, name):
    own = f"Brain/skills/{name}/THIS-PROJECT.md" if kind == "skills" else f"Brain/roles/this-project/{name}.md"
    return [f"Brain/skills/{name}/SKILL.md" if kind == "skills" else f"Brain/roles/{name}.md", *([own] if (Path(root) / own).is_file() else [])]


def read_json(path, default):
    try:
        found = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return default
    except ValueError:
        raise ValueError(f"{path} is damaged; repair or remove it") from None
    if not isinstance(found, type(default)):
        raise ValueError(f"{path} is damaged; repair or remove it")
    return found


def write(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    draft.write_bytes(text.encode("utf-8"))
    for wait in (*WAITS, None):
        try:
            os.replace(draft, path)
            return
        except OSError:
            if wait is None:
                draft.unlink(missing_ok=True)
                raise
            time.sleep(wait)


def safe_name(text):
    return re.sub(r"[^A-Za-z0-9_-]", "_", text)


@contextlib.contextmanager
def locked(state, stale=LOCK_STALE, wait=LOCK_WAIT):
    path, deadline = Path(state) / "lock", time.time() + max(wait, 0.1)
    path.parent.mkdir(parents=True, exist_ok=True)
    held = False
    while not held and time.time() < deadline:
        try:
            os.close(os.open(path, os.O_CREAT | os.O_EXCL))
            held = True
        except OSError:
            with contextlib.suppress(OSError):
                if time.time() - path.stat().st_mtime > stale:
                    path.unlink()
            time.sleep(0.02)
    try:
        yield held
    finally:
        if held:
            path.unlink(missing_ok=True)
