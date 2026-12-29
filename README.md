# Universal Brain

One brain for any project. Agents of different companies (Claude, Codex, Gemini and others) work in the same project at the same time, also from different computers, with the same rules, the same skills and one backlog. It starts general and becomes as specific as your project needs.

## Install

You need [Python](https://www.python.org/downloads/) 3.10 or newer and [Git](https://git-scm.com/downloads). There is nothing else to install.

**1. Get the Brain**, one time per computer. Fork it first when you want to make your own version; only the owner changes this one.

```
git clone https://github.com/TheGirzy/Universal-Brain.git
cd Universal-Brain
```

**2. Put it in your project.** On macOS and Linux, write `python3` in place of `python`.

```
python install.py init "path/to/your/project"
```

It looks at the files and chooses the fitting packs. Choose them yourself with `--packs coding,design`, or use `--packs ""` for none. An existing `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, settings and hooks stay; the Brain adds its own part.

**3. Let an agent set it up.** Open the project in any agent and say: **"Set up the Brain for this project."** It looks at the project, asks what it cannot know, and fills in `Brain/PROJECT.md`. Codex asks you once to trust the project and its hooks.

**4. Commit the new files and push them.** A second computer or person then only clones or pulls your project. The Brain is inside it, and claims are shared from the first command on.

## The defaults, and why

You can change each one per project in `Brain/project.json`. [brain/SETTINGS.md](brain/SETTINGS.md) has every setting.

| Default | Why | Change it |
|---|---|---|
| **You approve first.** Agents start only work that you asked for or approved | Agents find work faster than you can judge it. You keep the direction and the cost | `approval_before_start`: `false` |
| **No comments in code.** Scripts consist solely of code, and a check stops new comments | A comment costs tokens each time it is read, and becomes wrong when the code changes while nothing checks it. Agents trust it and make mistakes. Clear names say the same and stay true | `guards.comments`: `false`, or `--allow-comments` with `init` |
| **Claim before you change.** One agent per item and per file; an edit of a file that another agent claimed is refused | Agents do not see each other's conversations, so this prevents double and lost work | `guards.claims`: `false` |
| **Live between computers.** Claims and the backlog go through the Git remote of your project at once, without a commit | Two people otherwise do the same work twice. It needs no server and no extra account. Everyone who can read the remote can read the backlog | `share_live`: `false` |
| **Skill first.** An agent is stopped once when it starts work without reading the skill for it | A skill that nobody read has no use | `guards.skills`: `false` |
| **No double code** (on with the pack `coding`) | A copy is repaired in one place and stays wrong in the other | `guards.duplicates`: `false` |
| **Look for best practices each month.** A session then puts a short search on the backlog; a model that is new in the project gets a check at once. Changes are proposed to you | Models change every few months, and old advice can make a new one worse | `best_practices_days`: `0` for never |
| **An autonomous run asks first, once.** Before it starts, the agent asks whether it may spend money, publish, delete what cannot be recovered, add dependencies or change rules | Nobody is asked during the run, and these are hard to take back | `autonomous`: `allow`, `allow: <limit>` or `wait` for each |
| **Chat pictures are not saved** | They take room and can be private | `save_images`: `true` |
| **Pushing asks first** | A push is visible to others and hard to take back | Table "Permissions" in `Brain/PROJECT.md` |
| **Somebody else than the maker reviews** | A maker overlooks its own mistakes | Your own rule in `Brain/PROJECT.md` |
| **Rules say what to do**, not what is forbidden | The makers of the models advise it: a clear action leaves less to guess | A style, only advised by `doctor` |

## What it does

- **Backlog with claims.** See who works on what, give an item to an agent, and add the skills that it needs. A new item that looks like an existing one is pointed out. `brain.py waiting` lists what needs your yes.
- **Order and proof.** An item can wait until another is closed (`--after`), and can say what must be seen before it closes (`--done-when`).
- **Commit check for every agent.** A commit that holds files claimed on another computer, or files of two agents at once, is stopped. This also works for agents without hooks.
- **Autonomous mode.** Say "do this autonomously", and the agent works without questions until your tasks are done. Say "keep going by yourself", and it then looks for more useful work until you stop it. An end time is possible with both. You get a report at the end.
- **Code map.** `brain.py map` shows where code is and what uses it, for about twenty languages. It makes the map from your own project and renews it at each use, reading only changed files. An agent then reads some lines instead of whole files, which saves tokens. `map --view` makes a page for people.
- **Memory.** `brain.py recall <words>` searches decisions, lessons, finished work and commits, and gives short hits with the place to read more.
- **Affected tests.** `brain.py tests` finds and runs the tests that a change can touch, and remembers what passed.
- **Guards of your own.** Protect a speed-up, forbid a slow way, or keep parts of the code apart, with one line in the settings.
- **New computer.** The Brain tells what is missing to work on the project, and installs it after your yes.
- **It keeps up.** A model, client or tool that was not seen before gets a "fit check" on the backlog, and a refresh against current best practices becomes due from time to time.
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

## Update a project, and learn from it

When this folder has a newer version than your project, the agents there tell you.

```
git pull
python install.py update "path/to/your/project"
```

What the project changed stays, and so do your settings. When both sides changed a file, yours stays and the new one is put in `Brain/.update/` for an agent to join; then run `install.py resolved`.

```
python install.py learned "path/to/your/project"
```

This shows what a project learned, so that you can bring the good parts back here for all projects.

A project with an older Brain of its own takes the parts over by hand: [PORTING.md](PORTING.md).

## Limits

- Live sharing needs a Git remote where every participant may push. Without network an agent refuses to claim, unless it uses `--offline`; then the first claim that reached the remote wins.
- Another computer sees a change of the backlog when an agent there runs a command, gets a message or edits a file (checked at most once per one or two minutes). The claim itself always asks the remote.
- Claude Code and Codex have hooks that refuse a wrong edit. Other clients follow the written rules and use `brain.py hello`; only the commit check stops them. A hook does not see every change that a shell command makes to a file.
- The code map links by name. It is a good first list, no proof.

## This repository

`brain/` is what every project gets, `packs/` the extras, `entry/` the files with which a client finds the Brain, `tests/` the checks (`python tests/run.py`; GitHub runs them on Windows, macOS and Linux after each push).

## License

[MIT](LICENSE): use, change and share it freely, and keep the copyright notice in it.
