# Brain: how agents work in this project

The one place where any agent, of any company or model, finds how to work here. Plain Markdown plus small Python tools without dependencies. The Brain starts general and grows with the project: what is learned here stays here.

## What to read

1. [RULES.md](RULES.md) and [PROJECT.md](PROJECT.md), always. PROJECT.md is the owner's: it wins.
2. The few skills for your work: `python Brain/tools/brain.py skills <what the work is>`. All of them, for people: [skills/INDEX.md](skills/INDEX.md).
3. For a subject that the owner may have settled, search [decisions/DECISIONS.md](decisions/DECISIONS.md).

## Where things are

| You want to | Go to |
|---|---|
| Change something in the project | [task-workflow](skills/task-workflow/SKILL.md) |
| See what is open, claim work, see who does what | [BACKLOG.md](BACKLOG.md), and `python Brain/tools/brain.py active` |
| Change an item, when the owner wants it | `python Brain/tools/brain.py change <id>` with `--type`, `--priority`, `--state`, `--summary`, `--where`, `--done-when`, `--to`, `--above` or `--below`; people do it in the Hub |
| Look up an idea that was dropped, and why | `python Brain/tools/brain.py dropped <words>` |
| Drop an item, or delete it, when the owner wants it | `done <id> --result dropped --reason '...'` keeps the idea for later. `python Brain/tools/brain.py delete <id>` removes its text for good |
| Know what was done, decided or learned about a subject | `python Brain/tools/brain.py recall <words>` |
| Find code and what uses it, without reading files | `python Brain/tools/brain.py map <name, file or folder>`, `map --ask <question>`, `map --show <name>` for its code only, `map --path <from> <to>`; people see it in the Hub |
| Show people the work, the code map, the knowledge and the settings | The Brain Hub: `python Brain/tools/brain.py hub`, or open `Brain/Hub.html` |
| Bring this Brain to the newest version | It does so by itself; now: `python Brain/tools/brain.py update` |
| Do work that comes back the same way each time, or make a pipeline for it | `python Brain/tools/brain.py pipeline`, and the skill [pipelines](skills/pipelines/SKILL.md) |
| Check the code with the linters and own rules, or see what could be set up | `python Brain/tools/brain.py lint`, and `--audit` |
| Know which tests a change can affect, and which are missing or out of date | `python Brain/tools/brain.py tests`, and `--audit` for the whole project |
| Change a setting, or see its reason | [SETTINGS.md](SETTINGS.md) |
| See what is finished | [BACKLOG-DONE.md](BACKLOG-DONE.md) |
| Set up the Brain for this project, or teach it something new | [grow-the-brain](skills/grow-the-brain/SKILL.md) |
| Change a rule, skill, hook or process | [CHANGING-THE-BRAIN.md](CHANGING-THE-BRAIN.md) |
| Work without questions until a given time | [autonomous-mode](skills/autonomous-mode/SKILL.md) |
| Know what changed in models and tools, and what to test again | [CHANGELOG-ENV.md](CHANGELOG-ENV.md), [WORKAROUNDS.md](WORKAROUNDS.md), [tests/MODEL-EVAL.md](tests/MODEL-EVAL.md) |
| Find what makes work slow or expensive | [OPTIMIZATION.md](OPTIMIZATION.md) (role `optimizer`) |
| Know the lessons of earlier mistakes | [LESSONS.md](LESSONS.md) |
| Refresh an agent that is already working | [prompts/REFRESH-PROMPT.md](prompts/REFRESH-PROMPT.md) |

| Path | Content | Who changes it |
|---|---|---|
| `PROJECT.md`, `project.json` | The project, the owner's rules, settings of the tools | The owner, or an agent on the owner's request |
| `pipelines/` | Work that comes back, as fixed steps with inputs and a check | An agent, by the skill [pipelines](skills/pipelines/SKILL.md) |
| `own/` | Scripts of this project for the Brain, such as an own check | An agent, as a rule change |
| `skills/`, `roles/` | How to do one kind of work; who does it. `THIS-PROJECT.md` in a skill and `roles/this-project/` hold what is different here | [CHANGING-THE-BRAIN.md](CHANGING-THE-BRAIN.md) |
| `work/<task-id>/` | Spec, state, evidence and review of a task | The agent that holds the task |
| `tools/` | `brain.py` and the hooks. `python Brain/tools/brain.py -h` lists the commands | Only updates |
| `.state/` | Claims, code map and session data of this computer, not in Git. The backlog and claims are shared live through the Git reference `refs/brain/live` | The tools only |

Each document has one place, and the others link to it.
