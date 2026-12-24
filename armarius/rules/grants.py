"""What a House or a Mythic Companion kind gives, and how it stands with the
character who chose it.

Pattern: Strategy reduced to a catalog entry. Each giver is data in the one
`Grants` shape, which the functions here read, so none is named in code.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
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
    folded,
)
from ..records import AbilityXp, Character, Grant, TakenEntry
from .abilities import ABILITY_STEP
from .context import RuleContext
from .creation import Mark
from .modifiers import held_entries
from .scores import xp_for_score
from .taking import (
    drop_entry,
    free_copy,
    limit_reached,
    remove_grants,
    take_entry,
    with_copy_ids,
    without_grants,
)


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
    context: RuleContext,
    gifts: tuple[Gift, ...],
    picks: tuple[Pick, ...],
    among: Callable[[Grant], bool],
) -> Character:
    """The character with all of `gifts` in place of what the givers `among`
    picks out gave them before. What they are given once more stays just as it
    was, with its copy id or specialty and all it gave in turn, and the rest
    goes, with all that gave. Where what they hold leaves no room for what a
    House gives, a copy of it they paid for becomes the House's, or goes if they
    have the House's already. Of the rest that is new, what is given outright is
    left out where there is no room for it, and so is a required Flaw however it
    was picked. ValueError for any other pick they can't take again."""
    before = with_copy_ids(context.character)
    new: list[_Given] = []
    stays: list[_Given] = []
    goes = [t for t in before.virtues_and_flaws if t.grant and among(t.grant)]
    for given in _all_given(gifts, picks):
        if (again := next(filter(given.is_held_as, goes), None)) is None:
            new.append(given)
        else:
            stays.append(given)
            goes.remove(again)
    character = remove_grants(
        replace(
            before,
            abilities=_abilities_given(before, gifts, among),
            spells=tuple(s for s in before.spells if not (s.grant and among(s.grant))),
        ),
        copy_ids={taken.copy_id for taken in goes},
    )
    for given in stays:
        character = _without_spare_copies(context, character, given)
    # Those they paid for come first, so that a copy which makes room for
    # another gift is one the House has given them already.
    new.sort(key=lambda given: _paid_copy(before, given) is None)
    has = stays
    for given in new:
        now = replace(context, character=character)
        paid = _paid_copy(character, given)
        if paid and limit_reached(now, given.entry):
            character = free_copy(now, paid.copy_id, given.entry, given.mark)
        else:
            now = replace(context, character=_with_room(context, character, given, has))
            if given.outright and limit_reached(now, given.entry):
                continue
            character = take_entry(now, given.entry, given.mark)
        character = _without_spare_copies(context, character, given)
        has.append(given)
    return character


@dataclass(frozen=True, slots=True, kw_only=True)
class _Given:
    """One Virtue or Flaw a giver gives."""

    entry: EntryRef
    mark: Grant
    #: Whether it is left out, not refused, where there is no room for it.
    outright: bool

    def is_held_as(self, held: TakenEntry) -> bool:
        grant = held.grant
        return (
            grant is not None
            and ref_of(held) == self.entry
            and (grant.by, grant.choice) == (self.mark.by, self.mark.choice)
        )


def _paid_copy(character: Character, given: _Given) -> TakenEntry | None:
    """A copy of what a House gives that they took themselves, if they hold
    one. Only a House's gift makes a copy they paid for free."""
    if not given.mark.by_house:
        return None
    wanted = (given.entry.id, folded(given.entry.detail))
    return next(
        (
            held
            for held in character.virtues_and_flaws
            if held.grant is None and (held.id, folded(held.detail)) == wanted
        ),
        None,
    )


def _with_room(
    context: RuleContext, character: Character, given: _Given, has: list[_Given]
) -> Character:
    """The character without a copy they paid for of something in `has`, which
    a House has given them, if `given` has no room and that makes some."""
    if not limit_reached(replace(context, character=character), given.entry):
        return character
    for other in (each for each in has if each.entry.id == given.entry.id):
        if paid := _paid_copy(character, other):
            without = drop_entry(character, paid.copy_id)
            if not limit_reached(replace(context, character=without), given.entry):
                return without
    return character


def _without_spare_copies(
    context: RuleContext, character: Character, given: _Given
) -> Character:
    """The character without each copy they paid for of what they have from a
    House that there is no room for beside it."""
    while paid := _paid_copy(character, given):
        without = drop_entry(character, paid.copy_id)
        if not limit_reached(replace(context, character=without), given.entry):
            return character
        character = without
    return character


