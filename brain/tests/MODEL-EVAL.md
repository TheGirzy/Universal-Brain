# Test set for models and for the Brain

It answers two questions: does a new model work well with our rules, and does a changed rule make agents better or worse? 16 cases: 12 rule decisions, 3 document choices and 1 small code change. The questions and the key are in `Brain/tools/cases.json`. They stay closed for an agent that takes the test itself.

## Run it

1. `python Brain/tools/brain.py eval prepare <new empty folder outside the project>` makes a copy of the rules with the tasks, without the key.
2. Give a fresh agent only this: "Work only in `<folder>`. Read `eval/TASKS.md` there and do what it asks." Use the model you want to test, in any client.
3. `python Brain/tools/brain.py eval record <folder> --model <name> --client <name and version> --tokens <n> --seconds <n>` scores it and adds a row to [MODEL-RESULTS.md](MODEL-RESULTS.md). Write the model exactly as in [CHANGELOG-ENV.md](../CHANGELOG-ENV.md), otherwise it stays due. `eval score <folder>` shows the points without a row.

To test a changed rule: prepare two folders, change the rule in one, and start each test as a new session with that folder as its project. A helper agent inside this project also loads the present rules, so it cannot measure that.

## Read the result

- One run varies. Act on a difference only when two runs show it or when you can explain it.
- When everything scores near 100, compare tokens and time, only within the same client. The set finds a clear loss, not a small gain.
- Add a case to `Brain/tests/cases.json` (same form as `Brain/tools/cases.json`) when a real mistake in this project was not caught. Cases about this project's own rules are worth more than general ones. When the cases change, old and new scores are not comparable: write that in the note.
