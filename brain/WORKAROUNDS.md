# Workarounds: rules that a new model or tool can make obsolete

Most rules are about the project and the owner. They do not age. The rules below exist only because of how a model or tool behaves today. Each one carries its label (for example `[W08]`) at the rule itself.

`python Brain/tools/brain.py due` lists what a new version has put in question. `doctor` finds a label without a row, or a row without a label.

## When something is due

A due item is no emergency and does not interrupt a task. A model that is new here, also after a switch during a session, gets a backlog item by itself; the agent that takes it does this:

1. **New model:** read the official guide of its maker for prompts and agents. Take the test set with it ([tests/MODEL-EVAL.md](tests/MODEL-EVAL.md)) and compare with the last results. Look for: rules that it does not follow, steps that it no longer needs, limits that it has and others do not, and statements in the skills about what a model can do that are no longer true for it.
2. **New client:** find out how it loads rules and skills, and whether it has hooks. Correct the entry files or the table in PROJECT.md when it does not reach the Brain.
3. **Workaround:** do its retest. Reproduce the old problem itself; that it "must be solved by now" proves nothing.
4. **Still needed:** update "Made for". **No longer needed, or something new is needed:** propose the change to the owner with the evidence, by [CHANGING-THE-BRAIN.md](CHANGING-THE-BRAIN.md).

The Brain serves the weakest model that works here. Remove guidance only when all of them can do without it, or move it to where only the weaker one reads it.

## When you add a rule for a model or tool problem

Add a row here and the label at the rule in the same change. "Made for" holds component names as in [CHANGELOG-ENV.md](CHANGELOG-ENV.md), with a version or the start of one (`2.1` covers every 2.1.x), separated by `;`. Only a rule with a retest belongs here.

| ID | Rule | Why it exists | Made for | Retest |
|---|---|---|---|---|
| W08 | Hand over from the tenth compaction | Summaries lose facts in long sessions | Claude model claude-opus-5-6 | In a session with ten or more compactions, ask five facts from its first part and compare them with the records |
| W10 | Changes of the Brain reach running sessions through a hook | Clients read the rule files only at the start of a session | Claude Code 2.1 | Change a rule file during a session without the hook and ask for the new text |
| W11 | Stubs in `.claude/skills` and `.agents/skills` that point to the Brain | Claude Code reads only the first folder, the other clients the second (2026-12-27) | Claude Code 2.1 | Read https://code.claude.com/docs/en/skills: does Claude Code read `.agents/skills`, or can the folder be set? |
| W14 | Hooks keep an autonomous run going, with our own task list and clock | A model ends its turn to report or to ask, before the work is done | Claude Code 2.1; Claude model claude-opus-5-6 | Read https://code.claude.com/docs/en/goal, then give one task list with an end time to `/goal` without our hooks and compare |
