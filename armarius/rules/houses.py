"""Choosing a Hermetic House and what it gives (DE pp. 45-46)."""

from __future__ import annotations

from dataclasses import replace
from typing import Final

from ..catalog import DE_BOOK, Choice, Citation, House, Opens
from ..records import Character, Grant
from .breakdown import Line
from .context import RuleContext
from .creation import Check, Mark, concept_begun, left_empty, worst
from .grants import (
    Gift,
    Pick,
    check_picks,
    give,
    holds_a_stray,
    how_gifts_stand,
    why_unchecked,
)
from .modifiers import fact_targets, is_opened
from .taking import remove_grants

HOUSE_CITATION = Citation(book=DE_BOOK, page=45, verified=True)
_STRAY: Final[tuple[Mark, str]] = (
    "✘",
    "They still have what a House gave and theirs doesn't. Choosing a House "
    "again, or none, takes it back.",
)


def may_join(context: RuleContext, house_id: str) -> bool:
    """Whether everyone of their type is of a House, as a magus is, or they hold
    a Virtue or Flaw that opens this one to them, as Redcap does House Mercere
    (DE p. 105)."""
    return _type_joins_a_house(context) or is_opened(context, house_id)


def is_of_the_order(context: RuleContext) -> bool:
    """Whether they are a member of the Order of Hermes: a magus, or someone
    who may join a House without being one, as a Redcap may (DE pp. 15, 105)."""
    return _type_joins_a_house(context) or _is_let_into_a_house(context)


def _type_joins_a_house(context: RuleContext) -> bool:
    allowed = context.allowance
    return allowed is not None and allowed.joins_a_house


def _is_let_into_a_house(context: RuleContext) -> bool:
    """Whether a Virtue or Flaw they hold opens any House to them. What a House
    gave them can't."""
    character = remove_grants(context.character, _by_house)
    opened = fact_targets(replace(context, character=character), Opens)
    return any(isinstance(context.catalog.get(key), House) for key in opened)


def open_houses(context: RuleContext) -> tuple[House, ...]:
    """The Houses they may join, by name. What a House gave them opens none."""
    without = replace(context, character=remove_grants(context.character, _by_house))
    houses = (e for e in context.catalog.entries.values() if isinstance(e, House))
    found = (house for house in houses if may_join(without, house.id))
    return tuple(sorted(found, key=House.label))


def choices_of_house(context: RuleContext, house: House) -> tuple[Choice, ...]:
    """What they choose among what the House gives them, as `join_house`'s
    picks answer it."""
    gifts = _gifts(context, house)
    return tuple(choice for gift in gifts for choice in gift.grants.choices)


def join_house(
    context: RuleContext, house: House | None, picks: tuple[Pick, ...]
) -> Character:
    """The character in `house`, or in none, with what it gives a magus (DE
    p. 45) in place of what any House gave them before. ValueError if nothing
    they hold without that lets them join, and for a pick `check_picks` or
    `give` refuses."""
    without = replace(context, character=remove_grants(context.character, _by_house))
    if house and not may_join(without, house.id):
        raise ValueError("Nothing this character has lets them join that House.")
    gifts = _gifts(context, house)
    check_picks(context.catalog, "House", gifts, picks)
    character = replace(context.character, house=house.id if house else None)
    return give(replace(context, character=character), gifts, picks, _by_house)


def check_house(context: RuleContext) -> Check | None:
    """Whether a House is chosen, by someone who may join it, and what it
    gives is held and nothing any other gave."""
    character = context.character
    if character.house is None:
        if holds_a_stray(context, (), _by_house):
            return _check(_STRAY)
        if _type_joins_a_house(context):
            mark = left_empty(begun=concept_begun(character))
            return _check((mark, "None chosen yet."))
        if _is_let_into_a_house(context):
            return _check(("☞", "They may join a House, and are in none."))
        return None
    house = context.catalog.get(character.house)
    known = house if isinstance(house, House) else None
    parts: list[tuple[Mark, str]] = []
    # What a House gave can't be what lets them join it.
    without = replace(context, character=remove_grants(character, _by_house))
    if not may_join(without, character.house):
        parts.append(("✘", "Nothing they hold lets them join a House."))
    if known is None:
        parts.append(why_unchecked(context.catalog, character.house, "House"))
        if holds_a_stray(
            context, (), lambda grant: grant.by_house and grant.by != character.house
        ):
            parts.append(_STRAY)
        return _check(*parts)
    parts.append(("✔", ""))
    gifts = _gifts(context, known)
    if holds_a_stray(context, gifts, _by_house):
        parts.append(_STRAY)
    if not _type_joins_a_house(context):
        return _check(*parts, house=known)
    parts.extend(how_gifts_stand(context, "House", gifts))
    warping = known.warping
    pending = warping and Line(
        source_id=known.id,
        label=f"Warping Point, {warping.condition}",
        amount=warping.points,
        citation=warping.citation,
    )
    return _check(*parts, house=known, pending=(pending,) if pending else ())


def _by_house(grant: Grant) -> bool:
    return grant.by_house


def _gifts(context: RuleContext, house: House | None) -> tuple[Gift, ...]:
    """What the House gives them: nothing unless everyone of their
    type is of one."""
    if house is None or not _type_joins_a_house(context):
        return ()
    mark = Grant(
        by=house.id,
        by_house=True,
        reason=f"House {house.label()}",
        book=house.citation.book,
        page=house.citation.page,
    )
    return (Gift(grants=house.grants, mark=mark),)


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
