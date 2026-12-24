"""What a House or a Mythic Companion kind gives, and how it stands with the
character who chose it.

Pattern: Strategy reduced to a catalog entry. Each giver is data in the one
`Grants` shape, which the functions here read, so none is named in code.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterator
from dataclasses import dataclass, replace

from ..catalog import (
    Ability,
    Catalog,
    Choice,
    EntryRef,
    Grants,
    OpenSlot,
    PickOne,
    RequiredFlaw,
    VirtueOrFlaw,
)
from ..records import AbilityXp, Character, Grant, TakenEntry
from .abilities import ABILITY_STEP
from .context import RuleContext
from .creation import Mark
from .modifiers import held_entries
from .scores import xp_for_score
from .taking import drop_entry, limit_reached, take_entry


@dataclass(frozen=True, slots=True, kw_only=True)
class Pick:
    """What a player answers one of an entry's choices with."""

    #: The choice's key in the chosen entry.
    choice: str
    entry: EntryRef


@dataclass(frozen=True, slots=True, kw_only=True)
class Gift:
    """Some of what a giver gives, and the mark each of it is held with."""

    grants: Grants
    mark: Grant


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


def givers_of(character: Character, among: Callable[[Grant], bool]) -> set[str]:
    """The id of every giver, of the sort `among` picks out, that gave them
    something they have."""
    entries = (taken.grant for taken in character.virtues_and_flaws if taken.grant)
    abilities = (grant for held in character.abilities for grant in held.grants)
    return {grant.by for grant in (*entries, *abilities) if among(grant)}


def check_picks(
    catalog: Catalog, giver: str, gifts: tuple[Gift, ...], picks: tuple[Pick, ...]
) -> None:
    """ValueError for a pick that answers none of the choices, for one answered
    more often than it can be, or for a pick that isn't a Virtue or Flaw the
    catalog knows or the choice names."""
    choices = {choice.key: choice for gift in gifts for choice in gift.grants.choices}
    answered: list[str] = []
    for pick in picks:
        if (choice := choices.get(pick.choice)) is None:
            raise ValueError(f"That {giver} doesn't offer that choice.")
        answered.append(pick.choice)
        if answered.count(pick.choice) > _most_answers(choice):
            raise ValueError("That choice has been answered too many times.")
        entry = catalog.get(pick.entry.id)
        # An option the choice names is allowed before the catalog has it.
        awaited = entry is None and pick.entry.id in {ref.id for ref in _named(choice)}
        if not awaited and not isinstance(entry, VirtueOrFlaw):
            raise ValueError("The catalog has no such Virtue or Flaw.")


def give(
    context: RuleContext, gifts: tuple[Gift, ...], picks: tuple[Pick, ...]
) -> Character:
    """The character with all of `gifts`. What is given outright is left out
    where what they took themselves leaves no room for it. ValueError for a
    pick they can't take again."""
    character = context.character

    def take(entry: EntryRef, mark: Grant, *, outright: bool) -> None:
        nonlocal character
        now = replace(context, character=character)
        if not (outright and limit_reached(now, entry)):
            character = take_entry(now, entry, mark)

    for gift in gifts:
        for entry in gift.grants.entries:
            take(entry, gift.mark, outright=True)
    for gift in gifts:
        for choice in gift.grants.choices:
            mark = replace(gift.mark, choice=choice.key)
            answers = [pick.entry for pick in picks if pick.choice == choice.key]
            for entry in answers:
                take(entry, mark, outright=False)
            if isinstance(choice, RequiredFlaw) and not answers:
                take(choice.entry, mark, outright=True)
        for ability in gift.grants.abilities:
            character = grant_ability(character, ability, gift.mark)
    return character


def with_specialties_of(character: Character, before: Character) -> Character:
    """The character, each Ability with no specialty having the one it had
    `before`: one taken back and given again keeps it."""
    kept = {ref_of(held): held.specialty for held in before.abilities}
    abilities = tuple(
        replace(held, specialty=held.specialty or kept.get(ref_of(held), ""))
        for held in character.abilities
    )
    return replace(character, abilities=abilities)


def holds_a_stray(
    character: Character, gifts: tuple[Gift, ...], among: Callable[[Grant], bool]
) -> bool:
    """Whether a giver of the sort `among` picks out gave them something that
    isn't among `gifts`."""
    entries = {ref for gift in gifts for ref in gift.grants.entries}
    keys = {choice.key for gift in gifts for choice in gift.grants.choices}
    abilities = {ref for gift in gifts for ref in gift.grants.abilities}
    return any(
        not _from(gifts, grant)
        or (grant.choice not in keys if grant.choice else ref_of(taken) not in entries)
        for taken in character.virtues_and_flaws
        if (grant := taken.grant) and among(grant)
    ) or any(
        not _from(gifts, grant) or grant.choice or ref_of(held) not in abilities
        for held in character.abilities
        for grant in held.grants
        if among(grant)
    )


def ref_of(held: TakenEntry | AbilityXp) -> EntryRef:
    return EntryRef(id=held.id, detail=held.detail)


