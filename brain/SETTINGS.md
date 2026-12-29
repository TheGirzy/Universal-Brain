# Settings, and why the defaults are what they are

All in `Brain/project.json`. The switches are also in the Brain Hub (`Brain/Hub.html`), under Settings. A setting that is missing there has its default. A change needs the owner's approval, and holds from the next command on.

## Switches

| Setting | Default | What it does | Why this default |
|---|---|---|---|
| `approval_before_start` | `true` | Agents start only work that the owner asked for or approved | Agents find work faster than a person can judge it. The owner keeps the direction and the cost |
| `share_live` | `true` | Claims and the backlog are live between computers, through the Git remote. The name of a remote chooses that one; `false` keeps everything on this computer | Two people on one project otherwise do the same work twice. It needs no server and no extra account. Everyone who can read the remote can read the backlog |
| `guards.claims` | `true` | Refuses an edit of a file that another agent has claimed, and a commit with files that are claimed on another computer or by two agents | Agents do not see each other's conversations |
| `guards.skills` | `true` | Stops an agent once when a tool, file or command shows that work starts without its skill. `start` and `brain.py skills` name at most three skills that fit | A skill that nobody read has no use, and one that the work does not need costs tokens and distracts |
| `guards.comments` | `true` | Scripts consist solely of code (rule 1) | A comment is read and paid for each time, and becomes wrong when the code changes while nothing checks it. Agents trust it and make mistakes. Clear names say the same and stay true, because the code uses them |
| `guards.duplicates` | `false`; `true` with the pack `coding` | Refuses new copies of code or files at a commit | A copy is repaired in one place and stays wrong in the other. Projects without code often copy on purpose |
| `guards.tests` | `false`; `true` with the pack `coding` | Refuses a commit with new code when no test reaches it and the commit has no test. Exceptions stand in `tests.without` | Code without a test breaks unseen when the next agent changes it. It follows names and measures no coverage; the reviewer judges whether the tests are good |
| `auto_update` | `true` | Looks for a new version of the Brain at most once an hour and installs it. `"ask"` tells the owner first, `false` switches it off | Repairs and new best practices reach every project without work. Only a version whose tests passed is offered, the project's own changes stay, and a version that does not work here is taken back. As long as it is on (also `"ask"`), edits and commits of the core files are refused, because a changed core makes updates hard to join; what the project adds has its own places ([CHANGING-THE-BRAIN.md](CHANGING-THE-BRAIN.md), step 3). `false` opens the core |
| `update_commit` | `true` | Commits an update, with only its own files, on this computer. It never pushes | An update that nobody commits gets mixed with other work. Set it to `false` when each commit must be seen first |
| `open_hub` | `true` | Opens the Brain Hub in the browser at the start of a session: at most once a day, and only when it is not open | The owner sees at once what waits for a yes. With `false`, open `Brain/Hub.html` yourself |
| `best_practices_days` | `30` | After this many days a session puts "Look up current best practices" on the backlog. `0` switches it off | Models and tools change every few months, and old advice can make a new model worse. A month is often enough to notice and costs one short search |
| `autonomous` | `ask` for all five | What an autonomous run may do: `money`, `publish` (push, merge, tag, release, put online), `delete` (what cannot be recovered), `dependencies`, `rules`. Each is `ask` (the agent asks before the run starts), `wait` (it is prepared and waits for the owner), `allow`, or `allow: <limit>`; `money` needs an amount with its currency, `"allow: at most 20 euro per run"` | These are hard to take back, and during the run nobody is asked. One question at the start prevents a surprise and a run that stands still. Answers that are always the same belong here |
| `save_images` | `false` | Saves the pictures of Claude Code chats in `ChatImages/`, outside Git. A name chooses another folder | Pictures take room and can be private, so the owner chooses |

## Lists, empty at first

| Setting | For | One entry |
|---|---|---|
| `done_when` | Conditions that hold for every item. `done` then asks what was seen for each. Use it for work where a missed step is expensive: it also holds for small corrections | `"The build passes"` |
| `checks` | Commands that prove that the project works. `on_commit` runs it before each commit. `clean` runs it there on only the files of the commit, which finds a forgotten file; it is for a check that needs no installed folders | `{"name": "build", "command": "make", "on_commit": true, "clean": true}` |
| `tests` | The test command. `{files}` becomes the tests that a change can affect. `on_commit` runs them before each commit, on the files in the folder; a file of which only a part is staged stops it. A pass is remembered for exactly the same commit and changes | `{"command": "python -m pytest {files}", "on_commit": false}` (one object) |
| `tests.without` | Code that needs no automatic test, each path with its reason. `guards.tests` and `tests --audit` skip it | `{"command": "...", "without": {"src/effects/**": "judged by eye"}}` |
| `needs` | What a computer must have. A session tells what is missing; `brain.py setup --install` installs it after the owner's yes | `{"name": "Node", "why": "Builds the site.", "check": "node --version", "install": "winget install OpenJS.NodeJS"}` |
| `watch` | Tools whose new version asks for a fit check | `{"name": "Godot", "file": "project.godot", "pattern": "features=.*?(\\d+\\.\\d+)"}` |
| `layers` | Which part of the code may use which. A new use in the wrong direction stops the commit; what exists stays allowed | `{"core": {"folders": ["src/core"], "may_use": []}, "ui": {"folders": ["src/ui"], "may_use": ["core"]}}` (one object) |
| `keep` | Lines that must survive, such as a speed-up. A commit that removes one is stopped | `{"id": "cache", "file": "src/db.py", "pattern": "^CACHE = True$", "why": "Three times as fast"}` |
| `instead` | A slow or outdated way, with the better one. Only new uses are stopped. `inside` limits it to functions with these names | `{"id": "each-frame", "files": ["src/**"], "inside": ["update"], "pattern": "load\\(", "use": "load once and keep it"}` |
| `duplicates` | The limits of `guards.duplicates`: how many equal `lines` (10) with how many `characters` (200) count as a copy, `only` these paths, and `skip` those | `{"lines": 15, "characters": 300, "only": ["src/**"], "skip": ["**/*_Atlas.png"]}` (one object) |
| `not_ours` | Paths with work of others, such as a bought kit. The guards for comments, copies and tests skip them | `"Assets/SomeKit/**"` |
| `skills_off` | Skills that this project does not want, for example because its own skill does the same. They leave the index, the lists of the clients and the choice; updates keep them current | `"encounter-design"` |
| `recall` | More files or folders that `recall` searches | `"docs/lessons.md"` |
| `work_folders` | Older task folders that still count as work, beside `Brain/work` | `"docs/tasks"` |
| `update_from` | Another source for updates, such as your own fork. Default: where this Brain came from | `"https://github.com/you/Universal-Brain.git"` |
| `map_skip` | Folders that the code map leaves out | `"generated"` |

`python Brain/tools/brain.py guard project` checks `layers`, `keep` and `instead` on your changes before the commit.
