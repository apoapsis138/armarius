"""Choosing a Hermetic House and what it gives (DE pp. 45-46).

Pattern: Strategy reduced to a catalog entry. Each House is data in one
`Grants` shape, which the functions here read, so no House is named in code.
"""

from __future__ import annotations

from collections.abc import Collection, Iterator
from dataclasses import dataclass, replace
from typing import Final

from ..catalog import (
    DE_BOOK,
    Catalog,
    CatalogEntry,
    Citation,
    EntryRef,
    House,
    OpenSlot,
    PickOne,
    VirtueOrFlaw,
)
from ..records import AbilityXp, Character, Grant, TakenEntry
from .abilities import ABILITY_STEP
from .breakdown import Line
from .context import RuleContext
from .creation import Check, Mark
from .modifiers import held_virtues_and_flaws
from .scores import xp_for_score

HOUSE_CITATION = Citation(book=DE_BOOK, page=45, verified=True)
#: From best to worst: a step stands as its worst part does.
_WORST: Final[tuple[Mark, ...]] = ("✔", "☞", "○", "✘")


@dataclass(frozen=True, slots=True, kw_only=True)
class Pick:
    """What a player answers one of an entry's choices with."""

    #: The choice's key.
    choice: str
    entry: EntryRef


def grant_entry(character: Character, entry: EntryRef, grant: Grant) -> Character:
    """The character with `entry` as well, marked as free."""
    taken = TakenEntry(id=entry.id, detail=entry.detail, grant=grant)
    return replace(character, virtues_and_flaws=(*character.virtues_and_flaws, taken))


def grant_ability(character: Character, ability: EntryRef, grant: Grant) -> Character:
    """The character with a score of 1 in `ability` for free, on top of what
    they have put into it. One already given for free is left as it is."""
    given = xp_for_score(1, ABILITY_STEP)
    rest: list[AbilityXp] = []
    held = AbilityXp(id=ability.id, detail=ability.detail, xp=0)
    for each in character.abilities:
        if (each.id, each.detail) == (ability.id, ability.detail):
            held = each
        else:
            rest.append(each)
    if held.grant:
        return character
    held = replace(held, xp=held.xp + given, granted_xp=given, grant=grant)
    return replace(character, abilities=(*rest, held))


def remove_grants(character: Character, givers: Collection[str]) -> Character:
    """The character without what any of `givers` gave, keeping the experience
    they put into an Ability themselves."""

    def abilities() -> Iterator[AbilityXp]:
        for held in character.abilities:
            if held.grant is None or held.grant.by not in givers:
                yield held
            elif own := held.xp - held.granted_xp:
                yield replace(held, xp=own, granted_xp=0, grant=None)

    return replace(
        character,
        abilities=tuple(abilities()),
        virtues_and_flaws=tuple(
            taken
            for taken in character.virtues_and_flaws
            if taken.grant is None or taken.grant.by not in givers
        ),
    )


def may_join(context: RuleContext, house_id: str) -> bool:
    """Whether they are a magus, or hold a Virtue or Flaw that opens this
    House to them, as Redcap does House Mercere (DE p. 105)."""
    return context.character.type == "magus" or house_id in _opened(context)


def join_house(
    character: Character, house: House | None, picks: tuple[Pick, ...], catalog: Catalog
) -> Character:
    """The character in `house`, or in none, with what it gives a magus (DE
    p. 45) in place of what any House gave them before. ValueError for a pick
    that answers no choice of the House's, or one answered twice."""
    keys = {choice.key for choice in _choices(character, house)}
    asked = [pick.choice for pick in picks]
    if not keys.issuperset(asked):
        raise ValueError("That House doesn't offer that choice.")
    if len(set(asked)) != len(asked):
        raise ValueError("A choice can be answered only once.")
    givers = {key for key, each in catalog.entries.items() if isinstance(each, House)}
    if character.house:
        givers.add(character.house)
    character = remove_grants(character, givers)
    character = replace(character, house=house.id if house else None)
    if house is None or character.type != "magus":
        return character
    given = Grant(
        by=house.id,
        reason=f"House {house.label()}",
        book=house.citation.book,
        page=house.citation.page,
    )
    for entry in house.grants.entries:
        character = grant_entry(character, entry, given)
    for pick in picks:
        character = grant_entry(
            character, pick.entry, replace(given, choice=pick.choice)
        )
    for ability in house.grants.abilities:
        character = grant_ability(character, ability, given)
    return character


