---
name: specification
description: Write a short specification before a normal or large change, with outcome, scope, assumptions, risks and measurable checks, so that maker and reviewer agree on what done means.
---
# Specification

Use the [template](../task-workflow/templates/SPEC.md); for a normal change a few lines are enough. Base it on what is really in the project, and mark each assumption.

- **Outcome:** the owner's request, the present and the desired result, the cases where it can go wrong, and what is not part of it.
- **Assumptions:** and each unknown that matters with its answer. An open one marks the spec BLOCKED.
- **Checks:** as many as the risk needs. Each has an expected result and a way to show it.

| The work | Good checks |
|---|---|
| Behaviour of code | A test that fails first; for a bug, the way to repeat it |
| Something people see | Captures in the real place at fixed sizes and states, next to an approved reference |
| Text | Facts against their source, a reader who answers questions from the text, length, terms |
| A model, sound or other asset | Measured limits (size, length, budget) and a look or listen in the real place |
| What only a person can judge | One concrete question for the owner or a test person, with what is good and what is wrong |

- **Parts and owners:** what gets which job, and what must be cleaned up first. Each part keeps one job after the change.
- **Large work:** split it into steps that each leave a working project and have their own checks, review and commit.

Fix the checks before you build. Only a change of scope that the owner approved alters them afterwards.
