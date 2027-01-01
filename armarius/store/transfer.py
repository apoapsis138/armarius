"""A whole saga as one JSON document, and back.

The document holds the saga's info, every record by kind, what is kept
unplaced, the Diary in its order, every Picture's bytes and the saga's own
sources, so it stands alone. It carries no
record versions or change counter: an imported saga starts its own, and its
format version, not the saga's tables, says how to read it. An import is
checked whole at the store's door before anything is written, then made whole
or not at all (workshop.py).
"""

from __future__ import annotations

import base64
import json
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Final, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    JsonValue,
    ValidationError,
    field_validator,
)

from ..records import Record, Role, SagaDate, SagaInfo, SagaSource
from . import boundary, pictures, sources
from .covenant_places import with_places
from .errors import InvalidRecord, NewerSaga
from .kinds import BY_NAME, KINDS, SAGA
from .recurring_events import with_events
from .repository import SagaReads, SagaStore
from .schema import give_copy_ids
from .season_stamps import dated_document
from .seats import SavedPlayer
from .typed_gear import without_typed_gear
from .workshop import make_at

FORMAT = "armarius-saga"
#: Raised only when an older Armarius would misread an export (GLOSSARY,
#: "Format version"); a migration of the saga's tables leaves it alone.
#: Version 1 dated the saga, its Diary and its Secrets by year and season, and
#: version 2 held a typed armor Protection and Encumbrance, version 3 had
#: covenants that stood on no Place, and version 4 had a Calendar entry's
#: `repeat` and date, and an imported event's `named_day`, for a recurrence.
FORMAT_VERSION = 5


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
    date: SagaDate
    actor: str
    words: str
    #: The ids of the records it is about; absent from an export made before
    #: entries kept them.
    about: list[str] | None = None
    as_player: bool = False
    read_by_all: bool = False

    @field_validator("words")
    @classmethod
    def _has_words(cls, words: str) -> str:
        if not words.strip():
            raise ValueError("a Diary entry needs words")
        return words


class PlayerEntry(_Strict):
    id: str
    name: str
    role: Role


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
    #: Absent from an export made before a saga could have any.
    sources: list[dict[str, JsonValue]] = []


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
                date=e.date,
                actor=e.actor,
                words=e.words,
                about=None if e.about is None else sorted(e.about),
                as_player=e.as_player,
                read_by_all=e.read_by_all,
            )
            for e in saga.diary()
        ],
        pictures=kept,
        players=[
            PlayerEntry(id=p.id, name=p.name, role=p.role) for p in saga.players()
        ],
        sources=sources.dump(saga.saga_sources()),
    )


def _from_version_1(text: str) -> str:
    document = dated_document(text, found_in="import")
    return json.dumps({**document, "format_version": 2})


def _from_version_2(text: str) -> str:
    return without_typed_gear(text, found_in="import")


def _from_version_3(text: str) -> str:
    return with_places(text, found_in="import")


def _from_version_4(text: str) -> str:
    return with_events(text, found_in="import")


#: What takes an export from each older version to the next.
_UPGRADES: Final[Mapping[int, Callable[[str], str]]] = {
    1: _from_version_1,
    2: _from_version_2,
    3: _from_version_3,
    4: _from_version_4,
}


def _document(text: str) -> SagaDocument:
    version = boundary.format_version(text, FORMAT)
    if version is not None and version > FORMAT_VERSION:
        raise NewerSaga("That export was made by a newer Armarius than this one.")
    while version in _UPGRADES:
        text, version = _UPGRADES[version](text), version + 1
    try:
        document = SagaDocument.model_validate_json(text)
    except ValidationError as error:
        raise InvalidRecord(
            f"That isn't an Armarius saga export ({boundary.problem(error, 'the file')})."
        ) from None
    if document.format_version != FORMAT_VERSION:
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
    tuple[SagaSource, ...],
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
        sources.parse(document.sources, found_in="import"),
    )


def _build(path: Path, document: SagaDocument) -> None:
    info, records, kept, players, own = _checked(document)
    with SagaStore.create(path, info) as saga:
        with saga.write() as tx:
            for entry, data in kept:
                if data is None:
                    tx.keep_missing_picture(entry.kind, entry.name)
                else:
                    tx.keep_picture(entry.kind, data)
            tx.put_all(records, found_in="import")
            for source in own:
                tx.keep_source(source)
            for entry in document.overflow:
                tx.keep_overflow(entry.record_id, entry.book, entry.path, entry.value)
            for line in document.diary:
                tx.keep_diary(
                    line.date,
                    line.actor,
                    line.words,
                    line.about,
                    as_player=line.as_player,
                    read_by_all=line.read_by_all,
                )
        seats = saga.seats()
        for player in players:
            seats.add_player(player)


def import_saga(text: str, path: Path) -> SagaStore:
    """A new saga at `path` from an export's text, open for writing.
    Refused whole (InvalidRecord, LinkError or NewerSaga) if any of it fails
    the store's checks; FileExistsError if a saga, or what one left behind,
    is already there."""
    document = _document(text)
    make_at(path, lambda built: _build(built, document))
    return SagaStore.open(path)
