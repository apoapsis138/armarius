"""Advancing the saga by a season, as one Command from the host's desktop
or a storyguide's Remote seat (ADR 0048). It reads the whole saga, so it is
refused if anything changed since it was asked for."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import ClassVar

from ..records import SEASONS, Record
from ..store import SagaReads, StoreError, player_reference_problem
from ..store.snapshot import LoadedSnapshot, load_snapshot
from .command import Change, Command, Refused, SagaCommand, WholeSaga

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
        done = [words for step in self.steps if (words := step(change)) is not None]
        now = change.saga.info()
        at = SEASONS.index(now.season) + 1
        year = now.year + at // len(SEASONS)
        season = SEASONS[at % len(SEASONS)]
        change.write.set_info(replace(now, year=year, season=season))
        return " ".join([*done, f"The saga moved on to {season} {year}."])


@dataclass(frozen=True, slots=True, kw_only=True)
class UndoSeason(SagaCommand):
    """Command to undo the last season advance, optionally confirming at
    `confirm_at`."""

    confirm_at: int | None = None


def season_to_undo(saga: SagaReads) -> LoadedSnapshot | Refused:
    """The saga as it was before the season advance that can be undone, or why
    none can. StoreError if that can't be read."""
    loaded = load_snapshot(saga.path)
    now = saga.info()
    if (now.year, now.season) != (loaded.advanced_to_year, loaded.advanced_to_season):
        return Refused(
            "invalid",
            f"The saga has moved on from {loaded.advanced_to_season} "
            f"{loaded.advanced_to_year}; that season can no longer be undone.",
        )
    if (
        loaded.saga_id != saga.saga_id
        or saga.change_counter < loaded.advance_change_counter
        or not saga.has_diary_at(
            loaded.advance_change_counter,
            loaded.advanced_to_year,
            loaded.advanced_to_season,
        )
    ):
        return Refused(
            "invalid",
            "The season snapshot does not match this saga and cannot be restored.",
        )
    if _names_removed_or_demoted_player(loaded.records, saga):
        return Refused(
            "invalid",
            "A Player named in the season snapshot has since been removed "
            "or changed role.",
        )
    return loaded


def undo_brings_back(saga: SagaReads, record_id: str) -> bool:
    """Whether undoing the season would bring the record back, were it deleted
    now. One made since the season advanced would stay gone."""
    try:
        before = season_to_undo(saga)
    except StoreError:
        return False
    return not isinstance(before, Refused) and any(
        record.id == record_id for record in before.records
    )


def _names_removed_or_demoted_player(
    records: Sequence[Record], saga: SagaReads
) -> bool:
    """Whether restoring `records` would assign any record to a removed Player
    or a storyguide who has since been demoted to a player."""
    retired = saga.retired_players()
    roles = {player.id: player.role for player in saga.players()}
    return any(
        player_reference_problem(record, retired, roles) is not None
        for record in records
    )
