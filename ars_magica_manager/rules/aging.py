"""Aging and Decrepitude: the yearly roll made in Winter.

- Rolled every Winter from the first after 35 (50 with Strong Faerie Blood),
  or at any age under a Longevity Ritual (then, before that age, 10+ counts
  as 9).
- Aging Total = a stress die (no botch) + age / 10 (rounded up) - Living
  Conditions - the Longevity Ritual's modifier - the familiar's bronze cord,
  plus the Virtues and Flaws that change aging rolls (Faerie Blood -1).
  Virtues and Flaws can also change the Living Conditions (Mild Aging +1),
  the roll to survive a Crisis, or keep Aging Points off the
  Characteristics (Unaging).
- 3+ adds a year of apparent age; 10+ gives Aging Points on the table; 13
  and 22+ give enough to reach the next Decrepitude score, and a Crisis.
- A Characteristic's Aging Points above the absolute value of its score
  lower it by 1 and start again. Every Aging Point is also a Decrepitude
  point: 5 = 1, 15 = 2, 30 = 3, 50 = 4, 75 = 5, and on as an Ability
  (105 = 6, 140 = 7), with no highest score (DE p. 392).
- An animal grog's kind has its own start and age modifier, and rolls
  in other seasons too (rules.animal_aging).
- Age Quickly and Demonic Blood: the effective age is twice the real age
  (used for the roll and a Longevity Ritual's vis), with two rolls a year.
- Nobody in Twilight ages (DE p. 229).
- A Crisis: a simple die + age / 10 + Decrepitude on the Crisis table; a
  Longevity Ritual guarantees survival, then ends. The survivor spends the
  next season recovering.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import NamedTuple

from ..models import Aging, Character, Saga
from . import animal_aging, dice, effects, roll_engine, sites
from . import xp as xp_rules
from .breakdown import Breakdown, Line
from .roll_engine import RollContext
from .scores import sources

SOURCE = (
    "Ars Magica Definitive Edition, Chapter 10: Long-Term Events, Aging, pp. 391-392"
)

START_AGE = 35
CHARACTERISTICS = (
    "intelligence",
    "perception",
    "strength",
    "stamina",
    "presence",
    "communication",
    "dexterity",
    "quickness",
)
#: The Aging table's single-Characteristic rows (10-12 is the player's
#: choice: the app takes the highest score).
_TABLE: dict[int, tuple[str, ...]] = {
    14: ("quickness",),
    15: ("stamina",),
    16: ("perception",),
    17: ("presence",),
    18: ("strength", "stamina"),
    19: ("dexterity", "quickness"),
    20: ("communication", "presence"),
    21: ("intelligence", "perception"),
}
#: The Crisis table: (highest total, result, survival difficulty or None).
CRISIS: tuple[tuple[int, str, int | None], ...] = (
    (8, "Bedridden a week", None),
    (14, "Bedridden a month", None),
    (15, "Minor illness", 3),
    (16, "Serious illness", 6),
    (17, "Major illness", 9),
    (18, "Critical illness", 12),
)
TERMINAL = "Terminal illness (only CrCo 40 saves)"


def decrepitude_score(points: int) -> int:
    """The Decrepitude `points` Aging Points give: they rise as an
    Ability's experience, with no highest score (DE p. 392, totals DE p.
    375)."""
    return xp_rules.score_from_xp(points, xp_rules.ABILITY_FACTOR)


def points_for_score(score: int) -> int:
    """The least Aging Points that give Decrepitude `score`."""
    return xp_rules.ability_xp(max(0, score))


def decrepitude_problem(score: int) -> str | None:
    """Why a typed Decrepitude can't stand; None if it can. The book prints
    no highest score (DE p. 392)."""
    if score >= 0:
        return None
    return "Decrepitude can't be below 0."


def set_decrepitude(aging: Aging, score: int) -> None:
    """Put Decrepitude at `score` (0 or more), its points the least that
    give it."""
    aging.decrepitude = max(0, score)
    aging.decrepitude_points = points_for_score(aging.decrepitude)


def add_decrepitude(aging: Aging, points: int) -> None:
    """Count `points` Aging Points toward Decrepitude, which rises as an
    Ability does (DE p. 392)."""
    aging.decrepitude_points += points
    aging.decrepitude = decrepitude_score(aging.decrepitude_points)


def set_aging_points(aging: Aging, points: dict[str, int]) -> None:
    """Correct the Aging Points of the Characteristics in `points` by hand.
    Decrepitude's points move by as much (DE p. 392); no Characteristic
    drops until a later roll places a point."""
    new = {**aging.aging_points, **points}
    moved = sum(new.values()) - sum(aging.aging_points.values())
    aging.aging_points = {name: n for name, n in new.items() if n}
    add_decrepitude(aging, max(-aging.decrepitude_points, moved))


def _effects(character: Character, applies_to: str) -> list[effects.Effect]:
    return effects.collect(sources(character), applies_to)


def _amount(character: Character, applies_to: str) -> int:
    return int(effects.amount_total(_effects(character, applies_to)))


def start_age(character: Character) -> int:
    """The age the character's aging rolls start at."""
    found = [e.amount or 0 for e in _effects(character, "aging_start")]
    animal = animal_aging.start_age(character)
    return int(max([START_AGE if animal is None else animal, *found]))


