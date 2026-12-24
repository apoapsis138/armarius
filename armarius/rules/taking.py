"""Taking and dropping a Virtue or Flaw (DE p. 63), and taking a starting
spell (DE p. 44).

Every Command that changes the Virtues and Flaws a character holds does it
through these functions, one that gives them for free included.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Final

from ..catalog import (
    DE_BOOK,
    CreationStage,
    EntryRef,
    Spell,
    VirtueOrFlaw,
    folded,
)
from ..records import Character, CreationSpend, Grant, TakenEntry
from .context import RuleContext
from .ledger import spends_of
from .modifiers import held_entries

#: How an entry was gained when whatever gave it doesn't say.
GAINED_IN_PLAY: Final = "gained In Play"


def as_created(context: RuleContext) -> RuleContext:
    """`context` without the Virtues and Flaws gained after creation, which
    no limit of creation applies to."""
    character = context.character
    kept = tuple(
        held
        for held in character.virtues_and_flaws
        if not (held.grant and held.grant.gained)
    )
    return replace(context, character=replace(character, virtues_and_flaws=kept))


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
    context: RuleContext, entry: EntryRef, grant: Grant | None = None
) -> Character:
    """The character with `entry` as well, and with `grant` if something gave
    it to them. One taken In Play always says how it was gained. ValueError
    for one more than may be taken in all or with that detail, for a detail on one
    with no blank to fill, or for one that is no Virtue or Flaw, though a giver
    the catalog has may name one it hasn't yet."""
    known = context.catalog.get(entry.id)
    awaited = known is None and grant and context.catalog.get(grant.by)
    if not awaited and not isinstance(known, VirtueOrFlaw):
        raise ValueError("The catalog has no such Virtue or Flaw.")
    if entry.detail and isinstance(known, VirtueOrFlaw) and not known.has_blank:
        raise ValueError("That Virtue or Flaw has nothing to fill in.")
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
    taken = TakenEntry(id=entry.id, detail=entry.detail, grant=grant)
    return replace(character, virtues_and_flaws=(*character.virtues_and_flaws, taken))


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


def held_copy(character: Character, entry: EntryRef) -> TakenEntry | None:
    """The copy of `entry` that dropping it takes. In Creation, one gained In
    Play goes only if they have no other. Then one that something gave them
    goes after one of their own, and of two alike in that the latest goes."""
    creating = character.play_state == "In Creation"

    def drop_order(held: TakenEntry) -> tuple[bool, bool]:
        grant = held.grant
        return bool(creating and grant and grant.gained), bool(grant and grant.by)

    copies = (
        held
        for held in reversed(character.virtues_and_flaws)
        if held.id == entry.id and folded(held.detail) == folded(entry.detail)
    )
    return min(copies, key=drop_order, default=None)


def drop_entry(character: Character, taken: TakenEntry) -> Character:
    """The character without the latest copy of `taken`. ValueError if they
    don't hold it."""
    kept = list(reversed(character.virtues_and_flaws))
    try:
        kept.remove(taken)
    except ValueError:
        raise ValueError("They don't have that Virtue or Flaw.") from None
    return replace(character, virtues_and_flaws=tuple(reversed(kept)))
