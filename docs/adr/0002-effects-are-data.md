# Effects are data: one modifier model

Every catalog entry that changes a number (character and laboratory Virtues
and Flaws, covenant Boons and Hooks, user-made entries) carries its effects
as `Modifier`s, checked at load against the registry in `totals.py`, and
`rules.effects.collect()` gathers them from every record involved. Flat
amounts add first, then multipliers multiply; rounding belongs to the rule
that owns the total. Nothing looks an entry up by name to decide what it
does, so a house-ruled or user-made entry works the same as a book's.

## Considered Options

- Per-purpose flags on an entry, with the rule in code.
- One-off maps from an entry's key to a number.
- Code hooks per entry.

All three were rejected because each keeps an entry's effect out of its
data. This is settled; DESIGN.md section 5 describes the model.

## Amendment: spells carry effects too

A spell's harm is data the same way. A `Spell` carries `SpellEffect`s
(damage with its +X, Form and whether it allows Soak; a named wound;
Fatigue levels), checked at load like a `Modifier`. In a fight,
`rules.spell_effects` resolves each by its kind through one dict of
resolvers once the spell penetrates or hits, then applies what it would
do to the target and records what actually changed, so that striking the
roll from the Chronicle can take it back. A new kind of effect is a new
entry in that dict, not a new branch in the fight code.

Effects that last are the next step: a Condition holds `Modifier`s for a
Duration, so a spell that leaves a penalty behind carries it as the same
modifier model, ending when its Duration does.
