"""The one order every number is worked in: a part, the score, the rule's own
formula, the total, halvings, increases, and the most it may come to.

All *Ars Magica Fifth Edition: Definitive Edition*, printed pages: rounding
p. 6, Affinity with (Ability) p. 69, Linguist p. 91, Potent Magic p. 104, Spell
Improvisation p. 109, Ways of the (Land) p. 115, Deficient Form p. 125, Fish Out
of Water p. 130, Weak Enchanter p. 152, Spontaneous Magic p. 214.
"""

from __future__ import annotations

from dataclasses import replace
from fractions import Fraction
from itertools import accumulate, permutations
from pathlib import Path
from typing import Any

import pytest
from conftest import Falls, made_up_pack

from armarius.catalog import (
    DE_BOOK,
    Citation,
    RatioChange,
    load_definitive_edition,
)
from armarius.records import Character, SagaDate, SagaInfo, TakenEntry
from armarius.rules import (
    NO_AURA,
    Breakdown,
    Line,
    RatioLine,
    RuleContext,
    bare_casting_score,
    casting_total,
    roll,
    switched,
    with_every_roll,
)

SAGA = SagaInfo(name="Durenmar", date=SagaDate(year=1220, month=3, day=1))
HALF = Fraction(1, 2)


def _cited(page: int) -> Citation:
    return Citation(book=DE_BOOK, page=page, verified=True)


def _line(label: str, amount: int, page: int) -> Line:
    return Line(source_id="sample", label=label, amount=amount, citation=_cited(page))


def _ratio(label: str, change: RatioChange, part: Fraction, page: int) -> RatioLine:
    return RatioLine(
        source_id="sample", label=label, change=change, part=part, citation=_cited(page)
    )


DEFICIENCY = _ratio("Deficient Form", "multiply", HALF, 125)
ENCHANTER = _ratio("Weak Enchanter", "multiply", HALF, 152)
AFFINITY = _ratio("Affinity with Latin", "increase", HALF, 69)
LINGUIST = _ratio("Linguist", "increase", Fraction(1, 4), 91)


@pytest.mark.parametrize(
    ("start", "ratios", "reached"),
    [
        (29, (DEFICIENCY,), [14]),
        (26, (DEFICIENCY, ENCHANTER), [13, 6]),
        (3, (AFFINITY, LINGUIST), [5, 7]),
        (8, (AFFINITY, LINGUIST), [12, 15]),
        (9, (DEFICIENCY, LINGUIST), [4, 5]),
        (-4, (AFFINITY,), [-4]),
    ],
)
def test_halvings_round_down_before_increases_round_up_the_largest_first(
    start: int, ratios: tuple[RatioLine, ...], reached: list[int]
) -> None:
    """Rounding down unless told (DE p. 6): two halvings make a quarter (DE
    pp. 125, 152). An Affinity and Linguist each round up (DE pp. 69, 91)."""
    for order in permutations(ratios):
        made = Breakdown(
            total_kind="soak", lines=(_line("Base", start, 6),), ratios=order
        )
        assert made.total == reached[-1]
        worked = made.terms[1:]
        assert {(each.label, each.citation) for each in worked} == {
            (each.label, each.citation) for each in ratios
        }
        assert list(accumulate((each.amount for each in worked), initial=start)) == [
            start,
            *reached,
        ]


def test_a_spontaneous_spell_is_divided_then_added_to_then_halved() -> None:
    """(Casting Score + stress die) / 2, and "Modifiers that affect the casting
    total are not divided" (DE p. 214). A Deficiency halves what that comes to
    (DE p. 125): 22 and a 6 are 14, 17 with Spell Improvisation's 3, then 8."""
    made = Breakdown(
        total_kind="formulaic_casting",
        lines=(_line("Creo", 8, 214), _line("Ignem", 6, 214), _line("Others", 8, 214)),
        formula=_ratio("Tiring", "multiply", HALF, 214),
        on_total=(_line("Spell Improvisation", 3, 109),),
        ratios=(DEFICIENCY,),
    )
    thrown = roll(Falls(6), made, saga=SAGA, mode="stress")
    assert thrown.total == 8
    assert [(line.amount, line.citation.page) for line in thrown.lines[3:]] == [
        (-14, 214),
        (3, 109),
        (-9, 125),
    ]
    # A Confidence Point adds to the result once that is known (DE p. 29).
    assert replace(thrown, confidence_points=1).total == 11
    assert (
        roll(
            Falls(6),
            Breakdown(
                total_kind="ability",
                lines=(_line("Base", 30, 6),),
                ratios=(DEFICIENCY,),
                most=_line("Most", 10, 6),
            ),
            saga=SAGA,
            mode="stress",
        ).total
        == 10
    )


def _virtue(name: str, *modifiers: dict[str, Any], **more: Any) -> dict[str, Any]:
    return {
        "id": f"vf_{name}",
        "kind": "virtue",
        "name": name.replace("_", " ").title(),
        "size": "minor",
        "category": "general",
        "modifiers": list(modifiers),
        **more,
    }


def _claimed(name: str) -> dict[str, Any]:
    return {"when": {"kind": "circumstance", "circumstance": name}}


