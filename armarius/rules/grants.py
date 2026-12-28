"""What a House, a type, a Mythic Companion kind or a Virtue or Flaw gives, and how it
stands with the character who has it.

Pattern: Strategy reduced to a catalog entry. Each giver is data in the one
`Grants` shape, which the functions here read, so none is named in code.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass, replace

from ..catalog import (
    Catalog,
    Choice,
    EntryRef,
    GivenAbility,
    Grants,
    Held,
    OpenSlot,
    PickOne,
    RequiredFlaw,
    VirtueFlawAllowance,
    VirtueOrFlaw,
)
from ..records import (
    AbilityKey,
    AbilityXp,
    Character,
    CharacterType,
    Grant,
    SupernaturalRealm,
    TakenEntry,
)
from .abilities import ABILITY_STEP, ability_held, ability_key
from .context import RuleContext
from .creation import Check, Concern, Mark, worst
from .modifiers import held_entries
from .scores import xp_for_score
from .taking import (
    as_created,
    choose_again,
    drop_entry,
    free_copy,
    in_place_of,
    limit_reached,
    own_copy,
    paid_copies,
    realm_held,
    remove_grants,
    take_entry,
    with_copy_ids,
    with_realm,
    without_grants,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Pick:
    """What a player answers one of a giver's choices with, or which realm they
    say something it gives with no choice is of."""

    #: The choice's key in the giver. Empty for something it gives outright.
    choice: str
    entry: EntryRef
    #: The realm a Supernatural one is to be of. None is the one it already has,
    #: or the one it is of when nobody says.
    realm: SupernaturalRealm | None = None
    #: The same for what `entry` gives in turn.
    gives: tuple[Pick, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class Gift:
    """Some of what a giver gives, and the mark each of it is held with."""

    grants: Grants
    mark: Grant


def grant_ability(character: Character, ability: EntryRef, grant: Grant) -> Character:
    """The character with a score of 1 in `ability` for free, on top of what
    they have put into it. However many give it, the score of 1 is given once.
    One they have in another case is the same one, and stays spelled as it is."""
    given = xp_for_score(1, ABILITY_STEP)
    held = ability_held(character, ability.id, ability.detail)
    rest = [each for each in character.abilities if each is not held]
    if not held.grants:
        held = replace(held, xp=held.xp + given, granted_xp=given, grants=(grant,))
    else:
        held = replace(held, grants=(*held.grants, grant))
    return replace(character, abilities=(*rest, held))


def check_picks(
    catalog: Catalog, giver: str, gifts: tuple[Gift, ...], picks: tuple[Pick, ...]
) -> None:
    """ValueError for a pick that answers none of the choices and is of nothing
    given outright, for one answered more often than it can be, or for a pick
    that isn't a Virtue or Flaw the catalog knows or the choice names, or can't
    be of the realm it says. One with a choice of its own is refused too, as
    nothing could answer that, and so is one whose own picks are refused."""
    _check_against(catalog, giver, [gift.grants for gift in gifts], picks)


def _check_against(
    catalog: Catalog, giver: str, grants: Sequence[Grants], picks: tuple[Pick, ...]
) -> None:
    """`check_picks`, against all that one giver `grants`."""
    choices = {choice.key: choice for each in grants for choice in each.choices}
    answered: list[str] = []
    outright = [pick for pick in picks if not pick.choice]
    for ref in (ref for each in grants for ref in each.entries):
        if pick := _said_of(outright, ref):
            _check_realms(catalog, ref, pick)
    if outright:
        raise ValueError(f"That {giver} doesn't give that.")
    for pick in (pick for pick in picks if pick.choice):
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
        if isinstance(entry, VirtueOrFlaw) and entry.grants.choices:
            raise ValueError("What is picked can't have a choice of its own to make.")
        catalog.check_choices(pick.entry)
        _check_realms(catalog, pick.entry, pick)


def _check_realms(catalog: Catalog, entry: EntryRef, pick: Pick) -> None:
    """ValueError if `entry`, or what it gives in turn, can't be as `pick` says."""
    realm_held(catalog, entry, pick.realm)
    known = catalog.get(entry.id)
    found = isinstance(known, VirtueOrFlaw)
    giver, grants = (known.kind.capitalize(), known.grants) if found else ("", Grants())
    _check_against(catalog, giver or "entry", (grants,), pick.gives)


