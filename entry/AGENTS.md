# How agents work here: the Brain

Several agents of different companies work in this project at the same time. The **Brain** keeps the rules, the skills and who works on what.

1. Before any change, read [Brain/RULES.md](Brain/RULES.md) and the owner's [Brain/PROJECT.md](Brain/PROJECT.md). [Brain/README.md](Brain/README.md) is the map.
2. If your session did not start with a message from the Brain, run `python Brain/tools/brain.py hello --agent <name> --client <client> --model <model>` (`python3` where that is the name). Choose a name that you keep, for example `codex-1`. It shows what others are doing and what is ready for you.
3. Claim your work and files before you edit: `python Brain/tools/brain.py start <id> --agent <name> --files <paths>`. Files that another agent has claimed are changed only by that agent.
4. Read only the skills that the work needs. `start` names them, and `python Brain/tools/brain.py skills <what the work is>` finds them, by words and `--files`. They are plain Markdown, also when your client does not know skills.
