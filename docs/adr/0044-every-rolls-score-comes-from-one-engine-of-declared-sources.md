---
status: superseded
---

# Every roll's score comes from one engine of declared sources

Status: Superseded by [ADR 0053](0053-rules-and-rolls-run-from-verified-catalog-data.md)

Each roll worked out its own sum by hand at its call site. The sheet roll, hedge casting, a fight's casting, the sheet's casting grid, the lab grid and the combat, Twilight, covenant and town rolls each added a different subset of what counts: one left out Conditions, another the aura's realm, another wounds and Fatigue, another a Focus or a specialty. Review fixes since 2026-12-06 missed Puissant five times, Conditions twice and the aura twice, each found one call site at a time.

So every roll's score comes from one engine, a registry of term sources per roll kind:

- **One function per roll kind.** Casting Score, Lab Total, Penetration, Magic Resistance, certamen, combat, the sheet roll, hedge casting, Twilight, aging, recovery, study, the covenant, manor and town rolls, botch dice and creatures each get one function, and every caller goes through it.
- **One roll context.** That function takes a roll context: who rolls, the scene's or laboratory's aura and its realm, which Conditions are held, and the saga. A caller never passes the aura itself; the context finds it, the Scene first. The context's aura is the present aura, where the roller is now: the playing Scene's (`scene_aura.roll_context`), else `realms.present_aura`'s (the place they are at, the aura typed for them while away, a covenant they are a guest at, else home), for casting, Penetration and the like. The home aura (`realms.home_aura`: their covenant's) is not the context's: the rolls the book ties to where a character lives, such as seasons, aging and warping (DE pp. 410-411) and recovery, read it in a source of their own.
- **Declared sources.** Each roll kind declares the term sources it runs: Puissant, specialty and Conditions on scores; the aura with its realm alignment; wounds and Fatigue; Virtue, Boon, Hook and place effects; and saga settings that change a term. A source reads what it needs from the context, so adding a source to a roll kind is one line in its list, not an edit at every call site.
- **A Breakdown back.** The function returns a Breakdown, each term with its label and amount, and the total. The Chronicle's roll record, the sheet roll and the fight's terms are views of it.
- **Whole-sum steps stay named.** A step that acts on the whole sum, such as halving for a Deficiency or rounding, is not a source: it stays a named step owned by its roll kind, run after the sources. The engine's `run` only lists a multiplier; `roll` runs the stages after the die (`rules.stages`: the Breakdown's multipliers and any stage the caller passes, such as a spontaneous spell's Divide), rounds down, and caps a botch at 0 last (DE pp. 6-7), returning each stage as it ran.

This sits on top of ADR 0002 and DESIGN.md section 5 and does not reopen them: `effects.collect` and `combine` stay as they are, and flat amounts still add before multipliers multiply.

## Consequences

A roll kind's list of sources is where a reader finds what counts in it. A score read outside the engine (an Art's or Ability's raw level in roll code) is a bug the guard test catches. Saved Chronicle roll records keep their labelled terms: a Breakdown is turned into terms when the record is written, so no save changes.

## Considered options

- **Chain of Responsibility, a pipeline of handlers passing a running total along:** makes order implicit, lets one step interfere with the next, and needs each step to keep its own share of the breakdown. Above all it hands the combine order that ADR 0002 already fixed to whoever builds each chain.
- **Keep summing by hand at each call site:** the misses listed above show where that leads; every new rule would need finding and changing at every site again.