def _said_of(said: list[Pick], entry: EntryRef) -> Pick | None:
    """What they say of `entry`, taken out of `said`: the one with its choices,
    or else one that says no choices, as a seat may name it by its id alone."""
    for named in (entry, EntryRef(id=entry.id)):
        for pick in said:
            if pick.entry == named:
                said.remove(pick)
                return pick
    return None


def take_with_gifts(
    context: RuleContext,
    entry: EntryRef,
    picks: tuple[Pick, ...] = (),
    grant: Grant | None = None,
    realm: SupernaturalRealm | None = None,
) -> Character:
    """The character with `entry` as `take_entry` has it, and with what it gives
    them for free, `picks` answering its choices. What they hold no room for of
    what it gives outright is left out. ValueError where `take_entry`,
    `check_picks` or `give` has one."""
    character = take_entry(context, entry, grant, realm)
    copy = character.virtues_and_flaws[-1]
    return _with_its_gifts(replace(context, character=character), copy, picks)


def retake_with_gifts(
    context: RuleContext,
    copy_id: str,
    entry: EntryRef,
    picks: tuple[Pick, ...] = (),
    realm: SupernaturalRealm | None = None,
) -> Character:
    """The character with that copy as `choose_again` has it, as if it had been
    chosen so in the first place. What it gives now and gave before stays as it
    was, and the rest of what it gave goes. ValueError where `choose_again`,
    `check_picks` or `give` has one."""
    character = choose_again(context, copy_id, entry, realm)
    copy = own_copy(character, copy_id)
    given = _with_its_gifts(_not_gained_now(context, character), copy, picks)
    return replace(given, play_state=character.play_state)


def exchange_with_gifts(
    context: RuleContext,
    copy_id: str,
    entry: EntryRef,
    picks: tuple[Pick, ...] = (),
    realm: SupernaturalRealm | None = None,
) -> Character:
    """The character with `entry`, and what it gives, as if it had been chosen
    in place of that copy, which goes with all it gave (Grogs p. 61). ValueError
    where `take_with_gifts` or `own_copy` has one."""
    # A copy in a damaged save may have no id to keep its place by.
    before = with_copy_ids(context.character)
    old = own_copy(before, copy_id)
    now = _not_gained_now(context, drop_entry(before, copy_id))
    after = take_with_gifts(now, entry, picks, old.grant, realm)
    return in_place_of(before, copy_id, replace(after, play_state=before.play_state))


def _not_gained_now(context: RuleContext, character: Character) -> RuleContext:
    """`context` for filling the place of a copy they have already, whose own
    mark says when it was gained: nothing is marked as gained today."""
    return replace(context, character=replace(character, play_state="In Creation"))


def _with_its_gifts(
    context: RuleContext, copy: TakenEntry, picks: tuple[Pick, ...]
) -> Character:
    """The character with all that `copy`, which they hold, gives them."""
    known = context.catalog.get(copy.id)
    if not isinstance(known, VirtueOrFlaw):
        return context.character
    gifts = _gifts_of(context.catalog, known, copy)
    check_picks(context.catalog, known.kind.capitalize(), gifts, picks)
    return give(context, gifts, picks, lambda mark: mark.by_copy == copy.copy_id)


def check_gifts(context: RuleContext) -> tuple[Check, ...]:
    """What is amiss with what each Virtue or Flaw they hold gives them."""
    # A copy in a damaged save may have no id to tell what it gave by.
    context = replace(context, character=with_copy_ids(context.character))
    found: list[Check] = []
    for entry, taken in held_entries(as_created(context))[0]:
        given, giver = entry.grants, entry.kind.capitalize()
        gifts = _gifts_of(context.catalog, entry, taken)
        stray = holds_a_stray(
            context, gifts, lambda mark, by=taken.copy_id: mark.by_copy == by
        )
        if not (given.entries or given.choices or given.abilities or stray):
            continue
        remedy = f"Dropping both and taking the {giver} again"
        parts = [*how_gifts_stand(context, giver, gifts, remedy=remedy)]
        if any(
            ref.chosen and entry.answer(taken, ref.chosen) is None
            for ref in given.abilities
        ):
            words = (
                f"The {giver} gives an Ability only once its blank is filled in, "
                "which dropping it and taking it again does."
            )
            parts.append(("✘", words))
        if stray:
            words = f"They have something the {giver} doesn't give them."
            parts.append(("✘", words))
        mark = worst(("✔", *(mark for mark, _ in parts)))
        if mark == "✔":
            continue
        words = " ".join(words for _, words in parts if words)
        found.append(
            Check(
                step=f"What {context.catalog.label(taken)} gives",
                mark=mark,
                words=words,
                citation=entry.citation,
                about=(Concern(taken.copy_id, words),),
            )
        )
    return tuple(found)


