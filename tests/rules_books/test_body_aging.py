"""Aging, the Grogs Aging Chart and the Living Conditions war and medicine
bring, as the books state them:

- The Aging Total is a stress die + age / 10 (rounded up) - Living
  Conditions - the Longevity Ritual; 3 or more ages the character an
  apparent year, 10-12 gives an Aging Point in any Characteristic, 13 and
  22 or more enough Aging Points for the next Decrepitude score and a
  Crisis, 14-21 points in the Characteristics the table names (DE pp.
  391-392).
- Under a Longevity Ritual a character rolls before 35, treating every
  total of 10 or more as 9 until 35 (DE p. 391).
- The Crisis Total is a simple die + age / 10 (rounded up) + Decrepitude:
  8 or less bedridden a week, 9-14 a month, 15 a Minor illness (DE p. 392).
- Decrepitude 4 is extremely frail; at 5 the character is bedridden and
  dying, past the frail roll (DE p. 392).
- Age Quickly: effective age rises two years for every year that passes
  (DE p. 119).
- The Aging Chart: a decade spent partly at one Aging Score and partly at
  another uses the higher; a part of a decade takes its share of the
  chart's numbers and of the apparent-age die, rounding fractions up; the
  chart's points stand alone when no crisis is taken (Grogs pp. 65-66).
- Lords of Men: -1 Living Conditions for a year with a season campaigning
  (p. 102), -2 on the next Aging roll for those returning to land put to
  chevauchee (p. 103), -2 for a year with a season under siege (p. 112).
- A physician's regimen raises Living Conditions after a year, as far as
  the physician's Medicine keeps it (Art & Academe pp. 58-59).
"""

from __future__ import annotations

from ars_magica_manager.models import (
    Ability,
    Aging,
    Background,
    Battle,
    Character,
    Saga,
    Siege,
)
from ars_magica_manager.rules import aging, grog_aging, living
from ars_magica_manager.rules.grog_aging import ChartTotal, Decade
from ars_magica_manager.rules.rounding import round_up
from ars_magica_manager.rules.xp import ability_xp

from .cases import Case, Dice, magus, table, vf

# -- The aging roll (DE pp. 391-392) --

#: (stress die faces, age, Living Conditions) -> (apparent year, any
#: Points, named Points, Crisis).
AGING_TABLE_CASES = [
    Case(
        "2 or less: no apparent aging", "DE p. 392", ([2], 50, 5), (False, 0, {}, False)
    ),
    Case("3 ages an apparent year", "DE p. 392", ([3], 50, 5), (True, 0, {}, False)),
    Case(
        "9: apparent year, no Points", "DE p. 392", ([9], 50, 5), (True, 0, {}, False)
    ),
    Case("10: a Point in any", "DE p. 392", ([5], 50, 0), (True, 1, {}, False)),
    Case("12: a Point in any", "DE p. 392", ([7], 50, 0), (True, 1, {}, False)),
    Case(
        "13: to the next Decrepitude and a Crisis",
        "DE p. 392",
        ([8], 50, 0),
        (True, 5, {}, True),
    ),
    Case(
        "14: Quickness", "DE p. 392", ([9], 50, 0), (True, 0, {"quickness": 1}, False)
    ),
    Case(
        "21: Intelligence and Perception",
        "DE p. 392",
        ([1, 8], 50, 0),  # a doubled 8
        (True, 0, {"intelligence": 1, "perception": 1}, False),
    ),
    Case(
        "22: to the next Decrepitude and a Crisis",
        "DE p. 392",
        ([1, 8], 60, 0),
        (True, 5, {}, True),
    ),
]


@table(AGING_TABLE_CASES)
def test_the_aging_table(case: Case) -> None:
    faces, age, living_mod = case.inputs
    found = aging.roll(magus(), age, living_mod, 0, Dice(faces))
    assert (found.apparent, found.any_points, found.points, found.crisis) == (
        case.expected
    )


#: (stress die face, age) -> the Aging Total, under a Longevity Ritual of 1.
RITUAL_CASES = [
    Case("a total of 10 before 35 counts as 9", "DE p. 391", (8, 30), 9),
    Case("from 35 the total stands", "DE p. 391", (8, 35), 11),
]


@table(RITUAL_CASES)
def test_a_ritual_holds_totals_at_9_before_35(case: Case) -> None:
    face, age = case.inputs
    subject = magus(aging=Aging(longevity_modifier=1))
    assert aging.roll(subject, age, 0, 0, Dice([face])).total == case.expected


#: Longevity Ritual modifier -> whether a 30-year-old rolls this Winter.
ROLLS_BEFORE_35_CASES = [
    Case("a ritual means rolling before 35", "DE p. 391", 1, True),
    Case("no ritual, no roll before 35", "DE p. 391", 0, False),
]


@table(ROLLS_BEFORE_35_CASES)
def test_who_rolls_before_35(case: Case) -> None:
    subject = magus(aging=Aging(longevity_modifier=case.inputs))
    assert aging.rolls_this_year(subject, 30) is case.expected


# -- Crises and Decrepitude (DE p. 392) --

#: (simple die face, Decrepitude) at age 50 -> the Crisis's opening.
CRISIS_CASES = [
    Case("8: bedridden a week", "DE p. 392", (3, 0), "8 (die 3): Bedridden a week."),
    Case("9: bedridden a month", "DE p. 392", (4, 0), "9 (die 4): Bedridden a month."),
    Case(
        "14: bedridden a month", "DE p. 392", (9, 0), "14 (die 9): Bedridden a month."
    ),
    Case("15: a Minor illness", "DE p. 392", (9, 1), "15 (die 9): Minor illness."),
]


