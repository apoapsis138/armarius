"""Game-state-only Memento snapshot kept beside a saga for Undo Advance.

Pattern: Memento. A snapshot is the shared `GameStateMemento` (game_state.py)
in an envelope that says which saga and which move of the date it undoes, never
the Diary, seat admissions or revocations, or monotonic record versions. It is
written beside `<saga>.armarius` as `<saga>.season-undo.json` through a
`.part` file and atomic rename, and checked whole at the boundary on load.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Literal

from pydantic import ValidationError

from ..records import SagaDate
from . import boundary, pictures
from .errors import InvalidRecord, MissingSnapshot
from .game_state import (
    FORMAT_VERSION,
    GameState,
    GameStateMemento,
    HeldIn,
    PictureListing,
    Strict,
    checked,
    upgraded,
)
from .season_stamps import date_season

FORMAT = "armarius-season-undo"
_HELD_IN: Final = HeldIn(place="season snapshot", subject="The season snapshot")


class _Envelope(Strict):
    format: Literal["armarius-season-undo"]
    format_version: int
    saga_id: str
    captured_at_change_counter: int
    advance_change_counter: int
    advanced_to: SagaDate


# The fields of the last base come first in the file, and in what a refusal
# names first.
class SeasonSnapshot(GameStateMemento[PictureListing], _Envelope):
    pass


@dataclass(frozen=True, slots=True)
class LoadedSnapshot:
    """A validated Memento snapshot ready to check or restore."""

    saga_id: str
    captured_at_change_counter: int
    advance_change_counter: int
    advanced_to: SagaDate
    state: GameState
    pictures: tuple[tuple[pictures.PictureKindName, str], ...]


def snapshot_path(saga_path: Path) -> Path:
    """The sibling Memento file for the saga at `saga_path`."""
    return saga_path.with_name(saga_path.stem + ".season-undo.json")


def stage_snapshot(
    saga_path: Path,
    state: GameStateMemento[PictureListing],
    *,
    saga_id: str,
    captured_at_change_counter: int,
    advance_change_counter: int,
    advanced_to: SagaDate,
) -> Path:
    """Write a complete snapshot to a sibling `.part` file, flushed to disk."""
    document = SeasonSnapshot(
        format=FORMAT,
        format_version=FORMAT_VERSION,
        saga_id=saga_id,
        captured_at_change_counter=captured_at_change_counter,
        advance_change_counter=advance_change_counter,
        advanced_to=advanced_to,
        **dict(state),
    )
    target = snapshot_path(saga_path)
    part = target.with_name(f"{target.name}.{os.getpid()}.part")
    data = document.model_dump_json(indent=1).encode("utf-8")
    try:
        with part.open("wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        try:
            part.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return part


def publish_snapshot(part: Path, saga_path: Path) -> None:
    """Atomically put a staged snapshot in place beside the saga."""
    os.replace(part, snapshot_path(saga_path))


def remove_snapshot(saga_path: Path) -> None:
    """Remove the sibling season-undo snapshot, if one is present."""
    snapshot_path(saga_path).unlink(missing_ok=True)


def _date_envelope(document: dict[str, object]) -> None:
    """Date the move a snapshot at format version 1 undoes."""
    date_season(
        document,
        found_in=_HELD_IN.place,
        year="advanced_to_year",
        season="advanced_to_season",
        date="advanced_to",
    )


def load_snapshot(saga_path: Path) -> LoadedSnapshot:
    """Read and validate the sibling season snapshot.
    MissingSnapshot if none is present; InvalidRecord if unreadable or damaged."""
    path = snapshot_path(saga_path)
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise MissingSnapshot("There is no move of the date to undo.") from None
    except OSError, UnicodeDecodeError:
        raise InvalidRecord(
            "The season snapshot is damaged and cannot be restored."
        ) from None
    version = boundary.format_version(text, FORMAT)
    if version is not None:
        if not 1 <= version <= FORMAT_VERSION:
            raise InvalidRecord(
                f"The season snapshot uses unsupported format version {version}."
            )
        text = upgraded(text, version, _HELD_IN, date_envelope=_date_envelope)
    try:
        document = SeasonSnapshot.model_validate_json(text)
    except ValidationError as error:
        raise InvalidRecord(
            f"The season snapshot is damaged ({boundary.problem(error, 'the file')})."
        ) from None
    if not document.saga_id.strip():
        raise InvalidRecord("The season snapshot is missing its saga identity.")
    if (
        document.captured_at_change_counter < 0
        or document.advance_change_counter <= document.captured_at_change_counter
    ):
        raise InvalidRecord("The season snapshot has an invalid change counter.")
    state = checked(document, _HELD_IN)
    # Two years the calendar lacks can both move to one it has. A later version's
    # date may have been set back.
    if version == 1 and state.info.date >= document.advanced_to:
        raise InvalidRecord("The season snapshot isn't from before its season advance.")
    for entry in document.pictures:
        if not pictures.is_kept_name(entry.name):
            raise InvalidRecord(
                f"The season snapshot lists an invalid picture {entry.name!r}."
            )
    return LoadedSnapshot(
        saga_id=document.saga_id,
        captured_at_change_counter=document.captured_at_change_counter,
        advance_change_counter=document.advance_change_counter,
        advanced_to=document.advanced_to,
        state=state,
        pictures=tuple((entry.kind, entry.name) for entry in document.pictures),
    )