def _gifts_of(
    catalog: Catalog, entry: VirtueOrFlaw, held: TakenEntry
) -> tuple[Gift, ...]:
    """What that copy of `entry` gives. An Ability that a blank says the kind
    of is the one the copy fills it with, and none while it is empty. Two that
    come to the same one are given once."""
    abilities: dict[AbilityKey, GivenAbility] = {}
    for ref in entry.grants.abilities:
        if ref.chosen:
            if (filled := entry.answer(held, ref.chosen)) is None:
                continue
            ref = replace(ref, detail=filled.value, chosen="")
        abilities.setdefault(compared(ref), ref)
    mark = Grant(
        by=entry.id,
        by_copy=held.copy_id,
        gained=held.grant.gained if held.grant else "",
        reason=f"given by {catalog.label(held)}",
        book=entry.citation.book,
        page=entry.citation.page,
    )
    grants = replace(entry.grants, abilities=tuple(abilities.values()))
    return (Gift(grants=grants, mark=mark),)


def abilities_from(
    catalog: Catalog, held: Iterable[TakenEntry]
) -> frozenset[AbilityKey]:
    """Each Ability that those copies give, by its id and detail."""
    copies = ((catalog.get(copy.id), catalog.as_chosen(copy)) for copy in held)
    return frozenset(
        compared(ref)
        for entry, copy in copies
        if isinstance(entry, VirtueOrFlaw)
        for gift in _gifts_of(catalog, entry, copy)
        for ref in gift.grants.abilities
    )


def give(
    context: RuleContext,
    gifts: tuple[Gift, ...],
    picks: tuple[Pick, ...],
    among: Callable[[Grant], bool],
    *,
    keep_existing: bool = False,
    take: Callable[
        [
            RuleContext,
            EntryRef,
            tuple[Pick, ...],
            Grant | None,
            SupernaturalRealm | None,
        ],
        Character,
    ] = take_with_gifts,
) -> Character:
    """The character with all of `gifts` in place of what the givers `among`
    picks out gave them before. What they are given once more stays just as it
    was, with its copy id or specialty and all it gave in turn, and the rest
    goes, with all that gave. Where `keep_existing` is true, an entry already
    held outside `among` satisfies the gift without being marked or replaced.
    Where what they hold leaves no room for what a House or their type gives, a
    copy of it they paid for becomes the giver's, or goes if they have the
    giver's already. Of the rest that is new, what is given outright is left out where
    there is no room for it, and so is a required Flaw however it was picked.
    ValueError for any other pick they can't take again."""
    before = with_copy_ids(context.character)
    own_existing = (
        [
            t
            for t in before.virtues_and_flaws
            if not (t.grant and (among(t.grant) or t.grant.by_house))
        ]
        if keep_existing
        else []
    )
    new: list[Given] = []
    stays: list[Given] = []
    same_givers = {_giver(gift.mark) for gift in gifts}
    goes = [
        t
        for t in before.virtues_and_flaws
        if t.grant
        and among(t.grant)
        and not (
            keep_existing
            and _giver(t.grant) in same_givers
            and context.catalog.get(t.id) is None
        )
    ]
    for given in all_given(context.catalog, gifts, picks):
        if keep_existing and any(
            context.catalog.are_alike(held, given.entry) for held in own_existing
        ):
            continue
        if (again := given.held_in(context.catalog, goes)) is None:
            new.append(given)
        else:
            stays.append(given)
            goes.remove(again)
            before = _with_realms_of(
                context.catalog, before, again.copy_id, given.realm, given.gives
            )
    character = remove_grants(
        replace(
            before,
            abilities=abilities_given(before, gifts, among),
            spells=tuple(s for s in before.spells if not (s.grant and among(s.grant))),
        ),
        copy_ids={taken.copy_id for taken in goes},
    )
    for given in stays:
        character = _without_spare_copies(context, character, given)
    # Those they paid for come last, as one of those needs no room of its own.
    new.sort(key=lambda given: bool(_paid_copies(context.catalog, before, given)))
    for given in new:
        now = replace(context, character=character)
        if _paid_copies(context.catalog, character, given) and limit_reached(
            now, given.entry
        ):
            copy_id = _paid_copies(context.catalog, character, given)[0].copy_id
            character = free_copy(now, given.entry, given.mark)
            character = _with_realms_of(
                context.catalog, character, copy_id, given.realm, given.gives
            )
        else:
            roomy = _with_room(context, character, given, (*stays, *new))
            now = replace(context, character=roomy)
            if given.outright and limit_reached(now, given.entry):
                continue
            character = take(now, given.entry, given.gives, given.mark, given.realm)
        character = _without_spare_copies(context, character, given)
    return character


