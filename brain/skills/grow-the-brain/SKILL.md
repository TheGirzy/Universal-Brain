---
name: grow-the-brain
description: Make this Brain fit its project. Use for the first run in a new project, when the same mistake or question comes back, when a kind of work has no skill yet, when a new agent or model joins, or when the owner asks to teach the agents something.
---
# Grow the Brain

A new Brain knows how to work, not what this project is. It becomes as precise as the project needs by adding what real work taught, at the moment that it is taught. A rule without a real mistake behind it costs every agent tokens and attention.

## First run (when PROJECT.md says "Setup status: NEW")

About fifteen minutes, one time, by one agent. Claim it: `add --type research --priority high --summary 'Set up the Brain' --where Brain/PROJECT.md --by <you> --approved`, then `start`.

1. **Look.** Read the project's own documents, folders, settings and last commits. Fill in the Profile in [PROJECT.md](../../PROJECT.md) from what you see: only what every task needs and an agent would not find by itself. A study of rule files found that a general description of a project makes agents dearer and no better, and that its unusual habits and tools are worth writing down. In an existing project, its habits win over ours.
2. **Ask once.** One message with at most five questions that the project does not answer and that change how agents work: goal and phase, what agents may do without asking (also in an autonomous run: `autonomous` in the settings), language, quality that must be kept or improved, which agents take part. Give your proposal for each, so that "yes" is an answer.
3. **Settings** in `Brain/project.json` ([SETTINGS.md](../../SETTINGS.md) has all of them, with the reason of each default):
   - `checks`: the commands that prove the project works, `{"name": "tests", "command": "npm test", "on_commit": false}`. Put `on_commit` on true only for a check of a few seconds.
   - `watch`: tools whose new version matters, `{"name": "Godot", "file": "project.godot", "pattern": "config/features=.*?\"(\\d+\\.\\d+)"}`, or a list in a JSON file, `{"name": "Package", "file": "package.json", "path": ["dependencies"]}`.
   - `tests`: `{"command": "python -m pytest {files}"}` lets `brain.py tests` run only the tests that a change can affect.
   - `needs`: what a computer must have to work here, so that a second computer hears what is missing.
   - `guards`: `deletion` (keeps the project from being deleted), `claims` (files of others), `skills` (read the skill first), `comments` (scripts consist solely of code), `pipelines` (one pipeline in place of like scripts), `duplicates` (finds new copies of code or files), `tests` (new code comes with a test).
   - A project with code: run `python Brain/tools/brain.py lint --audit` and `python Brain/tools/brain.py tests --audit`. No pipeline while the project has a remote: give your advice on one (skill delivery-pipeline of the pack `coding`). For a game that is often only checks without the engine.
4. **Skills.** Are the packs right for this project? The owner adds one with the installer of the Universal Brain (`add-pack`). Keep only the skills that belong here.
5. **Starting backlog.** Add what you found that is open, broken or missing, as proposals.
6. Change the status line to `Setup status: READY (date)`, run `doctor`, and tell the owner in a few lines what the Brain now knows and what is still UNSET.

## While working

| You notice | Do |
|---|---|
| A mistake, a surprise, a correction by the owner | One line in [LESSONS.md](../../LESSONS.md). Already there? Raise "Seen" |
| "Seen" is 2 or more, or one time is already too much | Propose a form: a guard when a script can check it, else a line in a skill, else a rule |
| The owner decides something that holds for later | A row in [DECISIONS.md](../../decisions/DECISIONS.md) |
| The same steps or a like script for the second or third time | Make a pipeline ([pipelines](../pipelines/SKILL.md)) |
| The same explanation for the third time, or a kind of work without a skill that will come back | Propose a skill |
| A speed-up, fix or setting that a later change could undo without anybody noticing | Propose a `keep` entry in `project.json` |
| The same mistake, or a slow or outdated way, comes back in code | Propose a lint rule: a rule of the linter, or an `instead` entry with examples (skill `lint-rules` of the pack `coding`) |
| Parts of the code start to depend on each other in the wrong direction | Propose `layers` |
| The project has a standard of its own (style, architecture, tone, formula) that agents keep asking for | A project skill or document that shows it, with one approved example |

