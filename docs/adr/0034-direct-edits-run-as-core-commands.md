---
status: accepted
---

# Direct edits run as core commands, never as widgets changing records

A value changed by clicking it on a sheet (a Direct edit: on a Health section, a Fatigue chip, a Light, Medium or Heavy wound box, or the Incapacitating or Dead box) is changed by a command the core builds, an `Act` (or a `Confirm` where a misclick costs dear, as marking Dead does), run through the page's `run` like any Edit form's Save. The widget only says what was clicked, by a Qt signal (`gui/figures.py`'s `FatigueLadder.level_clicked`, `WoundTrack.wound_clicked` and `mark_clicked`); `gui/direct_edits.py` connects it to the core's command (`health_edits.py`) and hands the step to `run`, which saves the saga and redraws the page. A click that would change nothing gets no command, so nothing is saved.

We chose this because Direct edits are the start of making every sheet changeable in place: running them through the one path keeps saving, redrawing, read-only seats and hosted sagas behaving the same as the forms, keeps the rules in the core (ADR 0001), and leaves Undo possible later, since every change is a command.

## Considered options

- **Widgets writing the record and asking for a save themselves:** less code per control, but it scatters saving and permission checks across the drawing code, and a hosted saga's host would no longer be the one path every change takes (ADR 0014).

## Consequences

- A figure that takes Direct edits draws as before unless the page makes it clickable: where the seat may not change the record (the same check that hides the section's Edit), or the record has nothing to change (a creature that never tires), nothing is clickable.
- A Direct edit changes only the value it names: no Diary entry, nothing else on the sheet.
- The terminal keeps its forms; the core commands are there for terminal keys if they are wanted.
