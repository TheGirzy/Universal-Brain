import contextlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOL = "python Brain/tools/brain.py"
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


def read_json(path, default):
    try:
        found = json.loads(Path(path).read_text(encoding="utf-8"))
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
