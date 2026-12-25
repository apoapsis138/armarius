---
status: superseded
---

# Every rule follows one recipe, held by one guard

Status: Superseded by [ADR 0053](0053-rules-and-rolls-run-from-verified-catalog-data.md)

ADR 0044 gave every roll's score one engine, but nothing made a rule use it. A die was still thrown and totalled by hand beside the engine: Initiative and a Disguise roll each added a stress die to their score themselves, and Initiative kept a botch at 0 where the book keeps it at the modifiers (DE p. 7). Records were changed the same way, a wound, a point of xp or a pawn of vis written wherever a form or season needed it.

So every rule follows one recipe:

- **Numbers are data with pages.** A rule's figures live in data that cites its book and printed page, not in code.
- **Every roll goes through the roll engine.** `roll_engine.roll` runs a rule's roll kind (ADR 0044) and throws its die; no die is thrown by hand beside `roll_engine.run`. A stress die's total is `dice.rolled_total`, which keeps a botch no higher than 0: the modifiers when they are below it, else 0.
- **Whole-sum steps in one order.** Steps that act on the whole sum run after it, in the order their roll kind names.
- **One function per change to a record.** Warping, aging, Confidence, Fatigue, wounds, xp and raw vis each change through their rules function.
- **Tests take their values from the book.** An expected value is the book's, with its page.
- **A Virtue's effect is on its entry.** Code doesn't check a Virtue by its id: its effect is a Modifier or declared field on its catalog entry. A Structural Virtue (GLOSSARY) is listed with its page and checked through `catalog.has_virtue`.
- **A season's total is declared.** Each activity names the roll kind its outcome runs for the season's total, or is listed with the reason it has none.

One guard, `tests/test_recipe_guard.py`, holds the recipe for the whole app. It fails on a new roll outside the engine, a new total made by hand from a stress die, a new write of a record field outside its function, a new Virtue checked by its id outside the catalog, or a new activity whose total isn't declared. What goes round the recipe today is listed in it by rule family, and the lists may only shrink, an entry going as its site moves onto the recipe. A rule whose book keeps a botch otherwise, such as a Charter's Strength (TME p. 36), is listed as an exception with its page.

## Consequences

A new rule can't go round the recipe without the guard naming what to use instead. The guard reads named functions and fields in the source, so code that reaches them some other way, such as a `setattr` loop over a form's values or a record handed to a helper under another name, isn't seen. A die thrown outside `dice` and the roll engine is off the recipe even in a function that also runs the roll kind. Wounds, xp and raw vis have no single function yet; until one is made, the guard only stops new writers of them.

## Considered options

- **Each family choosing its own way:** rules built this way each made their own dice, totals and record changes, so the same botch mistake had to be found and fixed one rule at a time.
- **A guard per family:** fourteen guards would drift apart and a rule between two families would fall to neither; one guard with lists by family keeps one definition of the recipe.
