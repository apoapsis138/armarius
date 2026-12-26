"""Rolls, Ability Totals and auras, each value worked from the book.

All *Ars Magica Fifth Edition: Definitive Edition*, printed pages: dice and
botches p. 7, rounding p. 6, Abilities p. 157 and p. 158, the Advancement
Table p. 49, Casting Score p. 213, Realm Interaction p. 411, stress dice left
out p. 524.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from fractions import Fraction
from itertools import product
from pathlib import Path
from typing import Any, cast

import pytest
from conftest import Falls, made_up_pack

from armarius.catalog import (
    DE_BOOK,
    Ability,
    Catalog,
    Citation,
    CitedTable,
    Modifier,
    Spell,
    TableRow,
    TotalKind,
    VirtueOrFlaw,
    load_definitive_edition,
)
from armarius.records import AbilityXp, Character, Realm, SagaInfo, TakenEntry
from armarius.rules import (
    AbilityStanding,
    Breakdown,
    DieMode,
    Line,
    Place,
    RuleContext,
    ability_score_total,
    ability_standing,
    ability_total,
    against,
    base_botch_dice,
    botch_chance,
    casting_score,
    characteristic_roll,
    ease_factor,
    roll,
    round_down,
    round_up,
    switched,
)

PAGE = Citation(book=DE_BOOK, page=7, verified=True)
CATALOG = load_definitive_edition()
MUNDANE = Place(realm="mundane", aura=0)
SAGA = SagaInfo(name="Durenmar", year=1220, season="Spring")


def _context(character: Character, place: Place = MUNDANE) -> RuleContext:
    return RuleContext(saga=SAGA, character=character, place=place, catalog=CATALOG)


def _ability(entry_id: str) -> Ability:
    entry = CATALOG.get(entry_id)
    assert isinstance(entry, Ability)
    return entry


def _sum(amount: int, kind: TotalKind = "ability", botch_dice: int = 0) -> Breakdown:
    def line(value: int) -> Line:
        return Line(source_id="sample", label="Sample", amount=value, citation=PAGE)

    return Breakdown(
        total_kind=kind,
        lines=(line(amount),),
        botch_dice=(line(botch_dice),) if botch_dice else (),
    )


@pytest.mark.parametrize(
    ("mode", "faces", "modifiers", "total"),
    [
        pytest.param("simple", (0,), 3, 13, id="a simple 0 is ten"),
        pytest.param("simple", (1,), 3, 4, id="a simple 1 is one"),
        pytest.param("stress", (6,), 9, 15, id="the book's 6"),
        pytest.param("stress", (1, 1, 5), 9, 29, id="the book's 1, 1, 5"),
        pytest.param("stress", (1, 0), 9, 29, id="a 0 after a 1 is ten, doubled"),
        pytest.param("stress", (0, 4), 9, 9, id="a 0 that doesn't botch"),
    ],
)
def test_a_die_adds_to_its_breakdown(
    mode: DieMode, faces: Sequence[int], modifiers: int, total: int
) -> None:
    """DE p. 7."""
    dice = Falls(*faces)
    made = roll(dice, _sum(modifiers), saga=SAGA, mode=mode)
    assert (made.total, made.botches) == (total, 0)
    assert made.die.faces + made.die.botch_faces == tuple(faces)
    assert dice.left == []


@pytest.mark.parametrize(("face", "total"), [(0, 13), (1, 4)])
def test_a_stress_die_switched_off_falls_as_a_simple_one(face: int, total: int) -> None:
    """DE p. 524: "simply ignore stress dice, and always use a simple die". A 0
    is ten and throws no botch dice, and a 1 isn't thrown again."""
    dice = Falls(face)
    saga = switched(SAGA, "stress_dice", on=False)
    made = roll(dice, _sum(3), saga=saga, mode="stress", botch_adjustment=2)
    assert (made.total, made.botched, made.die.mode) == (total, False, "simple")
    assert made.stress_switched_off
    plain = roll(Falls(face), _sum(3), saga=saga, mode="simple")
    assert (plain.total, plain.stress_switched_off) == (total, False)


