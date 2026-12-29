# This project (owner controlled)

Setup status: NEW

The owner's facts and rules. They win over everything else in the Brain. An agent changes this file only on the owner's request, or during the first setup with the owner's answers. `UNSET` means: find it in the project, or ask when a decision depends on it. Write down only what the project shows or the owner said.

## Profile

| Field | Value |
|---|---|
| Project | UNSET |
| Goal, and for whom | UNSET |
| Kind of work (code, design, game, text, a mix) | UNSET |
| Phase (idea, prototype, live) and what may break | UNSET |
| Owner | UNSET |
| Language: conversation / files / what users see | UNSET |
| Main tools, platforms and versions | Detect |
| Where things are (source, assets, documents) | Detect |
| How to run, build and check it | Detect; commands in `project.json` under `checks` |
| Quality that must be kept or improved (speed, size, accessibility, style) | UNSET |

## Permissions

| Action | Allowed |
|---|---|
| Start work that the owner did not ask for | No: put it on the backlog. In an autonomous run that the owner asked to keep going: yes, as its skill says |
| Commit | Every agent, its own files, after the checks |
| Push the current branch | Ask first |
| Merge, tag, release, delete a branch, publish | Only on the owner's explicit request |
| New dependency, paid service, or account | Ask first |
| Lead agent that divides work and settles conflicts | None: the owner |

## Agents

Who works here and what they are good at. `assign` uses these names. Leave it empty when every agent may do everything.

| Agent | Client and model | Use for | Not for |
|---|---|---|---|

## Rules of the owner

-