def unaging(character: Character) -> bool:
    """Whether Aging Points never lower the character's Characteristics."""
    return bool(_effects(character, "unaging"))


def living_conditions(character: Character, living: int) -> int:
    """The Living Conditions modifier with the character's Virtues and
    Flaws (Mild Aging +1, Poor Living Conditions -1)."""
    return living + _amount(character, "living_conditions")


def aging_rate(character: Character) -> int:
    """How many years of effective age each year adds: 2 with Age Quickly
    or Demonic Blood (DE pp. 76, 119), else 1."""
    found = [int(e.amount or 1) for e in _effects(character, "aging_rate")]
    return max([1, *found])


def add_points(character: Character, name: str, points: int) -> list[str]:
    """Add Aging Points to a Characteristic: they count toward
    Decrepitude, and once more than its score (ignoring the sign) it falls
    by one and they start again, unless the character's Aging Points never
    lower Characteristics. Returns what changed."""
    add_decrepitude(character.aging, points)
    return place_points(character, name, points)


#: How an aging roll's "any Characteristic" point is written in the
#: Aging Points due: its Decrepitude is already counted (DE p. 392: the
#: Crisis rolls with it), so placing it adds only to the Characteristic.
ANY_POINT = "Aging roll"


def place_points(character: Character, name: str, points: int) -> list[str]:
    """Put Aging Points whose Decrepitude is counted into a
    Characteristic: once more than its score (ignoring the sign) it falls
    by one and they start again, unless Aging Points never lower the
    character's Characteristics. Returns what changed."""
    score = getattr(character.characteristics, name)
    after = put_points(
        character.aging.aging_points, name, points, score, unaging(character)
    )
    if after == score:
        return []
    setattr(character.characteristics, name, after)
    return [f"{name.title()} falls to {after:+d}."]


def put_points(
    aging_points: dict[str, int], name: str, points: int, score: int, unaging: bool
) -> int:
    """Add `points` to the Characteristic `name`'s Aging Points: once more
    than its `score` ignoring the sign, the score falls by one and they all
    go (DE p. 391), never when `unaging`. Returns the score after."""
    aging_points[name] = aging_points.get(name, 0) + points
    if aging_points[name] > abs(score) and not unaging:
        aging_points[name] = 0
        return score - 1
    return score


def take_points(aging: Aging, name: str, points: int) -> None:
    """Take up to `points` Aging Points off the Characteristic `name`
    (a Purification), never below none."""
    aging.aging_points[name] = max(0, aging.aging_points.get(name, 0) - points)


AGE_QUICKLY = "vf_age_quickly"


