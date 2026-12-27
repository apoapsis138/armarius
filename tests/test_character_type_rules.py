"""What is so of everyone of one type of character, read from the catalog."""

from __future__ import annotations

from dataclasses import replace
from typing import Any, get_args

import pytest
from conftest import INFO

from armarius.catalog import (
    DE_BOOK,
    Catalog,
    EntryRef,
    House,
    VirtueFlawAllowance,
    VirtueOrFlaw,
    load_definitive_edition,
)
from armarius.records import AbilityXp, Character, CharacterType, Grant, TakenEntry
from armarius.rules import (
    NO_AURA,
    RuleContext,
    check_house,
    check_mythic_kind,
    check_supernatural_abilities,
    choices_of_house,
    confidence_points,
    confidence_score,
    gain_notes,
    is_of_the_order,
    join_house,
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
    chosen, given = catalog.get("house_bonisagus"), catalog.get("house_tremere")
    assert isinstance(chosen, House) and isinstance(given, House)
    assert bool(choices_of_house(plain, chosen)) == in_a_house
    if in_a_house:
        joined = join_house(plain, given, ())
        assert joined.house == given.id and joined.virtues_and_flaws
        check = check_house(replace(plain, character=joined))
        assert check is not None and check.mark == "✔"
    # Whoever a Virtue lets into a House is given nothing by it.
    redcap = being("vf_redcap", house="house_mercere")
    check = check_house(redcap)
    assert check is not None and (check.mark == "✔") != in_a_house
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


def test_what_a_grog_is_warned_of_comes_in_one_order() -> None:
    catalog = load_definitive_edition()
    given = Grant(by="house_tremere", reason="House", book=DE_BOOK, page=46)
    knight = TakenEntry(id="vf_knight", grant=given)
    held = [TakenEntry(id=id) for id in ("vf_visions", "vf_minor_ambitious")]
    character = Character(
        id="c", name="Ada", type="grog", virtues_and_flaws=(knight, *held)
    )
    context = RuleContext(
        saga=INFO, character=character, place=NO_AURA, catalog=catalog
    )
    noble = catalog.get("vf_landed_noble")
    assert isinstance(noble, VirtueOrFlaw)
    caution, keeps = gain_notes(context, noble, EntryRef(id=noble.id))
    assert caution.startswith("A grog gaining a Major Virtue")
    assert keeps.startswith("Knight stays as well")

    visions = catalog.get("vf_visions")
    assert isinstance(visions, VirtueOrFlaw)
    every = replace(visions, and_categories=("social_status", "personality"))
    notes = gain_notes(context, every, EntryRef(id=every.id))
    for note, opening in zip(
        notes,
        (
            "A Flaw only if",
            "Knight stays as well",
            "A grog shouldn't gain a Story Flaw",
            "They have a Story Flaw already",
            "That makes 2 Personality Flaws",
        ),
        strict=True,
    ):
        assert note.startswith(opening)
