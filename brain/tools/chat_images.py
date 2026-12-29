import base64
import binascii
import hashlib
import json
import re
import sys
from pathlib import Path

from common import ROOT, config, git, locked, main_root, read_json, state_dir, write

LOGS = Path.home() / ".claude/projects"
IMAGES = {".png": ".png", ".jpg": ".jpg", ".jpeg": ".jpg", ".gif": ".gif", ".webp": ".webp"}
TYPES = {"image/png": ".png", "image/jpeg": ".jpg", "image/gif": ".gif", "image/webp": ".webp"}


def folder(root):
    name = config(root).get("save_images")
    return main_root(root) / (name if isinstance(name, str) else "ChatImages") if name else None


def safe(text, limit):
    return re.sub(r"[^\w().,' -]+", " ", text)[:limit].strip(" .") or "image"


def content(entry):
    found = (entry.get("message") or {}).get("content")
    return [p for p in found if isinstance(p, dict)] if isinstance(found, list) else []


def entries(raw):
    for line in raw.splitlines():
        if b'"image"' in line or b'"SendUserFile"' in line or b'"tool_use"' in line:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if isinstance(entry, dict) and isinstance(entry.get("message"), dict):
                yield entry


def pictures(root, raw):
    names = {}
    for entry in entries(raw):
        when = str(entry.get("timestamp", ""))[:19].replace("T", " ").replace(":", "")
        for part in content(entry):
            if part.get("type") == "tool_use":
                data = part["input"] if isinstance(part.get("input"), dict) else {}
                names[part.get("id")] = Path(str(data.get("file_path"))).stem if data.get("file_path") else str(part.get("name")).split("__")[-1]
                for given in (data.get("files") or []) if part.get("name") == "SendUserFile" else []:
                    path = Path(root) / str(given)
                    if path.suffix.lower() in IMAGES and path.is_file():
                        yield when, path.stem, path.read_bytes(), IMAGES[path.suffix.lower()]
            inner = part.get("content") if part.get("type") == "tool_result" else [part]
            for picture in inner if isinstance(inner, list) else []:
                source = picture.get("source") if isinstance(picture, dict) and picture.get("type") == "image" else None
                if source and source.get("data"):
                    try:
                        yield when, names.get(part.get("tool_use_id"), "image"), base64.b64decode(source["data"]), TYPES.get(source.get("media_type"), ".png")
                    except (binascii.Error, ValueError):
                        continue


def by_size(root):
    found = {}
    for name in git(root, "ls-files", "-z").split("\0"):
        path = Path(root) / name
        if path.suffix.lower() in IMAGES and path.is_file():
            found.setdefault(path.stat().st_size, []).append(path)
    return found


def in_project(own, data):
    return any(path.read_bytes() == data for path in own.get(len(data), []))


def collect(root, logs=LOGS):
    target = folder(root)
    if not target:
        return 0
    file, added = state_dir(root) / "images/read.json", 0
    with locked(file.parent) as held:
        if not held:
            return 0
        saved = read_json(file, {"read": {}, "known": []})
        known, name = set(saved["known"]), re.sub(r"[^A-Za-z0-9]", "-", str(main_root(root).resolve()))
        own = None
        for project in [logs / name, *sorted(logs.glob(name + "--*"))]:
            for log in sorted(project.rglob("*.jsonl")):
                key, start = log.relative_to(logs).as_posix(), saved["read"].get(log.relative_to(logs).as_posix(), 0)
                if log.stat().st_size <= start:
                    continue
                with log.open("rb") as source:
                    source.seek(start)
                    raw = source.read()
                raw = raw[: raw.rfind(b"\n") + 1]
                for when, title, data, suffix in pictures(root, raw):
                    mark = hashlib.sha256(data).hexdigest()[:12]
                    own = by_size(root) if own is None else own
                    if mark in known or in_project(own, data):
                        continue
                    known.add(mark)
                    place = target / log.relative_to(project).parts[0].removesuffix(".jsonl")[:8]
                    place.mkdir(parents=True, exist_ok=True)
                    write(place / ".gitignore", "*\n")
                    (place / f"{when} {safe(title, 60)} {mark}{suffix}").write_bytes(data)
                    added += 1
                saved["read"][key] = start + len(raw)
        write(file, json.dumps({"read": saved["read"], "known": sorted(known)}))
    return added


def main(argv=None, root=ROOT):
    if not folder(root):
        print('Off. Set `save_images` in Brain/project.json to true, or to the name of a folder.')
        return 0
    print(f"{collect(root)} new image(s) in {folder(root)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
