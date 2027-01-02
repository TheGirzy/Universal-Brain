# Changes

What is new per version, for the owner of a project. An agent shows the part that a project did not have yet.

## 1.15.0

- Dropped items have their own column on the board. It is hidden; "Show dropped" opens it. An item keeps its whole text, its place and your reason, and "Bring back" puts it on the board again.
- Agents look up what was dropped with `brain.py dropped <words>`, and hear it when they add an idea that looks the same.
- A deleted backlog item is gone for good: its text leaves the backlog, the search of agents and the log of steps. Undo works for a few seconds. Drop an item to keep the idea.
- The code map shows a turning circle while it loads, searches or reads.

## 1.14.0

- A new code map in the Hub: all code as one picture to zoom into, with colours per part, most used or changed lately. Click a file to see its parts, what it uses, what uses it and the code. Ask a question, find the way between two parts, and see where agents work. New code appears by itself.
- For agents, less to read: `brain.py map --ask <question>`, `--show <name>` and `--path <from> <to>`. The map now knows who calls what.
- An agent that prints a whole long code file or searches the whole project gets the short answer of the map first. Switch: `guards.reading`.
- Delete backlog items, lessons, decisions, models, and your own skills, roles and pipelines in the Hub. You can put them back for 30 days. Skills of the Brain have a switch. For agents: `brain.py delete <id>`.
- On the board, "On hold" stands between "Approved" and "In progress". An opened item shows its whole text, and a text box keeps the height that you drag.
- Repaired: claiming many files in a large project took minutes, and now takes a moment. The map of large projects is much faster. The Hub keeps its address after an update.

## 1.13.0

- The Brain Hub has a new design, dark by default, with a switch to light.
- The backlog is a board. Drag cards between the stages and into the order in which agents take them, with Undo. It also works by touch and by keyboard. Click a card to change its text, place, finish line, category, priority, stage or agent, and to see its history. Add an item right in a column. The list is still there.
- A new page Agents shows each agent of any company: its model, its item, what it does now, its last steps and whether it needs you. It can give a notice on your computer. This costs no tokens. Switch: `track_agents`. In Codex, trust the new hooks once with `/hooks`.
- `Ctrl K` searches items, agents, settings, skills and lessons. Settings and Knowledge have a search. A finished item can be opened again as a new one.
- `brain.py change` also takes `--summary`, `--where`, `--done-when`, `--to`, `--above` and `--below`. The order reaches your other computers.

## 1.12.0

- The Backlog page of the Brain Hub has a button "New item": add work by hand, with category, priority, place and when it is finished. It warns when an open item looks the same.

## 1.11.0

- The backlog in the Brain Hub has buttons per category (bug, feature, ...), which work together with the stage and the search. Each button shows how many items it has.

## 1.10.0

- The backlog in the Brain Hub can be changed by hand: category, priority and stage of each open item. A change reaches other computers at once. Work of an agent asks first. For agents: `brain.py change <id>`.
- The backlog in the Hub is sorted by priority.

## 1.9.0

- Pipelines: work that comes back becomes fixed steps with inputs and a check, in `Brain/pipelines/`. `brain.py pipeline` lists, runs, makes and checks them. `start` names one that fits, and an agent that writes the third script for the same work is stopped once. Setting `guards.pipelines`, on by default.
- Lint rules: linters in `lint` run on the changed files and refuse a commit with findings (`guards.lint`, on by default; without entries it does nothing). `brain.py lint` runs them, `--fix` repairs, `--audit` says what fits the project. Own rules in `instead` can carry examples that `doctor` tests. Skill `lint-rules` in the pack `coding`. `tests.on_commit` is now a switch in the Hub.
- Protection against deletion: a command, patch or commit that deletes the whole project, its history, most of its files, the home folder or a drive is refused, also when somebody asks for it in the chat. Setting `guards.deletion`, on by default; only the owner switches it off.

## 1.8.0

- The core of the Brain (the files that updates replace) is protected while `auto_update` is on: an edit or commit that changes it is refused, with the place where the change belongs. So an update always fits.
- New places for what a project adds: `THIS-PROJECT.md` and `trigger.own.txt` beside a skill, `Brain/roles/this-project/` for roles, and `Brain/own/` for scripts. Agents read them together with the original, and they win.
- An automatic update no longer stops on tools that a project changed: the new tool is used, and the own one is kept in `Brain/work/` with an item on the backlog.
- The check whether a new version works here also holds on a busy computer: one slow part no longer switches it off, and it now tries an edit and a commit too.
- A project that changed its core earlier gets one backlog item to move those changes. `brain.py update --original` puts the originals back and keeps the own texts.

## 1.7.0

- Live backlog: two items that got the same number on two computers are both kept, also after a pull, a merge or a switch to another branch, and also when one of them is closed already. A rebuilt live backlog keeps the claims and closed items. A commit looks first at what other computers claimed a moment ago.
- Agents read only the skills that fit: `start` names at most three, and `brain.py skills <what the work is>` finds them. Switch a skill off with `skills_off`.
- The guards read the real content of files in Git LFS, and see scripts that are written through an engine tool.
- The layer check sees classes that are split over three or more files.
- When tools that a project changed clash with a new version, the update is taken back and names them, and `update --take` uses the new ones and keeps those of the project aside.
- New settings: `duplicates` (limits of the copy check), `not_ours`, `recall`, `work_folders`. A project can add its own questions to the model test in `Brain/tests/cases.json`.

## 1.6.0

- The Brain updates itself and keeps what the project changed. Switch: `auto_update`.
- The Brain Hub: one page with who works on what, what needs your yes, the code map, knowledge and all settings. Open `Brain/Hub.html`. Switch for opening by itself: `open_hub`.
- New code comes with a test (`guards.tests`, on with the pack `coding`). `brain.py tests --audit` finds code without tests and tests that lost their subject.
- A skill for CI/CD: whether a project needs it, and how.
- A project with a Brain of its own can switch to this one: `install.py adopt`.