@pytest.mark.parametrize(
    ("kind", "modifiers", "total"),
    [("ability", 9, 0), ("ability", -4, -4), ("formulaic_casting", -4, 0)],
)
def test_a_botch_counts_each_zero_and_takes_the_total(
    kind: TotalKind, modifiers: int, total: int
) -> None:
    """DE p. 7: a botch is never above 0, and a Casting Total's is 0 (p. 213).
    The base die, the rule's one and the one asked for are thrown together."""
    dice = Falls(0, 0, 7, 0)
    made = roll(
        dice, _sum(modifiers, kind, 1), saga=SAGA, mode="stress", botch_adjustment=1
    )
    assert (made.botches, made.total) == (2, total)
    assert made.die.botch_faces == (0, 7, 0)
    assert made.botched


@pytest.mark.parametrize(
    ("rule_dice", "adjustment", "cant_botch", "thrown"),
    [
        pytest.param(0, 0, False, 1, id="the base is one die"),
        pytest.param(3, 0, False, 4, id="a rule adds to it"),
        pytest.param(3, 2, False, 6, id="and the asker to that"),
        pytest.param(3, -2, False, 2, id="or takes from it"),
        pytest.param(0, -3, False, 0, id="never below none"),
        pytest.param(3, 2, True, 0, id="can't botch, whatever the rules add"),
    ],
)
def test_botch_dice_are_a_base_and_an_adjustment(
    rule_dice: int, adjustment: int, cant_botch: bool, thrown: int
) -> None:
    """DE p. 7: "The base for most situations is a single botch die", and with
    none to throw a first 0 is "simply a roll of zero"."""
    breakdown = _sum(-4, botch_dice=rule_dice)
    base = base_botch_dice(breakdown, adjustment=adjustment)
    assert (base[0].amount, base[0].citation) == (1, PAGE)
    assert base[1:] == breakdown.botch_dice

    made = roll(
        Falls(0, *[5] * thrown),
        breakdown,
        saga=SAGA,
        mode="stress",
        botch_adjustment=adjustment,
        cant_botch=cant_botch,
    )
    assert len(made.die.botch_faces) == thrown
    assert (made.botch_adjustment, made.cant_botch) == (adjustment, cant_botch)
    # A first 0 that doesn't botch adds nothing, and keeps a sum below 0.
    assert (made.total, made.botched) == (-4, False)


def test_floored_lines_take_the_same_botch_dice_in_either_order() -> None:
    """A floor is the fewest dice its own line may leave (DE p. 91). The book has
    no two floors on one roll. The engine takes the higher first, 4 to 3 and
    then 3 to 1, so that both count in full."""
    more = _sum(0, botch_dice=3).botch_dice
    high, low = (
        replace(more[0], source_id=f"floor_{floor}", amount=-2, floor=floor)
        for floor in (3, 1)
    )
    for floored in ((high, low), (low, high)):
        breakdown = replace(_sum(0), botch_dice=(*more, *floored))
        base = base_botch_dice(breakdown, adjustment=0)
        assert sum(line.amount for line in base) == 1
    for wrong in ({"floor": -1}, {"amount": 1}):
        with pytest.raises(ValueError, match="floor"):
            replace(high, **wrong)


@pytest.mark.parametrize(
    ("faces", "modifiers", "target", "met", "margin", "botched"),
    [
        pytest.param((6,), 3, 9, True, 0, False, id="equal is enough"),
        pytest.param((8,), 3, 9, True, 2, False, id="over by two"),
        pytest.param((5,), 3, 9, False, -1, False, id="one short"),
        pytest.param((0, 0), 9, 9, False, -9, True, id="a botch"),
        pytest.param((0, 0), 9, 0, True, 0, True, id="botched, 0 against 0"),
        pytest.param((0, 5), -2, -2, True, 0, False, id="a 0 with a negative sum"),
    ],
)
def test_a_roll_is_judged_against_its_ease_factor(
    faces: Sequence[int],
    modifiers: int,
    target: int,
    met: bool,
    margin: int,
    botched: bool,
) -> None:
    """DE p. 7: "If the total equals or exceeds the Ease Factor, the action
    succeeds"."""
    line = ease_factor(target, Catalog({}))
    assert (line.label, line.amount, line.citation) == ("Ease Factor", target, PAGE)
    made = roll(Falls(*faces), _sum(modifiers), saga=SAGA, mode="stress", target=line)
    assert made.outcome == against(made.total, line)
    assert made.outcome is not None
    assert (made.outcome.met, made.outcome.margin) == (met, margin)
    assert made.botched == botched
    assert roll(Falls(5), _sum(1), saga=SAGA, mode="simple").outcome is None