def how_gifts_stand(
    context: RuleContext, giver: str, gifts: tuple[Gift, ...]
) -> Iterator[tuple[Mark, str]]:
    """How each of `gifts` stands with the character. `giver` is the word for
    what gave them, such as "House"."""
    character, catalog = context.character, context.catalog
    given = [
        taken
        for taken in character.virtues_and_flaws
        if taken.grant and _from(gifts, taken.grant)
    ]
    # A copy beyond what may be taken gives nothing, and may equal one that does.
    counted = {id(taken) for _, taken in held_entries(context)[0]}
    standing = [t for t in given if id(t) in counted or t.id not in catalog]
    outright = {ref_of(t) for t in standing if t.grant and not t.grant.choice}
    answers = {
        choice.key: [t for t in standing if t.grant and t.grant.choice == choice.key]
        for gift in gifts
        for choice in gift.grants.choices
    }
    abilities = {
        ref_of(held)
        for held in character.abilities
        if any(_from(gifts, grant) for grant in held.grants)
    }
    all_given = [ref for gift in gifts for ref in gift.grants.entries]
    all_abilities = [ref for gift in gifts for ref in gift.grants.abilities]
    missing = [ref for ref in all_given if ref not in outright]
    missing += [
        flaw.entry
        for gift in gifts
        for flaw in gift.grants.flaws
        if not answers[flaw.key]
    ]
    bought = [
        (entry.label(ref.detail), limit)
        for ref in missing
        if (limit := limit_reached(context, ref)) and (entry := catalog.get(ref.id))
    ]
    for label, limit in bought:
        yield (
            "✘",
            f"The {giver} gives them {label}, which can be taken {limit}, and what "
            "they have leaves no room for it. Dropping theirs and choosing the "
            f"{giver} again gives them this one instead.",
        )
    if len(missing) > len(bought) or not abilities.issuperset(all_abilities):
        yield "✘", f"Something the {giver} gives them is missing."
    lacking = sum(
        not isinstance(catalog.get(ref.id), kind)
        for refs, kind in ((all_given, VirtueOrFlaw), (all_abilities, Ability))
        for ref in refs
    )
    if lacking:
        yield "✔", f"The catalog has no entry yet for {lacking} of what it gives."
    for gift in gifts:
        for choice in gift.grants.choices:
            yield from _how_answered(choice, answers[choice.key], catalog)


def _from(gifts: tuple[Gift, ...], grant: Grant) -> bool:
    """Whether whoever gives `gifts` gave it."""
    return any(
        (grant.by, grant.by_house) == (gift.mark.by, gift.mark.by_house)
        for gift in gifts
    )


def _named(choice: Choice) -> tuple[EntryRef, ...]:
    """The entries the choice names."""
    match choice:
        case PickOne():
            return choice.options
        case RequiredFlaw():
            return (choice.entry,)
        case OpenSlot():
            return ()


def _most_answers(choice: Choice) -> int:
    return max(1, choice.or_minors) if isinstance(choice, OpenSlot) else 1


def _how_answered(
    choice: Choice, held: list[TakenEntry], catalog: Catalog
) -> Iterator[tuple[Mark, str]]:
    name = choice.name
    if not held:
        # A Flaw with none held is one of those missing.
        if not isinstance(choice, RequiredFlaw):
            yield "○", f"{name}: none chosen yet."
    elif len(held) > _most_answers(choice):
        yield "✘", f"{name}: more than one is held."
    elif isinstance(choice, OpenSlot):
        yield _slot(choice, held, catalog)
    elif ref_of(held[0]) in _named(choice):
        unknown = "the catalog has no entry yet for what they hold."
        yield "✔", "" if held[0].id in catalog else f"{name}: {unknown}"
    elif isinstance(choice, PickOne) or not choice.substitute:
        yield "✘", f"{name}: what they hold isn't one of the options."
    else:
        yield _substitute(choice, held[0], catalog)


def _slot(slot: OpenSlot, held: list[TakenEntry], catalog: Catalog) -> tuple[Mark, str]:
    sizes = {slot.size, "minor"} if slot.or_minors else {slot.size}
    known = [(t, entry) for t in held if (entry := catalog.get(t.id)) is not None]
    for taken, entry in known:
        if (
            not isinstance(entry, VirtueOrFlaw)
            or entry.kind != slot.kind
            or entry.size not in sizes
            or slot.category not in (None, entry.category)
            or slot.outside_category == entry.category
        ):
            return "✘", f"{slot.name}: {entry.label(taken.detail)} isn't one."
    whole = sum(
        isinstance(entry, VirtueOrFlaw) and entry.size == slot.size
        for _, entry in known
    )
    if whole and len(held) > 1:
        return "✘", f"{slot.name}: more than one is held."
    if len(known) < len(held):
        return "☞", f"{slot.name}: what they hold isn't in the catalog."
    if not whole and len(held) < slot.or_minors:
        return "○", f"{slot.name}: {len(held)} of {slot.or_minors} Minor ones chosen."
    if slot.about:
        return "☞", f"{slot.name}: the troupe judges whether it is {slot.about}."
    return "✔", ""


def _substitute(
    flaw: RequiredFlaw, taken: TakenEntry, catalog: Catalog
) -> tuple[Mark, str]:
    entry = catalog.get(taken.id)
    if entry is None:
        return "☞", f"{flaw.name}: what they hold isn't in the catalog."
    label = entry.label(taken.detail)
    if not isinstance(entry, VirtueOrFlaw) or (entry.kind, entry.size) != (
        "flaw",
        flaw.size,
    ):
        size = flaw.size.capitalize()
        return "✘", f"{flaw.name}: a substitute is a {size} Flaw, and {label} isn't."
    return "☞", f"{flaw.name}: the troupe agrees whether {label} is suitable."
