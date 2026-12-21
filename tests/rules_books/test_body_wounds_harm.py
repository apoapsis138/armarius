"""Fatigue, harm, bruises and disease, as the Definitive Edition, Lords of
Men, Art & Academe, Against the Dark and Dies Irae state them:

- Fatigue (DE p. 403): six levels lost and regained one at a time, never
  past Fresh or Unconscious; long-term levels are among those lost, the
  more serious treated as short-term (DE pp. 403-404).
- Injury (DE p. 407): bonus + stress die against Soak + stress die, the
  excess read on the Damage Table, whose last column is death; the Impact
  table's collapsing stone building is +21.
- Deprivation (DE p. 407): a check each period, against 3 and then 1 more,
  a failure a long-term Fatigue level for water or food.
- Form Bonuses (DE pp. 206-209): starvation is Herbam's, and drowning,
  Auram's or Aquam's, is a lack of air.
- Bruises (Lords of Men p. 131): the Damage Table's level as a bruise; each
  bruise's interval and Improvement Ease Factor, and its one residual
  wound at its first improvement.
- Disease (Art & Academe p. 46): Disease Avoidance meets or beats the
  Stable Ease Factor (DE p. 7's equals-or-exceeds), a botch catching it a stage
  worse; a power's disease (Against the Dark p. 116) has no avoidance and
  takes its long-term Fatigue; surgery returns a disease only if it had
  worsened (Art & Academe p. 61).
- Blight (Dies Irae p. 94): any Magic Resistance stops a blight.
"""

from __future__ import annotations

from ars_magica_manager.models import (
    Character,
    Characteristics,
    Condition,
    Disease,
    FatigueLevel,
    Modifier,
    Wounds,
)
from ars_magica_manager.rules import body, disease, fatigue, harm

from .cases import Case, Dice, magus, table


def _person(stamina: int = 0, fatigue_level: FatigueLevel = "fresh") -> Character:
    person = Character(
        id="p",
        name="Pia",
        type="companion",
        characteristics=Characteristics(stamina=stamina),
    )
    person.fatigue_level = fatigue_level
    return person


# -- Fatigue --

FATIGUE = [
    Case(
        "Dazed losing two stops at Unconscious",
        "DE p. 403",
        ("dazed", 2),
        ("unconscious", 1),
    ),
    Case(
        "Winded regaining two stops at Fresh",
        "DE p. 403",
        ("winded", -2),
        ("fresh", -1),
    ),
]


@table(FATIGUE)
def test_fatigue_levels_stop_at_fresh_and_unconscious(case: Case) -> None:
    start, levels = case.inputs
    pia = _person(fatigue_level=start)
    moved = fatigue.tire(pia, levels)
    assert (pia.fatigue_level, moved) == case.expected


def test_long_term_levels_are_those_lost_last() -> None:
    """DE pp. 403-404: "If a character has lost both Long- and Short-Term
    Fatigue levels, the more serious levels are treated as short term."
    Weary from two short-term levels, then three long-term ones lost:
    Unconscious, three of the five long-term."""
    pia = _person(fatigue_level="weary")
    assert fatigue.tire(pia, 3, long_term=True) == 3
    assert (pia.fatigue_level, pia.long_term_fatigue) == ("unconscious", 3)


# -- Injury --

INJURIES = [
    Case(
        "bonus 6 and die 5 against Soak 3 and die 2 is a Medium Wound",
        "DE p. 407",
        (6, [5, 2]),
        (["Damage 11 against Soak 5", "A Medium Wound."], False),
    ),
    Case(
        "a collapsing stone building's excess of 23 kills",
        "DE p. 407",
        (21, [5, 0]),
        (["Damage 26 against Soak 3", "Killed outright."], True),
    ),
]


