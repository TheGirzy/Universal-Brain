import argparse
import math
import re
import sys
from collections import Counter
from pathlib import Path

from common import ROOT, git, paths_of

PLACES = ("Brain/decisions", "Brain/LESSONS.md", "Brain/BACKLOG-DONE.md", "Brain/BACKLOG.md", "Brain/work")
WEIGHT = {"Brain/decisions": 1.5, "Brain/LESSONS.md": 1.5}
COMMITS = 3000
WIDTH = 170
SMALL = {"the", "and", "for", "with", "from", "that", "this", "what", "how", "why", "was", "are", "did", "een", "het", "van", "voor", "met", "hoe", "wat"}


def inside(place):
    return not (Path(place).is_absolute() or re.match(r"[/\\]|\w:", place) or ".." in Path(place).parts)


def words(text):
    return [re.sub(r"(?:ing|ed|es|s|en)$", "", w) if len(w) > 5 else w for w in re.findall(r"\w{2,}", text.casefold()) if w not in SMALL]


def deleted(root):
    path = Path(root) / "Brain/BACKLOG-DONE.md"
    text = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
    return re.compile(rf"(?<![\w-])(?:{'|'.join(found)})(?!\w)") if (found := re.findall(r"^\| (B\d+) \|.*Deleted by the owner \| deleted \|\s*$", text, re.M)) else None


def entries(root):
    gone = deleted(root)
    for place in dict.fromkeys([*PLACES, *paths_of(root, "recall"), *paths_of(root, "work_folders")]):
        path = root / place
        if not inside(place):
            continue
        for file in sorted(path.rglob("*.md")) if path.is_dir() else [path] if path.is_file() else []:
            name, head = file.relative_to(root).as_posix(), ""
            if gone and gone.search(name):
                continue
            block, start = [], 0
            for number, line in enumerate([*file.read_text(encoding="utf-8", errors="replace").splitlines(), ""], 1):
                if line.startswith("|"):
                    if not re.match(r"\|[-| :]+\|?$", line) and not line.rstrip().endswith("Deleted by the owner | deleted |") and not re.match(r"\| (?:Id|Date) \|", line):
                        yield f"{name}:{number}", line.strip("| "), WEIGHT.get(place, 1)
                elif line.strip() and not line.startswith("#"):
                    start = start or number
                    block.append(line.strip())
                else:
                    if block:
                        yield f"{name}:{start}", f"{head}: {' '.join(block)}" if head else " ".join(block), WEIGHT.get(place, 1)
                    block, start = [], 0
                    if line.startswith("#"):
                        head = line.strip("# ")
    for line in git(root, "log", f"-{COMMITS}", "--date=short", "--format=%h%x09%ad %s").splitlines():
        commit, _, text = line.partition("\t")
        if not (gone and gone.search(text)):
            yield f"commit {commit}", text, 0.8


def recall(root, asked, count=8):
    wanted = set(words(asked))
    if not wanted:
        return []
    every = [(where, text, weight, set(words(text))) for where, text, weight in entries(Path(root))]
    seen = Counter(w for *_, found in every for w in found & wanted)
    ranked = []
    for order, (where, text, weight, found) in enumerate(every):
        hit = found & wanted
        if hit:
            value = sum(math.log(1 + len(every) / seen[w]) for w in hit) * weight * (len(hit) / len(wanted)) / math.log(8 + len(found))
            ranked.append((-value, order, where, text))
    return [(where, excerpt(text, wanted)) for _, _, where, text in sorted(ranked)[:count]]


def excerpt(text, wanted):
    text = " ".join(text.split())
    if len(text) <= WIDTH:
        return text
    spot = next((m.start() for m in re.finditer(r"\w{2,}", text) if set(words(m[0])) & wanted), 0)
    start = max(0, min(spot - WIDTH // 3, len(text) - WIDTH))
    return ("..." if start else "") + text[start:start + WIDTH] + ("..." if start + WIDTH < len(text) else "")


def main(argv=None, root=ROOT):
    top = argparse.ArgumentParser(prog="brain.py recall", description="Search what was done, decided and learned here. Short hits; open the line that you need")
    top.add_argument("words", nargs="+")
    top.add_argument("--count", type=int, default=8)
    a = top.parse_args(argv)
    found = recall(root, " ".join(a.words), a.count)
    print("\n".join(f"{where}: {text}" for where, text in found) or "nothing recorded about this")
    if found:
        print("Read only the line that you need: open the file at that line, or `git show --stat <commit>`.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