@pytest.mark.parametrize(
    ("xp", "score"), [(0, 0), (1, 0), (4, 0), (5, 1), (14, 1), (15, 2), (75, 5)]
)
def test_ability_total_comes_from_xp(xp: int, score: int) -> None:
    """DE p. 49 for the scores, p. 157 for having none, p. 158 for the sum."""
    awareness = AbilityXp(id="ab_awareness", xp=xp, specialty="searching")
    context = _context(
        Character(id="ch-a", name="A", perception=2, abilities=(awareness,))
    )

    def total(*, specialty: bool) -> Breakdown:
        return ability_total(
            context,
            _ability("ab_awareness"),
            characteristic="perception",
            specialty=specialty,
        )

    plain = total(specialty=False)
    assert [(line.label, line.amount, line.citation.page) for line in plain.lines] == [
        ("Perception", 2, 158),
        ("Awareness", score, 161),
    ]
    assert [line.amount for line in plain.botch_dice] == ([] if xp else [3])
    with_specialty = total(specialty=True)
    assert with_specialty.total == 2 + score + 1
    assert with_specialty.lines[-1].label == "Specialty: searching"


def test_an_ability_with_a_blank_is_held_apart_and_may_need_experience() -> None:
    """DE p. 157 and p. 159: each Area Lore is an Ability of its own, and an
    asterisked one can't be used with no experience in it."""
    lore = _ability("ab_area_lore")
    held = (
        AbilityXp(id="ab_area_lore", detail="Normandy", xp=30),
        AbilityXp(id="ab_area_lore", detail="Provence", xp=5),
        AbilityXp(id="ab_area_lore", detail="Rome", xp=0),
    )
    context = _context(Character(id="ch-b", name="B", abilities=held))

    def last_line(detail: str, *, specialty: bool = False) -> Line:
        return ability_total(
            context,
            lore,
            detail=detail,
            characteristic="intelligence",
            specialty=specialty,
        ).lines[-1]

    assert (last_line("Normandy").label, last_line("Normandy").amount) == (
        "Area Lore: Normandy",
        3,
    )
    assert last_line("Provence").amount == 1
    for untrained in ("Rome", "Iberia"):
        with pytest.raises(ValueError, match="no experience in Area Lore: "):
            last_line(untrained)
    with pytest.raises(ValueError, match="no specialty"):
        last_line("Normandy", specialty=True)
    with pytest.raises(ValueError, match="Awareness is a single Ability"):
        ability_total(
            context,
            _ability("ab_awareness"),
            detail="forest",
            characteristic="perception",
            specialty=False,
        )


@pytest.mark.parametrize(
    ("realm", "aura", "modifier", "botch_dice"),
    [
        ("mundane", 0, None, None),
        ("magic", 5, 5, None),
        ("faerie", 4, 2, 4),
        ("faerie", 5, 2, 5),
        ("faerie", 1, 0, 1),
        ("divine", 3, -9, 3),
        ("infernal", 5, -5, 5),
    ],
)
def test_an_aura_helps_or_hinders_magic(
    realm: Realm, aura: int, modifier: int | None, botch_dice: int | None
) -> None:
    """DE p. 411, whose own examples are Dominion 3 and Faerie 4. Encumbrance
    is taken away whatever the aura (DE p. 213)."""
    pilum = CATALOG.get("spell_pilum_of_fire")
    assert isinstance(pilum, Spell)
    burdened = Character(id="ch-c", name="C", encumbrance=3)
    score = casting_score(
        _context(burdened, Place(realm=realm, aura=aura)), pilum, within_focus=False
    )
    assert score.total == (modifier or 0) - 3
    added = [line.amount for line in score.lines if line.source_id == "aura"]
    assert added == ([] if modifier is None else [modifier])
    assert [line.amount for line in score.botch_dice] == (
        [] if botch_dice is None else [botch_dice]
    )


