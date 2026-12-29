# Take parts over into an older Brain

For a project that has its own Brain, not made by `install.py`. Adapt the parts to its paths, table, words and rules; its own rules win. The code here is the reference, and the tests show the behaviour that must hold.

## Live backlog between computers

Code: [share.py](brain/tools/share.py), and its use in [backlog.py](brain/tools/backlog.py), [hook.py](brain/tools/hook.py) and [session.py](brain/tools/session.py). Tests: [test_share.py](tests/test_share.py).

**How it works**

1. The Git remote holds one extra reference, `refs/brain/live`. It is no branch. It points to a commit without a parent that holds one file, `live.json`: `rows` (open items), `closed`, `claims`, `last` (highest number) and `past` (short hashes of earlier versions of each row).
2. A command that changes something reads this state, joins it with the local files, does its work in memory, and pushes with `git push --no-verify --force-with-lease=refs/brain/live:<commit that was read>`. The server accepts one computer; the other is refused, reads again and tries again. Only after the push does it write the local files.
3. Reading commands, the session start, each message of the owner and each edit refresh the local files (at most once per one or two minutes for the last two).
4. Remote not reachable: a claim is refused, unless `--offline`. Other commands work locally and join at the next contact.

**What went wrong before it was right.** Each line has a test; keep it.

- Join three ways: the last shared state (kept per checkout for rows, per computer for claims), the local files, and the live state. An old row in an old checkout or a fresh clone is recognised by its hash in `past`; at the very first contact, fill `past` from the Git history of the backlog file. "Equal to HEAD" alone does not mean old: an edit can be committed before it is shared.
- After a push that succeeded, write the local files with the state that was pushed as the base. The old base gives a renumbered item a second number.
- Two computers can use one number for two items while one is offline. Note at `add` and `done` who the item is (added, by, summary, where), and give the later one a new number. This also holds for an item that was made and closed offline.
- Items that were closed before the first contact are published as closed, so that an old checkout does not bring them back.
- Between asking for the reference and fetching it, a newer one can arrive. Ask again until the commit that was named is there.
- Edits by hand are joined per cell. When both sides changed one cell, the first one stays and a message says so.
- A claim holds the computer (a random code, no name of the computer or person), so the same agent name on two computers is two agents.
- Hooks: waiting for a lock takes at most 2 seconds and the whole contact at most 12, well below the time limit of the hook. A hook that runs out of time lets the edit through.
- Check the form of `live.json` before use. A damaged one gets a clear message, and one command that shares the local backlog again (`live --repair`).
- A remote that can be read but not written gets its own message, and the claims of others stay visible.
- An item can wait for another by its number. When that number changes in a join, change it in the waiting items too, without changing the copy of what was read.
- A command is typed with the numbers that this computer showed. When the join before it gives an item a new number, the command must follow that item (`renumbered`). An agent also remembers old numbers from before: note each changed number per computer, and refuse a command that still uses one, once per agent, with the names of both items (`old_number`).
- Two orders that are each correct can make a circle together. The first one stays, the later one is taken back with a message (`open_circles`).
- Two computers can plan the same monthly item or fit check. The join keeps one (`planned_there`).
- Two backlog files with `merge=union` in `.gitattributes` join by themselves in a pull.

**Test with random work too:** three clones and one local bare remote; at random add, approve, start, stop, close, edit by hand, commit, pull, go offline and come back. At the end all clones show the same items, each item stands once, closed items stay closed, and no file has two owners. Use a local bare remote for tests. Then try it once with the real remote.

## Smaller parts

| Part | Code | What it gives |
|---|---|---|
| Memory | [recall.py](brain/tools/recall.py) | `recall <words>`: short hits from decisions, lessons, finished work and commits, with the place to read more |
| Ask the map | `about` in [code_map.py](brain/tools/code_map.py) | `map <name, file or folder>` prints some lines (definition, lines, users) in place of a large overview file |
| Double items | `alike` in [backlog.py](brain/tools/backlog.py) | `add` names an item that looks alike |
| What waits | `waiting`, `approve` | One list for the owner, and several approvals at once |
| Order of items | `order`, `blockers`, `awaited` | `--after B012`: `next` leaves the item out and `start` refuses it until the other is closed. A circle or an unknown number is refused |
| Done when | `conditions`, `done` | `--done-when` at `add`; `done` then needs `--checked` with what was seen. `done_when` in the settings holds for every item |
| Switch of model | `model_now`, `recent_models` in [env_log.py](brain/tools/env_log.py), `model_switch` in [session.py](brain/tools/session.py) | A new model is noticed at the next message of the owner, not only at the start of a session |
| Monthly search | `practices_due`, `practice_rows` | Puts "Look up current best practices" on the backlog when the last one is a month old |
| Autonomous run | `permissions`, `next_step` in [autonomy.py](brain/tools/autonomy.py) | `--keep-going` finds new work after the last task until the owner stops it. `start` refuses while money, publishing, final deletion, dependencies or changed rules have no answer from the owner or the settings |
| Weight of the rules | `weight` in [doctor.py](brain/tools/doctor.py) | A hint when every session loads more than 20,000 characters of rules |
| Commit check for claims | `mixed` | Stops a commit with files that are claimed on another computer, or by two agents |
| Room of a message | `said` in [hook.py](brain/tools/hook.py) | Claude Code cuts a hook message above 10,000 characters to a short preview; stay below it |
| Test memory | [affected.py](brain/tools/affected.py) | A pass counts only for the same commit plus the same changes. A file of which only a part is staged stops the commit check |
| New computer | [setup.py](brain/tools/setup.py) | Names what is missing, and installs it after a yes |
