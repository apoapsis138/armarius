"""What is so of everyone of one type of character, read from the catalog."""

from __future__ import annotations

from dataclasses import replace
from typing import Any, get_args

import pytest
from conftest import INFO

from armarius.catalog import (
    Catalog,
    EntryRef,
    VirtueFlawAllowance,
    VirtueOrFlaw,
    load_definitive_edition,
)
from armarius.records import AbilityXp, Character, CharacterType, TakenEntry
from armarius.rules import (
    NO_AURA,
    RuleContext,
    check_house,
    check_mythic_kind,
    check_supernatural_abilities,
    confidence_points,
    confidence_score,
    gain_notes,
    is_of_the_order,
    open_houses,
    open_kinds,
)

#: By type: their Confidence Score and Points (DE pp. 29, 52); whether they
#: are of a House (DE p. 45) and of a kind of Mythic Companion (DE p. 55);
#: whether The Gift lets them have a Supernatural Ability with no Virtue (DE
#: p. 64); and what is said as they gain a second Minor Personality Flaw, a
#: third (DE p. 63), a Story Flaw and a Major Virtue (Grogs pp. 62-63).
TYPES: dict[CharacterType, tuple[object, ...]] = {
    "magus": (1, 3, True, False, False, "", "a character", False, False),
    "companion": (1, 3, False, False, True, "", "a character", False, False),
    "Mythic Companion": (1, 3, False, True, True, "", "a character", False, False),
    "grog": (0, 0, False, False, True, "a grog", "a grog", True, True),
}
#: As for a type of which the catalog says nothing.
NO_RULES = (1, 3, False, False, True, "", "", False, False)


def _rules_of(catalog: Catalog, type: CharacterType) -> tuple[object, ...]:
    def being(*held: str, **more: Any) -> RuleContext:
        entries = tuple(
            TakenEntry(id=id, copy_id=f"c{at}") for at, id in enumerate(held)
        )
        character = Character(
            id="c", name="Ada", type=type, virtues_and_flaws=entries, **more
        )
        return RuleContext(
            saga=INFO, character=character, place=NO_AURA, catalog=catalog
        )

    def said(gained: str, *held: str) -> str:
        entry = catalog.get(gained)
        assert isinstance(entry, VirtueOrFlaw)
        return " ".join(gain_notes(being(*held), entry, EntryRef(id=gained)))

    def who(many: int, *held: str) -> str:
        words = said("vf_minor_ambitious", *held)
        for each, most in (("a grog", 1), ("a character", 2)):
            if (
                f"That makes {many} Personality Flaws; {each} should have no more "
                f"than {most} (DE p. 63)."
            ) in words:
                return each
        assert "Personality Flaws" not in words
        return ""

    plain = being()
    in_a_house = check_house(plain) is not None
    assert in_a_house == is_of_the_order(plain) == bool(open_houses(plain))
    of_a_kind = check_mythic_kind(plain) is not None
    assert of_a_kind == bool(open_kinds(plain))
    gifted = being("vf_the_gift", abilities=(AbilityXp(id="ab_second_sight", xp=5),))
    ability = check_supernatural_abilities(gifted)
    assert ability is not None
    one = "vf_minor_ambitious"
    return (
        confidence_score(plain).total,
        confidence_points(plain).total,
        in_a_house,
        of_a_kind,
        ability.mark == "✔",
        who(2, one),
        who(3, one, "vf_major_ambitious"),
        "A grog shouldn't gain a Story Flaw unless it's temporary or they're "
        "becoming a companion (Grogs p. 62)." in said("vf_visions"),
        "A grog gaining a Major Virtue: the troupe should be cautious, unless "
        "they're becoming a companion (Grogs p. 63)." in said("vf_landed_noble"),
    )


@pytest.mark.parametrize("type", get_args(CharacterType))
def test_each_type_has_the_rules_its_allowance_says_and_no_others(
    type: CharacterType,
) -> None:
    shipped = load_definitive_edition()
    assert _rules_of(shipped, type) == TYPES[type]

    allowed = shipped.allowance_for(type)
    assert allowed is not None
    others = {
        id: entry
        for id, entry in shipped.entries.items()
        if not isinstance(entry, VirtueFlawAllowance)
    }
    assert _rules_of(replace(shipped, entries=others), type) == NO_RULES
    # The rules go with the entry, whatever the type is called.
    other: CharacterType = "companion" if type == "grog" else "grog"
    moved = {**others, allowed.id: replace(allowed, character_type=other)}
    assert _rules_of(replace(shipped, entries=moved), other) == TYPES[type]
