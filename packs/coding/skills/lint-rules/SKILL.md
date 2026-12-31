---
name: lint-rules
description: Decide on, set up, connect or repair a linter, formatter or type check, and write lint rules of the project itself. Use when a project with code has no linter, when the same mistake comes back in code, when lint findings stop a commit, or when the owner wants a rule enforced.
---
# Lint rules

A lint rule is a rule that a program checks. A written rule depends on an agent that reads and follows it; a lint rule stops each agent and person in the same way, names the line, and costs no tokens in a session. So a rule that a program can judge belongs here, and a rule that needs judgment stays in text or with the reviewer.

`python Brain/tools/brain.py lint --audit` shows what is connected and what this project could set up.

## Is it useful here?

| Situation | Advice |
|---|---|
| The project has a linter already | Connect it, always: its rules then hold for every commit |
| Code that lives on, by more agents or people, without a linter | Propose the usual linter of the language, with its recommended rules. A new tool needs the owner's yes |
| The same mistake or outdated way for the second time | One own rule (below) |
| A border between parts of the code | `layers` in `Brain/project.json` |
| Behaviour: does it calculate, save or show the right thing? | A test ([test-design](../test-design/SKILL.md)) |
| Taste, naming that needs thought, design | The reviewer or the owner |
| An experiment that goes away soon, or a project without code | Leave it out |

Tests and lint find different faults, so a project that lives on has both. For lint the start is cheap: do that first. Tests come with each change.

## Connect a linter

1. Read the official page of the tool for the version that this project uses. Fix that version in the project's own dependencies, and add the tool to `needs`, so that each computer can install it.
2. Start with the recommended rules. Take rules that find faults before rules of taste; leave layout to a formatter.
3. Add an entry to `lint` in `Brain/project.json`. `{files}` becomes the changed files that fit:
   `{"name": "Ruff", "files": ["**/*.py"], "command": "ruff check --force-exclude {files}", "fix": "ruff check --force-exclude --fix {files}"}`
   `in` names a folder with its own settings, such as `web`; the command then runs there. A command without `{files}`, such as Clippy, judges the whole folder, also the open work of others: use `{files}` where the tool can.
4. Warnings pass in most tools: set a rule that matters to "error".
5. Plant one fault, see the commit stop, and take the fault out.
6. The project has CI? Run the same command there.

From then on `brain.py lint` checks your changes, `--fix` repairs what the tool can, and a commit with findings is refused (`guards.lint`).

## An old project with many findings

New findings stop, and the old ones go step by step. The commit check looks at whole files that change, so give the old findings a place first:

| Tool | Way |
|---|---|
| ESLint 9.24 or newer | `eslint --suppress-all` writes the old findings to `eslint-suppressions.json`; commit it, and tidy it with `--prune-suppressions` after a repair, because ESLint fails on leftovers. It holds only rules on "error" |
| golangci-lint | `--new-from-rev=HEAD` shows only new findings |
| Others | Start with the few rules that matter most, or name old files in the settings of the tool (for Ruff `per-file-ignores`), and make that list shorter each time |

A large automatic repair is a commit by itself, made while nobody else has those files claimed.

## A rule of the project itself

First look whether the linter has the rule: a setting is better than own code. Otherwise add an entry to `instead`; it needs no tool and works for every language:

`{"id": "no-print", "files": ["src/**"], "pattern": "\\bprint\\(", "use": "use the log, so that a user can switch it off", "bad": ["print(x)"], "good": ["sprint(x)"]}`

- Only new uses are stopped, so an old project can start at once.
- `use` is the message that the next agent reads: what to do, and why.
- `bad` and `good` are examples. `doctor` checks that the pattern finds each of `bad` and none of `good`.
- It reads text, so choose a pattern that is hard to hit by chance. When the rule must understand code, write it for the linter (ESLint, Roslyn and others can load own rules) or as a script in `Brain/own/`, started by `checks`.
- A new rule needs the owner's yes; a request of the owner is that yes.

## A finding stops you

1. Repair the code. The rule stays as strict as it was.
2. The rule is wrong for this place? Write the exception in the settings of the tool, for that one path, with the owner's yes. An exception in a comment is a comment, so the check on comments stops it (rule 1).
3. The rule is wrong more often than right? Propose to change or remove it. A rule that everybody works around costs more than it gives.

## Enforce tests

- `guards.tests` refuses new code that no test reaches. On with this pack.
- `tests.command` tells how to run them, with `{files}` for only the tests that a change can touch.
- `tests.on_commit: true` runs those before each commit. Useful when they take less than about a minute; slower ones run in CI ([delivery-pipeline](../delivery-pipeline/SKILL.md)).
