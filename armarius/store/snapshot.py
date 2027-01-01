"""Game-state-only Memento snapshot kept beside a saga for Undo Advance.

Pattern: Memento. A snapshot captures only game-state tables (`saga` info,
records, overflow, picture listings and the saga's own sources) — never the Diary, seat admissions
or revocations, or monotonic record versions and change counter. It is
written beside `<saga>.armarius` as `<saga>.season-undo.json` through a
`.part` file and atomic rename, and checked whole at the boundary on load.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, JsonValue, ValidationError

from ..records import Record, SagaDate, SagaInfo, SagaSource
from . import boundary, pictures, sources
from .covenant_places import with_places
from .errors import InvalidRecord, MissingSnapshot
from .kinds import BY_NAME, KINDS, SAGA
from .recurring_events import with_events
from .repository import Overflow, SagaReads
from .schema import give_copy_ids
from .season_stamps import date_season, dated_document
from .typed_gear import without_typed_gear

FORMAT = "armarius-season-undo"
UNDO_FORMAT_VERSION = 5


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class SnapshotOverflow(_Strict):
    record_id: str | None
    book: str
    path: str
    value: JsonValue


class SnapshotPicture(_Strict):
    kind: pictures.PictureKindName
    name: str


class SeasonSnapshot(_Strict):
    format: Literal["armarius-season-undo"]
    format_version: int
    saga_id: str
    captured_at_change_counter: int
    advance_change_counter: int
    advanced_to: SagaDate
    info: dict[str, JsonValue]
    records: dict[str, list[dict[str, JsonValue]]]
    overflow: list[SnapshotOverflow]
    pictures: list[SnapshotPicture]
    #: Absent from one taken before a saga could have any.
    sources: list[dict[str, JsonValue]] = []


@dataclass(frozen=True, slots=True)
class CapturedState:
    """The game state before a move of the date, held until the move commits."""

    info: dict[str, JsonValue]
    records: dict[str, list[dict[str, JsonValue]]]
    overflow: list[SnapshotOverflow]
    pictures: list[SnapshotPicture]
    sources: list[dict[str, JsonValue]]


@dataclass(frozen=True, slots=True)
class LoadedSnapshot:
    """A validated Memento snapshot ready to check or restore."""

    saga_id: str
    captured_at_change_counter: int
    advance_change_counter: int
    advanced_to: SagaDate
    info: SagaInfo
    records: tuple[Record, ...]
    overflow: tuple[Overflow, ...]
    pictures: tuple[tuple[pictures.PictureKindName, str], ...]
    sources: tuple[SagaSource, ...]


def snapshot_path(saga_path: Path) -> Path:
    """The sibling Memento file for the saga at `saga_path`."""
    return saga_path.with_name(saga_path.stem + ".season-undo.json")


def capture_state(saga: SagaReads) -> CapturedState:
    """Read the game-state tables from `saga` before the date is moved."""
    records: dict[str, list[dict[str, JsonValue]]] = {}
    for kind in KINDS:
        checker = boundary.adapter(kind.record)
        records[kind.name] = [
            checker.dump_python(stored.record, mode="json")
            for stored in saga.find(kind.record)
        ]
    kept_pictures: list[SnapshotPicture] = []
    for name, kind in saga.kept_pictures():
        kept_pictures.append(
            SnapshotPicture.model_validate({"kind": kind, "name": name})
        )
    return CapturedState(
        info=boundary.adapter(SagaInfo).dump_python(saga.info(), mode="json"),
        records=records,
        overflow=[
            SnapshotOverflow.model_validate(
                {
                    "record_id": entry.record_id,
                    "book": entry.book,
                    "path": entry.path,
                    "value": entry.value,
                }
            )
            for entry in saga.kept_overflow()
        ],
        pictures=kept_pictures,
        sources=sources.dump(saga.saga_sources()),
    )


def stage_snapshot(
    saga_path: Path,
    state: CapturedState,
    *,
    saga_id: str,
    captured_at_change_counter: int,
    advance_change_counter: int,
    advanced_to: SagaDate,
) -> Path:
    """Write a complete snapshot to a sibling `.part` file, flushed to disk."""
    document = SeasonSnapshot(
        format=FORMAT,
        format_version=UNDO_FORMAT_VERSION,
        saga_id=saga_id,
        captured_at_change_counter=captured_at_change_counter,
        advance_change_counter=advance_change_counter,
        advanced_to=advanced_to,
        info=state.info,
        records=state.records,
        overflow=state.overflow,
        pictures=state.pictures,
        sources=state.sources,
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


def _once(what: str, keys: Iterable[tuple[object, ...]]) -> None:
    if (named := boundary.first_duplicate(keys)) is not None:
        raise InvalidRecord(f"The season snapshot holds {what} {named} twice.")


def _from_version_1(text: str) -> str:
    """A snapshot that dated its saga by year and season, as version 2."""
    document = dated_document(text, found_in="season snapshot")
    date_season(
        document,
        found_in="season snapshot",
        year="advanced_to_year",
        season="advanced_to_season",
        date="advanced_to",
    )
    return json.dumps({**document, "format_version": 2})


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
    by_season = version == 1
    if by_season:
        text, version = _from_version_1(text), 2
    if version == 2:
        text, version = without_typed_gear(text, found_in="season snapshot"), 3
    if version == 3:
        text, version = with_places(text, found_in="season snapshot"), 4
    if version == 4:
        text, version = with_events(text, found_in="season snapshot"), 5
    if version is not None and version != UNDO_FORMAT_VERSION:
        raise InvalidRecord(
            f"The season snapshot uses unsupported format version {version}."
        )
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
    unknown = sorted(set(document.records) - set(BY_NAME))
    if unknown:
        raise InvalidRecord(
            f"The season snapshot holds records of unknown kinds: {', '.join(unknown)}."
        )
    info = boundary.validate(SAGA, dict(document.info), found_in="season snapshot")
    # Two years the calendar lacks can both move to one it has. A later version's
    # date may have been set back.
    if by_season and info.date >= document.advanced_to:
        raise InvalidRecord("The season snapshot isn't from before its season advance.")
    # A snapshot from before copies had ids gets them as an older save does.
    for character in document.records.get("character", []):
        give_copy_ids(character)
    records = tuple(
        boundary.validate(kind, dict(fields), found_in="season snapshot")
        for kind in KINDS
        for fields in document.records.get(kind.name, [])
    )
    _once("record", ((record.id,) for record in records))
    _once("unplaced value", ((o.record_id, o.book, o.path) for o in document.overflow))
    _once("picture", ((p.kind, p.name) for p in document.pictures))
    kept_pictures: list[tuple[pictures.PictureKindName, str]] = []
    for entry in document.pictures:
        if not pictures.is_kept_name(entry.name):
            raise InvalidRecord(
                f"The season snapshot lists an invalid picture {entry.name!r}."
            )
        kept_pictures.append((entry.kind, entry.name))
    overflow = tuple(
        Overflow(o.record_id, o.book, o.path, o.value) for o in document.overflow
    )
    return LoadedSnapshot(
        saga_id=document.saga_id,
        captured_at_change_counter=document.captured_at_change_counter,
        advance_change_counter=document.advance_change_counter,
        advanced_to=document.advanced_to,
        info=info,
        records=records,
        overflow=overflow,
        pictures=tuple(kept_pictures),
        sources=sources.parse(document.sources, found_in="season snapshot"),
    )
