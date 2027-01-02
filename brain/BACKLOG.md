# Backlog: what is open and who works on it

Only open items. Finished ones are in [BACKLOG-DONE.md](BACKLOG-DONE.md). Use the command: it takes the next id, checks the claims, fills in the time and locks the file. Put texts in single quotes. `python Brain/tools/brain.py`:

| When | Command |
|---|---|
| What can I take? | `next --agent <you>` |
| Something new | `add --type bug --priority low --summary '...' --where '...' --by <you>`, with `--approved` when the owner asked for it. People can add it in the Hub |
| The owner says yes | `approve <id>` |
| The owner wants another type, priority, state, text or order | `change <id> --type bug --priority high --state 'on hold' --reason '...'`, also `--summary`, `--where`, `--done-when`, `--to`, `--above <id>` or `--below <id>`; people do it in the Hub |
| It can only start after others | `add ... --after B012`, or `assign <id> --after B012 B013`; `--after none` ends it |
| It may only close when something is seen | `add ... --done-when '...'`; `done` then needs `--checked '<what you saw>'` |
| Give it to an agent, with skills | `assign <id> --to codex --skills test-design,architecture` |
| Start, and claim the files | `start <id> --agent <you> --files 'src/login/**' docs/login.md` |
| More files | `files <id> --agent <you> <paths>` |
| Finished | `done <id> --agent <you> --summary '...'`, also `--result dropped` or `--result 'kept as feature'` with `--reason '...'` |
| Was this idea dropped before, and why? | `dropped <words>` |
| Not finished | `stop <id> --agent <you> --left '...'` |
| Who does what | `active` |

- One row per item, all cells filled. Search both files for a duplicate first. Say how to repeat a bug, or that you only read it. Long details go in `Brain/work/<task-id>/`.
- `For` is `anyone` or an agent, with the skills to read in brackets. `codex` also fits `codex-1`.
- `kept as feature` is the owner's decision: that behaviour stays as it is, and needs no new report.
- Commit both backlog files together. The commit check refuses a wrong row, or a row that disappeared.
- Before a `git pull`: commit both backlog files. After it: `live`, then `check`. Two items that met with one number are both kept, and you hear the new number.
- To open a closed item again: put its row back with a new state, for example `approved (<date>)`, and remove its line from the closed list. After `live --repair`, look at `active`.

| State | Meaning |
|---|---|
| `open` | Not approved yet, nobody works on it |
| `waits for owner` | Needs a decision of the owner first |
| `approved (YYYY-MM-DD)` | The owner said yes, not started |
| `in progress (<task-id>, <agent>, YYYY-MM-DD HH:MM)` | This agent works on it. Leave it alone |
| `on hold (reason)` | The owner does not want it now |

## Open items

| Id | Type | Priority | State | Summary | Where | For | Added | By |
|---|---|---|---|---|---|---|---|---|
