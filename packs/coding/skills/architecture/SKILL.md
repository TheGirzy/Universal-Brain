---
name: architecture
description: Keep code easy to change - one job per part, clear borders, features that can be removed. Use before you design or change the structure of code, add a class, module, service or dependency, touch a large file with many jobs, or review such a change.
---
# Architecture

Goal: a change stays in one place, and removing one feature does not break the rest. In an existing project its own structure comes first: follow it, and propose a better one instead of mixing two.

## Rules

1. **One job per part.** Name the job of a class or module in one short sentence without "and". Judge jobs, coupling and who changes the state: a long file is only a reason to look.
2. **Decisions apart from the outside world.** Rules and calculations are plain code without framework, network, database or screen, so that a fast test can prove them. Thin adapters do the rest.
3. **Features talk through contracts:** a small interface, an event, or data. Contracts are the only route between features: internals stay private, and shared state goes through its owner. A part receives everything it needs from its caller.
4. **A missing feature degrades,** and the others keep running.
5. **One owner per state.** Others ask the owner to change it. Only the owner raises its events.
6. **Layers go one way.** A layer names only itself and lower ones. Write the layers of this project in `MAP.md` beside this file.
7. **Outside values are checked at the border** by the side that has the authority: the server.
8. **An abstraction comes when it is needed.** An interface or base class needs a second use, a test that needs it, or a part that must be removable. When behaviour differs per kind, use one part per kind instead of a growing list of conditions.

## When you find a tangle

- Outside your change: a backlog item, type `architecture`, with the reason that it matters. Go on.
- Your change must go through it: first take out the job that you need, without a change of behaviour and with a test that pins the present behaviour; then make your change. If that is too large, ask the owner.

**Take a job out safely:** a test for the present behaviour → move one job to a new part with a clear name → the old part calls the new one → tests → remove dead code. One job per commit. Keep public names, saved data and stored references as they are, or migrate them on purpose.

## Guards

Rules that a script can check belong in the project's own linter (forbidden imports, layers, cycles) and in `checks` in `Brain/project.json`. `duplicates` in `guards` stops new copies at the commit; a pair that must stay goes in `Brain/duplicates-allowed.txt` as `file | other file | reason`. No script counts jobs: maker and reviewer judge that.