def quick_since(character: Character) -> int | None:
    """The year Age Quickly began, when the Flaw names one (a curse or a
    magical disaster later in life, DE p. 119); None: from birth."""
    for vf in character.virtues_flaws:
        if vf.vf_id == AGE_QUICKLY:
            since = vf.params.get("since", "").strip()
            return int(since) if since.isdigit() else None
    return None


def _quick_from(character: Character) -> int | None:
    """The real age at which the faster aging began (None: from birth)."""
    since, born = quick_since(character), character.background.year_born
    return None if since is None or born is None else max(0, since - born)


def effective_age(character: Character, age: int) -> int:
    """The age the aging table and a Longevity Ritual use: the real age,
    or for one who ages twice as fast, twice it from birth (Demonic Blood,
    DE p. 76) or from the year Age Quickly began."""
    rate = aging_rate(character)
    start = _quick_from(character)
    if rate == 1 or start is None:
        return age * rate
    return age if age <= start else start + (age - start) * rate


def rolls_per_year(character: Character, age: int | None = None) -> int:
    """Aging rolls each Winter: two for one who ages twice as fast, once
    the faster aging has begun."""
    start = _quick_from(character)
    if start is not None and age is not None and age <= start:
        return 1
    return aging_rate(character)


def rolls_this_year(character: Character, age: int | None) -> bool:
    """Whether the character makes an aging roll this Winter: from the age
    aging starts, or with a Longevity Ritual; never a being of Magic the
    Great Elixir made immortal (TMRE p. 44)."""
    if age is None or character.being_of_magic:
        return False
    return age >= start_age(character) or ritual_modifier(character, age) > 0


def ritual_age(character: Character) -> int | None:
    """The age a Longevity Ritual in play was made at; None with no ritual,
    or one whose year isn't recorded."""
    made = character.aging.longevity_year
    born = character.background.year_born
    if not character.aging.longevity_modifier or made is None or born is None:
        return None
    return made - born


def ritual_modifier(character: Character, age: int) -> int:
    """What the Longevity Ritual takes off the roll made at `age`: nothing
    before it was made. One with no year recorded covers every roll."""
    made = ritual_age(character)
    if made is not None and age < made:
        return 0
    return character.aging.longevity_modifier


def first_roll_age(character: Character) -> int:
    """The age the aging rolls begin: earlier than start_age for a ritual
    made before it (DE p. 391)."""
    made = ritual_age(character)
    start = start_age(character)
    return start if made is None else min(start, made)


@dataclass
class AgingResult:
    """What a year's aging roll does to one character (not yet applied)."""

    character_id: str
    total: int
    die: int
    apparent: bool = False
    points: dict[str, int] = field(default_factory=dict)
    #: Aging Points "in any Characteristic": how many, the player choosing
    #: where (DE p. 392); `suggested` is where they would fall, highest
    #: Characteristic first, as the form's default.
    any_points: int = 0
    suggested: list[str] = field(default_factory=list)
    crisis: bool = False
    crisis_text: str = ""
    #: Whether the Longevity Ritual ends (it saw the character through a
    #: Crisis).
    ritual_ends: bool = False
    notes: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class AgingInputs:
    """An aging roll's own figures: the die, the age modifier, the Living
    Conditions modifier and what a Longevity Ritual, a Lesser Elixir taken
    with it and a familiar's bronze cord take off."""

    die: int
    age: int
    living: int
    longevity: int = 0
    elixir: int = 0
    bronze_cord: int = 0


_LIVING = "Living Conditions"


def _own_terms(inputs: AgingInputs) -> list[tuple[Line, str]]:
    taken = (
        ("Longevity Ritual", inputs.longevity),
        ("Lesser Elixir", inputs.elixir),
        ("bronze cord", inputs.bronze_cord),
    )
    terms = [
        (Line("die", amount=inputs.die), f"die {inputs.die}"),
        (Line("age", amount=inputs.age), _signed("age", inputs.age)),
    ]
    if inputs.living:
        terms.append(
            (
                Line(_LIVING, amount=-inputs.living),
                f"- {_LIVING} {inputs.living:+d}",
            )
        )
    terms += [
        (Line(label, amount=-amount), _signed(label, -amount))
        for label, amount in taken
        if amount
    ]
    return terms


