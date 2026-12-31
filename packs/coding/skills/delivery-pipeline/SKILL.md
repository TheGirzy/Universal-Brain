---
name: delivery-pipeline
description: Decide on, set up, repair or change a CI/CD pipeline (automatic checks after a push, builds, releases). Use when a project with a remote has none, when a pipeline fails or is slow, or when the owner wants automatic releases.
---
# Delivery pipeline

A pipeline runs the checks on a clean computer after each push. It finds what works only on the maker's computer, and holds for every agent, also one that skipped a check. (Work that agents repeat in the project, such as an export, is a pipeline of the Brain: skill `pipelines`.)

## Does this project need one?

| Project | Advice |
|---|---|
| Library, website, app or service with tests and a remote | Yes: checks on each push and pull request |
| Game or program in a large engine | Checks of data, plain code and style: yes. The engine's own tests and builds only when a licence, a computer with enough room and time per run are there; often a check on the maker's computer before the commit is the better choice |
| Art, sound, text | Only simple checks: names, sizes, dead links, missing files |
| Experiment, or no remote | Later: the project's `checks` and `tests` settings are enough |

Give the owner your advice in two lines, with what it costs (minutes, money, accounts). Setting one up needs their yes, once. When the answer is no, write it in the decisions of the project with the reason.

## Checks (CI)

1. Use what the remote offers (GitHub Actions, GitLab CI and so on). Read its present documentation for versions and limits.
2. Run the same commands as `checks`, `lint` and `tests` in `Brain/project.json`, so that there is one source.
3. Fast first: style and types, then tests, then builds. Independent parts at the same time. A guide: an answer within ten minutes.
4. Test on each system and version that the project promises to support, and on no others.
5. Give the job only the rights that it needs; read-only is the start. Secrets live in the secret store of the remote. Pin actions of others to a version.
6. See it fail once on a planted fault in a branch, then see it pass.

A red pipeline comes first: the one who made it red repairs the cause. A test that fails now and then is broken ([test-design](../test-design/SKILL.md)).

## Release (CD)

Releasing puts something online, so it starts only after the owner's yes. Prefer a release that a person starts, from a version that passed all checks, with a way back that was tried. Fully automatic release fits when tests cover what matters and a wrong version can be taken back in minutes.

## Keep it current

When a check, folder or tool goes, its step in the pipeline goes in the same change. A step that has not found anything useful in a long time and costs minutes is a proposal to remove.
