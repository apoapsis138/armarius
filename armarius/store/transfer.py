"""A whole saga as one JSON document, and back.

The document is the shared `GameStateMemento` (game_state.py) in an envelope
that adds the Diary in its order, the Players and every Picture's bytes, so it
stands alone. It carries no record versions or change counter: an imported saga
starts its own, and its format version, not the saga's tables, says how to read
it. An import is checked whole at the store's door before anything is written,
then made whole or not at all (workshop.py).
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Literal

from pydantic import Field, ValidationError, field_validator

from ..records import Role, SagaDate
from . import boundary, pictures
from .errors import InvalidRecord, NewerSaga
from .game_state import (
    FORMAT_VERSION,
    GameState,
    GameStateMemento,
    HeldIn,
    PictureListing,
    Strict,
    capture_state,
    checked,
    once,
    upgraded,
)
from .repository import SagaReads, SagaStore
from .seats import SavedPlayer
from .workshop import make_at

FORMAT = "armarius-saga"
_HELD_IN: Final = HeldIn(place="import", subject="That export")


class PictureEntry(PictureListing):
    #: The picture's bytes in base64; None for one whose file had gone.
    data: str | None


class DiaryLine(Strict):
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


class PlayerEntry(Strict):
    id: str
    name: str
    role: Role


class SagaDocument(GameStateMemento[PictureEntry]):
    format: Literal["armarius-saga"]
    format_version: int
    #: Absent from an export made before sagas kept a Diary.
    diary: list[DiaryLine] = Field(default_factory=list[DiaryLine])
    #: Absent from an export made before sagas kept Players. Carries ids,
    #: names and roles only: never passcode hashes, credentials or requests.
    players: list[PlayerEntry] = Field(default_factory=list[PlayerEntry])


def export_saga(saga: SagaReads) -> str:
    """The whole saga as JSON text, as one commit left it, for `import_saga`
    to read back. Pictures whose files have gone are listed without bytes."""
    with saga.snapshot():
        return _document_of(saga).model_dump_json(indent=1)


def _document_of(saga: SagaReads) -> SagaDocument:
    state = capture_state(saga)
    kept: list[PictureEntry] = []
    for listed in state.pictures:
        data = pictures.read(saga.path, listed.kind, listed.name)
        encoded = None if data is None else base64.b64encode(data).decode("ascii")
        kept.append(PictureEntry(kind=listed.kind, name=listed.name, data=encoded))
    shared = dict(state)
    shared["pictures"] = kept
    return SagaDocument(
        format=FORMAT,
        format_version=FORMAT_VERSION,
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
        players=[
            PlayerEntry(id=p.id, name=p.name, role=p.role) for p in saga.players()
        ],
        **shared,
    )


def _document(text: str) -> SagaDocument:
    version = boundary.format_version(text, FORMAT)
    if version is not None and version > FORMAT_VERSION:
        raise NewerSaga("That export was made by a newer Armarius than this one.")
    if version is not None:
        text = upgraded(text, version, _HELD_IN)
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


@dataclass(frozen=True, slots=True)
class _Import:
    """An export checked whole, ready to be made a saga."""

    state: GameState
    pictures: list[tuple[PictureEntry, bytes | None]]
    diary: list[DiaryLine]
    players: list[SavedPlayer]


def _checked(document: SagaDocument) -> _Import:
    state = checked(document, _HELD_IN)
    players = [
        SavedPlayer(id=entry.id, name=entry.name, role=entry.role)
        for entry in document.players
    ]
    once("player", ((p.id,) for p in players), _HELD_IN)
    return _Import(
        state=state,
        pictures=[(entry, _picture_bytes(entry)) for entry in document.pictures],
        diary=document.diary,
        players=players,
    )


def _build(path: Path, whole: _Import) -> None:
    state = whole.state
    with SagaStore.create(path, state.info) as saga:
        with saga.write() as tx:
            for entry, data in whole.pictures:
                if data is None:
                    tx.keep_missing_picture(entry.kind, entry.name)
                else:
                    tx.keep_picture(entry.kind, data)
            tx.put_all(state.records, found_in="import")
            for source in state.sources:
                tx.keep_source(source)
            for left in state.overflow:
                tx.keep_overflow(left.record_id, left.book, left.path, left.value)
            for line in whole.diary:
                tx.keep_diary(
                    line.date,
                    line.actor,
                    line.words,
                    line.about,
                    as_player=line.as_player,
                    read_by_all=line.read_by_all,
                )
        seats = saga.seats()
        for player in whole.players:
            seats.add_player(player)


def import_saga(text: str, path: Path) -> SagaStore:
    """A new saga at `path` from an export's text, open for writing.
    Refused whole (InvalidRecord, LinkError or NewerSaga) if any of it fails
    the store's checks; FileExistsError if a saga, or what one left behind,
    is already there."""
    whole = _checked(_document(text))
    make_at(path, lambda built: _build(built, whole))
    return SagaStore.open(path)
