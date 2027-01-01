"""What a rule hands the date as it moves: something that falls due, and how it
is worked out."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from ..catalog import Catalog
from ..records import Character, Record, SagaDate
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
    """What came of something that fell due. Its words are only about the record
    it fell due on and those it changed, since who may read them is settled by
    those."""

    words: str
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
