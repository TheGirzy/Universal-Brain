---
name: performance
description: Keep software fast while it grows, and make it faster with proof. Use before you add work that runs often (each frame, request, row or keystroke), before you change something that was made faster, and when something is slow.
---
# Performance

New work keeps the speed that exists. Measure where you can, and say `UNVERIFIED` where you cannot.

## Before you build

- Look at `keep` in `Brain/project.json`: each entry is a speed-up with its reason. Work with it. The commit check stops a change that removes one.
- Find out how often your code runs, and with how much data in real use. Work that runs once at the start may be simple; work in a loop, frame or request has a cost each time.
- Prefer reacting to a change over asking again and again. Do a search, load or connection once and keep the result while it is valid.
- Leave repeated work at once when there is nothing to do.

## Measure

1. Choose the busiest real case and one number: time per frame or request, memory, start time, size.
2. Measure with and without the change, on the same computer, in turns, at least three times. A single run can differ by ten percent.
3. Find the slowest part with a profiler before you change something to make it faster. Change one thing at a time.
4. Write both numbers in the record of the task. A clear loss is repaired inside the task; when the feature needs it, tell the owner the cost and let the owner choose.

## Protect the gain

- A speed-up that a later change could undo without a failing test gets a `keep` entry: `{"id", "file", "pattern", "why"}`, with the measured gain in `why`.
- A slow way that keeps coming back gets an `instead` entry: `{"id", "files", "pattern", "use"}`, and `inside` when it is only slow in certain functions. Both need the owner's yes ([SETTINGS.md](../../SETTINGS.md)).
- Moved or replaced a protected line? Change its entry in the same commit.
