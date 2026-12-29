"""Taking and dropping Virtues and Flaws, as Commands (DE pp. 61-63)."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Final

from ..catalog import Catalog, EntryRef, Held, VirtueOrFlaw
from ..records import Character, SupernaturalRealm
from ..rules import (
    VIRTUE_AND_FLAW_CHECKS,
    Pick,
    RuleContext,
    check_supernatural_abilities,
    check_tradition,
    drop_entry,
    exchange_with_gifts,
    held_copy,
    is_from_type,
    picks_apart,
    retake_with_gifts,
    settle_house,
    take_and_settle_house,
)
from .command import Change, Command, RecordsRead, Refusal
from .creation import FinishSteps, as_player_sees, read_character

#: Drops and takes in one change, together.
MOST_CHANGES: Final = 50

_STEPS: FinishSteps[RuleContext] = FinishSteps(
    checks=(*VIRTUE_AND_FLAW_CHECKS, check_tradition, check_supernatural_abilities)
)


def _write(change: Change, then: RuleContext) -> None:
    change.write.put(then.character)
    check_as_taken(change, then)


def check_as_taken(change: Change, then: RuleContext) -> None:
    """Say how the Virtues and Flaws of one In Creation then stand."""
    if then.character.play_state == "In Creation":
        change.checks.extend(_STEPS.check(as_player_sees(then, change.saga)))


@dataclass(frozen=True, slots=True, kw_only=True)
class DropVirtueOrFlaw(Command):
    """Drop the copy they hold with that id, and all it gave them. One whose
    source is out of play may go too, but one the catalog knows nothing of is
    only the storyguide's to take off, by an edit.

    In Creation the answer says how the character then stands. In Play it is
    their storyguide's ruling, and nothing is checked."""

    read: RecordsRead
    character_id: str
    copy_id: str

    def changed(self, context: RuleContext) -> Character:
        """The character after it. ValueError if it can't be done."""
        return self._dropped(context)[1]

    def _dropped(self, context: RuleContext) -> tuple[Held, Character]:
        """What goes, and the character without it."""
        named = _known_copy(
            context.catalog, context.character, self.copy_id, dropped=True
        )
        after = drop_entry(context.character, self.copy_id)
        return named, settle_house(context, after)

    def apply(self, change: Change) -> str:
        context = read_character(
            change.saga, change.catalog, self.read, self.character_id
        )
        try:
            named, character = self._dropped(context)
        except ValueError as error:
            raise Refusal(str(error)) from error
        _write(change, replace(context, character=character))
        return f"{change.catalog.label(named)} was dropped from {character.name}."


@dataclass(frozen=True, slots=True, kw_only=True)
class Take:
    """One to be taken, with what it gives them for free. What breaks a limit
    of creation is saved and marked; one more than the entry says may be taken
    is refused, and so is a pick that answers none of its choices or a realm it
    can't be of. One that makes them of a House moves them there, as
    `settle_house` does."""

    entry: EntryRef
    #: What answers the choices it offers.
    picks: tuple[Pick, ...] = ()
    #: The realm a Supernatural one is to be of, if they say.
    realm: SupernaturalRealm | None = None
    #: The copy of the same entry that is chosen differently, by its id. It
    #: stays the same copy, gained when it was. Empty for one more.
    instead_of: str = ""
    #: Whether that copy is of another entry, chosen wrongly, which this is
    #: exchanged for: a new copy in its place, as if chosen when that was.
    exchange: bool = False

    def __post_init__(self) -> None:
        if self.exchange and not self.instead_of:
            raise ValueError("Say which copy it is exchanged for.")


@dataclass(frozen=True, slots=True, kw_only=True)
class ChangeVirtuesAndFlaws(Command):
    """Drop some, then take others, all in one change or none of it. In
    Creation the answer says how the character then stands. In Play it is their
    storyguide's ruling, and nothing is checked."""

    read: RecordsRead
    character_id: str
    #: The ids of the copies to drop.
    drops: tuple[str, ...] = ()
    takes: tuple[Take, ...] = ()

    def changed(self, context: RuleContext) -> Character:
        """The character after it. ValueError if any of it can't be done."""
        character = context.character
        if len(self.drops) + len(self.takes) > MOST_CHANGES:
            raise ValueError(f"One change takes and drops at most {MOST_CHANGES}.")
        for copy_id in self.drops:
            _known_copy(context.catalog, character, copy_id, dropped=True)
            now = replace(context, character=character)
            character = settle_house(now, drop_entry(character, copy_id))
        for take in self.takes:
            # The new copy keeps the old one's mark, and one gained later is
            # outside creation's points.
            if take.exchange and character.play_state != "In Play":
                raise ValueError("Only a character In Play exchanges one for another.")
            now = replace(context, character=character)
            if take.instead_of:
                own, of_house = picks_apart(context.catalog, take.entry, take.picks)
                _known_copy(context.catalog, character, take.instead_of)
                chosen = exchange_with_gifts if take.exchange else retake_with_gifts
                taken = chosen(now, take.instead_of, take.entry, own, take.realm)
                character = settle_house(now, taken, of_house)
            else:
                character = take_and_settle_house(
                    now, take.entry, take.picks, realm=take.realm
                )
        return character

    def apply(self, change: Change) -> str:
        context = read_character(
            change.saga, change.catalog, self.read, self.character_id
        )
        if not (self.drops or self.takes):
            raise Refusal("There is nothing to take or drop.")
        try:
            character = self.changed(context)
        except ValueError as error:
            raise Refusal(str(error)) from error
        _write(change, replace(context, character=character))
        return self._said(context)

    def _said(self, context: RuleContext) -> str:
        label, name = context.catalog.label, context.character.name

        def lost(copy_id: str) -> str:
            held = held_copy(context.character, copy_id)
            return label(held) if held else ""

        said = [f"{lost(each)} was dropped from {name}." for each in self.drops]
        for take in self.takes:
            before = lost(take.instead_of) if take.instead_of else ""
            said.append(
                f"{before} became {label(take.entry)} for {name}."
                if before
                else f"{label(take.entry)} was taken for {name}."
            )
        return " ".join(said)


def _known_copy(
    catalog: Catalog, character: Character, copy_id: str, *, dropped: bool = False
) -> Held:
    """The copy they hold with that id. ValueError unless the catalog has it, or
    it is one to be `dropped` whose source is out of play. What their type gives stays
    while they are In Creation (DE p. 63)."""
    held = held_copy(character, copy_id)
    if held is None:
        raise ValueError("They don't have that Virtue or Flaw.")
    creating = character.play_state == "In Creation"
    given = held.grant and is_from_type(catalog, held.grant, character.type)
    if dropped and creating and given:
        raise ValueError("Their type gives them that, so it can't be dropped.")
    if dropped and catalog.set_aside(held.id):
        return held
    if not isinstance(catalog.get(held.id), VirtueOrFlaw):
        raise ValueError("The catalog has no such Virtue or Flaw.")
    return held