@dataclass(frozen=True, slots=True, kw_only=True)
class Given:
    """One Virtue or Flaw a giver gives."""

    entry: EntryRef
    mark: Grant
    #: Whether it is left out, not refused, where there is no room for it.
    outright: bool
    realm: SupernaturalRealm | None = None
    #: What they say of what it gives in turn.
    gives: tuple[Pick, ...] = ()

    def held_in(
        self, catalog: Catalog, among: Iterable[TakenEntry]
    ) -> TakenEntry | None:
        """The first of `among` that is this one, given before."""
        for held in among:
            grant = held.grant
            if (
                grant is not None
                and catalog.ref_of(held) == self.entry
                and _giver(grant) == _giver(self.mark)
                and grant.choice == self.mark.choice
            ):
                return held
        return None


def _paid_copies(
    catalog: Catalog, character: Character, given: Given
) -> tuple[TakenEntry, ...]:
    """Each copy of what a House or their type gives that they took themselves.
    Only such a gift makes a copy they paid for free."""
    if not (given.mark.by_house or is_from_type(catalog, given.mark)):
        return ()
    return paid_copies(catalog, character, given.entry)


def _with_room(
    context: RuleContext,
    character: Character,
    given: Given,
    gifts: tuple[Given, ...],
) -> Character:
    """The character without a copy they paid for of another of `gifts`, if
    `given` has no room and that makes some. One the House has yet to give them
    keeps a copy for it to make free."""
    if not limit_reached(replace(context, character=character), given.entry):
        return character
    for other in (each for each in gifts if each.entry.id == given.entry.id):
        has = other.held_in(context.catalog, character.virtues_and_flaws)
        if spare := _paid_copies(context.catalog, character, other)[0 if has else 1 :]:
            without = drop_entry(character, spare[0].copy_id)
            if not limit_reached(replace(context, character=without), given.entry):
                return without
    return character


def _without_spare_copies(
    context: RuleContext, character: Character, given: Given
) -> Character:
    """The character without each copy they paid for of what they have from a
    House that there is no room for beside it."""
    while paid := _paid_copies(context.catalog, character, given):
        without = drop_entry(character, paid[0].copy_id)
        if not limit_reached(replace(context, character=without), given.entry):
            return character
        character = without
    return character


def _with_realms_of(
    catalog: Catalog,
    character: Character,
    copy_id: str,
    realm: SupernaturalRealm | None,
    gives: tuple[Pick, ...],
) -> Character:
    """The character with that copy of `realm`, and what it gave them outright
    of the realms that `gives` says."""
    character = with_realm(catalog, character, copy_id, realm)
    said = [pick for pick in gives if not pick.choice]
    for held in character.virtues_and_flaws:
        grant = held.grant
        if grant is None or grant.by_copy != copy_id or grant.choice:
            continue
        if pick := _said_of(said, catalog.ref_of(held)):
            character = _with_realms_of(
                catalog, character, held.copy_id, pick.realm, pick.gives
            )
    return character


def all_given(
    catalog: Catalog, gifts: tuple[Gift, ...], picks: tuple[Pick, ...]
) -> Iterator[Given]:
    """Each Virtue and Flaw given with `picks`, those with no choice first."""
    said = [pick for pick in picks if not pick.choice]
    for gift in gifts:
        for entry in gift.grants.entries:
            pick = _said_of(said, entry) or Pick(choice="", entry=entry)
            yield Given(
                entry=entry,
                mark=gift.mark,
                outright=True,
                realm=pick.realm,
                gives=pick.gives,
            )
    for gift in gifts:
        for choice in gift.grants.choices:
            mark = replace(gift.mark, choice=choice.key)
            required = choice.entry if isinstance(choice, RequiredFlaw) else None
            answers = [pick for pick in picks if pick.choice == choice.key]
            if required and not answers:
                answers = [Pick(choice=choice.key, entry=required)]
            for pick in answers:
                yield Given(
                    entry=pick.entry,
                    mark=mark,
                    outright=pick.entry == required,
                    realm=pick.realm,
                    gives=pick.gives,
                )


