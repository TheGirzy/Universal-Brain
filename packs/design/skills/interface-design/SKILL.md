---
name: interface-design
description: Design, change or review an interface - website, app, dashboard, form, game HUD or a single control - so that it fits the product and works in every state. Use for any UI work, also when the UI is only a part of another task.
---
# Interface design

An element that works but looks as if it came from another product is a fault.

## Rules

1. **Reuse first.** Look for a component, icon or pattern in the project that does the job. Extend it before you draw a new one.
2. **Existing values only.** Colours, type sizes, spacing, radius, shadow and motion come from the theme or tokens. A missing one is added there, once, with a role as its name.
3. **Every state:** normal, hover, focus, pressed, disabled, loading, empty, error, success, too much content, too little. The empty and the error state tell what to do next.
4. **Reachable for everybody:** by keyboard with visible focus, with names for screen readers, touch targets of 44 px or so, text contrast 4.5:1, text that can grow, reduced motion respected.
5. **Every size** that the project supports. Everything stays apart, complete and in its place while content loads.
6. **Words are design.** A button says what happens. An error says what went wrong and how to go on. The same thing has the same name everywhere. Leave space for other languages.
7. **Feedback** for each action within 0.1 s; show progress for what takes longer than a second. Ask for a confirmation only when something cannot be undone, else offer undo.
8. **Show what is counted** in the unit that people think in, with the same formatting everywhere.

## Fit check (evidence for the review)

Do this with the real element in the running product.

1. Capture the whole screen, with the element in it, in each important state at the smallest and the largest supported size, in light and dark when both exist.
2. Put it next to three existing elements. Compare edge, colour, contrast, detail, spacing and type.
3. Answer in `STATE.md`. One "no" means: change it and capture again.
   - Would somebody believe that the same designer made all four?
   - Does every value come from the theme?
   - Is it clear in one second what it is and what it does?
   - Is the most important thing on the screen still the most important?
   - Does it look right when empty, full and wrong?
   - Did you go through it with the keyboard only?
4. If the owner gave a reference, put it beside the capture and name the differences that you kept on purpose.
