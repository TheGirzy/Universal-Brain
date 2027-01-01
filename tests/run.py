import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAMES = []
for file in sorted(HERE.glob("test_*.py")):
    text = file.read_text(encoding="utf-8")
    for block in re.split(r"^(?=class )", text, flags=re.M)[1:]:
        kind = re.match(r"class (\w+)", block)[1]
        NAMES += [f"tests.{file.stem}.{kind}.{test}" for test in re.findall(r"^    def (test_\w+)", block, re.M)]
PART = next((re.fullmatch(r"--part=(\d+)/(\d+)", a) for a in sys.argv[1:] if a.startswith("--part")), re.fullmatch(r"(\d)/(\d)", "1/1"))
if not PART or not 1 <= int(PART[1]) <= int(PART[2]):
    sys.exit("Use --part=1/4 for the first of four parts")
WORDS = [a for a in sys.argv[1:] if not a.startswith("--part")]
WANTED = [n for n in NAMES if not WORDS or any(w in n for w in WORDS)][int(PART[1]) - 1::int(PART[2])]


def run(name):
    done = subprocess.run([sys.executable, "-W", "ignore", "-m", "unittest", name], cwd=HERE.parent, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return name, done.returncode, done.stderr


with ThreadPoolExecutor(max(2, min(14, (os.cpu_count() or 4) * 3 // 4))) as pool:
    results = list(pool.map(run, WANTED))
failed = [(n, t) for n, c, t in results if c]
for name, text in failed:
    print(f"FAILED {name}\n{text}")
print(f"{len(results) - len(failed)} of {len(results)} tests pass")
sys.exit(bool(failed) or not results)
