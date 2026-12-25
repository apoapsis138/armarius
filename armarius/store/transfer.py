"""A whole saga as one JSON document, and back.

The document holds the saga's info, every record by kind, what is kept
unplaced, the Diary in its order, and every Picture's bytes, so it stands
alone. It carries no
record versions or change counter: an imported saga starts its own, and its
format version, not the saga's tables, says how to read it. An import is
checked whole at the store's door before anything is written, and is built
in a folder of its own beside its target; it takes its real name only once
it is complete, and never in place of a file already there. A refused or
failed import removes everything it made.
"""

from __future__ import annotations

import base64
import os
import shutil
import tempfile
from collections.abc import Iterable
from pathlib import Path
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    JsonValue,
    ValidationError,
    field_validator,
)

from ..records import Record, SagaInfo, Season
from . import boundary, pictures
from .errors import InvalidRecord, NewerSaga
from .kinds import BY_NAME, KINDS, SAGA
from .repository import SagaReads, SagaStore
from .schema import give_copy_ids
from .seats import PlayerRole, SavedPlayer

FORMAT = "armarius-saga"
#: Raised only when an older Armarius would misread an export (GLOSSARY,
#: "Format version"); a migration of the saga's tables leaves it alone.
FORMAT_VERSION = 1


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class PictureEntry(_Strict):
    name: str
    kind: pictures.PictureKindName
    #: The picture's bytes in base64; None for one whose file had gone.
    data: str | None


class OverflowEntry(_Strict):
    record_id: str | None
    book: str
    path: str
    value: JsonValue


class DiaryLine(_Strict):
    year: int
    season: Season
    actor: str
    words: str
    #: The ids of the records it is about; absent from an export made before
    #: entries kept them.
    about: list[str] | None = None
    as_player: bool = False

    @field_validator("words")
    @classmethod
    def _has_words(cls, words: str) -> str:
        if not words.strip():
            raise ValueError("a Diary entry needs words")
        return words


class PlayerEntry(_Strict):
    id: str
    name: str
    role: PlayerRole


class SagaDocument(_Strict):
    format: Literal["armarius-saga"]
    format_version: int
    info: dict[str, JsonValue]
    records: dict[str, list[dict[str, JsonValue]]]
    overflow: list[OverflowEntry]
    #: Absent from an export made before sagas kept a Diary.
    diary: list[DiaryLine] = []
    pictures: list[PictureEntry]
    #: Absent from an export made before sagas kept Players. Carries ids,
    #: names and roles only: never passcode hashes, credentials or requests.
    players: list[PlayerEntry] = []


def export_saga(saga: SagaReads) -> str:
    """The whole saga as JSON text, as one commit left it, for `import_saga`
    to read back. Pictures whose files have gone are listed without bytes."""
    with saga.snapshot():
        return _document_of(saga).model_dump_json(indent=1)


def _document_of(saga: SagaReads) -> SagaDocument:
    records: dict[str, list[dict[str, JsonValue]]] = {}
    for kind in KINDS:
        checker = boundary.adapter(kind.record)
        records[kind.name] = [
            checker.dump_python(stored.record, mode="json")
            for stored in saga.find(kind.record)
        ]
    kept: list[PictureEntry] = []
    for name, kind in saga.kept_pictures():
        data = pictures.read(saga.path, kind, name)
        encoded = None if data is None else base64.b64encode(data).decode("ascii")
        kept.append(
            PictureEntry.model_validate({"name": name, "kind": kind, "data": encoded})
        )
    return SagaDocument(
        format=FORMAT,
        format_version=FORMAT_VERSION,
        info=boundary.adapter(SagaInfo).dump_python(saga.info(), mode="json"),
        records=records,
        overflow=[
            OverflowEntry.model_validate(
                {
                    "record_id": o.record_id,
                    "book": o.book,
                    "path": o.path,
                    "value": o.value,
                }
            )
            for o in saga.kept_overflow()
        ],
        diary=[
            DiaryLine(
                year=e.year,
                season=e.season,
                actor=e.actor,
                words=e.words,
                about=None if e.about is None else sorted(e.about),
                as_player=e.as_player,
            )
            for e in saga.diary()
        ],
        pictures=kept,
        players=[
            PlayerEntry(id=p.id, name=p.name, role=p.role) for p in saga.saved_players()
        ],
    )


def _document(text: str) -> SagaDocument:
    try:
        document = SagaDocument.model_validate_json(text)
    except ValidationError as error:
        raise InvalidRecord(
            f"That isn't an Armarius saga export ({boundary.problem(error, 'the file')})."
        ) from None
    if document.format_version > FORMAT_VERSION:
        raise NewerSaga("That export was made by a newer Armarius than this one.")
    if document.format_version < FORMAT_VERSION:
        raise InvalidRecord(
            f"Exports at format version {document.format_version} can't be read."
        )
    unknown = sorted(set(document.records) - set(BY_NAME))
    if unknown:
        raise InvalidRecord(
            f"That export holds records of unknown kinds: {', '.join(unknown)}."
        )
    return document