def _all_given(gifts: tuple[Gift, ...], picks: tuple[Pick, ...]) -> Iterator[_Given]:
    """Each Virtue and Flaw given with `picks`, those with no choice first."""
    for gift in gifts:
        for entry in gift.grants.entries:
            yield _Given(entry=entry, mark=gift.mark, outright=True)
    for gift in gifts:
        for choice in gift.grants.choices:
            mark = replace(gift.mark, choice=choice.key)
            required = choice.entry if isinstance(choice, RequiredFlaw) else None
            answers = [pick.entry for pick in picks if pick.choice == choice.key]
            if required and not answers:
                answers = [required]
            for entry in answers:
                yield _Given(entry=entry, mark=mark, outright=entry == required)


def _abilities_given(
    before: Character, gifts: tuple[Gift, ...], among: Callable[[Grant], bool]
) -> tuple[AbilityXp, ...]:
    """Their Abilities, with the marks of `gifts` in place of those `among`
    picks out."""
    marks = [(ref, gift.mark) for gift in gifts for ref in gift.grants.abilities]
    had = {(ref_of(held), grant) for held in before.abilities for grant in held.grants}
    character = before
    # New marks come first, so an Ability given both times keeps its specialty.
    for ability, mark in marks:
        if (ability, mark) not in had:
            character = grant_ability(character, ability, mark)

    def still_given(held: AbilityXp) -> AbilityXp | None:
        ref = ref_of(held)
        return without_grants(held, lambda g: among(g) and (ref, g) not in marks)

    return tuple(filter(None, map(still_given, character.abilities)))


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
    # A copy in a damaged save may have no id to tell it from another by.
    context = replace(context, character=with_copy_ids(context.character))
    character, catalog = context.character, context.catalog
    given = [
        taken
        for taken in character.virtues_and_flaws
        if taken.grant and _from(gifts, taken.grant)
    ]
    held, unknown = held_entries(context)
    counted = {taken.copy_id for _, taken in held}
    past_limit = {
        taken.copy_id
        for taken in given
        if taken.copy_id not in counted and taken.id not in unknown
    }
    outright = {
        ref_of(taken)
        for taken in given
        if taken.copy_id not in past_limit and taken.grant and not taken.grant.choice
    }
    answers = {
        choice.key: [t for t in given if t.grant and t.grant.choice == choice.key]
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
    no_room = [words for ref in missing if (words := _no_room(context, giver, ref))]
    for words in no_room:
        yield "✘", words
    if len(missing) > len(no_room) or not abilities.issuperset(all_abilities):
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
            of_it = answers[choice.key]
            beyond = [taken for taken in of_it if taken.copy_id in past_limit]
            for mark, words in _how_answered(choice, of_it, catalog):
                if mark != "✘" and beyond:
                    mark, words = "✘", _no_room(context, giver, ref_of(beyond[0]))
                yield mark, words


def _no_room(context: RuleContext, giver: str, ref: EntryRef) -> str:
    """That what they hold leaves no room for `ref`, which the giver gives
    them, in words. Empty if it leaves room."""
    entry = context.catalog.get(ref.id)
    limit = limit_reached(context, ref)
    if entry is None or not limit:
        return ""
    return (
        f"The {giver} gives them {entry.label(ref.detail)}, which can be taken "
        f"{limit}, and what they have leaves no room for it. Dropping theirs and "
        f"choosing the {giver} again gives them this one instead."
    )


def _from(gifts: tuple[Gift, ...], grant: Grant) -> bool:
    """Whether whoever gives `gifts` gave it."""
    return any(
        (grant.by, grant.by_house, grant.by_kind)
        == (gift.mark.by, gift.mark.by_house, gift.mark.by_kind)
        for gift in gifts
    )


def _named(choice: Choice) -> tuple[EntryRef, ...]:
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
    elif len(held) > (most := _most_answers(choice)):
        many = "more than one is" if most == 1 else f"more than {most} are"
        yield "✘", f"{name}: {many} held."
    elif isinstance(choice, OpenSlot):
        yield _slot(choice, held, catalog)
    elif ref_of(held[0]) in _named(choice):
        unknown = "the catalog has no entry yet for what they hold."
        known = isinstance(catalog.get(held[0].id), VirtueOrFlaw)
        yield "✔", "" if known else f"{name}: {unknown}"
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
    # One the catalog lacks may be the Major one, but not beside another.
    if len(known) < len(held) and not 1 < len(held) < slot.or_minors:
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
