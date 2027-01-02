---
name: find-code
description: Find code and everything that uses it with little reading, in any language. Use before you explore an unfamiliar part, and before you rename, move or delete something.
---
# Find code

Overview first, then text search for the exact lines, then read only those lines. Code shows the behaviour; comments and old summaries can be wrong.

- **What is known already:** `python Brain/tools/brain.py recall <words>` searches decisions, lessons, finished work and commits. It gives short hits; open only the line that you need.
- **A question in plain words:** `python Brain/tools/brain.py map --ask where is the score saved` gives the best places with their lines, what they call and who calls them, within a limit of about 900 tokens (`--budget` changes it).
- **Overview:** `python Brain/tools/brain.py map` lists the parts of the code, their main names and what they need.
- **One part:** `python Brain/tools/brain.py map <Name>` gives the file and lines of a definition and who names it; with a file, all its definitions with their lines, what it uses and what uses it. With several names you get them in one call. The map renews itself at each call and reads only changed files, so it is current.
- **Only the code of one part:** `python Brain/tools/brain.py map --show <Name>` prints just that function or class, or the one around `<file>:<line>`. Use it in place of the whole file.
- **How two parts hang together:** `python Brain/tools/brain.py map --path <From> <To>` gives the shortest way from one to the other.
- **Sure or likely:** a `~` marks a link that is found by name only; read that line before you rely on it.
- **What the map is:** links by name, a good first list and no proof. Two parts with the same name can be mixed, and names inside strings are missing. Confirm with the language server when your client has one, else with `git grep --untracked -nw <Name> -- '*.ts'`. For a common name, first the files that name its type (`-lw`), then search in those.
- **Read just the part that you need.** Large output stays in your context and is paid for again with each step. Limit it (`head`, `-m`, a line range).
- **Users that search does not show:** names in strings, templates, reflection, dependency injection, routes, configuration, database fields, saved data, scenes and assets, scripts in CI, and other repositories.
- **Before you rename or delete:** search the name, the base types and interfaces, and the places above. Afterwards build and test. Stop when you cannot verify the users.