def _casts(amount: int, **more: Any) -> dict[str, Any]:
    return {"total": "formulaic_casting", "amount": amount, **more}


POTENT = {"kind": "unstacked", "among": "potent_magic", "affects": "score"}
IMPROVISED = {"kind": "unstacked"}
MADE_UP = (
    _virtue("potent_minor", _casts(3, **POTENT, **_claimed("potent"))),
    _virtue("potent_always", _casts(3, **POTENT)),
    _virtue("potent_major", _casts(6, **POTENT)),
    _virtue("improvised", _casts(5, **IMPROVISED), most_copies=2, most_alike=2),
    _virtue("two_more", _casts(2)),
    _virtue("four_more", _casts(4)),
    _virtue("one_less", _casts(-1)),
    _virtue(
        "halved",
        {
            "kind": "ratio",
            "total": "formulaic_casting",
            "change": "multiply",
            "numerator": 1,
            "denominator": 2,
        },
    ),
    _virtue(
        "land",
        {"total": "every_roll", "amount": 3, **_claimed("land")},
        {"total": "every_roll", "affects": "botch_dice", "amount": -1},
    ),
    _virtue("stressed", {"total": "stress_roll", "amount": -1}),
)


def _context(folder: Path, *held: str, claims: tuple[str, ...] = ()) -> RuleContext:
    return RuleContext(
        saga=SAGA,
        character=Character(
            id="ch",
            name="Bo",
            virtues_and_flaws=tuple(TakenEntry(id=f"vf_{each}") for each in held),
        ),
        place=NO_AURA,
        catalog=made_up_pack(folder, *MADE_UP, base=load_definitive_edition()),
        claimed_circumstances=frozenset(claims),
    )


def _casting_total(context: RuleContext) -> Breakdown:
    return casting_total(context, bare_casting_score(context, "creo", "ignem"))


def test_what_is_added_to_a_casting_total_is_not_in_the_casting_score(
    tmp_path: Path,
) -> None:
    """A Casting Total is the Casting Score and the die (DE p. 213)."""
    context = _context(tmp_path, "two_more", "potent_major", "halved")
    assert bare_casting_score(context, "creo", "ignem").total == 6
    assert _casting_total(context).total == 4


@pytest.mark.parametrize(
    ("held", "added"),
    [
        # "only one Potent Magic Virtue applies to any single activity" (p. 104)
        (("potent_always", "potent_major"), {"Potent Major": 6}),
        # "does not stack with other bonuses to his Casting Total" (p. 109)
        (("improvised", "two_more"), {"Improvised": 5}),
        (("improvised", "improvised"), {"Improvised": 5}),
        (("improvised", "two_more", "four_more"), {"Two More": 2, "Four More": 4}),
        # What takes away, or adds to the score, is no bonus to the total.
        (
            ("improvised", "one_less", "two_more", "potent_major"),
            {"Improvised": 5, "One Less": -1, "Potent Major": 6},
        ),
    ],
)
def test_what_does_not_stack_counts_only_when_it_is_the_best(
    tmp_path: Path, held: tuple[str, ...], added: dict[str, int]
) -> None:
    for order in permutations(held):
        made = _casting_total(_context(tmp_path, *order))
        changed = {each.label: each.amount for each in made.terms if each.amount}
        assert changed == added
        assert made.total == sum(added.values())


@pytest.mark.parametrize("claimed_first", [True, False])
def test_of_two_equal_bonuses_the_one_that_needs_no_claim_counts(
    tmp_path: Path, claimed_first: bool
) -> None:
    held = ("potent_minor", "potent_always")
    context = _context(
        tmp_path, *(held if claimed_first else held[::-1]), claims=("potent",)
    )
    made = _casting_total(context)
    assert {each.label: each.amount for each in made.terms if each.amount} == {
        "Potent Always": 3
    }


def test_a_claimed_bonus_that_is_passed_over_still_has_its_line(tmp_path: Path) -> None:
    context = _context(tmp_path, "potent_minor", "potent_major", claims=("potent",))
    made = _casting_total(context)
    assert made.total == 6
    assert ("Potent Minor, with a better one", 0) in [
        (each.label, each.amount) for each in made.terms
    ]


@pytest.mark.parametrize(
    ("mode", "stress_dice", "added"),
    [("simple", True, 3), ("stress", True, 2), ("stress", False, 3)],
)
def test_what_adds_to_every_roll_or_every_stress_roll_adds_to_any(
    tmp_path: Path, mode: Any, stress_dice: bool, added: int
) -> None:
    """ "All rolls" (DE p. 115), and "all stress rolls" (DE p. 130), of which
    there are none with Stress dice switched off (DE p. 524)."""
    context = replace(
        _context(tmp_path, "land", "stressed", claims=("land",)),
        saga=switched(SAGA, "stress_dice", on=stress_dice),
    )
    bare = Breakdown(total_kind="personality", lines=(_line("Brave", 1, 28),))
    made = with_every_roll(context, bare, mode)
    assert made.total == 1 + added
    assert [each.amount for each in made.botch_dice] == [-1]
