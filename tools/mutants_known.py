"""The harmless survivors of the mutation run (tools/mutants.py): changes no
test notices because no caller can see them, each with why. Keyed by the
module (under ars_magica_manager/) and the change as the run names it,
with how many such changes survive. A run fails on a survivor not here and
on one here that no longer survives, so this list only shrinks: kill a new
survivor with a book-cited test before reaching for it."""

from __future__ import annotations

#: Why a change can't be seen.
AT_ZERO = "at 0 both branches give 0, so where the line falls between them can't show"
WHOLE_BOOL = "a True or False is already 1 or 0, so rounding it changes nothing"
WHOLE_AMOUNTS = (
    "every catalog and place effect amount is a whole number, so int, ceil and"
    " floor agree"
)
WHOLE_SIZE = (
    "Size is a whole number, so rounding it up, down or toward zero gives the same"
)
WHOLE_ROLL = "the roll's lines are whole numbers, so their total is too"
NOT_HANDED_OVER = (
    "the wound is never handed over as dealt, so nothing reads whether it crushed"
)
NO_BOTCH_DICE = "the points gained only count the botch dice, which run() never rolls"
SOAK_WHOLE = "Soak Virtues add whole numbers, so their total has no fraction"

KNOWN: dict[str, tuple[int, str]] = {
    "rules/aging.py:_amount: int(effects.amount_total(_effects(character, applies_to)))"
    " -> math.ceil(effects.amount_total(_effects(character, applies_to)))": (
        1,
        WHOLE_AMOUNTS,
    ),
    "rules/aging.py:_amount: int(effects.amount_total(_effects(character, applies_to)))"
    " -> math.floor(effects.amount_total(_effects(character, applies_to)))": (
        1,
        WHOLE_AMOUNTS,
    ),
    "rules/aging.py:_signed: int(amount) -> math.ceil(amount)": (1, WHOLE_AMOUNTS),
    "rules/aging.py:_signed: int(amount) -> math.floor(amount)": (1, WHOLE_AMOUNTS),
    "rules/aging.py:_working: line.amount or 0 -> line.amount or 1": (
        1,
        "every line past the roll's own terms is an aging_roll effect, which"
        " always carries an amount",
    ),
    "rules/aging.py:aging_rate: e.amount or 1 -> e.amount or 2": (
        1,
        "Age Quickly and Demonic Blood, the only aging_rate effects, both give"
        " the amount 2 in the catalog",
    ),
    "rules/aging.py:aging_rate: int(e.amount or 1) -> math.ceil(e.amount or 1)": (
        1,
        WHOLE_AMOUNTS,
    ),
    "rules/aging.py:aging_rate: int(e.amount or 1) -> math.floor(e.amount or 1)": (
        1,
        WHOLE_AMOUNTS,
    ),
    "rules/aging.py:start_age: e.amount or 0 -> e.amount or 1": (
        1,
        "every aging_start effect in the catalog gives its age",
    ),
    "rules/aging.py:start_age: int(e.amount or 0) -> math.ceil(e.amount or 0)": (
        1,
        WHOLE_AMOUNTS,
    ),
    "rules/aging.py:start_age: int(e.amount or 0) -> math.floor(e.amount or 0)": (
        1,
        WHOLE_AMOUNTS,
    ),
    "rules/apothecary.py:preserve_base: int(roll_engine.run(PRESERVING,"
    " RollContext(roller=character), None).total) -> math.ceil(roll_engine.run("
    "PRESERVING, RollContext(roller=character), None).total)": (
        1,
        "Dexterity + an Ability score: a whole number already",
    ),
    "rules/apothecary.py:preserve_base: int(roll_engine.run(PRESERVING,"
    " RollContext(roller=character), None).total) -> math.floor(roll_engine.run("
    "PRESERVING, RollContext(roller=character), None).total)": (
        1,
        "Dexterity + an Ability score: a whole number already",
    ),
    "rules/apothecary.py:search_base: int(roll_engine.run(SEARCHING,"
    " RollContext(roller=character), None).total) -> math.ceil(roll_engine.run("
    "SEARCHING, RollContext(roller=character), None).total)": (
        1,
        "Perception + an Ability score: a whole number already",
    ),
    "rules/apothecary.py:search_base: int(roll_engine.run(SEARCHING,"
    " RollContext(roller=character), None).total) -> math.floor(roll_engine.run("
    "SEARCHING, RollContext(roller=character), None).total)": (
        1,
        "Perception + an Ability score: a whole number already",
    ),
    "rules/body.py:add_wounds: crushing=False -> crushing=True": (
        2,
        "add_wound keeps a wound's severity and source, never whether it crushed",
    ),
    "rules/body.py:clear_bruises: (wounds.bruises, wounds.spent_bruises)"
    " -> (wounds.spent_bruises, wounds.bruises)": (
        1,
        "both are set to an empty dict, so the order can't show",
    ),
    "rules/body.py:incapacitating_count: int(wounds.incapacitated)"
    " -> math.ceil(wounds.incapacitated)": (1, WHOLE_BOOL),
    "rules/body.py:incapacitating_count: int(wounds.incapacitated)"
    " -> math.floor(wounds.incapacitated)": (1, WHOLE_BOOL),
    "rules/chirurgy.py:care_lines: aid + care > nursing -> aid + care >= nursing": (
        1,
        "when aid + care equals the nurse's Chirurgy, the cap sets aid to"
        " nursing - care, which is aid already",
    ),
    "rules/complexion.py:mixes: (a, b) -> (b, a)": (
        1,
        "the test compares hot with hot, the same either way round",
    ),
    "rules/derived.py:_adjusted: int(effects.combine(penalty, found).total)"
    " -> math.ceil(effects.combine(penalty, found).total)": (
        1,
        "ceil and int agree on every negative total, and min(0, ...) turns any"
        " positive one to 0 either way",
    ),
    "rules/derived.py:_adjusted: int(effects.combine(penalty, found).total)"
    " -> math.floor(effects.combine(penalty, found).total)": (
        1,
        "no Virtue, Flaw or Condition multiplies a Wound or Fatigue penalty by"
        " a fraction (only x0 and whole adds), so the total is always whole",
    ),
    "rules/derived.py:primitive_burden: int(primitive_outfit(character))"
    " -> math.ceil(primitive_outfit(character))": (1, WHOLE_BOOL),
    "rules/derived.py:primitive_burden: int(primitive_outfit(character))"
    " -> math.floor(primitive_outfit(character))": (1, WHOLE_BOOL),
    "rules/derived.py:primitive_burden: int(primitive_weapons(character))"
    " -> math.ceil(primitive_weapons(character))": (1, WHOLE_BOOL),
    "rules/derived.py:primitive_burden: int(primitive_weapons(character))"
    " -> math.floor(primitive_weapons(character))": (1, WHOLE_BOOL),
    "rules/derived.py:soak: OFFICE_RESISTANCE.get(character.background.church_rank, 0)"
    " -> OFFICE_RESISTANCE.get(character.background.church_rank, 1)": (
        1,
        "an unlisted rank's 1 // 5 is 0, the same as 0 // 5",
    ),
    "rules/derived.py:soak: OFFICE_RESISTANCE.get(character.background.church_rank, 0)"
    " // 5 -> -(-OFFICE_RESISTANCE.get(character.background.church_rank, 0) // 5)": (
        1,
        "every office's Magic Resistance is a multiple of 5 (DE p. 420), so"
        " rounding up or down gives the same fifth",
    ),
    "rules/derived.py:soak: int(effects.amount_total(printed))"
    " -> math.ceil(effects.amount_total(printed))": (1, SOAK_WHOLE),
    "rules/derived.py:soak: int(effects.amount_total(printed))"
    " -> math.floor(effects.amount_total(printed))": (1, SOAK_WHOLE),
    "rules/derived.py:wound_penalty: wounds.light * WOUND_PENALTIES['light']"
    " -> wounds.light / WOUND_PENALTIES['light']": (
        1,
        "n * -1 and n / -1 are the same number, and _adjusted takes int of it",
    ),
    "rules/dice.py:botch_chance: botch_dice <= 0 -> botch_dice < 0": (
        1,
        "with no botch dice the formula below also gives 0, so the guard only"
        " stops negative counts",
    ),
    "rules/dice.py:ease_factor_label: EASE_FACTORS[0] -> EASE_FACTORS[1]": (
        1,
        "every Ease Factor of 0 or more replaces the starting word, and the"
        " book's table (DE p. 8) has none below 0",
    ),
    "rules/disease.py:_recovery_botch_dice: int(self_treated)"
    " -> math.ceil(self_treated)": (1, WHOLE_BOOL),
    "rules/disease.py:_recovery_botch_dice: int(self_treated)"
    " -> math.floor(self_treated)": (1, WHOLE_BOOL),
    "rules/fatigue.py:rest: int(night) -> math.ceil(night)": (1, WHOLE_BOOL),
    "rules/fatigue.py:rest: int(night) -> math.floor(night)": (1, WHOLE_BOOL),
    "rules/fatigue.py:tire: after > at -> after >= at": (
        1,
        "when no level moved, min(long-term + 0, level) is the long-term count"
        " set_fatigue already capped at the level",
    ),
    "rules/harm.py:_debilitation.apply: crushing=False -> crushing=True": (
        1,
        NOT_HANDED_OVER,
    ),
    "rules/harm.py:damage: int(derived.size(character).total)"
    " -> math.ceil(derived.size(character).total)": (1, WHOLE_SIZE),
    "rules/harm.py:damage: int(derived.size(character).total)"
    " -> math.floor(derived.size(character).total)": (1, WHOLE_SIZE),
    "rules/harm.py:deprivation: crushing=False -> crushing=True": (1, NOT_HANDED_OVER),
    "rules/harm.py:roll_bruises: hours / 24 -> hours / 25": (
        1,
        "the interval only meets an aid's Duration, and none (Sun half a day,"
        " Moon 14 days) falls between a bruise's hours over 25 and over 24",
    ),
    "rules/living.py:living_conditions: int(effects.amount_total(here))"
    " -> math.ceil(effects.amount_total(here))": (1, WHOLE_AMOUNTS),
    "rules/living.py:living_conditions: int(effects.amount_total(here))"
    " -> math.floor(effects.amount_total(here))": (1, WHOLE_AMOUNTS),
    "rules/realm_warping.py:holy: (methods, powers) -> (powers, methods)": (
        1,
        "the Methods and Powers are joined into one set, the same either way round",
    ),
    "rules/recovery.py:_nurse: chirurgy.chirurgy(other, chirurgy.PALLIATIVE) > 0"
    " -> chirurgy.chirurgy(other, chirurgy.PALLIATIVE) >= 0": (
        1,
        "a nurse of Chirurgy 0 adds no care and caps nothing (care_lines skips"
        " a 0), the same as no nurse",
    ),
    "rules/recovery.py:_roll_due: (entered, app) -> (app, entered)": (
        1,
        "the counts only grow, so the swapped pair equals the one before only"
        " when nothing changed, as the unswapped one does",
    ),
    "rules/recovery.py:_roll_due: (entered_before, app_before)"
    " -> (app_before, entered_before)": (
        1,
        "the counts only grow, so the swapped pair equals the one after only"
        " when nothing changed, as the unswapped one does",
    ),
    "rules/recovery.py:_roll_due: elapsed=True -> elapsed=False": (
        1,
        "the incapacitated roll's interval is one half-day tick, so any aid"
        " with a Duration reaching it has also held it by the roll",
    ),
    "rules/rounding.py:round_away_from_zero: value >= 0 -> value > 0": (1, AT_ZERO),
    "rules/rounding.py:round_nearest: value >= 0 -> value > 0": (1, AT_ZERO),
    "rules/stages.py:_product: Fraction(line.multiplier).limit_denominator(1000)"
    " -> Fraction(line.multiplier).limit_denominator(1001)": (
        1,
        "every multiplier the books give (a half, a third, half again, double)"
        " has a small denominator, so both limits find the same fraction",
    ),
    "rules/warping.py:aura_points: int(each) -> math.ceil(each)": (
        1,
        "the halves return before this line, so what is left is a whole number",
    ),
    "rules/warping.py:aura_points: int(each) -> math.floor(each)": (
        1,
        "the halves return before this line, so what is left is a whole number",
    ),
    "rules/warping.py:avoidance: roll_engine.run(AVOIDANCE,"
    " RollContext(roller=character), 0) -> roll_engine.run(AVOIDANCE,"
    " RollContext(roller=character), 1)": (1, NO_BOTCH_DICE),
    "rules/warping.py:comprehension: roll_engine.run(COMPREHENSION,"
    " RollContext(roller=character), 0) -> roll_engine.run(COMPREHENSION,"
    " RollContext(roller=character), 1)": (1, NO_BOTCH_DICE),
    "rules/warping.py:points_for: 5 * score * (score + 1) // 2"
    " -> -(-(5 * score * (score + 1)) // 2)": (
        1,
        "score * (score + 1) is always even, so the halving never rounds",
    ),
    "rules/warping.py:steps_shorter: int(comprehension(character).total)"
    " -> math.ceil(comprehension(character).total)": (1, WHOLE_ROLL),
    "rules/warping.py:steps_shorter: int(comprehension(character).total)"
    " -> math.floor(comprehension(character).total)": (1, WHOLE_ROLL),
    "rules/xp.py:score_from_xp: 4 * m + 1 -> 4 * m + 2": (
        1,
        "4m + 2 is never a square, so its square root rounds down to the"
        " same whole number as 4m + 1's",
    ),
}