def test_the_botch_chance_is_the_books_and_the_dices_own() -> None:
    """DE p. 8's table, in tenths of a percent, for 1 to 10 botch dice; and
    p. 7: "never higher than 10%"."""
    printed = [10, 19, 27, 34, 41, 47, 52, 57, 61, 65]
    chances = [botch_chance(dice) for dice in range(1, 11)]
    assert [round(chance * 1000) for chance in chances] == printed
    assert botch_chance(0) == botch_chance(-2) == 0
    assert botch_chance(99) < botch_chance(100) < Fraction(1, 10)

    # Every way one to three botch dice can fall after a first 0.
    for dice in (1, 2, 3):
        botched = sum(
            roll(
                Falls(0, *faces),
                _sum(0),
                saga=SAGA,
                mode="stress",
                botch_adjustment=dice - 1,
            ).botched
            for faces in product(range(10), repeat=dice)
        )
        assert Fraction(botched, 10 ** (dice + 1)) == botch_chance(dice)


def test_a_fraction_rounds_down_or_up_below_zero_too() -> None:
    """DE p. 6."""
    halves = [Fraction(5, 2), Fraction(-5, 2), Fraction(-3)]
    assert [round_down(value) for value in halves] == [2, -3, -3]
    assert [round_up(value) for value in halves] == [3, -2, -3]


def test_ease_factor_is_named_from_the_catalog_table() -> None:
    """DE p. 8 names each printed step (24+ open-ended); values between steps
    keep no name and cite p. 7. A pack's own table works under any entry id."""
    for amount, label, page in (
        (0, "Ease Factor (Trivial)", 8),
        (3, "Ease Factor (Simple)", 8),
        (6, "Ease Factor (Easy)", 8),
        (9, "Ease Factor (Average)", 8),
        (12, "Ease Factor (Hard)", 8),
        (15, "Ease Factor (Very Hard)", 8),
        (18, "Ease Factor (Impressive)", 8),
        (21, "Ease Factor (Remarkable)", 8),
        (24, "Ease Factor (Almost impossible)", 8),
        (30, "Ease Factor (Almost impossible)", 8),
        (-3, "Ease Factor", 7),
        (1, "Ease Factor", 7),
        (7, "Ease Factor", 7),
        (23, "Ease Factor", 7),
    ):
        line = ease_factor(amount, CATALOG)
        assert (
            line.label,
            line.amount,
            line.citation.page,
            line.citation.verified,
        ) == (label, amount, page, True)

    custom_cite = Citation(book="House Rules", page=11, verified=False)
    custom = Catalog(
        {
            "custom_scale_id": CitedTable(
                id="custom_scale_id",
                name="House Scale",
                citation=custom_cite,
                measures="ease_factor",
                columns={"label": "text"},
                rows=(TableRow(low=10, high=10, values={"label": "Daunting"}),),
            )
        }
    )
    named = ease_factor(10, custom)
    assert (named.source_id, named.label, named.citation) == (
        "custom_scale_id",
        "Ease Factor (Daunting)",
        custom_cite,
    )
    assert ease_factor(9, custom).label == "Ease Factor"
    assert ease_factor(9, Catalog({})).label == "Ease Factor"


