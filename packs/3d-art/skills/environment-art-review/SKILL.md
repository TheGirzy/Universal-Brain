---
name: environment-art-review
description: Improve and judge how a place looks - rooms, levels, landscapes, scenes, lights, fog, dressing, texture on large surfaces - in a few bounded rounds with captures. Use when you make or change an environment, or when the owner says that a space looks empty, flat, fake, generic, too dark or too bright.
---
# Environment art review

One object: [3d-art-direction](../3d-art-direction/SKILL.md). This skill is for the place as a whole. A fixed loop with a stop, because without it agents go round in circles.

## 1. What good looks like

1. **Three distances.** From afar the shape tells what it is; nearer, how it is built; close, how it was used.
2. **It looks built.** Everything stands, hangs or is fixed. Pipes and cables begin and end somewhere. Wear follows use: where people walk, water drips, hands touch.
3. **A quiet background.** The subject carries the detail, and there are places to rest.
4. **Light has a source** and shows the way. A lamp glows when it is on and is dark when it is off. Closed walls stop light.
5. **Dark still has content.** Mood keeps shapes that can be read and a route that can be found.
6. **Each texture, prop and room looks single** in one view: a repeat stays out of sight.
7. **What can be used stands out,** decoration looks like decoration.

Fixed values (density, palette, brightness, sizes) are the project's. Compare with an approved place of this project, opened beside yours.

## 2. The loop

1. **Frame,** six lines at most: what people do or decide here; what must stay (mood, secret); one approved comparison; limits; the smallest test that can be undone; the scale. Capture the present state from fixed cameras.
2. **Diagnose** in the real view and on a short walk. Look at plain geometry, colour without light, and the final picture apart; switch fog, light and effects off one by one and put them back. Write: what is visible → likely cause → smallest repair → what would prove you wrong.
3. **Try** one change in one representative place. Two cheap versions only for a real choice.
4. **Look** at the pictures yourself: same camera, seed, light and settings as before. Far, near and close, in each light state.
5. **Judge** versions A and B in random order. Pass, fail or unverified for: finding the way, mood, material, construction, use, motion, speed. Name one thing that became worse. Keep the old version when it wins.
6. **Refine** the worst defect, or roll out in small steps that can be undone. Afterwards check one other place that uses the same parts.

## 3. Limits

| Scale | For | Rounds | Versions |
|---|---|---|---|
| S | One prop, light or defect | 2 | 1 |
| M | One room or family of parts | 3 | 2 |
| L | A kit or several rooms | 3 per batch, 3 batches | 2 |

- One sheet of pictures per round, and one close-up. Verdicts in a table. Count the rounds in `STATE.md`; each try changes something that was not tried before.
- Two weak rounds on one cause: diagnose again and choose another. Two more: stop.
- Stop when all passes, only the owner can decide, or a limit is reached. Waiting for a tool leaves the count as it is.
- Repair plain defects yourself. When both versions work but feel different, ask the owner one question with matched pictures, a recommendation and what happens until the answer. Ask once.

[squint_check.py](squint_check.py) puts a grey, blurred copy next to a capture (needs Pillow): what must stand out must still be a separate shape.

Examples of a finding, a verdict table and a question: [EXAMPLES.md](EXAMPLES.md). Build a list of approved and rejected examples of this project beside this file; note who approved what, and call a picture "viewed" only when you opened it.
