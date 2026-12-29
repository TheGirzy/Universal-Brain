---
name: git-integration
description: Protect the work of others in a shared repository. Commit only your own reviewed files, and push only under the permissions of the owner. Read before a commit, push, branch or merge.
---
# Git integration

What is allowed is in [PROJECT.md](../../PROJECT.md), "Permissions". This skill is how. A project without Git: skip it, keep the claims.

## Before building

- Note the branch, the present commit and files that are already changed. Other people's changes stay as they are: no `reset --hard`, `clean`, force push or automatic stash. If your files already hold someone else's changes, ask.
- Several agents in one folder share one branch, and it stays checked out. An agent that needs its own branch works in its own worktree; claims also work between worktrees and between computers.
- The live backlog travels by itself through the reference `refs/brain/live` on the remote. It is no branch and holds no project files, so it needs no permission of the owner for a push; the Git account does need write access to the remote. The two backlog files in a commit are the history of it.
- Ask before you create or connect a repository, or add large binary files.

## Commit

All agents in a folder share one index, so a careless commit takes someone else's work along.

- Compare with what was reviewed. If it differs, have the difference reviewed.
- Add only your own new files, then `git commit --only -- <own paths>`. Stage by explicit path only: no `git add -A`, `git add .` or `commit -a`, because they take the files of others too.
- Include editable sources, the spec, evidence that matters, and both backlog files. Leave out caches, generated folders, credentials and other people's changes.
- The message names the result and the item (`B012`). The commit check runs with every commit: no `--no-verify`.

## Push and merge

1. Push when a task or complete milestone is committed and its checks and review passed; small commits in between wait for that moment.
2. First `git fetch`, then read `git log origin/<branch>..HEAD`: a push also sends the commits of others on this branch. Hold it when one of them is unfinished.
3. Hold it when a check failed or is missing, or when the difference holds credentials or private data.
4. If the remote refuses or has newer commits, stop and report it. Pushed history stays as it is: no force push.
5. A worktree or branch that is merged back: Git joins the two backlog files by itself. Commit them before a pull, and afterwards run `python Brain/tools/brain.py live` and `check`.

Before you report, look at the result with Git: the commit, the paths and `git ls-remote`. Report what you saw there.
