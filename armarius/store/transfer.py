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
from pathlib import Path
from typing import Annotated, Final, Literal

from pydantic import AfterValidator, Field, TypeAdapter, ValidationError

from ..diary_lines import Activity, DiarySource
from ..records import TROUPE, Character, Disclosure, Role, SagaDate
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
    refuse_unknown_kinds,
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


def _worded(words: str) -> str:
    if not words.strip():
        raise ValueError("a Diary entry needs words")
    return words


_Words = Annotated[str, AfterValidator(_worded)]


class SeasonSource(Strict):
    record_ids: Annotated[list[str], Field(min_length=1)]
    unnamed: _Words
    player_knew: bool
    known_to: list[str] | None


class DiaryLine(Strict):
    date: SagaDate
    actor: str
    words: _Words
    #: The ids of the records it is about; absent from an export made before
    #: entries kept them.
    about: list[str] | None = None
    as_player: bool = False
    read_by_all: bool = False
    #: Absent from an export made before entries had kinds.
    kind: Annotated[str, Field(min_length=1)] | None = None
    named: list[str] = Field(default_factory=list[str])
    named_known_to: list[str] | None = None
    source: SeasonSource | None = None
    activity: Activity | None = None
    undone: bool = False


def _listed(ids: frozenset[str] | None) -> list[str] | None:
    return None if ids is None else sorted(ids)


def _ids(listed: list[str] | None) -> frozenset[str] | None:
    return None if listed is None else frozenset(listed)


class PlayerEntry(Strict):
    id: str
    name: str
    role: Role


class DisclosureEntry(Strict):
    record_id: str
    player_id: str
    degree: str


class _Envelope(Strict):
    format: Literal["armarius-saga"]
    format_version: int


# The fields of the last base come first in the file, and in what a refusal
# names first.
class SagaDocument(GameStateMemento[PictureEntry], _Envelope):
    #: Absent from an export made before sagas kept a Diary.
    diary: list[DiaryLine] = Field(default_factory=list[DiaryLine])
    #: Absent from an export made before sagas kept Players. Carries ids,
    #: names and roles only: never passcode hashes, credentials or requests.
    players: list[PlayerEntry] = Field(default_factory=list[PlayerEntry])
    #: An export without them says that nobody was told of anyone.
    disclosures: list[DisclosureEntry] = Field(default_factory=list[DisclosureEntry])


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
                about=_listed(e.about),
                as_player=e.as_player,
                read_by_all=e.read_by_all,
                kind=e.kind,
                named=sorted(e.named),
                named_known_to=_listed(e.named_known_to),
                source=e.source
                and SeasonSource(
                    record_ids=sorted(e.source.record_ids),
                    unnamed=e.source.unnamed,
                    player_knew=e.source.player_knew,
                    known_to=_listed(e.source.known_to),
                ),
                activity=e.activity,
                undone=e.undone,
            )
            for e in saga.diary()
        ],
        players=[
            PlayerEntry(id=p.id, name=p.name, role=p.role) for p in saga.players()
        ],
        disclosures=[
            DisclosureEntry(
                record_id=told.record_id, player_id=told.player_id, degree=told.degree
            )
            for told in saga.disclosures()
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
    refuse_unknown_kinds(document, _HELD_IN)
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


def _disclosed(document: SagaDocument, state: GameState) -> list[Disclosure]:
    """Who was told of what, each of a character the document holds."""
    once(
        "disclosure",
        ((each.record_id, each.player_id) for each in document.disclosures),
        _HELD_IN,
    )
    people = {each.id for each in state.records if isinstance(each, Character)}
    if any(each.record_id not in people for each in document.disclosures):
        raise InvalidRecord("The import says who was told of a character it lacks.")
    told = {(each.record_id, each.player_id) for each in document.disclosures}
    if not {to for _, to in told} <= {TROUPE, *(each.id for each in document.players)}:
        raise InvalidRecord("The import says that a player it lacks was told.")
    if any(to != TROUPE and (of, TROUPE) in told for of, to in told):
        raise InvalidRecord("The import says twice that a player was told.")
    checker = TypeAdapter(Disclosure)
    try:
        return [checker.validate_python(dict(each)) for each in document.disclosures]
    except ValidationError as error:
        raise InvalidRecord(
            f"A disclosure in the import is damaged ({boundary.problem(error)})."
        ) from None


def _build(path: Path, document: SagaDocument) -> None:
    state = checked(document, _HELD_IN)
    players = [
        SavedPlayer(id=entry.id, name=entry.name, role=entry.role)
        for entry in document.players
    ]
    once("player", ((p.id,) for p in players), _HELD_IN)
    disclosed = _disclosed(document, state)
    kept = [(entry, _picture_bytes(entry)) for entry in document.pictures]
    with SagaStore.create(path, state.info) as saga:
        with saga.write() as tx:
            for entry, data in kept:
                if data is None:
                    tx.keep_missing_picture(entry.kind, entry.name)
                else:
                    tx.keep_picture(entry.kind, data)
            tx.put_all(state.records, found_in="import")
            for source in state.sources:
                tx.keep_source(source)
            for left in state.overflow:
                tx.keep_overflow(left.record_id, left.book, left.path, left.value)
            for told in disclosed:
                tx.disclose(told)
            for line in document.diary:
                tx.keep_diary(
                    line.date,
                    line.actor,
                    line.words,
                    line.about,
                    as_player=line.as_player,
                    read_by_all=line.read_by_all,
                    kind=line.kind,
                    named=line.named,
                    named_known_to=line.named_known_to,
                    source=line.source
                    and DiarySource(
                        record_ids=frozenset(line.source.record_ids),
                        unnamed=line.source.unnamed,
                        player_knew=line.source.player_knew,
                        known_to=_ids(line.source.known_to),
                    ),
                    activity=line.activity,
                    undone=line.undone,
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
