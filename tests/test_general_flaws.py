"""What the shipped General Flaws change, close, replace and take away.

Books cited, all in Ars Magica Fifth Edition: Definitive Edition: pp. 119, 122,
129, 130 and 148, as each case says.
"""

from __future__ import annotations

from dataclasses import replace
from functools import partial
from pathlib import Path

import pytest
from conftest import INFO, assert_refused_unchanged, writer_on
from creation_kit import (
    CHILDHOOD,
    LATER,
    MAKING,
    NATIVE,
    checks_of,
    edit,
    held,
    path_fixture,  # noqa: F401
    send,
    step_of,
    strict_fixture,  # noqa: F401
    writer_fixture,  # noqa: F401
)
from rules_kit import MUNDANE

from armarius.catalog import EntryRef, load_definitive_edition
from armarius.commands import (
    Applied,
    Desk,
    FinishCreation,
    Refused,
    RollAbility,
    SingleWriter,
    SpendCreationXp,
    TakeVirtueOrFlaw,
)
from armarius.records import AbilityXp, Characteristic, Chosen, TakenEntry
from armarius.rules import (
    NO_AURA,
    RuleContext,
    characteristic_total,
    check_raised_scores,
)

SHIPPED = load_definitive_edition()
BRAWL = "ab_brawl"
#: Ability Block of a group the player names, and the Abilities in it.
STREET = (
    ("abilities", "named"),
    ("name of the group", "Street skills"),
    ("abilities in it", "ab_carouse"),
    ("abilities in it", "ab_guile"),
)
MARTIAL = (("abilities", "martial"),)


def flaw(key: str, *choices: tuple[str, ...]) -> TakenEntry:
    """It held with each (blank, answer), or (blank, answer, kind), chosen."""
    chosen = (Chosen(blank=b, value=v, detail="".join(d)) for b, v, *d in choices)
    return TakenEntry(id=f"vf_{key}", choices=tuple(chosen))


def take(writer: SingleWriter, path: Path, wanted: TakenEntry) -> Applied | Refused:
    asked = EntryRef(id=wanted.id, choices=wanted.choices)
    result = send(writer, path, TakeVirtueOrFlaw, entry=asked, picks=())
    assert isinstance(result, Applied | Refused)
    return result


class Falls:
    """Dice that fall on these faces and no more."""

    def __init__(self, *faces: int) -> None:
        self.faces = list(faces)

    def face(self, sides: int) -> int:
        return self.faces.pop(0) or sides


def whoever(*holds: TakenEntry, **scores: int) -> RuleContext:
    now = replace(MAKING, virtues_and_flaws=holds, **scores)  # type: ignore[arg-type]
    return RuleContext(saga=INFO, character=now, place=NO_AURA, catalog=SHIPPED)


@pytest.mark.parametrize(
    ("ability", "adjustment", "falls", "botches"),
    [
        (BRAWL, 0, (0, 5), 1),
        (BRAWL, 0, (0, 0), 1),
        (BRAWL, 1, (0, 0, 0), 2),
        (BRAWL, -1, (0,), 1),
        (BRAWL, 0, (5,), 0),
        ("ab_swim", 0, (0, 5), 0),
    ],
)
def test_any_zero_with_an_ability_they_are_careless_with_is_a_botch(
    path: Path, ability: str, adjustment: int, falls: tuple[int, ...], botches: int
):
    """DE p. 122: at least a single botch, whatever the botch dice show, and
    only with the Ability it names."""
    with writer_on(path, dice=Falls(*falls)) as writer:
        edit(
            writer,
            path,
            abilities=tuple(AbilityXp(id=each, xp=15) for each in (BRAWL, "ab_swim")),
            virtues_and_flaws=(flaw("careless_with_ability", ("ability", BRAWL)),),
        )
        rolled = send(
            writer,
            path,
            RollAbility,
            actor=Desk(),
            place=MUNDANE,
            mode="stress",
            ability_id=ability,
            characteristic="dexterity",
            botch_adjustment=adjustment,
        )
    assert isinstance(rolled, Applied)
    [roll] = rolled.rolls
    assert (roll.botches, roll.botched) == (botches, botches > 0)


