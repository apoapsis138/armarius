"""Choosing a kind of Mythic Companion, what it gives and what it asks for
(DE pp. 55-58)."""

from __future__ import annotations

from dataclasses import replace
from typing import Final

from ..catalog import DE_BOOK, Catalog, Citation, Grants, MythicCompanionKind
from ..records import Character, Grant, TakenEntry
from .context import RuleContext
from .creation import Check, Mark, concept_begun, left_empty, worst
from .grants import (
    Gift,
    Pick,
    check_picks,
    give,
    has_required,
    holds_a_stray,
    how_gifts_stand,
    why_unchecked,
)
from .houses import settle_house
from .modifiers import held_entries, is_opened
from .stage_abilities import check_minimums, knows_any
from .taking import as_created, remove_grants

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
    return _type_is_of_a_kind(context) or is_opened(context, kind_id)


def _type_is_of_a_kind(context: RuleContext) -> bool:
    allowed = context.allowance
    return allowed is not None and allowed.is_of_a_kind


def open_kinds(context: RuleContext) -> tuple[MythicCompanionKind, ...]:
    """The kinds they may be of, by name. What a kind gave them opens none."""
    without = replace(context, character=remove_grants(context.character, _by_kind))
    entries = context.catalog.entries.values()
    kinds = (each for each in entries if isinstance(each, MythicCompanionKind))
    found = (kind for kind in kinds if may_be(without, kind.id))
    return tuple(sorted(found, key=MythicCompanionKind.label))


def given_by_kind(kind: MythicCompanionKind) -> tuple[Grants, ...]:
    """All the kind gives and requires, which `choose_kind`'s picks answer."""
    return tuple(gift.grants for gift in _gifts(kind))


def choose_kind(
    context: RuleContext, kind: MythicCompanionKind | None, picks: tuple[Pick, ...]
) -> Character:
    """The character of `kind`, or of none, with what it gives and requires in
    place of what any kind gave them before. ValueError if nothing they hold
    without that opens it to them, and for a pick `check_picks` or `give`
    refuses."""
    without = replace(context, character=remove_grants(context.character, _by_kind))
    if kind and not may_be(without, kind.id):
        raise ValueError("Only a Mythic Companion can be of that kind.")
    gifts = _gifts(kind)
    check_picks(context.catalog, "kind", gifts, picks)
    character = replace(context.character, mythic_kind=kind.id if kind else None)
    character = give(replace(context, character=character), gifts, picks, _by_kind)
    return settle_house(context, character)


def check_mythic_kind(context: RuleContext) -> tuple[Check, ...] | None:
    """Whether a kind is chosen, by someone who may be of it, what it gives
    and requires is held and nothing any other gave, and they have the least
    Abilities it asks for."""
    character = context.character
    if character.mythic_kind is None:
        if holds_a_stray(context, (), _by_kind):
            return (_check(_STRAY),)
        if _type_is_of_a_kind(context):
            mark = left_empty(begun=concept_begun(character))
            return (_check((mark, "None chosen yet.")),)
        return None
    kind = context.catalog.get(character.mythic_kind)
    parts: list[tuple[Mark, str]] = []
    # What a kind gave can't be what opens it to them.
    without = replace(context, character=remove_grants(character, _by_kind))
    if not may_be(without, character.mythic_kind):
        parts.append(("✘", "Only a Mythic Companion can be of a kind."))
    if not isinstance(kind, MythicCompanionKind):
        parts.append(why_unchecked(context.catalog, character.mythic_kind, "kind"))
        if holds_a_stray(
            context,
            (),
            lambda grant: grant.by_kind and grant.by != character.mythic_kind,
        ):
            parts.append(_STRAY)
        return (_check(*parts),)
    parts.append(("✔", ""))
    gifts = _gifts(kind)
    if holds_a_stray(context, gifts, _by_kind):
        parts.append(_STRAY)
    parts.extend(how_gifts_stand(context, "kind", gifts))
    chosen = _check(*parts, kind=kind)
    if not kind.minimums:
        return (chosen,)
    step = f"{STEP}: least Abilities"
    begun = knows_any(context, kind.minimums)
    return chosen, check_minimums(
        context, step, kind.minimums, kind.citation, begun=begun
    )


def kind_in_force(context: RuleContext) -> MythicCompanionKind | None:
    """The kind they chose, if the catalog has it and it is open to them. What
    any other gave is priced as if they had taken it themselves."""
    character = context.character
    kind = context.catalog.get(character.mythic_kind or "")
    without = replace(context, character=remove_grants(character, _by_kind))
    if isinstance(kind, MythicCompanionKind) and may_be(without, kind.id):
        return kind
    return None


def is_from_kind(kind: MythicCompanionKind | None, taken: TakenEntry) -> bool:
    grant = taken.grant
    return bool(kind and grant and grant.by_kind and grant.by == kind.id)


def is_free_from_kind(
    catalog: Catalog, kind: MythicCompanionKind | None, taken: TakenEntry
) -> bool:
    """Whether `kind` gave it at no cost, and doesn't require it instead."""
    if kind is None or taken.grant is None or not is_from_kind(kind, taken):
        return False
    if taken.grant.choice:
        return taken.grant.choice in {choice.key for choice in kind.free.choices}
    return catalog.ref_of(taken) in kind.free.entries


def pays_what_is_required(context: RuleContext, kind: MythicCompanionKind) -> bool:
    """Whether they have had from it, since creation, each Flaw `kind` requires
    or one that may stand in its place."""
    created = as_created(context)
    held, unknown = held_entries(created)
    counted = [taken for _, taken in held]
    counted += [t for t in created.character.virtues_and_flaws if t.id in unknown]
    given = [(t.grant.choice, t) for t in counted if t.grant and is_from_kind(kind, t)]
    return all(
        has_required(flaw, [t for key, t in given if key == flaw.key], context.catalog)
        for flaw in kind.required.flaws
    )


def _by_kind(grant: Grant) -> bool:
    return grant.by_kind


def _gifts(kind: MythicCompanionKind | None) -> tuple[Gift, ...]:
    """What the kind gives for free, then what it requires."""
    if kind is None:
        return ()
    free = Grant(
        by=kind.id,
        by_kind=True,
        reason=f"granted by {kind.label()}",
        book=kind.citation.book,
        page=kind.citation.page,
    )
    required = replace(free, reason=f"required by {kind.label()}")
    return (
        Gift(grants=kind.free, mark=free),
        Gift(grants=kind.required, mark=required),
    )


def _check(*parts: tuple[Mark, str], kind: MythicCompanionKind | None = None) -> Check:
    return Check(
        step=STEP,
        mark=worst(mark for mark, _ in parts),
        words=" ".join(words for _, words in parts if words),
        citation=kind.citation if kind else KIND_CITATION,
    )
