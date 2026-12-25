"""Taking and dropping a Virtue or Flaw (DE p. 63), and taking a starting
spell (DE p. 44).

Every Command that changes the Virtues and Flaws a character holds does it
through these functions, one that gives them for free included. Each held copy
has a random id of its own, minted here, and what it gives says so, so that
the two go together.
"""

from __future__ import annotations

import secrets
from collections.abc import Callable, Collection
from dataclasses import replace
from typing import Final

from ..catalog import (
    DE_BOOK,
    Catalog,
    CreationStage,
    EntryRef,
    Spell,
    VirtueOrFlaw,
    folded,
)
from ..records import (
    AbilityXp,
    Character,
    CreationSpend,
    Grant,
    SupernaturalRealm,
    TakenEntry,
)
from .context import RuleContext
from .ledger import spends_of
from .modifiers import held_entries

#: How an entry was gained when whatever gave it doesn't say.
GAINED_IN_PLAY: Final = "gained In Play"


def is_from_creation(held: TakenEntry) -> bool:
    """Whether they began play with it, taken or given, and didn't gain it
    later. A disability of the one sort is part of their Essential Nature and
    one of the other isn't (DE p. 211)."""
    return not (held.grant and held.grant.gained)


def as_created(context: RuleContext) -> RuleContext:
    """`context` without the Virtues and Flaws gained after creation, which
    no limit of creation applies to."""
    character = context.character
    kept = tuple(filter(is_from_creation, character.virtues_and_flaws))
    return replace(context, character=replace(character, virtues_and_flaws=kept))


def with_copy_ids(character: Character) -> Character:
    """The character, each Virtue and Flaw without a copy id given one."""
    held = tuple(
        taken if taken.copy_id else replace(taken, copy_id=secrets.token_hex(16))
        for taken in character.virtues_and_flaws
    )
    return replace(character, virtues_and_flaws=held)


def with_realms(
    character: Character, catalog: Catalog, saved: Collection[TakenEntry] = ()
) -> Character:
    """The character, each Supernatural Virtue and Flaw that says no realm of
    the one it is taken with. ValueError for a realm an entry can't be of, but
    one a copy among `saved` has may stay, so that a pack which changes an entry
    holds back no edit."""
    kept = {(taken.copy_id, taken.realm) for taken in saved if taken.realm}

    def settled(taken: TakenEntry) -> TakenEntry:
        if (taken.copy_id, taken.realm) in kept:
            return taken
        return replace(taken, realm=realm_held(catalog, taken.id, taken.realm))

    held = tuple(map(settled, character.virtues_and_flaws))
    return replace(character, virtues_and_flaws=held)


def realm_held(
    catalog: Catalog, entry_id: str, asked: SupernaturalRealm | None
) -> SupernaturalRealm | None:
    """The realm that entry is held with by whoever asks for that one.
    ValueError for one it can't be of, or for any while the catalog lacks it."""
    known = catalog.get(entry_id)
    if isinstance(known, VirtueOrFlaw):
        return known.realm_for(asked)
    if asked is not None:
        raise ValueError("The catalog can't say yet what realm that may be of.")
    return None


def limit_reached(context: RuleContext, entry: EntryRef) -> str:
    """How often `entry` may be taken, in words, if as many as that count
    already. Empty while they may take one more."""
    known = context.catalog.get(entry.id)
    counted, _ = held_entries(context)
    held = [taken.detail for _, taken in counted if taken.id == entry.id]
    if not isinstance(known, VirtueOrFlaw) or known.has_room(entry.detail, held):
        return ""
    in_all = known.most_copies is not None and len(held) >= known.most_copies
    most = known.most_copies if in_all else known.most_alike
    times = "only once" if most == 1 else f"only {most} times"
    return times if in_all else f"{times} for each choice"


def take_entry(
    context: RuleContext,
    entry: EntryRef,
    grant: Grant | None = None,
    realm: SupernaturalRealm | None = None,
) -> Character:
    """The character with `entry` as well, and with `grant` if something gave
    it to them. One taken In Play always says how it was gained. ValueError
    for one more than may be taken in all or with that detail, for a detail on one
    with no blank to fill, for a realm it can't be of, or for one that is no
    Virtue or Flaw, though a giver the catalog has may name one it hasn't yet."""
    known = context.catalog.get(entry.id)
    awaited = known is None and grant and context.catalog.get(grant.by)
    if not awaited and not isinstance(known, VirtueOrFlaw):
        raise ValueError("The catalog has no such Virtue or Flaw.")
    _check_detail(context, entry)
    if limit := limit_reached(context, entry):
        raise ValueError(f"They can't take that again. It can be taken {limit}.")
    character = context.character
    if character.play_state == "In Play" and not (grant and grant.gained):
        grant = (
            replace(grant, gained=GAINED_IN_PLAY)
            if grant
            else Grant(
                gained=GAINED_IN_PLAY,
                reason="Gained after creation, it counts at once",
                book=DE_BOOK,
                page=272,
            )
        )
    realm = realm_held(context.catalog, entry.id, realm)
    taken = TakenEntry(id=entry.id, detail=entry.detail, grant=grant, realm=realm)
    held = (*character.virtues_and_flaws, taken)
    return with_copy_ids(replace(character, virtues_and_flaws=held))


