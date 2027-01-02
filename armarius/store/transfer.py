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
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path
from typing import Annotated, Final, Literal

from pydantic import (
    AfterValidator,
    Field,
    TypeAdapter,
    ValidationError,
    model_validator,
)

from ..diary_lines import (
    MOST_REMOVED,
    MOST_TYPED_IN_USE,
    Activity,
    Brief,
    DiarySource,
    Removal,
    TypedMarks,
    TypedText,
    check_longer_text,
    check_reads_alike,
    refuse_sentinel,
)
from ..records import TROUPE, Character, Disclosure, Record, Role, SagaDate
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
from .repository import DiaryEntry, SagaReads, SagaStore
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


class SeasonBrief(Strict):
    did: _Words
    unnamed: _Words
    gained: _Words
    titles: list[_Words]


class RemovedLine(Strict):
    by: str
    as_player: bool
    at: Annotated[int, Field(ge=1)]

    @model_validator(mode="after")
    def _by_somebody(self) -> RemovedLine:
        refuse_sentinel(self.by, as_player=self.as_player)
        return self


class TypedLine(Strict):
    """What a line somebody typed has that no other does."""

    longer_text: str
    edited: bool
    removed: RemovedLine | None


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
    brief: SeasonBrief | None = None
    undone: bool = False
    typed: TypedLine | None = None
    #: What more one of Armarius's own says; absent from an export made before any
    #: did. What somebody typed keeps its longer text in `typed`.
    longer_text: str = ""

    @model_validator(mode="after")
    def _names_its_titles(self) -> DiaryLine:
        if self.brief and not all(each in self.words for each in self.brief.titles):
            raise ValueError("a Diary entry has the titles its words name")
        return self

    @model_validator(mode="after")
    def _as_it_was_typed(self) -> DiaryLine:
        if (self.kind == "typed") is (self.typed is None):
            raise ValueError("only a typed entry has the marks of one")
        if self.typed is None:
            check_longer_text(self.longer_text)
            check_reads_alike(self.longer_text, self.source, self.brief)
            return self
        if (
            (self.about is not None and (len(self.about) != 1 or not self.about[0]))
            or self.named
            or self.named_known_to is not None
            or self.source is not None
            or self.brief is not None
            or self.read_by_all
            or self.undone
            or self.longer_text
        ):
            raise ValueError("a typed entry is about one character alone")
        refuse_sentinel(self.actor, as_player=self.as_player)
        TypedText(
            date=self.date,
            words=self.words,
            activity=self.activity,
            longer_text=self.typed.longer_text,
        )
        return self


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
                brief=e.brief
                and SeasonBrief(
                    did=e.brief.did,
                    unnamed=e.brief.unnamed,
                    gained=e.brief.gained,
                    titles=list(e.brief.titles),
                ),
                undone=e.undone,
                longer_text="" if e.typed else e.longer_text,
                typed=e.typed
                and TypedLine(
                    longer_text=e.longer_text,
                    edited=e.typed.edited,
                    removed=e.typed.removed
                    and RemovedLine(
                        by=e.typed.removed.by,
                        as_player=e.typed.removed.as_player,
                        at=e.typed.removed.at,
                    ),
                ),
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


def _entry_of(line: DiaryLine, removed: Removal | None) -> DiaryEntry:
    """`line` for the store to keep, which gives it its own change counter and id."""
    source = line.source
    return DiaryEntry(
        change_counter=0,
        date=line.date,
        actor=line.actor,
        words=line.words,
        about=_ids(line.about),
        as_player=line.as_player,
        read_by_all=line.read_by_all,
        kind=line.kind,
        named=frozenset(line.named),
        named_known_to=_ids(line.named_known_to),
        source=source
        and DiarySource(
            record_ids=frozenset(source.record_ids),
            unnamed=source.unnamed,
            player_knew=source.player_knew,
            known_to=_ids(source.known_to),
        ),
        activity=line.activity,
        brief=line.brief
        and Brief(
            did=line.brief.did,
            unnamed=line.brief.unnamed,
            gained=line.brief.gained,
            titles=tuple(line.brief.titles),
        ),
        undone=line.undone,
        longer_text=line.typed.longer_text if line.typed else line.longer_text,
        typed=line.typed
        and TypedMarks(id="", edited=line.typed.edited, removed=removed),
    )


def _removals(
    lines: Iterable[DiaryLine], records: Iterable[Record]
) -> dict[int, Removal]:
    """Each Removed line's mark by its place in `lines`, those of one character
    numbered from 1 in the order they were Removed. InvalidRecord if a character has
    more typed entries than a Diary keeps, or anything else has one."""
    others = {each.id for each in records if not isinstance(each, Character)}
    in_use: dict[str | int, int] = defaultdict(int)
    taken_out: dict[str | int, list[tuple[int, int, RemovedLine]]] = defaultdict(list)
    for place, line in enumerate(lines):
        if line.typed is None:
            continue
        # A line that is about nobody now is in no Diary, and is counted by itself.
        whose = line.about[0] if line.about else place
        if whose in others:
            raise InvalidRecord("The import has a typed entry about no character.")
        if line.typed.removed is None:
            in_use[whose] += 1
        else:
            removed = line.typed.removed
            taken_out[whose].append((removed.at, place, removed))
    if max(in_use.values(), default=0) > MOST_TYPED_IN_USE:
        raise InvalidRecord(
            f"A Diary in the import has more than {MOST_TYPED_IN_USE:,} typed entries "
            "in use."
        )
    if max(map(len, taken_out.values()), default=0) > MOST_REMOVED:
        raise InvalidRecord(
            f"A Diary in the import has more than {MOST_REMOVED} Removed entries."
        )
    return {
        place: Removal(by=mark.by, as_player=mark.as_player, at=number)
        for each in taken_out.values()
        for number, (_, place, mark) in enumerate(sorted(each, key=lambda m: m[:2]), 1)
    }


def _build(path: Path, document: SagaDocument) -> None:
    state = checked(document, _HELD_IN)
    players = [
        SavedPlayer(id=entry.id, name=entry.name, role=entry.role)
        for entry in document.players
    ]
    once("player", ((p.id,) for p in players), _HELD_IN)
    disclosed = _disclosed(document, state)
    removals = _removals(document.diary, state.records)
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
            for place, line in enumerate(document.diary):
                tx.keep_entry(_entry_of(line, removals.get(place)))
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