@table(INJURIES)
def test_an_injury_reads_the_damage_table(case: Case) -> None:
    bonus, faces = case.inputs
    pia = _person(stamina=3)
    done = harm.injury(None, pia, {"bonus": bonus}, Dice(faces))
    assert (done.lines, pia.wounds.dead) == case.expected


# -- Deprivation and the Form that resists it --


def test_deprivation_checks_against_three_then_one_more() -> None:
    """DE p. 407: a Stamina check each period against 3, rising by 1; for
    water a failure costs a long-term Fatigue level."""
    pia = _person()
    done = harm.deprivation(None, pia, {"kind": "water", "periods": 2}, Dice([3, 3]))
    assert done.lines == [
        "Period 1: 3 against 3, holds out.",
        "Period 2: 3 against 4, a long-term Fatigue level (Winded).",
    ]
    assert (pia.long_term_fatigue, pia.wounds.deprived_fatigue) == (1, 1)


def test_starvation_is_resisted_by_herbam_not_by_drowning_forms() -> None:
    """DE pp. 206-209: Herbam resists starvation; drowning, Auram's or
    Aquam's, is suffocation, so a food check marked drowning is still
    Herbam's."""
    herbalist = magus(arts={"herbam": 5})
    done = harm.deprivation(
        None, herbalist, {"kind": "food", "drowning": True}, Dice([9])
    )
    assert done.lines[0] == "Each check (Herbam Form Bonus +1)."


# -- Bruises --


def test_a_blow_under_the_bruise_rule_leaves_a_bruise_of_its_level() -> None:
    """Lords of Men p. 131: "instead of suffering a wound, the target
    suffers a Bruise of the same level"."""
    pia = _person(stamina=3)
    done = harm.bruise(None, pia, {"bonus": 6}, Dice([5, 2]))
    assert done.lines == ["Damage 11 against Soak 5", "A Medium Bruise."]
    assert pia.wounds.bruises == {"medium": 1}


def test_a_bruise_leaves_one_residual_wound_however_often_it_improves() -> None:
    """Lords of Men p. 131: a Heavy Bruise (Ease Factor 15) improving
    leaves a Light Wound; "a single Bruise only leaves a single wound", so
    its improvements to Light (12) and to healed (10) leave none."""
    tough = _person(stamina=10)
    tough.wounds = Wounds(bruises={"heavy": 1})
    assert harm.roll_bruises(None, tough, Dice()) == [
        "Heavy Bruise improves to Medium (15), leaving a Light Wound"
    ]
    assert harm.roll_bruises(None, tough, Dice()) == [
        "Medium Bruise improves to Light (15)"
    ]
    assert harm.roll_bruises(None, tough, Dice()) == ["Light Bruise heals (15)"]
    assert tough.wounds.light == 1
    assert (tough.wounds.bruises, tough.wounds.spent_bruises) == ({}, {})


def test_a_fatal_bruise_leaves_only_its_incapacitating_wound() -> None:
    """Lords of Men p. 131: a Fatal Bruise's first improvement leaves an
    Incapacitating Wound; improving on through Heavy, whose own residual
    is a Light Wound, it leaves no second one."""
    tough = _person(stamina=10)
    tough.wounds = Wounds(bruises={"fatal": 1})
    for _ in range(3):
        harm.roll_bruises(None, tough, Dice())
    assert tough.wounds.bruises == {"medium": 1}
    found = tough.wounds
    assert (found.incapacitating, found.heavy, found.medium, found.light) == (
        1,
        0,
        0,
        0,
    )


def test_a_bruise_rolls_over_its_hours_so_a_sun_spell_aids_it() -> None:
    """Lords of Men p. 131: a Heavy Bruise's interval is two hours, inside
    a Sun Duration (DE p. 304), so a Sun spell's magical aid of +5 holds
    it: Stamina 5 + die 5 + 5 reaches 15."""
    pia = _person(stamina=5)
    pia.wounds = Wounds(bruises={"heavy": 1})
    pia.conditions = [
        Condition("Aid", duration="Sun", modifiers=[Modifier("magical_aid", amount=5)])
    ]
    assert harm.roll_bruises(None, pia, Dice()) == [
        "Heavy Bruise improves to Medium (15), leaving a Light Wound"
    ]


