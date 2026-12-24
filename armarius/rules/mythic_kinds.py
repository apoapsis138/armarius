"""Choosing a kind of Mythic Companion, what it gives and what it asks for
(DE pp. 55-58)."""

from __future__ import annotations

from dataclasses import replace
from typing import Final

from ..catalog import DE_BOOK, Citation, MythicCompanionKind
from ..records import Character, Grant
from .breakdown import Line
from .context import RuleContext
from .creation import Check, Mark, worst
from .grants import (
    Gift,
    Pick,
    check_picks,
    give,
    givers_of,
    holds_a_stray,
    how_gifts_stand,
    remove_grants,
    with_specialties_of,
)
from .modifiers import is_opened
from .stage_abilities import check_minimums

STEP: Final = "Mythic Companion kind"
KIND_CITATION = Citation(book=DE_BOOK, page=55, verified=True)
_STRAY: Final[tuple[Mark, str]] = (
    "✘",
    "They still have what a kind of Mythic Companion gave and theirs doesn't. "
    "Choosing a kind again, or none, takes it back.",
)


def may_be(context: RuleContext, kind_id: str) -> bool:
    """Whether they are a Mythic Companion, or hold a Virtue or Flaw that
    opens this kind to them."""
    is_one = context.character.type == "Mythic Companion"
    return is_one or is_opened(context, kind_id)


def choose_kind(
    context: RuleContext, kind: MythicCompanionKind | None, picks: tuple[Pick, ...]
) -> Character:
    """The character of `kind`, or of none, with what it gives and requires in
    place of what any kind gave them before. ValueError if nothing they hold
    without that opens it to them, and for a pick `check_picks` or `give`
    refuses."""
    before = context.character
    character = remove_grants(before, _kinds(context))
    if kind and not may_be(replace(context, character=character), kind.id):
        raise ValueError("Only a Mythic Companion can be of that kind.")
    gifts = _gifts(kind)
    check_picks(context.catalog, "kind", gifts, picks)
    character = replace(character, mythic_kind=kind.id if kind else None)
    given = give(replace(context, character=character), gifts, picks)
    return with_specialties_of(given, before)


def check_mythic_kind(context: RuleContext) -> tuple[Check, ...] | None:
    """Whether a kind is chosen, by someone who may be of it, what it gives
    and requires is held and nothing any other gave, and they have the least
    Abilities it asks for. Its own points are told of and not counted."""
    character = context.character
    givers = _kinds(context)
    if character.mythic_kind is None:
        if givers:
            return (_check(_STRAY),)
        if character.type == "Mythic Companion":
            return (_check(("○", "None chosen yet.")),)
        return None
    kind = context.catalog.get(character.mythic_kind)
    parts: list[tuple[Mark, str]] = []
    if not may_be(context, character.mythic_kind):
        parts.append(("✘", "Only a Mythic Companion can be of a kind."))
    if not isinstance(kind, MythicCompanionKind):
        parts.append(("☞", "Their kind isn't in the catalog, so it can't be checked."))
        return (_check(*parts),)
    parts.append(("✔", f"{kind.label()}."))
    gifts = _gifts(kind)
    if holds_a_stray(character, gifts, lambda grant: grant.by in givers):
        parts.append(_STRAY)
    parts.extend(how_gifts_stand(context, "kind", gifts))
    chosen = _check(*parts, kind=kind)
    if not kind.minimums:
        return (chosen,)
    step = f"{STEP}: least Abilities"
    return chosen, check_minimums(context, step, kind.minimums, kind.citation)


def _kinds(context: RuleContext) -> set[str]:
    """The id of every kind that gave them something they have. Their own is
    known by their record once the catalog no longer has it."""
    character, catalog = context.character, context.catalog
    return givers_of(
        character,
        lambda grant: (
            not grant.by_house
            and bool(grant.by)
            and (
                grant.by == character.mythic_kind
                or isinstance(catalog.get(grant.by), MythicCompanionKind)
            )
        ),
    )


def _gifts(kind: MythicCompanionKind | None) -> tuple[Gift, ...]:
    """What the kind gives for free, then what it requires."""
    if kind is None:
        return ()
    free = Grant(
        by=kind.id,
        reason=f"granted by {kind.label()}",
        book=kind.citation.book,
        page=kind.citation.page,
    )
    required = replace(free, reason=f"required by {kind.label()}")
    return (
        Gift(grants=kind.free, mark=free),
        Gift(grants=kind.required, mark=required),
    )


def _points(kind: MythicCompanionKind) -> tuple[Line, ...]:
    """The points the kind's own text gives, as it prints them."""
    points = kind.points
    if points is None:
        return ()
    rate = points.virtue_points_per_flaw_point if points.further_flaws else 0
    return tuple(
        Line(source_id=kind.id, label=label, amount=amount, citation=kind.citation)
        for label, amount in (
            ("Points of Virtues at no cost", points.free_virtue_points),
            ("Points of Flaws to pay for what it requires", points.flaws_owed),
            ("Further points of Flaws they may take", points.further_flaws),
            ("Points of Virtues for each of those", rate),
        )
        if amount
    )


def _check(*parts: tuple[Mark, str], kind: MythicCompanionKind | None = None) -> Check:
    return Check(
        step=STEP,
        mark=worst(mark for mark, _ in parts),
        words=" ".join(words for _, words in parts if words),
        citation=kind.citation if kind else KIND_CITATION,
        pending=_points(kind) if kind else (),
    )
