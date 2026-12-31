---
name: pipelines
description: Turn work that comes back into one fixed pipeline with inputs, steps and a check, or change or repair one. Use when the same kind of export, conversion, import, report, batch or cleanup is done again, when you are about to write another throwaway script, or when the owner asks for a pipeline.
---
# Pipelines

A pipeline does work that comes back the same way each time: the same steps, with only the inputs changed. A script that each agent writes anew costs tokens, differs a little each time, and nobody tested it. (Checks and releases on a server are something else: skill `delivery-pipeline` of the pack `coding`.)

## Use one

- `python Brain/tools/brain.py pipeline` lists them, and `start` names one that fits your task.
- `pipeline show <name>` gives inputs and steps; `pipeline run <name> input=value ...` runs it. Add `--dry` to see the commands first.
- It nearly fits? Extend it with an input that has a default, so that earlier uses stay the same.
- It fails? Repair the cause in the pipeline itself, then go on with `--from <step>`. The next agent then has the repair too.

## When to make one

| Situation | Do |
|---|---|
| The work is done for the second or third time, and its steps are the same | Make a pipeline |
| It happens once, or you do not know the steps well yet | Do it by hand, and note in the task what the steps were |
| Each time needs judgment (taste, design, reading) | A skill. Put only its mechanical parts in a pipeline |
| The project has a tool for it already (npm, make, an editor command) | Use that. A pipeline may call it, to join several of them with a check |

An agent may make one without asking, and tells the owner in one line. The owner's yes comes first when a step spends money, publishes, deletes, or adds a dependency.

## Make one

1. `python Brain/tools/brain.py pipeline new <name> --about "<what it makes>. Use when <moment>."` makes `Brain/pipelines/<name>/` with an example that runs. Agents find it by the words in its name and description: use those of the owner.
2. Start from the way that worked last time, and take out what was special for that one time. That becomes an input.
3. Fill in `pipeline.json`:

```json
{
  "description": "Make all icon sizes from one picture. Use when an icon is added or changed.",
  "inputs": {
    "source": {"about": "the picture", "path": true},
    "set": {"about": "for which system", "choices": ["web", "app"], "default": "web"}
  },
  "steps": [
    {"name": "resize", "run": ["python", "{here}/resize.py", "{source}", "{set}"], "minutes": 5}
  ],
  "makes": ["build/icons/{set}/*.png"],
  "checks": [
    {"name": "sizes", "run": ["python", "{here}/check_sizes.py", "{set}"]}
  ]
}
```

| Part | Meaning |
|---|---|
| `inputs` | Only what really differs. `about` always; `default`, `choices`, `pattern`, `path` (exists inside the project) and `many` (may come more than once) when they fit. Wrong input stops the run before the first step |
| `steps` | In order; the first fault stops the run. `run` is a list, the program and then each argument apart, so that spaces and quotes in an input are safe. (Windows reads the arguments of a batch file such as `npm` again, so there a value with `&`, `%` or quotes is refused.) It starts in the root of the project; `{here}` is the folder of the pipeline. `minutes` is the most that a step may take (30) |
| `makes` | Files that must be there and be new after the run |
| `checks` | Commands that fail when the result is wrong |
| `needs_yes` | What cannot be undone, in words: `"puts the build online"`. The run then needs the owner's yes, each time |

## A good pipeline

- **It proves its result.** `makes` or `checks` is required. Check the content where you can, and see the check fail once on a wrong result.
- **It can run beside itself.** Two agents can start it at the same moment, so each run writes files that carry the name of its input.
- **It can run twice.** The second run gives the same result: it replaces its own output and adds nothing double.
- **It changes only its own output.** Sources stay as they were. Before many files change, a first step writes the plan (what will change), and a second one checks that plan.
- **It explains its faults.** A step says what is wrong and what to do, and ends with a code other than 0.
- **One source for values.** Settings come from the project, versions of tools are fixed.
- **It is small.** Steps that also make sense apart are two pipelines.

Then `pipeline check <name>`, one real run, and commit the folder. An independent reviewer looks at it like at other code. A pipeline that nobody needs any more goes, together with its scripts.
