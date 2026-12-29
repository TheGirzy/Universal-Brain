# Settings, and why the defaults are what they are

All in `Brain/project.json`. A setting that is missing there has its default. A change needs the owner's approval, and holds from the next command on.

## Switches

| Setting | Default | What it does | Why this default |
|---|---|---|---|
| `approval_before_start` | `true` | Agents start only work that the owner asked for or approved | Agents find work faster than a person can judge it. The owner keeps the direction and the cost |
| `share_live` | `true` | Claims and the backlog are live between computers, through the Git remote. The name of a remote chooses that one; `false` keeps everything on this computer | Two people on one project otherwise do the same work twice. It needs no server and no extra account. Everyone who can read the remote can read the backlog |
| `guards.claims` | `true` | Refuses an edit of a file that another agent has claimed, and a commit with files that are claimed on another computer or by two agents | Agents do not see each other's conversations |
| `guards.skills` | `true` | Stops an agent once when it starts work without its skill | A skill that nobody read has no use |
| `guards.comments` | `true` | Scripts consist solely of code (rule 1) | A comment is read and paid for each time, and becomes wrong when the code changes while nothing checks it. Agents trust it and make mistakes. Clear names say the same and stay true, because the code uses them |
| `guards.duplicates` | `false`; `true` with the pack `coding` | Refuses new copies of code or files at a commit | A copy is repaired in one place and stays wrong in the other. Projects without code often copy on purpose |
| `best_practices_days` | `30` | After this many days a session puts "Look up current best practices" on the backlog. `0` switches it off | Models and tools change every few months, and old advice can make a new model worse. A month is often enough to notice and costs one short search |
| `autonomous` | `ask` for all five | What an autonomous run may do: `money`, `publish` (push, merge, tag, release, put online), `delete` (what cannot be recovered), `dependencies`, `rules`. Each is `ask` (the agent asks before the run starts), `wait` (it is prepared and waits for the owner), `allow`, or `allow: <limit>`; `money` needs an amount with its currency, `"allow: at most 20 euro per run"` | These are hard to take back, and during the run nobody is asked. One question at the start prevents a surprise and a run that stands still. Answers that are always the same belong here |
| `save_images` | `false` | Saves the pictures of Claude Code chats in `ChatImages/`, outside Git. A name chooses another folder | Pictures take room and can be private, so the owner chooses |

## Lists, empty at first

| Setting | For | One entry |
|---|---|---|
| `done_when` | Conditions that hold for every item. `done` then asks what was seen for each. Use it for work where a missed step is expensive: it also holds for small corrections | `"The build passes"` |
| `checks` | Commands that prove that the project works. `on_commit` runs it before each commit. `clean` runs it there on only the files of the commit, which finds a forgotten file; it is for a check that needs no installed folders | `{"name": "build", "command": "make", "on_commit": true, "clean": true}` |
| `tests` | The test command. `{files}` becomes the tests that a change can affect. `on_commit` runs them before each commit, on the files in the folder; a file of which only a part is staged stops it. A pass is remembered for exactly the same commit and changes | `{"command": "python -m pytest {files}", "on_commit": false}` (one object) |
| `needs` | What a computer must have. A session tells what is missing; `brain.py setup --install` installs it after the owner's yes | `{"name": "Node", "why": "Builds the site.", "check": "node --version", "install": "winget install OpenJS.NodeJS"}` |
| `watch` | Tools whose new version asks for a fit check | `{"name": "Godot", "file": "project.godot", "pattern": "features=.*?(\\d+\\.\\d+)"}` |
| `layers` | Which part of the code may use which. A new use in the wrong direction stops the commit; what exists stays allowed | `{"core": {"folders": ["src/core"], "may_use": []}, "ui": {"folders": ["src/ui"], "may_use": ["core"]}}` (one object) |
| `keep` | Lines that must survive, such as a speed-up. A commit that removes one is stopped | `{"id": "cache", "file": "src/db.py", "pattern": "^CACHE = True$", "why": "Three times as fast"}` |
| `instead` | A slow or outdated way, with the better one. Only new uses are stopped. `inside` limits it to functions with these names | `{"id": "each-frame", "files": ["src/**"], "inside": ["update"], "pattern": "load\\(", "use": "load once and keep it"}` |
| `map_skip` | Folders that the code map leaves out | `"generated"` |

`python Brain/tools/brain.py guard project` checks `layers`, `keep` and `instead` on your changes before the commit.
