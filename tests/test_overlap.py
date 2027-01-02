import random
import re
import sys
import time
import unittest

from tests.base import HOME

sys.path.insert(0, str(HOME / "brain/tools"))
import backlog


def slow_covers(pattern, path):
    signs = {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}
    regex = "".join(signs.get(p, re.escape(p)) for p in re.split(r"(\*\*/|\*\*|\*|\?)", pattern))
    return re.fullmatch(regex + "(?:/.*)?", path, re.I) is not None


def slow_overlap(ours, theirs, files):
    return any(slow_covers(a, b) or slow_covers(b, a) or any(slow_covers(a, f) and slow_covers(b, f) for f in files) for a in ours for b in theirs)


class Overlap(unittest.TestCase):
    def test_it_finds_exactly_what_comparing_everything_finds(self):
        choose = random.Random(7)
        parts, signs = ["src", "Src", "lib", "a.py", "b.py", "c.cs", "deep"], ["*", "**", "*.py", "?.py", "s*"]
        files = sorted({"/".join(choose.choices(parts, k=choose.randint(1, 4))) for _ in range(60)})
        hits = 0
        for _ in range(4000):
            ours, theirs = (["/".join(choose.choices([*parts, *signs] if choose.random() < 0.4 else parts, k=choose.randint(1, 4))) for _ in range(choose.randint(0, 3))] for _ in range(2))
            wanted = slow_overlap(ours, theirs, files)
            hits += wanted
            self.assertEqual(bool(backlog.overlap(ours, theirs, files)), wanted, (ours, theirs))
        self.assertTrue(400 < hits < 3600, hits)

    def test_many_paths_in_a_large_project_take_no_time(self):
        files = [f"src/{side}{n % 50}/f{n}.cs" for n in range(20000) for side in "ab"]
        begin = time.time()
        self.assertIsNone(backlog.overlap([f"src/a{n % 50}/f{n}.cs" for n in range(800)], [*(f"src/b{n % 50}/f{n}.cs" for n in range(800)), "docs/**/*.md"], files))
        self.assertEqual(backlog.overlap(["src/a1"], ["src/**/f51.cs"], files), "src/a1/f51.cs")
        self.assertLess(time.time() - begin, 3)


if __name__ == "__main__":
    unittest.main()
