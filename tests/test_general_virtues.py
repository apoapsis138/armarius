"""What the General Virtues change and give, and what they can't be held with.

Books cited, all in Ars Magica Fifth Edition: Definitive Edition:
- Academic Concentration and Alluring to (Beings): p. 69
- Giant Blood and Improved Characteristics: pp. 83 and 86
- Redcap and Self-Confident: pp. 105 and 107
- Student of (Realm) and Well-Traveled: pp. 110 and 116
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from conftest import INFO, taken_as
from creation_kit import (
    checks_of,
    drop,
    edit,
    held,
    path_fixture,  # noqa: F401
    send,
    strict_fixture,  # noqa: F401
    writer_fixture,  # noqa: F401
)

from armarius.catalog import EntryRef, load_definitive_edition
from armarius.commands import Applied, SingleWriter, TakeVirtueOrFlaw
from armarius.records import Character, Chosen, TakenEntry
from armarius.rules import (
    NO_AURA,
    RuleContext,
    characteristic_points,
    characteristic_total,
    collect_modifiers,
    confidence_points,
    confidence_score,
    points_held,
)


def _of(character: Character) -> RuleContext:
    return RuleContext(
        saga=INFO,
        character=character,
        place=NO_AURA,
        catalog=load_definitive_edition(),
    )


def _with(*entries: TakenEntry, strength: int = 0) -> RuleContext:
    return _of(
        Character(id="ch", name="A", strength=strength, virtues_and_flaws=entries)
    )


def _as(entry: str, **chosen: str) -> TakenEntry:
    """It held, with each blank answered. `_` stands for a space."""
    answers = (Chosen(blank=k.replace("_", " "), value=v) for k, v in chosen.items())
    return TakenEntry(id=entry, choices=tuple(answers))


MAGIC = _as("vf_student_of_realm", realm="magic")
FAERIE = _as("vf_student_of_realm", realm="faerie")
GREAT_STRENGTH = _as("vf_great_characteristic", characteristic="strength")


def test_a_general_virtue_changes_what_the_book_says_and_no_more() -> None:
    giant = TakenEntry(id="vf_giant_blood")
    for saved, total in ((0, 1), (3, 4)):
        made = characteristic_total(_with(giant, strength=saved), "strength")
        assert made.total == total

    great = replace(GREAT_STRENGTH, copy_id="b")
    for held_too, total in (((GREAT_STRENGTH,), 5), ((GREAT_STRENGTH, great), 6)):
        made = characteristic_total(_with(giant, *held_too, strength=3), "strength")
        assert made.total == total

    improved = (
        TakenEntry(id="vf_improved_characteristics", copy_id=each) for each in "ab"
    )
    assert characteristic_points(_with(*improved)).total == 7 + 3 + 3
    confident = _with(TakenEntry(id="vf_self_confident"))
    assert confidence_score(confident).total == 2
    assert confidence_points(confident).total == 5

    student = _with(
        MAGIC,
        _as("vf_student_of_realm", realm="infernal"),
    )
    added = {
        lore: [
            (line.label, line.amount)
            for line in collect_modifiers(student, "ability", lore)[0]
        ]
        for lore in ("ab_magic_lore", "ab_infernal_lore", "ab_faerie_lore")
    }
    assert added == {
        "ab_magic_lore": [("Student of Magic", 2)],
        "ab_infernal_lore": [("Student of Infernal", 2)],
        "ab_faerie_lore": [],
    }


def test_a_redcap_has_well_traveled_for_nothing_until_it_is_dropped(
    path: Path, writer: SingleWriter
) -> None:
    edit(writer, path, type="companion", virtues_and_flaws=())
    result = send(writer, path, TakeVirtueOrFlaw, entry=EntryRef(id="vf_redcap"))
    assert isinstance(result, Applied)
    now, _ = held(path)
    (given,) = (e for e in now.virtues_and_flaws if e.id == "vf_well_traveled")
    assert given.grant and (given.grant.by, given.grant.reason) == (
        "vf_redcap",
        "given by Redcap",
    )
    alone = tuple(e for e in now.virtues_and_flaws if e.id == "vf_redcap")
    assert points_held(_of(now), "virtue") == points_held(
        _of(replace(now, virtues_and_flaws=alone)), "virtue"
    )
    assert isinstance(drop(writer, path, "vf_redcap"), Applied)
    assert held(path)[0].virtues_and_flaws == ()


def _puissant(ability: str) -> TakenEntry:
    return taken_as("vf_puissant_ability", ability)


GEOMETRY = _as("vf_academic_concentration", subject="geometry")
ALLURING = _as("vf_alluring_to_beings", beings="animals")
GIFTED = TakenEntry(id="vf_the_gift")


@pytest.mark.parametrize(
    ("entries", "amiss"),
    [
        (
            (MAGIC, _puissant("ab_magic_lore")),
            "No one may have both Student of Magic and Puissant Magic Lore.",
        ),
        ((MAGIC, _puissant("ab_faerie_lore")), ""),
        (
            (FAERIE, MAGIC, _puissant("ab_magic_lore")),
            "No one may have both Student of Magic and Puissant Magic Lore.",
        ),
        (
            (GEOMETRY, _puissant("ab_artes_liberales")),
            "No one may have both Academic Concentration and Puissant Artes Liberales.",
        ),
        ((GEOMETRY, _puissant("ab_medicine")), ""),
        (
            (ALLURING, _as("vf_offensive_to_beings", beings="animals")),
            "No one may be both Alluring and Offensive to Animals.",
        ),
        ((ALLURING, _as("vf_offensive_to_beings", beings="faeries")), ""),
        (
            (ALLURING, GIFTED),
            "A character who has The Gift needs the Gentle Gift, or to be Inoffensive"
            " to Animals, to take it.",
        ),
        ((ALLURING, GIFTED, _as("vf_inoffensive_to_beings", beings="animals")), ""),
    ],
)
def test_what_was_chosen_says_which_two_may_not_be_held_together(
    path: Path, writer: SingleWriter, entries: tuple[TakenEntry, ...], amiss: str
) -> None:
    edit(writer, path, virtues_and_flaws=entries)
    said = [
        check.words
        for check in checks_of(writer, path)
        if check.mark == "✘" and check.step.startswith("What ")
    ]
    assert said == ([amiss] if amiss else [])