@table(CRISIS_CASES)
def test_the_crisis_table(case: Case) -> None:
    face, decrepitude = case.inputs
    text, _ends = aging.crisis(magus(), 50, decrepitude, Dice([face]))
    assert text.startswith(f"Aging Crisis: {case.expected}")


FRAIL_CASES = [
    Case("Decrepitude 4 is frail", "DE p. 392", 4, True),
    Case("Decrepitude 5 is dying, past frail", "DE p. 392", 5, False),
]


@table(FRAIL_CASES)
def test_frail_at_decrepitude_4(case: Case) -> None:
    assert aging.frail(magus(aging=Aging(decrepitude=case.inputs))) is case.expected


def test_age_quickly_from_birth_doubles_the_effective_age() -> None:
    """DE p. 119: effective age rises two years for every year that passes."""
    cursed = magus(
        vf("vf_age_quickly", since="1200"), background=Background(year_born=1200)
    )
    assert aging.effective_age(cursed, 21) == 42


# -- The Grogs Aging Chart (Grogs pp. 65-66) --


def _score_at(age: int) -> int:
    """The Aging Score with Living Conditions 0: age / 10, rounded up."""
    return round_up(age / 10)


#: (first age, end age) -> the decades, on average aging.
DECADE_CASES = [
    Case(
        "a decade wholly at one score keeps it",
        "Grogs p. 65",
        (41, 51),
        [Decade(41, 50, 5, 5, 1)],
    ),
    Case(
        "half a decade takes half, rounded up",
        "Grogs p. 65",
        (41, 46),
        [Decade(41, 45, 5, 3, 1)],
    ),
]


@table(DECADE_CASES)
def test_the_chart_s_decades(case: Case) -> None:
    first, end = case.inputs
    assert grog_aging.decades(first, end, _score_at, "average") == case.expected


#: (decade, simple die) -> years the apparent age moves.
APPARENT_CASES = [
    Case(
        "a part decade's die years are its share, rounded up",
        "Grogs p. 65",
        (Decade(41, 45, 5, 3, 1), 7),
        4,
    ),
]


@table(APPARENT_CASES)
def test_the_chart_s_apparent_age(case: Case) -> None:
    decade, die = case.inputs
    assert grog_aging.apparent_years(decade, die) == case.expected


def test_without_crises_the_chart_s_points_stand_alone() -> None:
    """Grogs p. 66: the chart's points apply as they are if no crisis is
    taken: no crises, no Decrepitude."""
    assert grog_aging.total(
        [Decade(35, 44, 5, 5, 1)], 0, take_crises=False
    ) == ChartTotal(5, 0, 0, 0)


# -- War and medicine on Living Conditions --


def _in_1220(character: Character) -> Saga:
    """A saga in 1220 with `character` and no covenant (Living Conditions 0)."""
    return Saga(id="s", name="S", current_year=1220, characters=[character])


#: Days of a siege begun Spring 1220 with the character inside -> Living
#: Conditions in 1220.
SIEGE_CASES = [
    Case("a season under siege: -2", "Lords of Men p. 112", 91, -2),
    Case("under a season: nothing", "Lords of Men p. 112", 90, 0),
]


@table(SIEGE_CASES)
def test_a_year_under_siege(case: Case) -> None:
    inside = magus()
    saga = _in_1220(inside)
    saga.sieges = [Siege("Siege", inside=[inside.id], days=case.inputs)]
    assert living.living_conditions(saga, inside) == case.expected


#: (ravaged covenant, battle's year, the character's covenant) -> the Aging
#: roll's modifier in 1220.
CHEVAUCHEE_CASES = [
    Case(
        "returning to ravaged land: -2", "Lords of Men p. 103", ("cov", 1220, "cov"), -2
    ),
    Case("another covenant's land", "Lords of Men p. 103", ("far", 1220, "cov"), 0),
    Case("last year's chevauchee", "Lords of Men p. 103", ("cov", 1219, "cov"), 0),
    Case("no chevauchee, no covenant", "Lords of Men p. 103", ("", 1220, ""), 0),
]


@table(CHEVAUCHEE_CASES)
def test_returning_to_land_put_to_chevauchee(case: Case) -> None:
    ravaged, year, home = case.inputs
    returning = magus()
    returning.covenant_id = home
    saga = _in_1220(returning)
    saga.battles = [Battle("Raid", year=year, chevauchee_on=ravaged)]
    assert living.chevauchee_aging(saga, returning) == case.expected


def test_a_season_campaigning_is_one_season() -> None:
    """Lords of Men p. 102: -1 for a year with a season in a campaigning
    army, a whole year (four seasons) bringing a Disease Avoidance roll."""
    soldier = magus(campaign_seasons=["1220 Summer", "1219 Winter"])
    assert living.campaign_seasons(soldier, 1220) == 1


def test_a_regimen_raises_living_conditions_after_a_year() -> None:
    """Art & Academe pp. 58-59: after a year under it, with a chirurgeon of
    Chirurgy 3, a single client's regimen gives +2 from Medicine 5 (+3 needs
    7)."""
    doctor = Character(
        id="d",
        name="Galen",
        type="companion",
        abilities=[
            Ability("Medicine", xp=ability_xp(5)),
            Ability("Chirurgy", xp=ability_xp(3)),
        ],
    )
    patient = Character(id="p", name="Odo", type="companion")
    patient.aging.regimen, patient.aging.regimen_by = 3, "d"
    patient.aging.regimen_since = 1220
    saga = Saga(id="s", name="S", current_year=1221, characters=[doctor, patient])
    assert living.living_conditions(saga, patient) == 2
