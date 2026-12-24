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
    Ability,
    CatalogEntry,
    Citation,
    EntryRef,
    Grants,
    House,
    OpenSlot,
    PickOne,
    VirtueOrFlaw,
)
from ..records import AbilityXp, Character, Grant, TakenEntry
from .abilities import ABILITY_STEP
from .breakdown import Line
from .context import RuleContext
from .creation import Check, Mark, worst
from .modifiers import held_entries, held_virtues_and_flaws, is_opened
from .scores import xp_for_score
from .taking import drop_entry, limit_reached, take_entry

HOUSE_CITATION = Citation(book=DE_BOOK, page=45, verified=True)
_STRAY: Final[tuple[Mark, str]] = (
    "✘",
    "They still have what a House gave and theirs doesn't. Choosing a House "
    "again, or none, takes it back.",
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Pick:
    """What a player answers one of an entry's choices with."""

    #: The choice's key in the chosen House's entry.
    choice: str
    entry: EntryRef


def grant_ability(character: Character, ability: EntryRef, grant: Grant) -> Character:
    """The character with a score of 1 in `ability` for free, on top of what
    they have put into it. However many give it, the score of 1 is given once."""
    given = xp_for_score(1, ABILITY_STEP)
    rest: list[AbilityXp] = []
    held = AbilityXp(id=ability.id, detail=ability.detail, xp=0)
    for each in character.abilities:
        if (each.id, each.detail) == (ability.id, ability.detail):
            held = each
        else:
            rest.append(each)
    if not held.grants:
        held = replace(held, xp=held.xp + given, granted_xp=given, grants=(grant,))
    else:
        held = replace(held, grants=(*held.grants, grant))
    return replace(character, abilities=(*rest, held))


def remove_grants(character: Character, givers: Collection[str]) -> Character:
    """The character without what any of `givers` gave, keeping the experience
    they put into an Ability themselves."""

    def abilities() -> Iterator[AbilityXp]:
        for held in character.abilities:
            left = tuple(grant for grant in held.grants if grant.by not in givers)
            if left or not held.grants:
                yield replace(held, grants=left)
            elif own := held.xp - held.granted_xp:
                yield replace(held, xp=own, granted_xp=0, grants=())

    for taken in character.virtues_and_flaws:
        if taken.grant and taken.grant.by in givers:
            character = drop_entry(character, taken)
    return replace(character, abilities=tuple(abilities()))


def may_join(context: RuleContext, house_id: str) -> bool:
    """Whether they are a magus, or hold a Virtue or Flaw that opens this
    House to them, as Redcap does House Mercere (DE p. 105)."""
    return context.character.type == "magus" or is_opened(context, house_id)


def join_house(
    context: RuleContext, house: House | None, picks: tuple[Pick, ...]
) -> Character:
    """The character in `house`, or in none, with what it gives a magus (DE
    p. 45) in place of what any House gave them before. What it gives
    outright is left out where what they took themselves leaves no room for it.
    ValueError if nothing they hold without that lets them join, for a pick
    that answers no choice of the House's or one answered twice, or for one
    that isn't a Virtue or Flaw the catalog knows or the choice names, or
    that they can't take again."""
    catalog = context.catalog
    before = {_ref(held): held.specialty for held in context.character.abilities}
    character = remove_grants(context.character, _houses(context.character))
    if house and not may_join(replace(context, character=character), house.id):
        raise ValueError("Nothing this character has lets them join that House.")
    offered = _offered(character, house)
    choices = {choice.key: choice for choice in offered.choices}
    if len({pick.choice for pick in picks}) != len(picks):
        raise ValueError("A choice can be answered only once.")
    for pick in picks:
        if (choice := choices.get(pick.choice)) is None:
            raise ValueError("That House doesn't offer that choice.")
        entry = catalog.get(pick.entry.id)
        # An option the choice names is allowed before the catalog has it.
        options = choice.options if isinstance(choice, PickOne) else ()
        awaited = entry is None and pick.entry.id in {option.id for option in options}
        if not awaited and not isinstance(entry, VirtueOrFlaw):
            raise ValueError("The catalog has no such Virtue or Flaw.")
    character = replace(character, house=house.id if house else None)
    if house is None:
        return character
    given = Grant(
        by=house.id,
        by_house=True,
        reason=f"House {house.label()}",
        book=house.citation.book,
        page=house.citation.page,
    )
    for entry in offered.entries:
        now = replace(context, character=character)
        if not limit_reached(now, entry):
            character = take_entry(now, entry, given)
    for pick in picks:
        character = take_entry(
            replace(context, character=character),
            pick.entry,
            replace(given, choice=pick.choice),
        )
    for ability in offered.abilities:
        character = grant_ability(character, ability, given)
    # One taken back and given again keeps its specialty.
    return replace(
        character,
        abilities=tuple(
            replace(held, specialty=held.specialty or before.get(_ref(held), ""))
            for held in character.abilities
        ),
    )


def check_house(context: RuleContext) -> Check | None:
    """Whether a House is chosen, by someone who may join it, and what it
    gives is held and nothing any other gave."""
    character = context.character
    if character.house is None:
        if _holds_a_stray(context, None):
            return _check(_STRAY)
        if character.type == "magus":
            return _check(("○", "None chosen yet."))
        if any(isinstance(context.catalog.get(key), House) for key in _opened(context)):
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
    if _holds_a_stray(context, known):
        parts.append(_STRAY)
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


def _offered(character: Character, house: House | None) -> Grants:
    """What the House gives them: nothing unless they are a magus."""
    return house.grants if house and character.type == "magus" else Grants()


def _houses(character: Character) -> set[str]:
    """The id of every House that gave them something they have."""
    entries = (taken.grant for taken in character.virtues_and_flaws if taken.grant)
    abilities = (grant for held in character.abilities for grant in held.grants)
    return {grant.by for grant in (*entries, *abilities) if grant.by_house}


def _gave(house: House | None, grant: Grant) -> bool:
    return house is not None and grant.by_house and grant.by == house.id


def _holds_a_stray(context: RuleContext, house: House | None) -> bool:
    """Whether they have for free what a House gave and theirs doesn't."""
    character = context.character
    offered = _offered(character, house)
    keys = {choice.key for choice in offered.choices}

    return any(
        not _gave(house, grant)
        or (grant.choice not in keys if grant.choice else ref not in offered.entries)
        for taken in character.virtues_and_flaws
        if (grant := taken.grant) and grant.by_house and (ref := _ref(taken))
    ) or any(
        not _gave(house, grant) or grant.choice or _ref(held) not in offered.abilities
        for held in character.abilities
        for grant in held.grants
        if grant.by_house
    )


def _ref(held: TakenEntry | AbilityXp) -> EntryRef:
    return EntryRef(id=held.id, detail=held.detail)


def _check(
    *parts: tuple[Mark, str], house: House | None = None, pending: tuple[Line, ...] = ()
) -> Check:
    return Check(
        step="House",
        mark=worst(mark for mark, _ in parts),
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
        if taken.grant and _gave(house, taken.grant)
    ]
    held, unknown = held_entries(context)
    counted = [taken for _, taken in held]
    past_limit = [t for t in given if t.id not in unknown and t not in counted]
    outright = {
        _ref(taken)
        for taken in given
        if taken.grant and not taken.grant.choice and taken not in past_limit
    }
    abilities = {
        _ref(held)
        for held in character.abilities
        if any(_gave(house, grant) for grant in held.grants)
    }
    missing = [ref for ref in house.grants.entries if ref not in outright]
    no_room = [words for ref in missing if (words := _no_room(context, ref))]
    for words in no_room:
        yield "✘", words
    if len(missing) > len(no_room) or not abilities.issuperset(house.grants.abilities):
        yield "✘", "Something the House gives them is missing."
    lacking = sum(
        not isinstance(catalog.get(ref.id), kind)
        for refs, kind in (
            (house.grants.entries, VirtueOrFlaw),
            (house.grants.abilities, Ability),
        )
        for ref in refs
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
            (taken,) = answers
            mark, words = _answer(choice, taken, catalog.get(taken.id))
            if mark != "✘" and taken in past_limit:
                mark, words = "✘", _no_room(context, _ref(taken))
            yield mark, words


def _no_room(context: RuleContext, ref: EntryRef) -> str:
    """That what they hold leaves no room for `ref`, which the House gives
    them, in words. Empty if it leaves room."""
    entry = context.catalog.get(ref.id)
    limit = limit_reached(context, ref)
    if entry is None or not limit:
        return ""
    return (
        f"The House gives them {entry.label(ref.detail)}, which can be taken {limit}, "
        "and what they have leaves no room for it. Dropping theirs and choosing the "
        "House again makes it free."
    )


def _answer(
    choice: PickOne | OpenSlot, taken: TakenEntry, entry: CatalogEntry | None
) -> tuple[Mark, str]:
    if isinstance(choice, PickOne):
        if _ref(taken) in choice.options:
            unknown = "the catalog has no entry yet for what they hold."
            known = isinstance(entry, VirtueOrFlaw)
            return "✔", "" if known else f"{choice.name}: {unknown}"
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