def _picture_bytes(entry: PictureEntry) -> bytes | None:
    if entry.data is None:
        return None
    try:
        data = base64.b64decode(entry.data, validate=True)
    except ValueError:
        raise InvalidRecord(
            f"Picture {entry.name!r} in the import isn't base64."
        ) from None
    if pictures.kept_name(entry.kind, data) != entry.name:
        raise InvalidRecord(
            f"Picture {entry.name!r} in the import doesn't match its bytes."
        )
    return data


def _once(what: str, keys: Iterable[tuple[object, ...]]) -> None:
    if (named := boundary.first_duplicate(keys)) is not None:
        raise InvalidRecord(f"That export holds {what} {named} twice.")


def _checked(
    document: SagaDocument,
) -> tuple[
    SagaInfo,
    list[Record],
    list[tuple[PictureEntry, bytes | None]],
    list[SavedPlayer],
]:
    info = boundary.validate(SAGA, dict(document.info), found_in="import")
    # An export from before copies had ids gets them as an older save does.
    for character in document.records.get("character", []):
        give_copy_ids(character)
    records = [
        boundary.validate(kind, dict(fields), found_in="import")
        for kind in KINDS
        for fields in document.records.get(kind.name, [])
    ]
    players = [
        SavedPlayer(id=entry.id, name=entry.name, role=entry.role)
        for entry in document.players
    ]
    _once(
        "record",
        (
            (fields.get("id"),)
            for kinds in document.records.values()
            for fields in kinds
        ),
    )
    _once("unplaced value", ((o.record_id, o.book, o.path) for o in document.overflow))
    _once("picture", ((p.kind, p.name) for p in document.pictures))
    _once("player", ((p.id,) for p in players))
    return (
        info,
        records,
        [(entry, _picture_bytes(entry)) for entry in document.pictures],
        players,
    )


def _build(path: Path, document: SagaDocument) -> None:
    info, records, kept, players = _checked(document)
    with SagaStore.create(path, info) as saga:
        with saga.write() as tx:
            for entry, data in kept:
                if data is None:
                    tx.keep_missing_picture(entry.kind, entry.name)
                else:
                    tx.keep_picture(entry.kind, data)
            tx.put_all(records, found_in="import")
            for entry in document.overflow:
                tx.keep_overflow(entry.record_id, entry.book, entry.path, entry.value)
            for line in document.diary:
                tx.keep_diary(
                    line.year,
                    line.season,
                    line.actor,
                    line.words,
                    line.about,
                    as_player=line.as_player,
                )
        seats = saga.seats()
        for player in players:
            seats.add_player(player)


def _publish(source: Path, target: Path) -> None:
    """Give the finished file `source` the name `target`, never in place of
    a file already there, however lately made (FileExistsError). A hard link
    does it in one step, so `target` never names half a file."""
    try:
        os.link(source, target)
    except FileExistsError:
        raise
    except OSError:
        _copy_new(source, target)


def _copy_new(source: Path, target: Path) -> None:
    """For a drive without hard links: copy `source` to a file created new
    at `target`, removing it if the copy fails. Only a crash mid-copy can
    leave part of it there."""
    with source.open("rb") as reading, target.open("xb") as writing:
        try:
            shutil.copyfileobj(reading, writing)
            writing.flush()
            os.fsync(writing.fileno())
        except BaseException:
            writing.close()
            target.unlink(missing_ok=True)
            raise


def import_saga(text: str, path: Path) -> SagaStore:
    """A new saga at `path` from an export's text, open for writing.
    Refused whole (InvalidRecord, LinkError or NewerSaga) if any of it fails
    the store's checks; FileExistsError if a saga or its Pictures folder is
    already there."""
    folder = pictures.folder_of(path)
    if path.exists() or folder.exists():
        raise FileExistsError(f"{path.name} already exists.")
    document = _document(text)
    workshop = Path(
        tempfile.mkdtemp(prefix=f".{path.stem}.importing-", dir=path.parent)
    )
    built = workshop / path.name
    moved_folder = False
    try:
        _build(built, document)
        if pictures.folder_of(built).exists():
            pictures.folder_of(built).rename(folder)
            moved_folder = True
        _publish(built, path)
    except BaseException:
        if moved_folder:
            shutil.rmtree(folder, ignore_errors=True)
        raise
    finally:
        shutil.rmtree(workshop, ignore_errors=True)
    return SagaStore.open(path)
