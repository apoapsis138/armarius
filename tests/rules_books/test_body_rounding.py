"""Body figures a fraction can reach, rounded as the Definitive Edition's
Introduction says where the rule itself doesn't: "if it does not, round
down" (DE p. 6), so -0.5 is -1, never 0."""

from __future__ import annotations

from ars_magica_manager.models import Character, Condition, Modifier
from ars_magica_manager.rules import aging, certamen, certamen_duel, derived

from .cases import Case, Dice, table


def _in(*modifiers: Modifier) -> Character:
    character = Character(id="h", name="Held", type="companion")
    character.conditions = [Condition("Held", modifiers=list(modifiers))]
    return character


def test_a_mastered_rune_halves_a_medium_wound_down():
    # Hedge Magic RE p. 121 halves "all penalties to your casting rolls"
    # and names no rounding, so -3 / 2 = -1.5 rounds down (DE p. 6).
    caster = Character(id="r", name="Rune carver", type="companion")
    caster.wounds.medium = 1
    assert [line.amount for line in derived.body_lines(caster, halved=True)] == [-2]


def test_a_halved_light_wound_still_costs_one():
    hurt = _in(Modifier("wound_penalty", multiplier=0.5))
    hurt.wounds.light = 1
    assert derived.character_wound_penalty(hurt) == -1


SOAK = [
    Case("half a point off Soak is a whole point", "DE p. 6", -0.5, -1),
    Case("half a point on Soak is none", "DE p. 6", 0.5, 0),
]


@table(SOAK)
def test_soak_rounds_down(case: Case) -> None:
    assert (
        derived.soak(_in(Modifier("soak", amount=case.inputs))).total == case.expected
    )


SIZE = [
    Case("half a Size smaller is a whole one", "DE p. 6", -0.5, -1),
    Case("half a Size larger is none", "DE p. 6", 0.5, 0),
]


@table(SIZE)
def test_size_rounds_down_and_narrows_the_wound_bands(case: Case) -> None:
    # Each wound band is 5 + Size wide, so Size -1 makes a Light wound 1 to 4.
    size = derived.size(_in(Modifier("size", amount=case.inputs))).whole
    assert size == case.expected
    assert derived.wound_ranges(size)[0] == ("Light", 1, 5 + case.expected)


LIVING = [
    Case("half a point worse is a whole point", "DE p. 6", -0.5, -1),
    Case("half a point better is none", "DE p. 6", 0.5, 0),
]


@table(LIVING)
def test_living_conditions_round_down(case: Case) -> None:
    held = _in(Modifier("living_conditions", amount=case.inputs))
    assert aging.living_conditions(held, 0) == case.expected


def test_two_half_points_off_an_aging_roll_round_once_at_the_total():
    # Two -0.5 modifiers add to -1, then the total rounds down (DE p. 6):
    # die 2 + age 40 / 10 = 4, less 1, is 5. The working shows each half.
    held = Character(id="h", name="Held", type="companion")
    held.conditions = [
        Condition("A", modifiers=[Modifier("aging_roll", amount=-0.5)]),
        Condition("B", modifiers=[Modifier("aging_roll", amount=-0.5)]),
    ]
    found = aging.roll(held, 40, 0, 0, Dice([2]))
    assert found.total == 5
    assert found.notes[0] == "Aging Total 5 (die 2 + age 4 - A 0.5 - B 0.5)."


def test_two_half_points_off_certamen_round_once_at_each_total():
    # Two -0.5 modifiers add to -1 before the total rounds down (DE p. 6),
    # never -1 each.
    magus = Character(id="m", name="Duelist", type="magus")
    magus.conditions = [
        Condition("A", modifiers=[Modifier("certamen_total", amount=-0.5)]),
        Condition("B", modifiers=[Modifier("certamen_total", amount=-0.5)]),
    ]
    found = certamen.certamen_totals(magus, "Creo", "Ignem")
    assert (found.initiative, found.attack_technique, found.resistance) == (-1, -1, -1)


def test_half_a_point_off_certamen_shows_as_a_half_and_takes_a_whole_point():
    # The card keeps the term as it adds in; the total rounds down (DE p. 6).
    magus = Character(id="m", name="Duelist", type="magus")
    magus.conditions = [
        Condition("A", modifiers=[Modifier("certamen_total", amount=-0.5)])
    ]
    assert ("A", -0.5) in certamen.initiative_terms(magus)
    assert ("A", -0.5) in certamen.total_terms(
        magus, "Creo", "Ignem", "Creo", attacking=True
    )
    found = certamen.certamen_totals(magus, "Creo", "Ignem")
    assert (found.initiative, found.attack_technique, found.resistance) == (-1, -1, -1)


def test_a_duel_card_scores_half_a_point_off_as_a_whole_point():
    # The first duelist's Initiative die botches (0, then a botch die of
    # 0): a botch totals no more than the terms, here -0.5 rounded down to
    # -1 (DE pp. 6, 7), and the card shows the half as it adds in.
    one, two = (Character(id=n, name=n, type="magus") for n in ("One", "Two"))
    one.conditions = [
        Condition("A", modifiers=[Modifier("certamen_total", amount=-0.5)])
    ]
    duel = certamen_duel.play(
        None,
        certamen_duel.Plan(one),
        certamen_duel.Plan(two),
        "Creo",
        "Ignem",
        Dice([0, 0, 5]),
    )
    card = duel.rolls[0]
    assert ("A", -0.5) in card.terms
    assert (card.score, card.total) == (-1, -1)


def test_a_fractional_aging_start_rounds_down():
    assert aging.start_age(_in(Modifier("aging_start", amount=40.5))) == 40


def test_a_fractional_aging_rate_rounds_down():
    assert aging.aging_rate(_in(Modifier("aging_rate", amount=2.5))) == 2


def test_an_aging_rate_with_no_amount_ages_a_year_a_year():
    assert aging.aging_rate(_in(Modifier("aging_rate"))) == 1
