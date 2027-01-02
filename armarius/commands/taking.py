"""Taking and dropping Virtues and Flaws, as Commands (DE pp. 61-63)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Final

from ..catalog import Catalog, EntryRef, Held, VirtueOrFlaw
from ..diary_lines import DiaryLine, check_longer_text, tidied_longer_text
from ..records import Character, SupernaturalRealm
from ..rules import (
    CAUSES,
    VIRTUE_AND_FLAW_CHECKS,
    Cause,
    CauseRow,
    Pick,
    RuleContext,
    check_supernatural_abilities,
    check_tradition,
    drop_entry,
    exchange_with_gifts,
    gain_refusal,
    held_copy,
    is_from_type,
    picks_apart,
    retake_with_gifts,
    settle_house,
    take_and_settle_house,
)
from .character_command import CharacterCommand, ChecksOf

#: Drops and takes in one change, together.
MOST_CHANGES: Final = 50

#: How the Virtues and Flaws of one In Creation stand, once some are taken.
TAKEN_CHECKS: Final[ChecksOf[RuleContext]] = (
    *VIRTUE_AND_FLAW_CHECKS,
    check_tradition,
    check_supernatural_abilities,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class DropVirtueOrFlaw(CharacterCommand):
    """Drop the copy they hold with that id, and all it gave them. One whose
    source is out of play may go too, but one the catalog knows nothing of is
    only the storyguide's to take off, by an edit.

    In Creation the answer says how the character then stands. In Play it is
    their storyguide's ruling, and nothing is checked."""

    line_kind = "virtue"
    checks = TAKEN_CHECKS

    copy_id: str

    def changed(self, context: RuleContext) -> Character:
        character = context.character
        _known_copy(context.catalog, character, self.copy_id, dropped=True)
        return settle_house(context, drop_entry(character, self.copy_id))

    def said(self, before: RuleContext, after: RuleContext) -> str:
        label = _label_of_copy(before, self.copy_id)
        return f"{label} was dropped from {after.character.name}."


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
class ChangeVirtuesAndFlaws(CharacterCommand):
    """Drop some, then take others, all in one change or none of it. In
    Creation the answer says how the character then stands. In Play it is their
    storyguide's ruling, and nothing is checked."""

    line_kind = "virtue"
    checks = TAKEN_CHECKS
    # One taken again just as it was still has its Diary entry.
    saves_unchanged = True

    #: The ids of the copies to drop.
    drops: tuple[str, ...] = ()
    takes: tuple[Take, ...] = ()
    #: Of one In Play alone, for the Diary: how it came about, if they say, and what
    #: happened. Whoever may read that line reads both.
    cause: Cause | None = None
    story: str = ""

    def changed(self, context: RuleContext) -> Character:
        if not (self.drops or self.takes):
            raise ValueError("There is nothing to take or drop.")
        character = context.character
        self.check_account(context)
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

    def check_account(self, context: RuleContext) -> None:
        """ValueError, in plain words, unless the Diary can keep how it came about
        and what happened. A form asks this alone as they are typed, since neither
        alters what the character becomes."""
        if self.cause or self.story:
            if context.character.play_state != "In Play":
                raise ValueError("Only a change In Play says how it came about.")
            check_longer_text(tidied_longer_text(self.story))
        if self.cause and self.cause not in self._ways(context):
            raise ValueError("That isn't a way this change comes about.")

    def _ways(self, context: RuleContext) -> Mapping[Cause, CauseRow]:
        """How it may have come about: none for anything but one gained, or one
        Flaw lost. A second Social Status kept beside the first is a change of it,
        not a gain."""
        match self.takes, self.drops:
            case (Take(instead_of="") as take,), ():
                gained = context.catalog.get(take.entry.id)
                if isinstance(gained, VirtueOrFlaw) and not gain_refusal(
                    context, gained, take.entry
                ):
                    return CAUSES[
                        "gain_flaw" if gained.kind == "flaw" else "gain_virtue"
                    ]
            case (), (copy_id,):
                held = held_copy(context.character, copy_id)
                lost = context.catalog.get(held.id) if held else None
                if isinstance(lost, VirtueOrFlaw) and lost.kind == "flaw":
                    return CAUSES["lose_flaw"]
            case _:
                pass
        return {}

    def said(self, before: RuleContext, after: RuleContext) -> DiaryLine:
        name = after.character.name
        said = [
            f"{_label_of_copy(before, copy_id)} was dropped from {name}."
            for copy_id in self.drops
        ]
        for take in self.takes:
            taken = before.catalog.label(take.entry)
            was = _label_of_copy(before, take.instead_of) if take.instead_of else ""
            said.append(
                f"{was} became {taken} for {name}."
                if was
                else f"{taken} was taken for {name}."
            )
        if self.cause:
            said.append(self._ways(before)[self.cause].told)
        return DiaryLine(
            " ".join(said), self.line_kind, longer_text=tidied_longer_text(self.story)
        )


def _label_of_copy(context: RuleContext, copy_id: str) -> str:
    held = held_copy(context.character, copy_id)
    return context.catalog.label(held) if held else ""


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