def abilities_given(
    before: Character, gifts: tuple[Gift, ...], among: Callable[[Grant], bool]
) -> tuple[AbilityXp, ...]:
    """Their Abilities, with the marks of `gifts` in place of those `among`
    picks out."""
    given = [(ref, gift.mark) for gift in gifts for ref in gift.grants.abilities]
    marks = {(compared(ref), mark) for ref, mark in given}
    had = {
        (compared(held), grant) for held in before.abilities for grant in held.grants
    }
    character = before
    # New marks come first, so an Ability given both times keeps its specialty.
    for ability, mark in given:
        if (compared(ability), mark) not in had:
            character = grant_ability(character, ability, mark)

    def still_given(held: AbilityXp) -> AbilityXp | None:
        ref = compared(held)
        return without_grants(held, lambda g: among(g) and (ref, g) not in marks)

    return tuple(filter(None, map(still_given, character.abilities)))


def why_unchecked(catalog: Catalog, giver_id: str, what: str) -> tuple[Mark, str]:
    """That what gives a character things can't be checked, as the catalog has
    nothing of that id in play. `what` is what it is to them, such as "House"."""
    if catalog.set_aside(giver_id) is None:
        return "☞", f"Their {what} isn't in the catalog, so it can't be checked."
    known = catalog.known(giver_id)
    named = f", {known.label()}," if known else ""
    return "☞", f"Their {what}{named} is out of play, so it can't be checked."


def holds_a_stray(
    context: RuleContext, gifts: tuple[Gift, ...], among: Callable[[Grant], bool]
) -> bool:
    """Whether a giver of the sort `among` picks out gave them something that
    isn't among `gifts`."""
    character, ref_of = context.character, context.catalog.ref_of
    entries = {ref for gift in gifts for ref in gift.grants.entries}
    keys = {choice.key for gift in gifts for choice in gift.grants.choices}
    abilities = {compared(ref) for gift in gifts for ref in gift.grants.abilities}
    return any(
        not _from(gifts, grant)
        or (grant.choice not in keys if grant.choice else ref_of(taken) not in entries)
        for taken in character.virtues_and_flaws
        if (grant := taken.grant) and among(grant)
    ) or any(
        not _from(gifts, grant) or grant.choice or compared(held) not in abilities
        for held in character.abilities
        for grant in held.grants
        if among(grant)
    )


def compared(ability: EntryRef | AbilityXp) -> AbilityKey:
    return ability_key(ability.id, ability.detail)


def how_gifts_stand(
    context: RuleContext, giver: str, gifts: tuple[Gift, ...], *, remedy: str = ""
) -> Iterator[tuple[Mark, str]]:
    """How each of `gifts` stands with the character. `giver` is the word for
    what gave them, such as "House", and `remedy` what makes room for one there
    is none for, which is choosing the giver again unless it says."""
    remedy = remedy or f"Dropping theirs and choosing the {giver} again"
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
        catalog.ref_of(taken)
        for taken in given
        if taken.copy_id not in past_limit and taken.grant and not taken.grant.choice
    }
    answers = {
        choice.key: [t for t in given if t.grant and t.grant.choice == choice.key]
        for gift in gifts
        for choice in gift.grants.choices
    }
    abilities = {
        compared(held)
        for held in character.abilities
        if any(_from(gifts, grant) for grant in held.grants)
    }
    all_given_refs = [ref for gift in gifts for ref in gift.grants.entries]
    all_abilities = [ref for gift in gifts for ref in gift.grants.abilities]
    missing = [ref for ref in all_given_refs if ref not in outright]
    missing += [
        flaw.entry
        for gift in gifts
        for flaw in gift.grants.flaws
        if not answers[flaw.key]
    ]
    no_room = [
        words for ref in missing if (words := _no_room(context, giver, ref, remedy))
    ]
    for words in no_room:
        yield "✘", words
    if len(missing) > len(no_room) or not abilities.issuperset(
        map(compared, all_abilities)
    ):
        yield "✘", f"Something the {giver} gives them is missing."
    for gift in gifts:
        for choice in gift.grants.choices:
            of_it = answers[choice.key]
            beyond = [taken for taken in of_it if taken.copy_id in past_limit]
            for mark, words in how_answered(choice, of_it, catalog):
                if mark != "✘" and beyond:
                    ref = catalog.ref_of(beyond[0])
                    mark, words = "✘", _no_room(context, giver, ref, remedy)
                yield mark, words


