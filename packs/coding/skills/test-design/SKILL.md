---
name: test-design
description: Write, change or review automated tests that find real faults and stay fast. Use for every new or changed test, when a test is slow or fails now and then, or to choose between a test and a check by a person.
---
# Tests that find faults and stay fast

A slow test stops everybody, each time that its subject changes. A fast test that cannot fail is worth nothing. Both are faults of the test.

## Test or person

| The fault | Check |
|---|---|
| Crash, lost data, wrong amount, broken rule, security, people who see different data | Automatic test at the cheapest level. A check by a person can only come on top |
| Something required is missing or cannot be reached | Simple automatic test of the data, plan or page |
| Taste, feel, clarity, fun, tone, look, sound | A check by a person: one concrete question, what is good, what is wrong. A simple test only for a clear limit |
| It cannot go wrong unseen, or it matters to nobody | No test |

A test that needs its own measuring tool or minutes per run is too heavy: choose a simple limit plus a check by a person, unless it guards the first row and nothing cheaper shows the fault.

## Quality

- Say for each test which fault it finds. Two tests for the same fault: keep the clearer one.
- See it fail once for the right reason: before the fix, or with a planted fault that you take out again.
- Test the behaviour, not the private steps, so that a refactor does not break it. Test your own logic with expected values that you worked out yourself; the framework has its own tests.
- It fails when there is nothing to check: when it loops over found things, assert first that there are some.
- The failure message names the case.
- Repeatable: fixed seeds and clock, no network, no order between tests, everything cleaned up. A test that fails now and then is broken: find the cause and repair that; a retry only hides it.
- Replace an outside service only at the border, and keep one real check that the border still fits.

## Speed

Use the cheapest level that can show the fault: plain code (milliseconds) → one part with a real file or database → the running program → the whole path of a user. Few of the last kind, only for paths that must always work. A guide: 2 s for a test, 5 s for a file of tests; above it, write down why.

Run the tests of what you changed while you build, and the project's full set before the integration when it is fast enough; else what the change can affect, and say what you did not run.

## Make a slow test faster

1. Measure which part takes the time.
2. List the faults that it finds now.
3. Take out work that no check looks at, then move each check to the cheapest level that still finds its fault. Fewer cases is the last choice.
4. For each moved check: plant the fault, see it fail, take the fault out.
5. Record old and new time. If a fault from step 2 is no longer found, the test became weaker: put the lost check back.
