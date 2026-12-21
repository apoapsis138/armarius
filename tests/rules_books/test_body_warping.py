"""Warping and its answers, checked against the books:

- Warping Score and Points (DE p. 389): 5 x the new Score raises it, so a
  Score holds 0 to 5 x (Score + 1) - 1 Points, and no Score is below 0.
- Living in a strong aura (DE p. 390): auras over 5 warp, by the table's
  row for the time spent there (always, half, frequently).
- Wizard's Twilight (DE pp. 228-230): a botched avoidance roll means
  Twilight; the time table from a Diameter at step 1, below step 1 a mere
  moment, a Warping Score of 10 Final Twilight, each botch on
  comprehension a step longer; a Virtue from 7 points.
- Effects for a non-magus by realm (DE p. 391; RoP: The Divine p. 62;
  RoP: The Infernal p. 17): the Major Flaw at 6 comes at each Score after.
- 2 or more points at once (RoP: Faerie p. 120): Divine before Infernal
  before Faerie, a reading where the books leave the order open.
- Divine Ascent (RoP: The Divine p. 63): a tie avoids it; months from
  Warping Score 6, three months a season by the saga's reading.
- Vituperation (RoP: The Infernal p. 95; DE p. 7): a tie resists it, a
  botched roll fails.
- Faerie Calling (RoP: Faerie p. 120): good when the total beats 3 x
  (Warping Score - Faerie Rank).
- Instant transport (TME pp. 112, 114; DE p. 390): a level 30 effect is
  powerful and warps the one carried, unless it was designed for them or
  they cast it; a Hermes' or Mercere's Portal never does, since its target
  is the portal's far end.
"""

from __future__ import annotations

