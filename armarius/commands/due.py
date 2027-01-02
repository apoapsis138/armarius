"""What a rule hands the date as it moves: something that falls due, and how it
is worked out."""

from __future__ import annotations

from collections.abc import Callable, Collection
from dataclasses import dataclass

from ..catalog import Catalog
from ..diary_lines import DiaryLine
from ..records import Book, Character, Record, SagaDate, SeasonPlan
from ..rules import DieSource, Roll
from ..store import SagaReads
from .command import Actor
from .rolling import RollCommand


@dataclass(frozen=True, slots=True)
class Working:
    """What is worked out as the date moves has this to work with. It isn't
    told who asked for the move, who may not be able to read whom it is about,
    so its words say what was thrown."""

    #: The saga, dated to the moment being worked out.
    saga: SagaReads
    #: Changes a record the saga has. It adds none.
    put: Callable[[Record], None]
    dice: DieSource
    catalog: Catalog


@dataclass(frozen=True, slots=True)
class SeasonWorking(Working):
    """What a season's work has, which besides changing records makes and drops
    Season plans, and adds the books written and copied in it. It makes no other
    record."""

    plan: Callable[[SeasonPlan], str]
    drop: Callable[[SeasonPlan], None]
    #: Gives the id of the book it adds.
    add: Callable[[Book], str]
    #: Writes a Diary entry of its own for what was changed since the last one,
    #: about that and the records with these ids.
    tell: Callable[[DiaryLine, Collection[str]], None]
    #: What the dice of the character with this id are thrown with: the faces the
    #: host entered, for one whose dice they throw.
    dice_for: Callable[[str], DieSource]


@dataclass(frozen=True, slots=True)
class SeasonWork:
    """What a season's work came to. Who may read its line is settled by its kind
    and the records it is about, along with those it changed."""

    line: DiaryLine
    #: The ids of every record the line tells of, changed or not.
    about: frozenset[str]


#: A season's work: it makes its changes and tells of them, or gives None if it
#: has nothing left to tell.
SeasonStep = Callable[[SeasonWorking], SeasonWork | None]


@dataclass(frozen=True, slots=True)
class Offered:
    """A roll the app threw that its character may spend Confidence on before
    the date moves any further (DE p. 29)."""

    roll: Roll
    #: The character as they were when it was thrown.
    character: Character
    #: Gives the Command that judges again what it did, once whoever asked for
    #: the move spends on it.
    judged_by: Callable[[Actor], RollCommand]


@dataclass(frozen=True, slots=True)
class Outcome:
    """What came of something that fell due. Its line is only about the record
    it fell due on and those it changed, since who may read it is settled by
    those and its kind."""

    line: DiaryLine
    #: More of it that only their storyguide may read, kept as a line of its own.
    aside: str = ""
    #: Whether the storyguide is needed before the date moves any further.
    stops: bool = False
    offered: Offered | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Due:
    """Something that falls due: at sunrise if `when` is a day, at sunset if it
    is a night."""

    when: SagaDate
    record_id: str
    #: Tells apart what falls due on one record at one moment.
    thing: str = ""
    #: Works it out, so that it is due no longer.
    work: Callable[[Working], Outcome]
    #: Whether working it out throws a die, which whoever moves the date may
    #: want to throw themself.
    rolls: bool = False

    @property
    def order(self) -> tuple[SagaDate, str, str]:
        """What a due source with several gives the first of."""
        return self.when, self.record_id, self.thing


#: The first thing due by the end of a span of time, given the saga, whose date
#: the span begins at, its last moment, and its catalog. What is due at the
#: saga's own date or earlier counts, since a move can stop before all of one
#: moment is worked out, and a season begins with its first morning still to be.
#: All of that is worked out at the saga's own date, so a source orders it as
#: due then.
DueSource = Callable[[SagaReads, SagaDate, Catalog], Due | None]
