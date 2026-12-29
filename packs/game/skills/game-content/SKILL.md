---
name: game-content
description: Design and build game features and content (levels, items, characters, rules, interactables) that share one base but feel different, and that players understand. Use for any new or changed gameplay, level, item or balance.
---
# Game content

## Start from the player

Write in one line what the player decides, feels or learns. Build only after that line is clear. Then the smallest version that a person can try. A feature is done when a player understood it without help; running code is only halfway.

- The game's theme, core loop, audience and difficulty are the owner's: [PROJECT.md](../../PROJECT.md) and [DECISIONS.md](../../decisions/DECISIONS.md). A new core rule or a changed feel needs a yes.
- What only a player can judge goes in [PLAY-CHECKS.md](../../PLAY-CHECKS.md). Crashes, lost progress, cheating and players who see different things always get an automatic or recorded check.

## Shared base, free content

For each kind of thing that the game has more than one of (levels, items, enemies, weapons):

| Shared: use what exists | Free: make it different |
|---|---|
| What the code needs from each member: data, components, sizes, sockets | Theme, shape, layout, colour, light, sound |
| The builder, the checks and the features of the system | Special rooms, dangers, behaviour, rules that only this member has |

- Two members that feel the same are a fault, also when every check passes. If the standard stands in the way of a good idea, change the standard or make an exception, and keep the idea whole.
- **A new feature works backwards:** build it in the shared part with a setting, give each older member its own form of it, and write an exception with a reason where it does not fit. One automatic check lists members that have neither.
- Keep per system one list of what a member must have. A change that adds a requirement changes that list too: gaps in it become broken content later.
- Values for balance live in data, in one place.

## Things that players use

Hard rules for levers, doors, pickups, stations and the like: [INTERACTABLES.md](INTERACTABLES.md). In short: one look is reserved for what can be used, its state is visible, and decoration looks like decoration.

## Related

Enemies and tension: [encounter-design](../encounter-design/SKILL.md). Models, places and sound have their own packs (`3d-art`, `audio`).