from ars_magica_manager.models import (
    Ability,
    Character,
    Characteristics,
    CharacterType,
    Saga,
    ScoredTrait,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import hybrid_magic, realm_warping, warping
from ars_magica_manager.rules.warping import ALWAYS, FREQUENT, HALF
from tests.rules_books.cases import Case, Dice, table


def _person(kind: CharacterType = "magus", score: int = 0, **stats: int) -> Character:
    person = Character(
        id="p", name="P", type=kind, characteristics=Characteristics(**stats)
    )
    warping.set_total(person, warping.points_for(score))
    return person


SCORE_CASES = [
    Case("the last point before Score 3", "DE p. 389", (2, 14), None),
    Case(
        "15 points raise Score 2",
        "DE p. 389",
        (2, 15),
        "Warping Points at Score 2 must be 0 to 14: 15 more raise the Score (DE p. 389).",
    ),
    Case(
        "no Points below 0",
        "DE p. 389",
        (2, -1),
        "Warping Points at Score 2 must be 0 to 14: 15 more raise the Score (DE p. 389).",
    ),
    Case("none at Score 0", "DE p. 389", (0, 0), None),
    Case("4 points stay at Score 0", "DE p. 389", (0, 4), None),
    Case(
        "5 points raise Score 0",
        "DE p. 389",
        (0, 5),
        "Warping Points at Score 0 must be 0 to 4: 5 more raise the Score (DE p. 389).",
    ),
    Case("no Score below 0", "DE p. 389", (-1, 0), "Warping Score must be 0 or more."),
]


@table(SCORE_CASES)
def test_warping_score_and_points(case: Case) -> None:
    score, points = case.inputs
    assert warping.typed_problem(score, points) == case.expected


#: The points over two years, the second of them odd.
AURA_CASES = [
    Case("an aura of 5 doesn't warp", "DE p. 390", (5, ALWAYS), 0),
    Case("aura 6 always: 1 a year", "DE p. 390", (6, ALWAYS), 2),
    Case("aura 6 half the time: none", "DE p. 390", (6, HALF), 0),
    Case("aura 7 half the time: 1 in two years", "DE p. 390", (7, HALF), 1),
    Case("aura 8 half the time: 1 a year", "DE p. 390", (8, HALF), 2),
    Case("aura 9 frequently: 1 a year", "DE p. 390", (9, FREQUENT), 2),
    Case("aura 10 always: 1 a month", "DE p. 390", (10, ALWAYS), 24),
]


@table(AURA_CASES)
def test_aura_warping_over_two_years(case: Case) -> None:
    aura, time = case.inputs
    assert warping.aura_points(aura, time, 0) + warping.aura_points(aura, time, 1) == (
        case.expected
    )


#: (Warping Score, points gained, Intelligence, dice: the extra Warping's
#: simple die, then comprehension's stress die and botch dice, then the
#: Twilight's) -> (its time, its seasons, a few words its notes hold).
TWILIGHT_CASES = [
    Case(
        "step 1 is a Diameter",
        "DE p. 228",
        (1, 1, 0, [5, 3, 2]),
        ("a Diameter (2 minutes)", 0, "no Virtue (fewer than 7 points)"),
    ),
    Case(
        "below step 1 a mere moment",
        "DE p. 228",
        (1, 1, 0, [5, 9, 2]),
        ("a mere moment", 0, "comprehended (9 against 3)"),
    ),
    Case(
        "Warping Score 10 is Final Twilight even comprehended",
        "DE p. 228",
        (10, 1, 5, [5, 9, 2]),
        ("eternity (Final Twilight)", 10_000, "comprehended (14 against 12)"),
    ),
    Case(
        "a botch adds a step",
        "DE p. 228",
        (6, 1, 0, [5, 0, 0, 5, 5]),
        ("a year", 4, "not comprehended (0 against 11, botched)"),
    ),
    Case(
        "7 points bring a Minor Virtue",
        "DE p. 230",
        (1, 2, 0, [5, 3, 2]),
        ("a Diameter (2 minutes)", 0, "a Minor Hermetic or Supernatural Virtue"),
    ),
]


@table(TWILIGHT_CASES)
def test_twilight_time_and_effects(case: Case) -> None:
    score, gained, intelligence, faces = case.inputs
    time, seasons, words = case.expected
    magus = _person(score=score, intelligence=intelligence)
    result = warping.twilight(magus, gained, 0, Dice(faces), enter=True)
    assert (result.time, result.seasons) == (time, seasons)
    assert words in " ".join(result.notes)


def test_a_botched_avoidance_roll_means_twilight() -> None:
    """DE p. 228: a botch on the roll to avoid Twilight."""
    magus = _person(score=1, stamina=5)
    result = warping.twilight(magus, 2, 0, Dice([0, 0, 2]))
    assert result.entered
    assert result.notes[0].endswith("against 5 (botched).")


#: A non-magus's Major Flaw at 6 comes again at 7 (DE p. 391).
REALM_SEVEN_CASES = [
    Case("Magic at 7", "DE p. 391", "Magic", "a Major Flaw from the main sources"),
    Case("Divine at 7", "RoP: The Divine p. 62", "Divine", "a Major Flaw (Blind"),
    Case("Infernal at 7", "RoP: The Infernal p. 17", "Infernal", "Age Quickly"),
]


@table(REALM_SEVEN_CASES)
def test_the_score_6_effect_comes_at_each_score_after(case: Case) -> None:
    (line,) = realm_warping.effects(6, 7, case.inputs)
    assert line.startswith(f"Warping Score 7 ({case.inputs} Warping): ")
    assert case.expected in line


def _holy_power() -> str:
    _, powers = hybrid_magic.methods_and_powers("Divine")
    return min(powers)


def _precedence_magus(*vf_ids: str, seeks_ascent: bool = False) -> Character:
    magus = _person()
    magus.virtues_flaws = [VirtueFlawInstance(vf_id=vf) for vf in vf_ids]
    if seeks_ascent:
        magus.abilities.append(Ability(_holy_power(), xp=5))
        magus.aging.seeks_ascent = True
    return magus


PRECEDENCE_CASES = [
    Case(
        "Infernal before Faerie",
        "RoP: Faerie p. 120",
        _precedence_magus("vf_the_false_gift", "vf_homunculus_wizard"),
        "Infernal",
    ),
    Case(
        "Divine before Infernal",
        "RoP: The Divine p. 63",
        _precedence_magus("vf_the_false_gift", seeks_ascent=True),
        "Divine",
    ),
]


@table(PRECEDENCE_CASES)
def test_which_realm_answers_first(case: Case) -> None:
    saga = Saga(id="s", name="S", characters=[case.inputs])
    assert realm_warping.response_realm(case.inputs, saga=saga) == case.expected


def test_a_tie_avoids_the_divine_ascent() -> None:
    """RoP: The Divine p. 63: Presence 2 + die 5 against 2
    points + die 5."""
    person = _person("companion", presence=2)
    result = realm_warping.divine_ascent(person, 2, 0, Dice([5, 5]), None, False)
    assert not result.entered


def test_ten_months_of_ascent_take_three_seasons() -> None:
    """RoP: The Divine p. 63, read as three months a season."""
    assert realm_warping.ascent_time(6, 4, 0) == (10, "months", 3)


#: Stamina 1 + die against 2 points + die (RoP: The Infernal p. 95).
VITUPERATION_CASES = [
    Case("a tie resists", "RoP: The Infernal p. 95", [5, 4], False),
    Case("a botch fails", "DE p. 7", [0, 0, 5], True),
]


@table(VITUPERATION_CASES)
def test_resisting_vituperation(case: Case) -> None:
    person = _person("companion", stamina=1)
    result = realm_warping.vituperation(person, 2, 0, Dice(case.inputs), None, False)
    assert result.entered is case.expected
    assert ("(botched)" in result.notes[0]) is case.expected


def test_a_calling_is_good_at_the_lowest_rank_it_beats() -> None:
    """RoP: Faerie p. 120: Perception 1 + die 5 = 6 beats 3 x
    (Warping Score 2 - Faerie Rank 1)."""
    person = _person("companion", score=2, perception=1)
    person.personality_traits = [ScoredTrait("Winter", 1, type="Sympathy")]
    result = realm_warping.faerie_calling(person, 2, 0, Dice([5]), None, False)
    assert "Faerie Rank +1: a good Calling." in result.notes[-1]


TRANSIT_CASES = [
    Case("a level 30 transport is powerful", "TME p. 114; DE p. 390", (30, {}), 1),
    Case("a level 25 transport is not", "TME p. 114; DE p. 390", (25, {}), 0),
    Case(
        "one designed for its target",
        "DE p. 390",
        (30, {"designed_for": True}),
        0,
    ),
    Case(
        "one the target cast themselves",
        "DE p. 390",
        (30, {"cast_by_target": True}),
        0,
    ),
    Case(
        "through Hermes' or a Mercere's Portal",
        "TME p. 112",
        (30, {"portal": True}),
        0,
    ),
]


@table(TRANSIT_CASES)
def test_warping_from_instant_transport(case: Case) -> None:
    level, kind = case.inputs
    assert realm_warping.transit_points(level, **kind) == case.expected
