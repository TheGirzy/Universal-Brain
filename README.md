# Universal Brain

One brain for any project. Agents of different companies (Claude, Codex, Gemini and others) work in the same project at the same time, also from different computers, with the same rules, the same skills and one backlog. It starts general and becomes as specific as your project needs.

## Install

You need [Python](https://www.python.org/downloads/) 3.10 or newer and [Git](https://git-scm.com/downloads). There is nothing else to install.

Every project gets its own Brain. One computer can hold many projects, each with a Brain that grows in its own direction.

**1. Download this repository.** This folder is only the installer, and you can use the same one for all your projects.

```
git clone https://github.com/TheGirzy/Universal-Brain.git
cd Universal-Brain
```

**2. Put a Brain in your project.** Repeat this step for each project that you want to give one. On macOS and Linux, write `python3` in place of `python`.

```
python install.py init "path/to/your/project"
```

It looks at the files and chooses the fitting packs. Choose them yourself with `--packs coding,design`, or use `--packs ""` for none. An existing `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, settings and hooks stay; the Brain adds its own part.

**3. Let an agent set it up.** Open the project in any agent and say: **"Set up the Brain for this project."** It looks at the project, asks what it cannot know, and fills in `Brain/PROJECT.md`. Codex asks you once to trust the project and its hooks.

**4. Look at the Brain Hub.** At the start of a session it opens in your browser: who works on what, what needs your yes, the code map, and all settings. You find it in your project as `Brain/Hub.html`.

**5. Commit the new files and push them.** The Brain is part of the project, so on another computer you clone or pull the project and its Brain comes along. Claims are shared from the first command on.

Do you want to change the Brain itself for all your projects? Fork this repository, and install from your fork.

## The defaults, and why

You can change each one per project in the Brain Hub, under Settings, or in `Brain/project.json`. [brain/SETTINGS.md](brain/SETTINGS.md) has every setting.

| Default | Why | Change it |
|---|---|---|
| **You approve first.** Agents start only work that you asked for or approved | Agents find work faster than you can judge it. You keep the direction and the cost | `approval_before_start`: `false` |
| **No comments in code.** Scripts consist solely of code, and a check stops new comments | A comment costs tokens each time it is read, and becomes wrong when the code changes while nothing checks it. Agents trust it and make mistakes. Clear names say the same and stay true | `guards.comments`: `false`, or `--allow-comments` with `init` |
| **Nobody deletes the project through an agent.** A command or commit that deletes the whole project, its history, most of its files, your home folder or a drive is refused, also when someone asks for it in the chat | It takes a second and one careless sentence. Known accidents went this way while the written rules forbade it, so a guard decides and not the model | `guards.deletion`: `false`, only by you; an agent that edits it is refused |
| **Work that comes back becomes a pipeline.** An agent that writes the third script for the same work is stopped once, and pointed to a pipeline | A new script each time costs tokens, differs a little each time, and nobody tested it | `guards.pipelines`: `false` |
| **Claim before you change.** One agent per item and per file; an edit of a file that another agent claimed is refused | Agents do not see each other's conversations, so this prevents double and lost work | `guards.claims`: `false` |
| **Live between computers.** Claims and the backlog go through the Git remote of your project at once, without a commit | Two people otherwise do the same work twice. It needs no server and no extra account. Everyone who can read the remote can read the backlog | `share_live`: `false` |
| **Skill first.** Each task gets at most three skills, only those that fit. An agent is stopped once when a tool, file or command shows that work starts without its skill | A skill that nobody read has no use, and one that the work does not need costs tokens | `guards.skills`: `false` |
| **New code comes with tests** (on with the pack `coding`). A commit with new code that no test reaches is refused | Code without a test breaks unseen when the next agent changes it. Work that only a person can judge is listed as an exception | `guards.tests`: `false`, or `tests.without` for some paths |
| **Lint rules are enforced.** A commit with findings of a connected linter is refused, for every agent. The Brain sees which linter a project has, and says when one is useful | A written rule depends on an agent that follows it. A lint rule stops everybody the same way, and costs no tokens | `guards.lint`: `false`, or an empty `lint` |
| **It updates itself.** The Brain installs each new tested version, and keeps what your project added. Meanwhile agents add own rules, skills and scripts in their own places, and leave the core files as they came | Repairs and new best practices reach all your projects without work | `auto_update`: `"ask"` or `false`; `update_commit`: `false` to commit updates yourself |
| **The Hub opens by itself**, at most once a day and only when it is not open | You see at once what waits for you | `open_hub`: `false`, and open `Brain/Hub.html` yourself |
| **The code map comes before much reading.** An agent that prints a whole long file, or searches the whole project, gets the short answer of the map first | All that an agent reads is paid for again at each later step | `guards.reading`: `false` |
| **No double code** (on with the pack `coding`) | A copy is repaired in one place and stays wrong in the other | `guards.duplicates`: `false` |
| **Look for best practices each month.** A session then puts a short search on the backlog; a model that is new in the project gets a check at once. Changes are proposed to you | Models change every few months, and old advice can make a new one worse | `best_practices_days`: `0` for never |
| **An autonomous run asks first, once.** Before it starts, the agent asks whether it may spend money, publish, delete what cannot be recovered, add dependencies or change rules | Nobody is asked during the run, and these are hard to take back | `autonomous`: `allow`, `allow: <limit>` or `wait` for each |
| **Chat pictures are not saved** | They take room and can be private | `save_images`: `true` |
| **Pushing asks first** | A push is visible to others and hard to take back | Table "Permissions" in `Brain/PROJECT.md` |
| **Somebody else than the maker reviews** | A maker overlooks its own mistakes | Your own rule in `Brain/PROJECT.md` |
| **Rules say what to do**, not what is forbidden | The makers of the models advise it: a clear action leaves less to guess | A style, only advised by `doctor` |

## Pipelines

A pipeline is work that comes back, such as an export, a conversion or a report, as fixed steps in your project (`Brain/pipelines/<name>/`). Every agent runs the same one, only the inputs differ, and it proves its result with a check. Ask any agent: **"Make a pipeline for this."**

```
python Brain/tools/brain.py pipeline
python Brain/tools/brain.py pipeline run make-icons source=art/logo.png
```

It checks the inputs before it starts, stops at the first fault with the reason, and goes on from there after a repair. A pipeline that publishes, spends money or cannot be undone asks for your yes at each run. Updates of the Brain leave your pipelines alone.

## The Brain Hub

One page per project, for people:

| Page | Shows |
|---|---|
| Home | What needs you, which agents work, what is ready and what was finished per day |
| Board | The backlog as a board: needs your yes, approved, in progress, on hold, finished. Drag a card to another column, or up and down to set the order in which agents take it. Click a card to change its text, priority, category or finish line. Filter per category with counts, or switch to a list. "Show dropped" opens the hidden column with ideas that you said no to, or not now: agents can look them up, and you can bring them back. Delete removes the text for good; what you committed before stays in the history of Git |
| Agents | Each agent of any company: its model, its item, what it does right now, its last steps and message, and whether it waits for you |
| Code map | All your code as one picture that you can zoom into. Colour it by part, most used or changed lately, click a file to see what uses it, ask a question, find the way between two parts, and see where agents work. It follows new code by itself |
| Knowledge | Lessons, your decisions, skills, roles, pipelines, and the models that worked here |
| Settings | Every switch with its reason |

**Where to find it:** open `Brain/Hub.html` in your project, or run `python Brain/tools/brain.py hub`. It opens by itself once a day; many agents share one page. Switch that off under Settings, "Open this page by itself". The page is dark; switch to light at the bottom left. `Ctrl K` finds items, agents and settings, `N` adds an item, and with the keyboard `Space` picks a card up.

**How it follows agents, for zero tokens:** the client (Claude Code, Codex) reports each step to a small log on your computer, and the page reads that log and the chat file. No agent reads or writes anything for it. Clients without hooks, such as Gemini and Cursor, show their backlog commands, their claims and the last file that changed in those claims. Agents on another computer show their claims only. In Codex, trust the new hooks once with `/hooks`. Switch: `track_agents`.

The page runs only on your computer: a small program listens on 127.0.0.1, asks for a key that is made on your computer, and stops after six hours without use. Without that program `Brain/Hub.html` shows the last saved state.

## What it does

- **Backlog with claims.** See who works on what, give an item to an agent, and add the skills that it needs. A new item that looks like an existing one is pointed out. `brain.py waiting` lists what needs your yes.
- **Order and proof.** An item can wait until another is closed (`--after`), and can say what must be seen before it closes (`--done-when`).
- **Commit check for every agent.** A commit that holds files claimed on another computer, or files of two agents at once, is stopped. This also works for agents without hooks.
- **Autonomous mode.** Say "do this autonomously", and the agent works without questions until your tasks are done. Say "keep going by yourself", and it then looks for more useful work until you stop it. An end time is possible with both. You get a report at the end.
- **Code map.** `brain.py map` shows where code is and what uses it, for about twenty languages. It makes the map from your own project and renews it at each use, reading only changed files. An agent then reads some lines instead of whole files, which saves tokens. It knows who calls what, answers a question in plain words (`--ask`), shows only the code of one part (`--show`) and the way between two parts (`--path`). People see it in the Hub. Several of these ideas come from [Graphify](https://github.com/Graphify-Labs/graphify); the code is our own and needs only Python.
- **Memory.** `brain.py recall <words>` searches decisions, lessons, finished work and commits, and gives short hits with the place to read more.
- **Lint rules and tests that hold.** `brain.py lint --audit` looks at your project and says which linter and test command fit. Rules of your own ("use the log instead of print") need one line, work for every language and stop only new uses. Tests before each commit are a switch in the Hub.
- **Affected tests.** `brain.py tests` finds and runs the tests that a change can touch, and remembers what passed. It names tests that use something that is gone, and `--audit` finds code without tests and tests that lost their subject.
- **CI/CD where it fits.** With the pack `coding`, an agent advises whether a pipeline is worth it for your project, and sets it up after your yes. For a game that is often only a check of data and plain code.
- **Guards of your own.** Protect a speed-up, forbid a slow way, or keep parts of the code apart, with one line in the settings.
- **New computer.** The Brain tells what is missing to work on the project, and installs it after your yes.
- **It keeps up.** A model, client or tool that was not seen before gets a "fit check" on the backlog, in which an agent reads its official guide and adapts the Brain. Once a month a search for new best practices follows.
- **It grows.** Agents write down lessons, and propose to make them into rules, skills or checks of the project.

## Packs

| Pack | For |
|---|---|
| `coding` | find code, architecture, tests, no double code |
| `design` | visual design, interfaces, design review |
| `game` | game content, encounters, play checks |
| `unity` | Unity; brings `game` and `coding` |
| `3d-art` | 3D art direction, assets, review of environments |
| `audio` | sound design |

`python install.py packs "C:\path\to\project"` shows what fits. Add one later:

```powershell
python install.py add-pack "C:\path\to\project" design
```

## Updates come by themselves

Each project looks for a new version of this repository when a session starts and while the Hub is open, at most once an hour. It takes a version only after GitHub's tests passed on Windows, macOS and Linux (the branch `stable`).

| In your project | At an update |
|---|---|
| Your rules, decisions, lessons, backlog, settings, own skills, roles and scripts, `PROJECT.md` | Stay as they are |
| A file of the Brain that you did not change | Gets the new version |
| A file that you changed, on other lines than the new version | Both changes are joined |
| A file that both changed on the same lines | Yours stays, and an item on the backlog asks an agent to join them |
| A tool of the Brain (`Brain/tools`) that you changed, and that clashes with the new version | The new one is used, and yours is kept in `Brain/work/brain-update-<version>/`. An item on the backlog asks an agent to compare them |
| A version that does not start in your project | Is taken back completely, and you hear it |

**A project can add everything, and the core stays as it came.** The core is what an update replaces: the general rules, skills, roles and tools. While updates are on, the Brain refuses an edit or a commit that changes it, and names the place where the change belongs, so that the next update always fits:

| You want | Place |
|---|---|
| An own rule or fact | `Brain/PROJECT.md`, which wins over the general rules |
| An own skill or role | `Brain/skills/<name>/`, `Brain/roles/<name>.md` |
| A general skill or role to work differently here | `THIS-PROJECT.md` in the folder of that skill, or `Brain/roles/this-project/<role>.md`. Agents read it with the original, and it wins |
| An own check or script | `Brain/own/`, started by `checks` in `Brain/project.json` |

A project that changed its core before this protection existed keeps getting updates; an item on its backlog moves those changes to their own place. With `auto_update` on `false` the core is open, and you join new versions yourself.

It waits while an agent works on files of the Brain or a merge is not finished. The update is one commit on your computer with only its own files; it never pushes. An agent tells you in one line what is new ([CHANGES.md](CHANGES.md)).

With more computers, push and pull as usual: a computer waits with its update when another one already pushed one. When two updated separately to different versions, a pull can conflict in files of the Brain. Take the newest side of `Brain/tools/` and `Brain/.installed.json` as a whole, join the other files by hand (files in conflict are open for that), and finish the merge.

An update brings code that runs on your computer, so you trust the owner of the source. To decide yourself, fork this repository and install from your fork: your projects then follow the fork, its branch `stable` when it has one and else its main branch. Or set `auto_update` to `"ask"` or `false`, and update with `python Brain/tools/brain.py update`.

## Learn from a project

```
python install.py learned "path/to/your/project"
```

This shows what a project learned, so that you can bring the good parts back here for all projects.

A project with an older Brain of its own can switch to this one, or take parts over: [PORTING.md](PORTING.md).

## Limits

- Live sharing needs a Git remote where every participant may push. Without network an agent refuses to claim, unless it uses `--offline`; then the first claim that reached the remote wins.
- Another computer sees a change of the backlog when an agent there runs a command, gets a message or edits a file (checked at most once per one or two minutes). The claim itself always asks the remote.
- The protection against deletion reads commands. It knows the usual ways, also through variables, `find`, PowerShell and code in a command, and no such check knows them all: a script that deletes files when it runs can pass it. So push often: a copy on another computer is the real safety. The sandbox of your client adds a wall that does not depend on reading commands.
- Claude Code and Codex have hooks that refuse a wrong edit. Other clients follow the written rules and use `brain.py hello`; only the commit check stops them. A hook does not see every change that a shell command makes to a file.
- The Hub is one page per project, on the computer where the agents work. A session over SSH or in the cloud does not open it.
- The code map and the check for tests link by name. It is a good first list, no proof.

## This repository

`brain/` is what every project gets, `packs/` the extras, `entry/` the files with which a client finds the Brain, `tests/` the checks (`python tests/run.py`; GitHub runs them on Windows, macOS and Linux after each push, and then moves the branch `stable`, which the projects follow).

## License

[MIT](LICENSE): use, change and share it freely, and keep the copyright notice in it.
