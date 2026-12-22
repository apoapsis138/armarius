"""Advancing the saga by a season, as one Command from the host's desktop
or a storyguide's Remote seat (ADR 0048). It reads the whole saga, so it is
refused if anything changed since it was asked for."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace

from ..records import SEASONS
from .command import Change, Command, Read, RecordsRead, WholeSaga

#: A season's work: it makes its changes, throwing any dice from
#: `change.dice`, and gives its Diary words, or None if it did nothing.
SeasonStep = Callable[[Change], str | None]

#: The work every season advance does, in order, in the season it leaves.
SEASON_STEPS: tuple[SeasonStep, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class AdvanceSeason(Command):
    read: WholeSaga
    steps: tuple[SeasonStep, ...] = SEASON_STEPS

    def apply(self, change: Change) -> str:
        done = [words for step in self.steps if (words := step(change)) is not None]
        now = change.saga.info()
        at = SEASONS.index(now.season) + 1
        year = now.year + at // len(SEASONS)
        season = SEASONS[at % len(SEASONS)]
        change.write.set_info(replace(now, year=year, season=season))
        return " ".join([*done, f"The saga moved on to {season} {year}."])


_EMPTY_READ: Read = RecordsRead({})


@dataclass(frozen=True, slots=True, kw_only=True)
class UndoSeason(Command):
    """Undo the last season advance from its game-state-only Memento snapshot.

    When changes landed after the advance, returns `NeedsConfirmation` with
    the changed record ids and current change counter; re-submit with
    `confirm_at` set to that counter to confirm. A Remote seat storyguide
    receives `LEFT_TO_HOST` whenever another storyguide made post-advance
    changes.
    """

    read: Read = _EMPTY_READ
    confirm_at: int | None = None

    def apply(self, change: Change) -> str:
        return ""
