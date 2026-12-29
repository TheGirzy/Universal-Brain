# Working on the Universal Brain itself

This repository is the source. A project gets a copy through `install.py`. Read [README.md](README.md) first.

- `brain/` goes to every project, so it holds only what is true for every project, engine and client. Knowledge for one kind of work belongs in `packs/<name>/`.
- A pack has `pack.json` (`name`, `description`, `detect`, and if needed `with`, `guards`, `watch`, `instead`, `seed`), `skills/` and `roles/`. A skill folder has the same name as its skill.
- Files in `SEEDS` in `install.py` are given once and then belong to the project. An update leaves them as they are.
- Python standard library only, 3.10 or newer; Windows, macOS and Linux. Scripts consist solely of code (`brain/RULES.md`, rule 1).
- Word each rule positively: the action or state that you want ([brain/CHANGING-THE-BRAIN.md](brain/CHANGING-THE-BRAIN.md), "Word it positively"). A test checks it.
- Write what a model can or cannot do as a test ("Can you hear? Try ..."), so that it stays true for newer models. A rule that exists only for a limit of today gets a label and a retest in [brain/WORKAROUNDS.md](brain/WORKAROUNDS.md).
- Write in simple English, and short: every line in `brain/RULES.md` costs each session.
- Run `python tests/run.py` before each commit. A bug gets a test first.
- [README.md](README.md) is the page that people see on GitHub. When a default, a best practice, a command or the way to install changes, change README.md and [brain/SETTINGS.md](brain/SETTINGS.md) in the same commit, with the reason of the default. Tell the owner when the short description on GitHub ("About") no longer fits.
- Raise `VERSION` when projects should notice the change.

## Take something back

Run `python install.py learned <project>`. For each line decide: does it hold for every project (`brain/`), for one kind of work (`packs/`), or only there (leave it)? Remove names, paths and numbers of that project, and ask the owner before you add a rule. Private content of a project stays in that project.

A project with an older Brain of its own, that was not made by `install.py`, takes parts over with [PORTING.md](PORTING.md).
