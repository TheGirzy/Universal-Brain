# Changes

What is new per version, for the owner of a project. An agent shows the part that a project did not have yet.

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