def _check_detail(context: RuleContext, entry: EntryRef) -> None:
    """ValueError for a detail on an entry with no blank to fill."""
    known = context.catalog.get(entry.id)
    if entry.detail and isinstance(known, VirtueOrFlaw) and not known.has_blank:
        raise ValueError("That Virtue or Flaw has nothing to fill in.")


def take_starting_spell(
    character: Character, stage: CreationStage, spell: Spell, age: int | None = None
) -> Character:
    """The character knowing `spell`, with the line that says the stage paid
    its level for it, in the year they reached `age` if it says. ValueError if they know it, or a step has paid for it."""
    if any(known.id == spell.id for known in character.spells) or any(
        (spend.buys, spend.target) == ("spells", spell.id)
        for spend in spends_of(character)
    ):
        raise ValueError("They have that spell already.")
    paid = CreationSpend(
        budget=stage.id, buys="spells", target=spell.id, amount=spell.level, age=age
    )
    return replace(
        character,
        spells=(*character.spells, TakenEntry(id=spell.id)),
        creation_ledger=(*character.creation_ledger, paid),
    )


def held_copy(character: Character, copy_id: str) -> TakenEntry | None:
    """The Virtue or Flaw they hold with that copy id, if they do."""
    copies = (held for held in character.virtues_and_flaws if held.copy_id == copy_id)
    return next(copies, None) if copy_id else None


def drop_entry(character: Character, copy_id: str) -> Character:
    """The character without that copy and all it gave them. ValueError if
    they don't hold it."""
    if held_copy(character, copy_id) is None:
        raise ValueError("They don't have that Virtue or Flaw.")
    return remove_grants(character, copy_ids={copy_id})


def paid_copies(character: Character, entry: EntryRef) -> tuple[TakenEntry, ...]:
    """Each copy of `entry` that nothing gave them."""
    wanted = (entry.id, folded(entry.detail))
    return tuple(
        held
        for held in character.virtues_and_flaws
        if held.grant is None and (held.id, folded(held.detail)) == wanted
    )


def free_copy(context: RuleContext, entry: EntryRef, grant: Grant) -> Character:
    """The character with their first paid copy of `entry` given to them with
    `grant`, as `entry` spells it. It keeps its id and all it gave them.
    ValueError if they have none, and for a detail on an entry with no blank to
    fill."""
    character = context.character
    paid = paid_copies(character, entry)
    if not paid:
        raise ValueError("They don't have that Virtue or Flaw.")
    _check_detail(context, entry)
    held = tuple(
        replace(taken, detail=entry.detail, grant=grant) if taken is paid[0] else taken
        for taken in character.virtues_and_flaws
    )
    return replace(character, virtues_and_flaws=held)


def with_realm(
    catalog: Catalog,
    character: Character,
    copy_id: str,
    realm: SupernaturalRealm | None,
) -> Character:
    """The character with that copy of `realm`. If that is None it is of the one
    it has, or if it has none of the one it is taken with. ValueError where
    `realm_held` has one."""

    def settled(taken: TakenEntry) -> TakenEntry:
        if taken.copy_id != copy_id or (realm is None and taken.realm):
            return taken
        return replace(taken, realm=realm_held(catalog, taken.id, realm))

    held = tuple(map(settled, character.virtues_and_flaws))
    return replace(character, virtues_and_flaws=held)


def without_grants(held: AbilityXp, goes: Callable[[Grant], bool]) -> AbilityXp | None:
    """The Ability without the marks `goes` picks out, and without the score
    given for free once none is left. None if nothing of it is their own."""
    left = tuple(grant for grant in held.grants if not goes(grant))
    if left or not held.grants:
        return replace(held, grants=left)
    own = held.xp - held.granted_xp
    return replace(held, xp=own, granted_xp=0, grants=()) if own else None


def remove_grants(
    character: Character,
    among: Callable[[Grant], bool] = lambda grant: False,
    *,
    copy_ids: Collection[str] = (),
) -> Character:
    """The character without the copies with `copy_ids`, what was given with a
    mark that `among` picks out, and all that any of those gave in turn,
    keeping the experience they put into an Ability themselves."""
    gone = set(copy_ids) - {""}

    def goes(grant: Grant) -> bool:
        return grant.by_copy in gone or among(grant)

    def also_go() -> set[str]:
        ids = {
            held.copy_id
            for held in character.virtues_and_flaws
            if held.grant and goes(held.grant)
        }
        return ids - gone - {""}

    while found := also_go():  # Each round adds one, so a loop of marks ends.
        gone |= found

    def kept(entries: tuple[TakenEntry, ...]) -> tuple[TakenEntry, ...]:
        return tuple(
            held
            for held in entries
            if held.copy_id not in gone and not (held.grant and goes(held.grant))
        )

    return replace(
        character,
        virtues_and_flaws=kept(character.virtues_and_flaws),
        abilities=tuple(
            left for held in character.abilities if (left := without_grants(held, goes))
        ),
        spells=kept(character.spells),
    )
