"""The harmless survivors of the mutation run (tools/mutants.py): changes no
test notices because no caller can see them, each with why. Keyed by the
module (under ars_magica_manager/) and the change as the run names it,
with how many such changes survive. A run fails on a survivor not here and
on one here that no longer survives, so this list only shrinks: kill a new
survivor with a book-cited test before reaching for it."""

from __future__ import annotations

#: Why a change can't be seen.
AT_ZERO = "at 0 both branches give 0, so where the line falls between them can't show"

KNOWN: dict[str, tuple[int, str]] = {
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
    "rules/rounding.py:round_away_from_zero: value >= 0 -> value > 0": (1, AT_ZERO),
    "rules/rounding.py:round_nearest: value >= 0 -> value > 0": (1, AT_ZERO),
    "rules/stages.py:_product: Fraction(line.multiplier).limit_denominator(1000)"
    " -> Fraction(line.multiplier).limit_denominator(1001)": (
        1,
        "every multiplier the books give (a half, a third, half again, double)"
        " has a small denominator, so both limits find the same fraction",
    ),
    "rules/xp.py:score_from_xp: 4 * m + 1 -> 4 * m + 2": (
        1,
        "4m + 2 is never a square, so its square root rounds down to the"
        " same whole number as 4m + 1's",
    ),
}
