"""Warping and Wizard's Twilight.

- The Warping Score advances like an Ability on Warping Points: n takes
  5 x n(n + 1) / 2 points in all.
- Automatic sources, each Winter: a Longevity Ritual (+1 a year) and living
  in a strong aura of another realm (6: 1, 7: 1, 8: 2, 9: 4, 10: 12 a
  year; a magus gains none from a Magic aura).
- Gaining 2+ points from one event takes a magus to the edge of Twilight:
  Stamina + Concentration + Vim Form Bonus + stress die against Warping
  Score + the points + Enigmatic Wisdom + the local aura + a stress die (no
  botch). She may choose to enter instead. Failing enters Twilight:
  Intelligence + Enigmatic Wisdom + stress die against Warping Score +
  stress die, each with 1 + the points as botch dice, decides whether it is
  comprehended (a botch on the Twilight's side leaves it 0 to beat).
- Its time goes by Warping Score: comprehended, each point Intelligence +
  die beats the Twilight's total by is a step shorter (below a Diameter, a
  moment); a botched comprehension a step longer for each zero, with a
  bad effect, and reaching row 10 is Final Twilight. It adds a
  simple die of Warping Points; the effects are sized by all the points
  gained: 2 xp a point, a Virtue (or Flaw) at 7 or more, a spell of that
  many magnitudes (DE pp. 228-230).
- Warping touches non-magi too: a Minor Flaw at Score 1 and 3, a Minor
  supernatural Virtue at 5 (no more points from auras of its kind), a
  Major Flaw at 6 and each point after; a Might score or Demonic Blood is
  immune (DE pp. 75, 389, 391). A body in Twilight doesn't age (DE p. 229).
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Final, NamedTuple

from ..models import SEASONS, Character, ConstantEffect, Saga
from ..models.character import AuraTime
from . import effects, roll_engine
from . import xp as xp_rules
from .breakdown import Breakdown, Line
from .derived import body_lines, form_bonus
from .roll_engine import RollContext
from .scores import ability_lines, effective_ability, sources

SOURCE = (
    "Ars Magica Definitive Edition, Chapter 10: Long-Term Events, Warping, pp. 389-391"
)
TWILIGHT_SOURCE = (
    "Ars Magica Definitive Edition, Chapter 7: Hermetic Magic, Wizard's "
    "Twilight, pp. 228-230"
)
#: What a non-magus's Warping Score brings (DE p. 391).
MUNDANE_EFFECTS: dict[int, str] = {
    1: "a Minor Flaw from the main source of the Warping",
    3: "a second Minor Flaw",
    5: (
        "a Minor supernatural Virtue attuned to the main source (no more "
        "Warping from living in auras of its kind; the app takes the main "
        "source to be the realm most of the counted Warping came from, else "
        "the aura where they live)"
    ),
    6: "a Major Flaw from the main sources of the Warping",
}
#: The Score from which a non-magus gains no more points from auras.
ATTUNED_SCORE = 5
#: The time table's last row, Final Twilight.
FINAL_STEP = 10

#: Warping Points a year from living always within a strong aura.
AURA_POINTS: dict[int, int] = {6: 1, 7: 1, 8: 2, 9: 4, 10: 12}
#: How much of their time a character spends in the aura (DE p. 390):
#: always (living, working and sleeping there), half (sleeping there but
#: working elsewhere, or two weeks in and two out), frequent visits (about
#: a quarter), or away.
ALWAYS: Final = "always"
HALF: Final = "half"
FREQUENT: Final = "frequent"
AWAY: Final = "away"
AURA_TIMES: dict[AuraTime, str] = {
    ALWAYS: "Always: lives, works and sleeps there",
    HALF: "Half the time",
    FREQUENT: "Frequent visits (about a quarter)",
    AWAY: "Lives elsewhere",
}
#: The points a year for half the time and frequent visits; 0.5 is one
#: point every second year.
PART_TIME_POINTS: dict[str, dict[int, float]] = {
    HALF: {6: 0, 7: 0.5, 8: 1, 9: 2, 10: 4},
    FREQUENT: {6: 0, 7: 0, 8: 0, 9: 1, 10: 2},
}
#: Time in Twilight by Warping Score, and the seasons it takes (0: less
#: than a season).
TWILIGHT_TIME: tuple[tuple[str, int], ...] = (
    ("a Diameter (2 minutes)", 0),
    ("two hours", 0),
    ("a Sun", 0),
    ("a day", 0),
    ("a Moon", 0),
    ("a season", 1),
    ("a year", 4),
    ("seven years", 28),
)


def points_for(score: int) -> int:
    return 5 * score * (score + 1) // 2


def score_for(points: int) -> int:
    """The Warping Score `points` buy: Warping rises as an Ability does."""
    return xp_rules.score_from_xp(points, xp_rules.ABILITY_FACTOR)


def total_points(character: Character) -> int:
    a = character.aging
    return points_for(a.warping_score) + a.warping_points


def typed_problem(score: int, points: int) -> str | None:
    """Why a Warping Score and points typed together can't stand: the
    points toward the next Score stay under the 5 x (Score + 1) that
    raise it (DE p. 389); None if they can."""
    if score < 0:
        return "Warping Score must be 0 or more."
    step = 5 * (score + 1)
    if not 0 <= points < step:
        return (
            f"Warping Points at Score {score} must be 0 to {step - 1}: "
            f"{step} more raise the Score (DE p. 389)."
        )
    return None


def set_total(character: Character, total: int) -> None:
    """Store `total` Warping Points as the Score and the points toward the
    next."""
    a = character.aging
    a.warping_score = score_for(max(0, total))
    a.warping_points = max(0, total) - points_for(a.warping_score)


def opened_to_arts(character: Character) -> bool:
    """A magus, or anyone else whose Hermetic Arts are opened (any Art with
    experience): who a laboratory Disaster's Warping takes to the edge of
    Twilight."""
    return character.type == "magus" or any(
        art.xp > 0 for art in character.arts.values()
    )


def immune(character: Character) -> bool:
    """Whether nothing warps the character: a Might score (Demonic Blood
    gives one, the Great Elixir a Magic Might) makes them part of a realm
    already (DE pp. 75, 389; TMRE p. 44). A Condition that says so counts
    too."""
    return character.being_of_magic or bool(
        effects.collect(sources(character), "warping_immune")
    )


def in_twilight(saga: Saga, character: Character) -> bool:
    """Whether the character is lost in Twilight this season (their body,
    if it stayed, doesn't age: DE p. 229)."""
    until = character.aging.twilight_until
    if not until:
        return False
    season, _, year = until.partition(" ")
    if season not in SEASONS or not year.isdigit():
        return False
    return (saga.current_year, SEASONS.index(saga.current_season)) <= (
        int(year),
        SEASONS.index(season),
    )


def mundane_effects(before: int, after: int) -> list[str]:
    """What a non-magus gains as their Warping Score goes from `before` to
    `after` (DE p. 391)."""
    found: list[str] = []
    for score in range(before + 1, after + 1):
        what = MUNDANE_EFFECTS.get(min(score, 6))
        if what:
            found.append(f"Warping Score {score}: {what}.")
    return found


def aura_points(aura: int, time: str = ALWAYS, year: int = 0) -> int:
    """Warping Points a year from an aura of this strength, by how much of
    their time they spend in it (one point every second year falls in an
    even year)."""
    if aura < 6 or time == AWAY:
        return 0
    strength = min(aura, 10)
    if time not in PART_TIME_POINTS:
        return AURA_POINTS.get(strength, 0)
    each = PART_TIME_POINTS[time].get(strength, 0)
    if 0 < each < 1:
        return 1 if year % 2 == 0 else 0
    return int(each)


@dataclass
class TwilightResult:
    entered: bool
    comprehended: bool = False
    time: str = ""
    seasons: int = 0
    extra_points: int = 0
    notes: list[str] = field(default_factory=list)


def twilight(
    character: Character,
    gained: int,
    aura: int,
    rng: random.Random,
    saga: Saga | None = None,
    *,
    enter: bool = False,
) -> TwilightResult:
    """The avoidance roll (and, failing it, Twilight) after `gained` points
    from one event, already added to the character's Warping. With
    `enter`, the magus chooses Twilight and makes no avoidance roll."""
    a = character.aging
    vim = form_bonus(character, "Vim")
    context = RollContext(roller=character, saga=saga)
    notes: list[str] = []
    botched = False
    if enter:
        notes.append("The magus chooses to enter Twilight.")
    else:
        mine = roll_engine.roll(AVOIDANCE, context, gained, rng)
        theirs = roll_engine.roll(PULL, context, Pull(gained, aura), rng)
        resist, against = mine.total, theirs.total
        notes.append(
            f"Avoiding Twilight: {resist} (Vim Form Bonus {vim:+d}) against "
            f"{against}" + (" (botched)" if mine.botched else "") + "."
        )
        botched = mine.botched
        if not botched and resist >= against:
            notes.append("The magus regains control in two minutes.")
            return TwilightResult(False, notes=notes)
    extra = roll_engine.roll(EXTRA_WARPING, None, None, rng).total
    my_roll = roll_engine.roll(COMPREHENSION, context, gained, rng)
    their_roll = roll_engine.roll(TWILIGHT_SIDE, context, gained, rng)
    comprehend, twilight_total = my_roll.total, their_roll.total
    my_die, their_die = my_roll.die, their_roll.die
    # p. 228 is silent on a tie, so a total that meets the target passes
    # (DE p. 7); against a botched Twilight the magus must beat 0 (p. 228).
    passes = comprehend > 0 if their_die.botched else comprehend >= twilight_total
    understood = not botched and not my_die.botched and passes
    step = a.warping_score
    if understood:
        step -= steps_shorter(character, my_die.value, twilight_total)
    elif my_die.botched:
        step += my_die.botches
    time, seasons = _twilight_time(step, a.warping_score, rng, saga)
    notes.append(
        f"Twilight: {'comprehended' if understood else 'not comprehended'} "
        f"({comprehend} against {twilight_total}"
        + (", botched" if my_die.botched else "")
        + f"); it lasts {time}; +{extra} more Warping Points."
    )
    notes.append(_effects_note(understood, gained + extra))
    return TwilightResult(True, understood, time, seasons, extra, notes)


def _avoidance_lines(context: RollContext, _: object) -> list[Line]:
    """Stamina + Concentration + Vim Form Bonus (DE pp. 228-230)."""
    character = context.roller
    vim = form_bonus(character, "Vim")
    return [
        Line(
            "Stamina", amount=character.characteristics.stamina, source=TWILIGHT_SOURCE
        ),
        *ability_lines(character, "Concentration", TWILIGHT_SOURCE),
        *([Line("Vim Form Bonus", amount=vim, source=TWILIGHT_SOURCE)] if vim else []),
    ]


def _comprehension_lines(context: RollContext, _: object) -> list[Line]:
    """Intelligence + Enigmatic Wisdom (DE pp. 228-230)."""
    character = context.roller
    return [
        Line(
            "Intelligence",
            amount=character.characteristics.intelligence,
            source=TWILIGHT_SOURCE,
        ),
        *ability_lines(character, "Enigmatic Wisdom", TWILIGHT_SOURCE),
    ]


def _body(context: RollContext, _: object) -> list[Line]:
    return body_lines(context.roller)


class Pull(NamedTuple):
    """What pulls a character toward Twilight: the Warping Points one
    event gained them and the local aura."""

    gained: int
    aura: int


def _pull_lines(context: RollContext, pull: Pull) -> list[Line]:
    """Warping Score + the points gained + Enigmatic Wisdom + the local
    aura, which counts as it is, whatever its realm (DE pp. 228-230)."""
    character = context.roller
    return [
        Line(
            "Warping Score",
            amount=character.aging.warping_score,
            source=TWILIGHT_SOURCE,
        ),
        Line("Warping Points gained", amount=pull.gained, source=TWILIGHT_SOURCE),
        *ability_lines(character, "Enigmatic Wisdom", TWILIGHT_SOURCE),
        Line("Aura", amount=pull.aura, source=TWILIGHT_SOURCE),
    ]


def _score_line(context: RollContext, _: object) -> list[Line]:
    """The Twilight's side of comprehension: the Warping Score (DE p. 228)."""
    return [
        Line(
            "Warping Score",
            amount=context.roller.aging.warping_score,
            source=TWILIGHT_SOURCE,
        )
    ]


def _avoidance_botch(_context: RollContext, gained: int, _found: Breakdown) -> int:
    return roll_engine.count_dice(AVOIDANCE_BOTCH_DICE, None, gained)


def _comprehension_botch(_context: RollContext, gained: int, _found: Breakdown) -> int:
    return comprehension_botch_dice(gained)


AVOIDANCE = roll_engine.RollKind[int](
    "Avoiding Twilight",
    sources=(_avoidance_lines, _body),
    botch_dice=_avoidance_botch,
)
PULL = roll_engine.RollKind[Pull](
    "Twilight's pull", sources=(_pull_lines,), botch_dice=0
)
COMPREHENSION = roll_engine.RollKind[int](
    "Comprehending Twilight",
    sources=(_comprehension_lines, _body),
    botch_dice=_comprehension_botch,
)
TWILIGHT_SIDE = roll_engine.RollKind[int](
    "The Twilight's roll",
    sources=(_score_line,),
    botch_dice=_comprehension_botch,
)
EXTRA_WARPING = roll_engine.RollKind[None, None](
    "Extra Twilight Warping", sources=(), stress=False
)


def avoidance(character: Character) -> Breakdown:
    """The roll to avoid Twilight, before the die."""
    return roll_engine.run(AVOIDANCE, RollContext(roller=character), 0)


def comprehension(character: Character) -> Breakdown:
    """The roll to comprehend Twilight, before the die."""
    return roll_engine.run(COMPREHENSION, RollContext(roller=character), 0)


def _one_die(_context: roll_engine.RollContext | None, _: int) -> int:
    """One botch die (DE pp. 228-230)."""
    return 1


def _gained_dice(_context: roll_engine.RollContext | None, gained: int) -> int:
    """One more botch die for each Warping Point gained (DE pp. 228-230)."""
    return gained


AVOIDANCE_BOTCH_DICE = roll_engine.BotchKind[int](
    "Avoiding Twilight", sources=(_one_die,)
)
COMPREHENSION_BOTCH_DICE = roll_engine.BotchKind[int](
    "Comprehending Twilight", sources=(_one_die, _gained_dice)
)


def steps_shorter(character: Character, die: int, twilight_total: int) -> int:
    """How many steps shorter a comprehended Twilight is: each point the
    roll beats the Twilight's total by without Enigmatic Wisdom, the
    wound and Fatigue penalties still counting (DE pp. 228-230)."""
    wisdom = effective_ability(character, "Enigmatic Wisdom")
    margin = int(comprehension(character).total) - wisdom + die - twilight_total
    return max(0, margin)


def comprehension_botch_dice(gained: int) -> int:
    """Each side's botch dice in comprehending Twilight: 1 + the points
    gained (DE pp. 228-230)."""
    return roll_engine.count_dice(COMPREHENSION_BOTCH_DICE, None, gained)


def _twilight_time(
    step: int, score: int, rng: random.Random, saga: Saga | None
) -> tuple[str, int]:
    """The real time a Twilight takes at this step of the table (step 1
    a Diameter, the Warping Score's step its base time), and its seasons."""
    # Row 10 is Final Twilight, reached by a Warping Score of 10 or by a
    # botch's steps down the same table (DE p. 228).
    if score >= 10 or step >= FINAL_STEP:
        return "eternity (Final Twilight)", 10_000
    if step < 1:
        return "a mere moment", 0
    if step == FINAL_STEP - 1:
        years = roll_engine.roll(LONGEST, roll_engine.SagaOnly(saga), None, rng).total
        return f"{years} years", 4 * years
    return TWILIGHT_TIME[step - 1]


def _seven_years(_context: roll_engine.SagaOnly, _: None) -> list[Line]:
    """The table's last row before Final Twilight: seven years + a stress
    die of years (DE p. 228)."""
    return [Line("Seven years", amount=7, source=TWILIGHT_SOURCE)]


LONGEST = roll_engine.RollKind[None, roll_engine.SagaOnly](
    "Twilight's years", sources=(_seven_years,), botch_dice=0
)


def time_for_score(
    score: int, rng: random.Random, saga: Saga | None
) -> tuple[str, int]:
    """The base time of Twilight's table for a Warping Score, and its
    seasons: what an ordeal that lasts "as long as Twilight would" takes."""
    return _twilight_time(score, score, rng, saga)


TWILIGHT_TRAIT_MINIMUM = 7
TWILIGHT_MAJOR_MINIMUM = 11


def twilight_trait_tier(points: int) -> str:
    """The tier of a Virtue or Flaw gained in Twilight (DE p. 230)."""
    if points < TWILIGHT_TRAIT_MINIMUM:
        return ""
    return "Major" if points >= TWILIGHT_MAJOR_MINIMUM else "Minor"


def _effects_note(understood: bool, points: int) -> str:
    """The storyguide's choice of Twilight's effects, sized by the points
    gained in all (DE pp. 229-230)."""
    xp = 2 * points
    tier = twilight_trait_tier(points)
    if understood:
        virtue = (
            f"a {tier} Hermetic or Supernatural Virtue"
            if tier
            else "no Virtue (fewer than 7 points)"
        )
        return (
            f"The storyguide chooses its effects ({points} points): a good "
            f"Twilight Scar, and {xp} xp in an Art, Magic Theory or Enigmatic "
            f"Wisdom, {virtue}, or a new spell of {points} magnitudes."
        )
    flaw = (
        f"a {tier} Hermetic or Supernatural Flaw"
        if tier
        else "no Flaw (fewer than 7 points)"
    )
    return (
        f"The storyguide chooses its effects ({points} points): a bad Twilight "
        f"Scar, and {xp} xp lost from an Art, Magic Theory or Enigmatic Wisdom, "
        f"{flaw}, or spells of {points} magnitudes lost."
    )


CONSTANT_SOURCE = (
    "Ars Magica Definitive Edition, Chapter 10: Warping, Constant "
    "Supernatural Effects, pp. 390-391"
)
#: A season's point for a powerful effect not made for the subject, on top
#: of the year's.
SEASONS_A_YEAR = 4


def constant_points(effect: ConstantEffect) -> int:
    """The Warping Points a constant effect gives each year: 1, and for a
    powerful one neither cast by nor designed for the subject 1 a season
    more (DE p. 391)."""
    if effect.powerful and not effect.designed_for:
        return 1 + SEASONS_A_YEAR
    return 1


def first_point(effect: ConstantEffect) -> int:
    """The Warping Point a powerful effect not made for the subject gives
    when it begins (DE p. 390)."""
    return 1 if effect.powerful and not effect.designed_for else 0
