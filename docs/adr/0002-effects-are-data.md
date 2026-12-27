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

## Amendment: one order, rounded as it goes

Several halvings and increases may reach one total, and the book rounds each
in turn: a halving down, an Affinity or Linguist up (DE pp. 6, 69, 91). In
Armarius 6 that rounding is no longer left to the rule that owns the total.
`Breakdown.worked` holds one order for every total, and DESIGN.md section 5
lists it. A rule supplies only its own formula, such as a Spontaneous spell's
division (DE p. 214).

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

## Amendment: healing and Conditions

Two more kinds join the resolvers. Healing either heals one wound (of a
named level, else the worst lesser one) or sets a bonus to Recovery rolls;
only the better magical aid counts, so it shares the one `Wounds.aid`
value. Striking it gives the healed wound back with its state as it was.

A Condition is a record, `models.Condition`: its name, the spell that left
it, its `Modifier`s, its Duration and when it began (the fight and round,
or the date). It is held by a character's sheet or, for a typed fighter
with no sheet, by the `Combatant`. `rules.conditions` adapts the held
Conditions into one more source for `effects.collect()`, beside the
Virtues and Flaws, so every total that collects a character's effects
counts them with no change of its own; a typed fighter's written figures
add their plain amounts. That is why a Condition's modifiers take only a
plain amount: no multiplier, `when` or `amount_param`.

A Diameter Condition ends after twenty rounds of the fight it began in
(DE p. 304), and every one of a fight's ends when the fight is decided or
restarted. The storyguide ends any other by hand.

## Amendment: Conditions on a score count wherever it is used

A Condition that changes an Art or an Ability counts in every roll that
uses that score, through the score layer (`rules.scores.effective_art`,
`effective_ability`), not only where a total collects effects. The books
say nothing on how a spell's change to an Art or Ability applies (DE pp.
330-331, 353, 355 describe such spells; the Lab Total, p. 249, and the
seasons, p. 239, don't mention them), so this is the app's own rule. Three
parts of it:

- The sheet's own score stays as the xp buys it, with its fixed bonuses;
  a Condition shows in the rolls, not on the sheet.
- A season's work (lab, study, writing, crafting, a covenant's season)
  counts only the Conditions that last the season: not Momentary,
  Concentration, Diameter, Sun or Moon (DE p. 304) unless kept up.
- A Condition doesn't give a score to a character without one in an
  Ability that needs experience, and what a prerequisite or threshold
  needs, or what learning, teaching and writing read (DE p. 105), is the
  score held, not a Condition on it.

A test fails on a new raw read of a score outside the score layer.
