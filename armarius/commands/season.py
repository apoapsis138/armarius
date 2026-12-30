"""Advancing the saga by a season, as one Command from the host's desktop
or a storyguide's Remote seat (ADR 0048). It reads the whole saga, so it is
refused if anything changed since it was asked for."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import ClassVar

from ..calendarium import first_morning, next_season, season_of
from ..records import LAST_YEAR
from .command import Change, Command, Refusal, SagaCommand, WholeSaga

#: A season's work: it makes its changes, throwing any dice from
#: `change.dice`, and gives its Diary words, or None if it did nothing. Its
#: words are only about records it changes, since who may read the entry is
#: settled by those.
SeasonStep = Callable[[Change], str | None]

#: The work every season advance does, in order, in the season it leaves.
SEASON_STEPS: tuple[SeasonStep, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class AdvanceSeason(Command):
    takes_snapshot: ClassVar[bool] = True
    read: WholeSaga
    steps: tuple[SeasonStep, ...] = SEASON_STEPS

    def apply(self, change: Change) -> str:
        season = next_season(season_of(change.saga.info().date))
        if season.year > LAST_YEAR:
            raise Refusal(f"The calendar ends with the year {LAST_YEAR}.")
        done = [words for step in self.steps if (words := step(change)) is not None]
        info = replace(change.saga.info(), date=first_morning(season))
        change.write.set_info(info)
        return " ".join([*done, f"The saga moved on to {season}."])


@dataclass(frozen=True, slots=True, kw_only=True)
class UndoSeason(SagaCommand):
    """Command to undo the last season advance, optionally confirming at
    `confirm_at`."""

    confirm_at: int | None = None
