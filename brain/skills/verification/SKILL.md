---
name: verification
description: How one independent reviewer judges a finished change, with evidence, before it is integrated. Defines what fails, the result values and the correction rounds. Read it as reviewer, and before you ask for a review.
---
# Independent verification

One review of the finished change, by an agent that did not make it, if possible of another model: a different model finds other mistakes. Steps in between go without a review; a very large task may review each complete milestone. Give the reviewer only the task folder and the paths, and keep your opinion of the result to yourself.

## What is judged

1. **It does what was asked:** each check of the spec, the cases where it can go wrong, and only what was asked.
2. **It is safe:** nothing is lost, leaked or opened. For software: who may call what, checks on outside values, secrets, saved data, dependencies. For content: private data, rights and licences, claims without a source.
3. **It fits:** it uses what exists, one job per part, values from their one source, and the skills for this kind of work are followed.

Result FAIL: a check without evidence that is called passed; a clearly smaller correct version exists; a copy of something that exists; a check that was weakened; created code without a test and without a stated reason; a test left behind for something that is gone; a change outside the scope or in files of another claim. A matter of taste is a note, not a failure, unless a skill or the owner made it a rule. Ask only for work within the scope.

## Results

- Each check gets `PASS`, `FAIL`, `N/A` or `UNVERIFIED`, with evidence. A failure names the exact place, the severity and how to repeat it.
- `UNVERIFIED` on a required check stops the integration. `N/A` needs a reason.
- The evidence belongs to one version (commit or file hashes). When a file changes afterwards, the reviewer looks at the changed part and what it can affect.
- What only the owner can judge is prepared for the owner: one page or a few steps, with a recommendation.

Correction rounds and when to stop: [task-workflow](../task-workflow/SKILL.md), "When checks fail". Give the maker the exact finding.
