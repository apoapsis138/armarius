"""A whole saga as one JSON document, and back.

The document holds the saga's info, every record by kind, what is kept
unplaced, and every Picture's bytes, so it stands alone. It carries no
record versions or change counter: an imported saga starts its own. An
import is checked whole at the store's door before anything is written, is
built under a temporary name, and takes its real name only once it is
complete, so a refused or failed import leaves nothing behind.
"""

from __future__ import annotations

import base64
import binascii
import shutil
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, JsonValue, ValidationError

from ..records import Record, SagaInfo
from . import boundary, pictures, writer
from .errors import InvalidRecord, NewerSaga
from .kinds import BY_NAME, KINDS, SAGA
from .repository import SagaReads, SagaStore
from .schema import MIGRATIONS

FORMAT = "armarius-saga"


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


class SagaDocument(_Strict):
    format: Literal["armarius-saga"]
    schema_version: int
    info: dict[str, JsonValue]
    records: dict[str, list[dict[str, JsonValue]]]
    overflow: list[OverflowEntry]
    pictures: list[PictureEntry]


def export_saga(saga: SagaReads) -> str:
    """The whole saga as JSON text."""
    records: dict[str, list[dict[str, JsonValue]]] = {}
    for kind in KINDS:
        checker = boundary.adapter(kind.record)
        records[kind.name] = [
            checker.dump_python(stored.record, mode="json")
            for stored in saga.find(kind.record)
        ]
    kept: list[PictureEntry] = []
    for name, kind in saga.kept_pictures():
        data = saga.picture(name)
        encoded = None if data is None else base64.b64encode(data).decode("ascii")
        kept.append(
            PictureEntry.model_validate({"name": name, "kind": kind, "data": encoded})
        )
    document = SagaDocument(
        format=FORMAT,
        schema_version=len(MIGRATIONS),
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
        pictures=kept,
    )
    return document.model_dump_json(indent=1)


def _document(text: str) -> SagaDocument:
    try:
        document = SagaDocument.model_validate_json(text)
    except ValidationError as error:
        first = error.errors()[0]
        where = ".".join(str(part) for part in first["loc"]) or "the file"
        raise InvalidRecord(
            f"That isn't an Armarius saga export ({where}: {first['msg']})."
        ) from None
    if document.schema_version > len(MIGRATIONS):
        raise NewerSaga("That export was made by a newer Armarius than this one.")
    if document.schema_version < len(MIGRATIONS):
        raise InvalidRecord(
            f"Exports at schema {document.schema_version} can't be read."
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
    except binascii.Error:
        raise InvalidRecord(
            f"Picture {entry.name!r} in the import isn't base64."
        ) from None
    if pictures.kept_name(entry.kind, data) != entry.name:
        raise InvalidRecord(
            f"Picture {entry.name!r} in the import doesn't match its bytes."
        )
    return data


def _checked(
    document: SagaDocument,
) -> tuple[SagaInfo, list[Record], list[tuple[PictureEntry, bytes | None]]]:
    info = boundary.validate(SAGA, dict(document.info), found_in="import")
    assert isinstance(info, SagaInfo)
    records = [
        boundary.validate(kind, dict(fields), found_in="import")
        for kind in KINDS
        for fields in document.records.get(kind.name, [])
    ]
    return (
        info,
        records,
        [(entry, _picture_bytes(entry)) for entry in document.pictures],
    )


def _remove(saga_path: Path) -> None:
    writer.remove_files(saga_path)
    shutil.rmtree(pictures.folder_of(saga_path), ignore_errors=True)


def _build(path: Path, document: SagaDocument) -> None:
    info, records, kept = _checked(document)
    with SagaStore.create(path, info) as saga, saga.write() as tx:
        for entry, data in kept:
            if data is None:
                tx.keep_missing_picture(entry.kind, entry.name)
            else:
                tx.keep_picture(entry.kind, data)
        for record in records:
            tx.put(record)
        for entry in document.overflow:
            tx.keep_overflow(entry.record_id, entry.book, entry.path, entry.value)


def import_saga(text: str, path: Path) -> SagaStore:
    """A new saga at `path` from an export's text, open for writing.
    Refused whole (InvalidRecord, LinkError or NewerSaga) if any of it fails
    the store's checks; FileExistsError if a saga or its Pictures folder is
    already there."""
    if path.exists() or pictures.folder_of(path).exists():
        raise FileExistsError(f"{path.name} already exists.")
    document = _document(text)
    building = path.with_name(f"{path.stem}.importing{path.suffix}")
    _remove(building)
    try:
        _build(building, document)
    except BaseException:
        _remove(building)
        raise
    folder = pictures.folder_of(building)
    if folder.exists():
        folder.rename(pictures.folder_of(path))
    building.replace(path)
    return SagaStore.open(path)