def _no_room(context: RuleContext, giver: str, ref: EntryRef, remedy: str) -> str:
    """That what they hold leaves no room for `ref`, which the giver gives
    them, in words. Empty if it leaves room."""
    limit = limit_reached(context, ref)
    if not limit:
        return ""
    return (
        f"The {giver} gives them {context.catalog.label(ref)}, which can be taken "
        f"{limit}, and what they have leaves no room for it. "
        f"{remedy} gives them this one instead."
    )


def _from(gifts: tuple[Gift, ...], grant: Grant) -> bool:
    """Whether whoever gives `gifts` gave it."""
    return any(_giver(grant) == _giver(gift.mark) for gift in gifts)


def is_from_type(
    catalog: Catalog, grant: Grant, kind: CharacterType | None = None
) -> bool:
    """Whether a type of character gave it: the one asked about, or any."""
    if grant.by_house or grant.by_kind or grant.by_tradition or grant.by_copy:
        return False
    giver = catalog.get(grant.by)
    if grant.gained or not isinstance(giver, VirtueFlawAllowance):
        return False
    return kind is None or giver == catalog.allowance_for(kind)


def _giver(grant: Grant) -> tuple[object, ...]:
    """What gave it, told apart from every other giver."""
    return (
        grant.by,
        grant.by_house,
        grant.by_kind,
        grant.by_tradition,
        grant.by_copy,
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


def how_answered(
    choice: Choice, held: list[TakenEntry], catalog: Catalog
) -> Iterator[tuple[Mark, str]]:
    name = choice.name
    if not held:
        # A Flaw with none held is one of those missing.
        if not isinstance(choice, RequiredFlaw):
            yield "✘", f"{name}: none chosen yet."
    elif len(held) > (most := _most_answers(choice)):
        many = "more than one is" if most == 1 else f"more than {most} are"
        yield "✘", f"{name}: {many} held."
    elif isinstance(choice, OpenSlot):
        yield _slot(choice, held, catalog)
    elif catalog.ref_of(held[0]) in _named(choice):
        yield "✔", ""
    elif isinstance(choice, PickOne) or not choice.substitute:
        yield "✘", f"{name}: what they hold isn't one of the options."
    else:
        yield _substitute(choice, held[0], catalog)


def has_required(flaw: RequiredFlaw, held: list[TakenEntry], catalog: Catalog) -> bool:
    """Whether `held` is that Flaw, or one known to be able to stand in its
    place."""
    marks = {mark for mark, _ in how_answered(flaw, held, catalog)}
    return any(
        catalog.ref_of(taken) in _named(flaw) or catalog.get(taken.id) for taken in held
    ) and marks.isdisjoint("✘")


def _slot(slot: OpenSlot, held: list[TakenEntry], catalog: Catalog) -> tuple[Mark, str]:
    known = [(t, entry) for t in held if (entry := catalog.get(t.id)) is not None]
    for taken, entry in known:
        if not isinstance(entry, VirtueOrFlaw) or not fits_slot(slot, entry, taken):
            return "✘", f"{slot.name}: {catalog.label(taken)} isn't one."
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
        return "✘", f"{slot.name}: {len(held)} of {slot.or_minors} Minor ones chosen."
    if slot.about:
        return "☞", f"{slot.name}: the troupe judges whether it is {slot.about}."
    return "✔", ""


def fits_slot(
    choice: OpenSlot | RequiredFlaw, entry: VirtueOrFlaw, held: Held | None = None
) -> bool:
    """Whether `entry` is of the sort that may answer `choice`: as it is `held`,
    or in one of the ways it may be taken."""
    if isinstance(choice, RequiredFlaw):
        return (entry.kind, entry.size) == ("flaw", choice.size)
    return entry.fits_slot(choice, held)


def _substitute(
    flaw: RequiredFlaw, taken: TakenEntry, catalog: Catalog
) -> tuple[Mark, str]:
    entry = catalog.get(taken.id)
    if entry is None:
        return "☞", f"{flaw.name}: what they hold isn't in the catalog."
    label = catalog.label(taken)
    if not isinstance(entry, VirtueOrFlaw) or not fits_slot(flaw, entry):
        size = flaw.size.capitalize()
        return "✘", f"{flaw.name}: a substitute is a {size} Flaw, and {label} isn't."
    return "☞", f"{flaw.name}: the troupe agrees whether {label} is suitable."