# -- Disease --

MARSH_FEVER = {
    "name": "Marsh fever",
    "level": "Minor",
    "interval": "month",
    "stable": 6,
    "improve": 12,
}

AVOIDANCE = [
    Case(
        "a total short of Stable 6 catches it",
        "A&A p. 46",
        [5],
        (["Disease Avoidance 5 against 6"], "Minor"),
    ),
    Case(
        "a total meeting Stable 6 avoids it",
        "A&A p. 46",
        [6],
        (["Disease Avoidance 6 against 6", "Avoided."], None),
    ),
    Case(
        "a botch catches it a stage worse",
        "A&A p. 46",
        [0, 0],
        (
            ["Disease Avoidance 0 against 6", "Botched: caught a stage worse."],
            "Serious",
        ),
    ),
]


@table(AVOIDANCE)
def test_disease_avoidance_meets_the_stable_ease_factor(case: Case) -> None:
    lines, level = case.expected
    pia = _person()
    done = harm.catch_disease(None, pia, dict(MARSH_FEVER), Dice(case.inputs))
    assert done.lines[: len(lines)] == lines
    assert [d.level for d in pia.wounds.diseases] == ([level] if level else [])


SAP = [
    Case(
        "a power's disease takes no avoidance roll",
        "Against the Dark p. 116",
        [5],
        None,
    ),
    Case(
        "a botch doesn't worsen a power's disease",
        "Against the Dark p. 116",
        [0, 0],
        None,
    ),
]


@table(SAP)
def test_sap_the_life_is_caught_as_it_is_with_two_long_term_levels(case: Case) -> None:
    """Against the Dark p. 116: Sap the Life is Serious, inflicted by the
    power, and takes two Fatigue levels back only when it abates."""
    pia = _person()
    done = harm.catch_disease(
        None, pia, {"aa_disease": disease.SAP_THE_LIFE.name}, Dice(case.inputs)
    )
    assert done.lines[:2] == [
        "Sap the Life is a power's: no Disease Avoidance, its Penetration decides.",
        "2 long-term Fatigue levels lost, regained only when Sap the Life abates.",
    ]
    assert [d.level for d in pia.wounds.diseases] == ["Serious"]
    assert (pia.fatigue_level, pia.long_term_fatigue) == ("weary", 2)


def test_surgery_on_a_disease_that_has_not_worsened_moves_nothing_back() -> None:
    """Art & Academe p. 61: "On a success, the disease returns to its
    starting Severity (if it had worsened)": one still at its first stage
    keeps its stable bonus."""
    ague = Disease("The Ague", level="Major", first_level="Major", bonus=3)
    assert body.operate(ague) is False
    assert (ague.level, ague.bonus, ague.surgery) == ("Major", 3, 3)


BLIGHT = [
    Case(
        "a magus's Corpus 1 is Magic Resistance enough",
        "Dies Irae p. 94",
        ({"corpus": 1}, {}),
        None,
    ),
    Case(
        "a magus's Parma without Arts stops it",
        "Dies Irae p. 94",
        ({}, {"Parma Magica": 1}),
        None,
    ),
]


@table(BLIGHT)
def test_any_magic_resistance_stops_a_blight(case: Case) -> None:
    arts, abilities = case.inputs
    resistant = magus(arts=arts, abilities=abilities)
    done = harm.catch_disease(
        None, resistant, {"aa_disease": disease.CORPUS_PESTILENCE.name}, Dice()
    )
    assert done.lines == [
        f"{disease.CORPUS_PESTILENCE.name}: Magus's Magic Resistance stops the "
        "blight (Dies Irae p. 94)."
    ]
    assert resistant.wounds.diseases == []