Propose means: tell the owner in one or two lines what happened, what you want to add and where. On a yes, follow [CHANGING-THE-BRAIN.md](../../CHANGING-THE-BRAIN.md).

## Make a project skill

1. Start from work that went well here: what did the maker know that a newcomer does not? Take the numbers, names and examples from the project.
2. Write when to use it, what good looks like, the few hard limits, the steps whose order matters, and the check at the end. Point to one approved example. Add what the owner rejected and why: that teaches more than praise.
3. Add a `trigger.txt` when a file, tool or command shows that this work starts.
4. `sync`, `doctor`, then let a fresh agent do a small task with it.

Example of the growth: "the model looks stiff" (lesson) → twice (rule: compare with an approved model) → a skill with a construction method, a capture sheet and a separate art review.

## Divide the work

When the owner asks to divide work: split it so that no two items need the same files, and record which one must come first with `--after`. One item is one result that can be checked by itself and fits in one session; write how to see that it is ready with `--done-when`. Start with three to five agents: more of them cost more to keep apart than they win. For each item, `add` or `assign` it with `--to` the agent that fits (table Agents in PROJECT.md) and `--skills` the skills to read. Judge an agent by results here (reviews, [tests/MODEL-RESULTS.md](../../tests/MODEL-RESULTS.md)); its name says little. A review goes to another agent than the maker.

## Join an update

The Brain updates itself from its source, and joins changes on different lines. When this project and the new version changed the same lines, the text of the project stays and an item "Join the Brain update" is on the backlog.

The way that needs the least work later is to give your own text its own place (Core and own, below) and take the new text as it is.

1. `python Brain/tools/brain.py update --conflicts` puts the new texts in `Brain/.update/`, at the same path.
2. For each: keep what the project decided, and take over what is new or repaired. When they contradict each other, the project wins; name the difference to the owner.
3. `sync` and `doctor`, and repair what they name. Then `python Brain/tools/brain.py update --resolved`, which closes these files again, and commit everything together.

Tools of the Brain only work together as one version. When a tool that this project changed clashes with the new one, the new one is used and the one of the project is kept in `Brain/work/brain-update-<version>/`. Compare them: most differences are in the new version already, or fit in a setting ([SETTINGS.md](../../SETTINGS.md)) or an own script in `Brain/own/`. Tell the owner what is left, so that it can go into the Universal Brain. (With `auto_update` on `false`, an update that clashes is taken back, and `update --take` does the same as above.)

## Core and own

The item "Move own changes out of the core of the Brain" means that this project changed files that updates replace, from before the core was protected. `python Brain/tools/brain.py doctor` names them. The updates keep working meanwhile; moving the changes makes that no text ever has to be joined again.

1. `python Brain/tools/brain.py update --original` puts all of them back as they came, and the texts of the project in `Brain/work/brain-own/`. Add file names to do only those.
2. Compare each pair. What the original says too can go. What is left goes to its place in [CHANGING-THE-BRAIN.md](../../CHANGING-THE-BRAIN.md), step 3: for a skill `THIS-PROJECT.md` and `trigger.own.txt` beside it, for a role `Brain/roles/this-project/<role>.md`, for a rule [PROJECT.md](../../PROJECT.md), for a script `Brain/own/`. An own script that `doctor` names in `Brain/tools/` moves there too, with the places that call it.
3. `sync`, `doctor`, and commit. Let a reviewer check that every rule and fact of the project is still there.

## A new agent or model joins

It reads the entry file and runs `hello`; the Brain then plans a fit check by itself ([WORKAROUNDS.md](../../WORKAROUNDS.md)). Add the agent to the table in PROJECT.md when the owner wants to give it its own kind of work.