@pytest.mark.parametrize(
    ("holds", "scores", "asked", "total", "marked"),
    [
        # DE p. 148.
        ((flaw("uninspirational"),), {"presence": 2}, "presence", 0, 1),
        ((flaw("uninspirational"),), {"presence": 2}, "stamina", 0, 1),
        ((flaw("uninspirational"),), {"communication": -2}, "communication", -2, 0),
    ],
)
def test_a_flaw_holds_a_characteristic_to_its_limit(
    holds: tuple[TakenEntry, ...],
    scores: dict[str, int],
    asked: Characteristic,
    total: int,
    marked: int,
):
    context = whoever(*holds, **scores)
    assert characteristic_total(context, asked).total == total
    assert [each.mark for each in check_raised_scores(context)] == ["✘"] * marked


def test_a_feral_upbringing_takes_the_place_of_the_first_five_years(
    path: Path, writer: SingleWriter, *, strict: bool
):
    """DE pp. 129-130: 120 experience points of its own, and no language. What
    the steps it replaces had bought stays, and is marked."""
    for budget, target, detail, amount in (
        (NATIVE, "ab_living_language", "Occitan", 75),
        (CHILDHOOD, "ab_swim", "", 30),
    ):
        spent = send(
            writer,
            path,
            SpendCreationXp,
            budget=budget,
            target=target,
            detail=detail,
            amount=amount,
        )
        assert isinstance(spent, Applied)
    assert isinstance(take(writer, path, flaw("feral_upbringing")), Applied)

    steps = {check.step: check for check in checks_of(writer, path)}
    for replaced in ("Native Language", "Early Childhood"):
        assert steps[replaced].mark == "✘"
        assert "Feral Upbringing" in steps[replaced].words
    own = steps["Feral Upbringing"].budget
    assert own is not None and own.total == 120
    assert steps["Living Language: Occitan"].mark == "✘"
    assert len(held(path)[0].creation_ledger) == 2
    finish = partial(send, writer, path, FinishCreation)
    if strict:
        assert_refused_unchanged(writer, path, finish, match="creation rules")
    else:
        assert isinstance(finish(), Applied)


@pytest.mark.parametrize(
    ("trained", "block", "closed", "left"),
    [
        (True, STREET, (LATER, "ab_carouse", ""), (LATER, "ab_folk_ken", "")),
        (True, MARTIAL, (LATER, "ab_bows", ""), (LATER, "ab_brawl", "")),
        # They could learn none of these without it, so it is marked too.
        (False, MARTIAL, (LATER, "ab_bows", ""), (LATER, "ab_brawl", "")),
        # All but their native language.
        (
            True,
            (("abilities", "languages"),),
            (LATER, "ab_living_language", "French"),
            (NATIVE, "ab_living_language", "Occitan"),
        ),
    ],
)
def test_an_ability_block_closes_its_whole_group_and_marks_what_was_spent(
    path: Path,
    writer: SingleWriter,
    trained: bool,
    block: tuple[tuple[str, str], ...],
    closed: tuple[str, str, str],
    left: tuple[str, str, str],
):
    """DE p. 119."""
    if trained:
        assert isinstance(take(writer, path, TakenEntry(id="vf_warrior")), Applied)
    blocked = flaw("ability_block", *block)
    step = step_of(take(writer, path, blocked), SHIPPED.label(blocked))
    assert (step and step.mark) == (None if trained else "✘")
    for budget, target, detail in (closed, left):
        spent = send(
            writer,
            path,
            SpendCreationXp,
            budget=budget,
            target=target,
            detail=detail,
            amount=5,
        )
        assert isinstance(spent, Applied)
    marked = {check.step for check in checks_of(writer, path) if check.mark == "✘"}
    names = [
        SHIPPED.label(AbilityXp(id=key, detail=detail, xp=5))
        for _, key, detail in (closed, left)
    ]
    assert [name in marked for name in names] == [True, False]