def test_ability_score_total_and_standing() -> None:
    """DE p. 49 (Advancement Table), p. 157 (specialty +1, untrained refusal):
    `ability_score_total` counts the specialty and a Modifier aimed at the
    Ability, as an Ability roll does, and `ability_standing` lists every held Ability with type, specialty, score, xp
    and next_score_xp while keeping entries absent from loaded packs."""
    character = Character(
        id="ch-stand",
        name="Aldric",
        abilities=(
            AbilityXp(id="ab_awareness", xp=0),
            AbilityXp(id="ab_area_lore", detail="Normandy", xp=14, specialty="legends"),
            AbilityXp(id="ab_magic_theory", xp=15, specialty="inventing spells"),
            AbilityXp(
                id="ab_from_unloaded_pack", detail="Thule", xp=75, specialty="ice"
            ),
        ),
    )
    context = _context(character)
    awareness = _ability("ab_awareness")
    area_lore = _ability("ab_area_lore")
    magic_theory = _ability("ab_magic_theory")

    gifted = VirtueOrFlaw(
        id="vf_gifted_theorist",
        name="Gifted Theorist",
        citation=magic_theory.citation,
        kind="virtue",
        size="minor",
        category="hermetic",
        modifiers=(Modifier(total="ability", target="ab_magic_theory", amount=2),),
    )
    aimed = replace(
        context,
        character=replace(character, virtues_and_flaws=(TakenEntry(id=gifted.id),)),
        catalog=Catalog({**CATALOG.entries, gifted.id: gifted}),
    )

    def lines(total: Breakdown) -> list[tuple[str, int, int]]:
        return [(line.label, line.amount, line.citation.page) for line in total.lines]

    score = ability_score_total(aimed, magic_theory, specialty=True)
    assert lines(score) == [
        ("Magic Theory", 2, 168),
        ("Specialty: inventing spells", 1, 157),
        ("Gifted Theorist", 2, 168),
    ]
    rolled = ability_total(
        aimed, magic_theory, characteristic="intelligence", specialty=True
    )
    assert rolled.lines[1:] == score.lines
    blanked = ability_score_total(context, area_lore, detail="Normandy")
    assert lines(blanked) == [("Area Lore: Normandy", 1, 159)]
    untrained = ability_score_total(context, awareness)
    assert (untrained.total, [line.amount for line in untrained.botch_dice]) == (0, [3])

    with pytest.raises(ValueError, match="no specialty"):
        ability_score_total(context, awareness, specialty=True)
    with pytest.raises(ValueError, match="no experience"):
        ability_score_total(context, area_lore, detail="Provence")

    standing = ability_standing(context)
    assert standing == (
        AbilityStanding(
            ability_id="ab_awareness",
            detail="",
            name="Awareness",
            type="general",
            specialty="",
            score=0,
            xp=0,
            next_score_xp=5,
            citation=awareness.citation,
        ),
        AbilityStanding(
            ability_id="ab_area_lore",
            detail="Normandy",
            name="Area Lore: Normandy",
            type="general",
            specialty="legends",
            score=1,
            xp=14,
            next_score_xp=15,
            citation=area_lore.citation,
        ),
        AbilityStanding(
            ability_id="ab_magic_theory",
            detail="",
            name="Magic Theory",
            type="arcane",
            specialty="inventing spells",
            score=2,
            xp=15,
            next_score_xp=30,
            citation=magic_theory.citation,
        ),
        AbilityStanding(
            ability_id="ab_from_unloaded_pack",
            detail="Thule",
            name="ab_from_unloaded_pack (Thule)",
            type=None,
            specialty="ice",
            score=5,
            xp=75,
            next_score_xp=105,
            citation=None,
        ),
    )


def test_bare_characteristic_roll_rules_function(tmp_path: Path) -> None:
    """DE p. 7, p. 27, p. 44: a bare Characteristic roll adds Characteristic
    (with child age and Characteristic Modifiers, never Ability Modifiers) plus
    a die against an Ease Factor, with no untrained botch dice."""
    catalog = made_up_pack(
        tmp_path / "char_roll",
        {
            "id": "vf_iron_will",
            "kind": "virtue",
            "name": "Iron Will",
            "size": "minor",
            "category": "general",
            "page": 2,
            "modifiers": [
                {
                    "total": "characteristic",
                    "target": "stamina",
                    "amount": 2,
                },
                {"total": "ability", "amount": 5},
            ],
        },
        base=CATALOG,
    )
    # Born 1210 in 1220 -> age 10 -> child modifier -2 (DE p. 44).
    child = Character(
        id="ch-child",
        name="Pip",
        year_of_birth=1210,
        stamina=1,
        virtues_and_flaws=(TakenEntry(id="vf_iron_will"),),
    )
    context = RuleContext(saga=SAGA, character=child, place=MUNDANE, catalog=catalog)
    # Stamina 1 - 2 (child aged 10) + 2 (Iron Will) = 1; die 8 -> total 9 vs EF 9.
    made = characteristic_roll(
        Falls(8), context, "stamina", mode="stress", ease_factor=9
    )
    assert made.breakdown.total_kind == "characteristic"
    assert [(line.source_id, line.amount) for line in made.breakdown.lines] == [
        ("stamina", 1),
        ("age", -2),
        ("vf_iron_will", 2),
    ]
    assert made.breakdown.botch_dice == ()
    assert (made.total, made.outcome) == (9, (True, 0))
    assert made.target is not None and made.target.label == "Ease Factor (Average)"

    # Stress 0 throws only the 1 base botch die (no untrained 3).
    botch_check = characteristic_roll(
        Falls(0, 5), context, "stamina", mode="stress", ease_factor=9
    )
    assert (len(botch_check.die.botch_faces), botch_check.botched) == (1, False)

    with pytest.raises(ValueError, match="not a Characteristic"):
        characteristic_roll(Falls(5), context, cast(Any, "encumbrance"), mode="simple")