def _signed(label: str, amount: float) -> str:
    amount = int(amount)
    return f"{'+' if amount >= 0 else '-'} {label} {abs(amount)}"


def _roll_terms(_context: RollContext, inputs: AgingInputs) -> list[Line]:
    return [line for line, _ in _own_terms(inputs)]


def _roll_effects(context: RollContext, _inputs: AgingInputs) -> list[effects.Effect]:
    """The Virtues and Flaws, the Conditions lasting the season (the roll
    is made once a year, in Winter), and the site's, that change the
    roll."""
    found = effects.collect(sources(context.roller, context.conditions), "aging_roll")
    if context.saga is not None:
        found += sites.character_effects(context.saga, context.roller, "aging_roll")
    return found


#: Aging Total = die + age / 10 - Living Conditions - Longevity Ritual -
#: bronze cord + Virtues and Flaws (DE pp. 391-392).
AGING = roll_engine.RollKind[AgingInputs](
    "Aging", sources=(_roll_terms,), effects=_roll_effects, season=True
)


def _working(inputs: AgingInputs, found: Breakdown) -> str:
    """The Aging Total's working as the diary writes it: "die 8 + age 5 -
    Living Conditions +1 - Faerie Blood 1"."""
    own = _own_terms(inputs)
    parts = [text for _, text in own]
    parts += [_signed(line.label, line.amount or 0) for line in found.lines[len(own) :]]
    return " ".join(parts)


def roll(
    character: Character,
    age: int,
    living: int,
    bronze_cord: int,
    rng: random.Random,
    saga: Saga | None = None,
    *,
    young: bool = False,
) -> AgingResult:
    """The year's aging roll for `character` aged `age`. A `young` roll
    (workshop exertion under 35) takes a simple die for the stress die,
    and its 13 brings no Crisis (City & Guild p. 74)."""
    die = dice.simple_die(rng) if young else dice.stress_die(rng, 0, saga=saga).value
    longevity = ritual_modifier(character, age)
    # The Lesser Elixir, in a dose of his own ritual (TMRE p. 42).
    elixir = character.alchemy.elixir_bonus if character.alchemy is not None else 0
    inputs = AgingInputs(
        die=die,
        age=animal_aging.age_modifier(character, age),
        living=living_conditions(character, living),
        longevity=longevity,
        elixir=elixir if longevity else 0,
        bronze_cord=bronze_cord,
    )
    found = roll_engine.run(AGING, RollContext(roller=character, saga=saga), inputs)
    total = int(found.total)
    if age < start_age(character) and longevity and total >= 10:
        total = 9
    result = AgingResult(character.id, total, die)
    result.notes.append(f"Aging Total {total} ({_working(inputs, found)}).")
    if total >= 3:
        result.apparent = True
    stats = character.characteristics
    if 10 <= total <= 12:
        result.any_points = 1
        result.suggested = [max(CHARACTERISTICS, key=lambda c: getattr(stats, c))]
    elif total in _TABLE:
        result.points = {name: 1 for name in _TABLE[total]}
    elif total == 13 or total >= 22:
        score = decrepitude_score(character.aging.decrepitude_points)
        needed = points_for_score(score + 1) - character.aging.decrepitude_points
        needed = max(1, needed)
        # Suggested over the Characteristics, highest first.
        order = sorted(CHARACTERISTICS, key=lambda c: -getattr(stats, c))
        result.any_points = needed
        result.suggested = [order[i % len(order)] for i in range(needed)]
        result.crisis = not (young and total == 13)
    return result


#: What Decrepitude 4 and 5 mean (DE p. 392; Unaging, p. 114).
FRAIL, DYING = 4, 5

#: Unnatural Vitality: no Crisis from stress above Decrepitude 4, and no
#: need to die at 5 (Lands of the Nile p. 100; Errata p. 87).
UNNATURAL_VITALITY = "vf_unnatural_vitality"


def _vital(character: Character) -> bool:
    return any(vf.vf_id == UNNATURAL_VITALITY for vf in character.virtues_flaws)