def check_house(context: RuleContext) -> Check | None:
    """Whether a House is chosen, by someone who may join it, and all it gives
    is held."""
    character = context.character
    if character.house is None:
        if character.type == "magus":
            return _check(("○", "None chosen yet."))
        if _opened(context):
            return _check(("☞", "They may join a House, and are in none."))
        return None
    house = context.catalog.get(character.house)
    known = house if isinstance(house, House) else None
    parts: list[tuple[Mark, str]] = []
    if not may_join(context, character.house):
        parts.append(("✘", "Nothing they hold lets them join a House."))
    if known is None:
        parts.append(("☞", "Their House isn't in the catalog, so it can't be checked."))
        return _check(*parts)
    parts.append(("✔", f"House {known.label()}."))
    if character.type != "magus":
        return _check(*parts, house=known)
    parts.extend(_benefit(context, known))
    warping = known.warping
    pending = warping and Line(
        source_id=known.id,
        label=f"Warping Point, {warping.condition}",
        amount=warping.points,
        citation=warping.citation,
    )
    return _check(*parts, house=known, pending=(pending,) if pending else ())


def _opened(context: RuleContext) -> set[str]:
    held, _ = held_virtues_and_flaws(context)
    return {opened for entry, _ in held for opened in entry.opens}


def _choices(
    character: Character, house: House | None
) -> tuple[PickOne | OpenSlot, ...]:
    """What the House asks of them: nothing unless they are a magus."""
    return house.grants.choices if house and character.type == "magus" else ()


def _check(
    *parts: tuple[Mark, str], house: House | None = None, pending: tuple[Line, ...] = ()
) -> Check:
    return Check(
        step="House",
        mark=max((mark for mark, _ in parts), key=lambda mark: _WORST.index(mark)),
        words=" ".join(words for _, words in parts if words),
        citation=house.citation if house else HOUSE_CITATION,
        pending=pending,
    )


def _benefit(context: RuleContext, house: House) -> Iterator[tuple[Mark, str]]:
    """How each thing the House gives a magus stands."""
    character, catalog = context.character, context.catalog
    given = [
        taken
        for taken in character.virtues_and_flaws
        if taken.grant and taken.grant.by == house.id
    ]
    outright = {
        EntryRef(id=taken.id, detail=taken.detail)
        for taken in given
        if taken.grant and not taken.grant.choice
    }
    abilities = {
        EntryRef(id=held.id, detail=held.detail)
        for held in character.abilities
        if held.grant
    }
    if not outright.issuperset(house.grants.entries) or not abilities.issuperset(
        house.grants.abilities
    ):
        yield "✘", "Something the House gives them is missing."
    lacking = sum(
        ref.id not in catalog
        for ref in (*house.grants.entries, *house.grants.abilities)
    )
    if lacking:
        yield "✔", f"The catalog has no entry yet for {lacking} of what it gives."
    for choice in house.grants.choices:
        answers = [t for t in given if t.grant and t.grant.choice == choice.key]
        if not answers:
            yield "○", f"{choice.name}: none chosen yet."
        elif len(answers) > 1:
            yield "✘", f"{choice.name}: more than one is held."
        else:
            yield _answer(choice, answers[0], catalog.get(answers[0].id))


def _answer(
    choice: PickOne | OpenSlot, taken: TakenEntry, entry: CatalogEntry | None
) -> tuple[Mark, str]:
    if isinstance(choice, PickOne):
        if EntryRef(id=taken.id, detail=taken.detail) in choice.options:
            return "✔", ""
        return "✘", f"{choice.name}: what they hold isn't one of the options."
    if entry is None:
        return "☞", f"{choice.name}: what they hold isn't in the catalog."
    if (
        not isinstance(entry, VirtueOrFlaw)
        or (entry.kind, entry.size) != (choice.kind, choice.size)
        or choice.category not in (None, entry.category)
        or choice.outside_category == entry.category
    ):
        return "✘", f"{choice.name}: {entry.label(taken.detail)} isn't one."
    if choice.about:
        return "☞", f"{choice.name}: the troupe judges whether it is {choice.about}."
    return "✔", ""
