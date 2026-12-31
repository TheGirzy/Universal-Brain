# Keeping work fast and cheap

The `optimizer` ([role](roles/optimizer.md)) finds what costs more time or tokens than it should, fixes the cause without a loss of quality, and keeps the Brain current and small. It is a separate agent, because a maker does not see the cost of its own habits. Run it when the owner asks, or on a schedule that the owner chose (twice a month is enough for a busy project; a client with scheduled tasks can start it).

## Steps

1. **Start.** Read the last rows of [tests/OPTIMIZER-LOG.md](tests/OPTIMIZER-LOG.md). For each change made then: did the number move, and did quality hold? Take a change back when it did not help or when it cost quality.
2. **Measure.** `python Brain/tools/brain.py report --days <n>` gives cost, time, errors and context per role, session and tool for Claude Code. For other clients use what they report themselves. Add the time of the checks and the size of what every session loads. Prices are list prices: a measure to compare, not a bill.
3. **Choose** at most three causes: the largest avoidable cost. A high cost can be right for hard work. Subtract time in which an agent waited for the owner.
4. **Find the cause** in the records before you change anything. Usual causes: a session that carries a large context through many small steps, large command output, repeated work, errors that come back, a rule that asks for more than its use, tools and connectors that load without being used.
5. **Fix** it, inside the limits below.
6. **Outside news**, once a month: the sections below.
7. **Check and record.** Each change gets a check that shows the gain and that quality held. The reviewer looks at it. Add a row to the log and report.

If nothing is worth a change, say so and stop: no change is a good result.

## What it may change

This becomes a standing approval when the owner starts this role for the first time. It is the exception to "a changed rule needs the owner's approval", for this role only.

In the core of the Brain (the files that updates replace) nobody changes anything here: what would be better there goes to the owner, with the numbers, for the Universal Brain. "Itself" is about what this project added: PROJECT.md excepted, its own skills, roles, `THIS-PROJECT.md` files, scripts in `Brain/own/` and lessons.

| Does it itself | Asks the owner first, with the numbers |
|---|---|
| Make a tool, hook or check faster or its output shorter, with the same verdict on the same input; repair a fault in it, with a test that failed first | Remove, skip or loosen a test, review, guard, budget or evidence requirement |
| Merge doubles, shorten, correct what is out of date, move text to where the work starts | A new rule, guard or hook, or a rule with a different meaning |
| Remove a rule that is proven to have no use: its subject is gone, or its retest in [WORKAROUNDS.md](WORKAROUNDS.md) shows that the problem is gone | Change or remove a decision or rule of the owner, or anything about security, credentials, Git safety or the limits of this role |
| Remove text that an agent finds by itself | The model or effort of a role, a new version of a tool, plugins, connectors, settings, permissions |

When both columns fit, the right one wins. PROJECT.md stays as the owner wrote it. The work of the project itself is outside this role: a finding there becomes a backlog item. Records of sessions hold private text: it stays in those records, out of the Brain, commits and searches.

## Keep the Brain small and current

- What every session loads (entry files, RULES.md, PROJECT.md, descriptions of skills and roles, tools of connectors). For each part: does every task need it, and would an agent make a mistake without it?
- Skills of plugins and connectors: a client lists the skill descriptions of everything that is switched on, in each session and each helper, and shortens them when the list grows too long. Compare that list with what the project uses, and name to the owner the plugins and connectors to switch off for this project. That is their decision.
- `python Brain/tools/brain.py due` and `doctor`: do the retests that are due. `doctor` tells when the rules that every session loads grow too long.
- [LESSONS.md](LESSONS.md): move what came back to a skill, rule or guard; remove what is no longer true.
- `python Brain/tools/brain.py skill-report`: a skill where agents are often stopped needs a clearer description. A skill that nobody used in months can go; propose `skills_off` for one of the core.
- In a project with code: `python Brain/tools/brain.py lint --audit` for linters and rules that fit, and `python Brain/tools/brain.py tests --audit`. Code without tests, tests without a subject and tests that are switched off become backlog items.
- Rules that contradict each other or that agents do not follow. A rule that must always hold belongs in a guard: propose that.

## Outside news

Two moments bring an agent here, also one that is not the optimizer: the backlog item "Look up current best practices", which a session adds each month (`best_practices_days`), and a new model or client ([WORKAROUNDS.md](WORKAROUNDS.md), "When something is due").

1. Read the sources below for the makers of the models and clients in [CHANGELOG-ENV.md](CHANGELOG-ENV.md), on the page itself.
2. Compare with our rules: which rule does the advice contradict, which one is no longer needed, and what is missing?
3. Propose each change to the owner by [CHANGING-THE-BRAIN.md](CHANGING-THE-BRAIN.md), with the source. Only a change with a yes goes in.
4. Add a row under "News" in [tests/OPTIMIZER-LOG.md](tests/OPTIMIZER-LOG.md), also when nothing was found, and close the item with a summary that starts with "Best practices": all computers then count from that day.

Start from the last date under "News" in the log. Read only what is newer, for the clients and tools that this project uses ([CHANGELOG-ENV.md](CHANGELOG-ENV.md)). Keep an item only when you can name the rule, workaround or tool of ours that it touches.

| Subject | Where |
|---|---|
| Claude Code | https://code.claude.com/docs/en/changelog and https://code.claude.com/docs/en/costs |
| Claude models and prices | https://platform.claude.com/docs/en/release-notes/overview and https://platform.claude.com/docs/en/about-claude/pricing (a new price goes in `Brain/own/prices.json`, in the form of `Brain/tools/prices.json`) |
| Codex | https://learn.chatgpt.com/docs/changelog |
| Gemini, Antigravity | https://aistudio.google.com/docs/changelog and https://antigravity.google/docs |
| Advice for rules and agents | https://code.claude.com/docs/en/best-practices, https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/overview and https://learn.chatgpt.com/docs/agent-configuration/agents-md |
| Tools of this project | The release pages that [PROJECT.md](PROJECT.md) names |

## Report to the owner

Short, the most useful first: what cost too much and why, what was changed with the number before and the number that you expect, what was removed, what news matters, and what could not be checked. End with one question at most.
