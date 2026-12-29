---
name: task-workflow
description: Steps and gates for every change to the project, in code, design, text, assets or a mix. Claim, specify, build, review, integrate and report, at the size of the change. Use at the start of any task that changes something.
---
# Task workflow

The goal: the owner gets what they asked for, proven by evidence, without damage to the work of others. How you reach it is your decision; the gates are fixed, because nothing else protects the shared project.

## Size first

| Size | Examples | What it needs |
|---|---|---|
| Small | A typing error, one value, a local repair without risk | Claim, make, one check, done |
| Normal | A bug, a feature, a screen, a chapter, an asset | All gates; the spec is a few lines |
| Large | More than one session, a shared system, saved data, security, money, a new look | All gates with the full template, in steps that each leave a working project |

When unsure, take the larger one.

## Gates

| Gate | Must be true before you pass it |
|---|---|
| Claim | The item is yours and holds your files (`start <id> --files ...`). Nobody else works on the same thing |
| Spec | Outcome, scope, assumptions and measurable checks are in `Brain/work/<task-id>/SPEC.md` ([specification](../specification/SKILL.md)) |
| Build | The checks pass, and you read your own result |
| Review | One independent reviewer passed the finished change ([verification](../verification/SKILL.md)) |
| Integrate | Only your own reviewed files are committed ([git-integration](../git-integration/SKILL.md)), the item is closed with `done` |

## Think before you build

1. **Outcome:** what is asked, what is there now, what is not part of it.
2. **Research:** what exists already in the project; the official source for what is new to you or can have changed. Copy only work whose licence you know and that allows it.
3. **Assumptions:** tell them to the owner before you build. Ask only when an unclear point changes the outcome, the cost or something that cannot be undone.
4. **Minimum:** the smallest change that does it.

## Build

- Know what is already broken before you start, and report it separately.
- For a bug or testable behaviour: see the check fail for the right reason, then make it pass. For work that is seen, heard or read: look at the real result in its real place, at the size and distance at which people meet it.
- Read the skills that `start` named, each when its part of the work begins. If none fits and this work will come back, note that for [grow-the-brain](../grow-the-brain/SKILL.md).
- Stay in scope. What you find beside it goes on the backlog.

## Helpers

The reviewer is always a separate agent. All other delegation is your choice. Give a helper the spec, the allowed files and the reason; it works under your claim. One agent at a time writes in a file. A client without helper agents runs a role in a new session.

## When checks fail

- Find the root cause, correct it, then repeat every check that the correction can affect. The spec and the checks stay as strict as they were: a pass comes from repairing the work.
- Three or more failures in the first formal pass: find and record the shared cause first, then repair it at that place.
- Stop and report when the same cause survives two rounds, after three rounds in total, at a serious security or data risk, or when a required tool or decision is missing. Go on with the parts that do not depend on it.

## Records and report

`STATE.md` lets another session, of any client, resume: decisions, paths, evidence, what is open. Update it at milestones and before a pause. On resume, read it with the spec and the present files, and continue from the last step with evidence. Templates: [SPEC](templates/SPEC.md), [STATE](templates/STATE.md), [REVIEW](templates/REVIEW.md).

Report to the owner: the outcome, the checks with their numbers, the review, what is committed or pushed, and what is open or unverified. When the owner must see or try something, end with a few numbered steps in plain words: where to go, what to do, what is good, what would be wrong.
