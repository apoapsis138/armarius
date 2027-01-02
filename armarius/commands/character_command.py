"""What every Command that changes one character shares, In Creation and In
Play: it is read, changed by one rule, saved and checked in one order.

Pattern: Template Method. `CharacterCommand` holds the sequence; each kind says
only what the character becomes, which checks tell of it and the Diary's words.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import ClassVar, Final, final

from ..catalog import Catalog
from ..diary_lines import DiaryLine
from ..records import Character, one_line
from ..rules import NO_AURA, Check, RuleContext, without_ended_hungers
from ..seats import Viewer, as_seen, seen
from ..store import SagaReads
from .command import Change, Command, RecordsRead, Refusal, refuse_others_read

#: Each says how its step stands, in one Check or several, or None if the
#: subject hasn't got it.
type ChecksOf[S] = tuple[Callable[[S], Check | tuple[Check, ...] | None], ...]


#: The longest account of what happened, so the Diary entry stays a line.
MOST_NOTE: Final = 500


def told_in_a_line(note: str, what: str, *, missing: str) -> None:
    """ValueError if the account of `what` is empty, in the words `missing`,
    or too long for a line of the Diary."""
    said = one_line(note)
    if not said:
        raise ValueError(missing)
    if len(said) > MOST_NOTE:
        raise ValueError(f"{what} is described in at most {MOST_NOTE} characters.")


def run_checks[S](checks: ChecksOf[S], subject: S) -> tuple[Check, ...]:
    found: list[Check] = []
    for check in checks:
        stands = check(subject)
        found.extend((stands,) if isinstance(stands, Check) else stands or ())
    return tuple(found)


def read_character(
    saga: SagaReads,
    catalog: Catalog,
    read: RecordsRead,
    character_id: str,
    *,
    before: str = "this step",
) -> RuleContext:
    """The character a Command names, for the rules. Refusal, naming what they
    had to be read `before`, if they weren't among what it read."""
    if character_id not in read.versions:
        raise Refusal(f"{character_id!r} wasn't read before {before}.")
    return RuleContext(
        saga=saga.info(),
        character=saga.get(Character, character_id).record,
        aura=NO_AURA,
        catalog=catalog,
    )


def as_player_sees(context: RuleContext, saga: SagaReads) -> RuleContext:
    """`context` with only what whoever plays the character may read of them,
    for a check or the Diary: those words go to its player, and are the same
    whoever asks."""
    player = Viewer(context.character.owner, "player")
    seen_character = as_seen(
        context.character,
        "player",
        lambda other: bool(other) and seen(player, saga, other) is not None,
    )
    return replace(context, character=seen_character.character)


@dataclass(frozen=True, slots=True, kw_only=True)
class CharacterCommand(Command):
    """A change to one character and nothing else. One that also changes
    another record, or a roll, is a `Command` with an `apply` of its own."""

    #: What tells how the character then stands, while they are In Creation.
    checks: ClassVar[ChecksOf[RuleContext]] = ()
    #: What they had to be read before, for the words that refuse it.
    unread_before: ClassVar[str] = "this step"
    #: Whether a change that leaves them as they were is saved all the same,
    #: with its Diary entry.
    saves_unchanged: ClassVar[bool] = False
    #: What it is, for the words that refuse one that read anyone else.
    called: ClassVar[str] = "This change"

    read: RecordsRead
    character_id: str

    def subject(self, saga: SagaReads, catalog: Catalog) -> RuleContext:
        """The character, for the rules. A kind for one play state alone
        refuses anyone in the other here."""
        return read_character(
            saga, catalog, self.read, self.character_id, before=self.unread_before
        )

    @abstractmethod
    def changed(self, context: RuleContext) -> Character:
        """The context's character after it, for `apply` to save and for a form
        to preview. ValueError, in plain words, if it can't be done."""

    @abstractmethod
    def said(self, before: RuleContext, after: RuleContext) -> str | DiaryLine:
        """The Diary's words for it, or its line where they won't do, from the
        character as whoever plays them may read them."""

    def for_storyguide(self, before: RuleContext) -> tuple[str, ...]:
        """More for the Diary that only the character's own storyguide may
        read, such as what a player isn't to know of what they did."""
        return ()

    @final
    def apply(self, change: Change) -> str | DiaryLine:
        context = self.subject(change.saga, change.catalog)
        refuse_others_read(self.character_id, self.read, self.called)
        try:
            character = self.changed(context)
        except ValueError as error:
            raise Refusal(str(error)) from error
        character = without_ended_hungers(
            replace(context, character=character), context.saga.date
        )
        if self.saves_unchanged or character != context.character:
            change.write.put(character)
        after = replace(context, character=character)
        shown = as_player_sees(after, change.saga)
        if character.play_state == "In Creation":
            change.checks.extend(run_checks(self.checks, shown))
        change.for_storyguide.extend(self.for_storyguide(context))
        return self.said(as_player_sees(context, change.saga), shown)