def dying(character: Character) -> bool:
    """Whether the character is bedridden and dying of old age: Decrepitude
    5 or more, the Unaging too, but not with Unnatural Vitality."""
    return character.aging.decrepitude >= DYING and not _vital(character)


def frailty(character: Character) -> str:
    """What the character's Decrepitude means once it reaches 4: frail,
    rolling on the Crisis Table for stressful activity (not for the
    Unaging), or at 5 or more bedridden and dying; "" below 4, and from 5
    with Unnatural Vitality."""
    score = character.aging.decrepitude
    if dying(character):
        return (
            f"Decrepitude {score}: bedridden, dying within a few months; no "
            "mortal help can save them (DE p. 392)."
        )
    if FRAIL <= score < DYING and not unaging(character):
        return (
            "Decrepitude 4: extremely frail; a long journey, a fight or other "
            "stressful activity means a roll on the Crisis Table (DE p. 392)."
        )
    return ""


LEPROSY = "vf_leprosy"


def leper(character: Character) -> bool:
    """Leprosy: a Heavy Wound at every Aging Crisis (DE p. 135)."""
    return any(vf.vf_id == LEPROSY for vf in character.virtues_flaws)


#: The Crisis results that can kill: an illness with a survival roll, or
#: worse (DE p. 392).
_HARMLESS_CRISES = tuple(label for _, label, against in CRISIS if against is None)


def fatal_crisis(text: str) -> bool:
    """Whether a Crisis (as crisis() wrote it) is potentially fatal: not
    only bedridden for a week or a month."""
    return not any(f": {label}." in text for label in _HARMLESS_CRISES)


def terminal_crisis(text: str, ritual: bool) -> bool:
    """Whether a Crisis (as crisis() wrote it) kills: a Terminal illness
    with no Longevity Ritual to see the character through (DE p. 392). The
    rare Creo Corpus 40 that could save them is the storyguide's to undo."""
    return f": {TERMINAL}." in text and not ritual


#: Medical attention through a crisis (DE p. 392).
PHYSICIAN = (
    "An attendant's Int + Medicine against 6 adds their Medicine score; only one doctor"
    " helps, and their botch takes 3 off (DE p. 392)."
)


class CrisisInputs(NamedTuple):
    age: int
    decrepitude: int


def _crisis_terms(_context: RollContext, inputs: CrisisInputs) -> list[Line]:
    return [
        Line("Age", amount=inputs.age, source=SOURCE),
        Line("Decrepitude", amount=inputs.decrepitude, source=SOURCE),
    ]


#: A Crisis: a simple die + age / 10 + Decrepitude (DE p. 392).
CRISIS_ROLL = roll_engine.RollKind[CrisisInputs](
    "Aging Crisis", sources=(_crisis_terms,)
)


def crisis(
    character: Character,
    age: int,
    decrepitude: int,
    rng: random.Random,
    saga: Saga | None = None,
) -> tuple[str, bool]:
    """Roll the Crisis: (what happens, whether the Longevity Ritual ends).
    Survival rolls are reported, not decided (the storyguide, medicine and
    magic can change them)."""
    die = dice.simple_die(rng)
    inputs = CrisisInputs(animal_aging.age_modifier(character, age), decrepitude)
    found = roll_engine.run(
        CRISIS_ROLL, RollContext(roller=character, saga=saga), inputs
    )
    total = die + int(found.total)
    ritual = ritual_modifier(character, age) > 0
    what, against = TERMINAL, None
    for top, label, difficulty in CRISIS:
        if total <= top:
            what, against = label, difficulty
            break
    text = f"Aging Crisis: {total} (die {die}): {what}."
    if ritual:
        text += " The Longevity Ritual sees the character through, then ends."
    elif against is not None:
        bonus = _effects(character, "crisis_survival")
        extra = "".join(f" + {e.name} {int(e.amount or 0)}" for e in bonus)
        text += f" Survival: Stamina{extra} stress roll against {against}."
        text += " " + PHYSICIAN
    return text, ritual
