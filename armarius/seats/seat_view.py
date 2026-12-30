"""The seat view: the saga as one viewer may have it, and the only thing a
Remote seat is sent of it.

Pattern: Read Model. It is projected afresh from the store through the table
in `fields.py`, so what a viewer may not read is absent from the data rather
than hidden when it is drawn, and nothing says that something was left out.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import MISSING, InitVar, dataclass, fields, replace
from typing import cast, overload

from ..records import Character, Covenant, Kept, Record, SagaDate
from ..store import KINDS, DiaryEntry, SagaReads, Stored
from .fields import FIELDS, Field, Table, can_read, reaches
from .viewer import Standing, Viewer


@dataclass(frozen=True, slots=True)
class SeenRecord:
    kind: str
    version: int
    #: The fields the viewer may read, by name. Something kept within a
    #: record, such as a Secret, is a mapping of its own.
    fields: Mapping[str, object]


@dataclass(frozen=True, slots=True)
class SeenEntry:
    """A Diary entry the viewer may read."""

    date: SagaDate
    #: The Remote seat that asked for the change; empty for the host.
    actor: str
    words: str


@dataclass(frozen=True, slots=True)
class SeatView:
    change_counter: int
    info: Mapping[str, object]
    records: tuple[SeenRecord, ...]
    #: The Pictures the records show: the only ones the viewer may ask for.
    pictures: frozenset[str]
    #: Oldest first.
    diary: tuple[SeenEntry, ...]


#: What a value the viewer may not read is projected to.
_HIDDEN = object()


@dataclass(frozen=True, slots=True)
class _Projection:
    table: Table
    #: Whether the viewer may read the record with this id.
    knows: Callable[[str], bool]
    #: What something kept within a record becomes, given what of it the
    #: viewer may read.
    within: Callable[[Kept, dict[str, object]], object]

    def fields_of(self, kept: Kept, standing: Standing) -> dict[str, object]:
        shape = self.table.get(type(kept))
        if shape is None:
            return {}
        read = {
            name: self._field(field, getattr(kept, name), standing)
            for name, field in shape.fields.items()
            if reaches(standing, field.read)
        }
        return {name: value for name, value in read.items() if value is not _HIDDEN}

    def _field(self, field: Field, value: object, standing: Standing) -> object:
        if field.link:
            return value if isinstance(value, str) and self.knows(value) else None
        return self._value(value, standing)

    def _value(self, value: object, standing: Standing) -> object:
        if value is None or isinstance(value, bool | str | int | float):
            return value
        if isinstance(value, Kept):
            shape = self.table.get(type(value))
            if shape is None or not (standing == "storyguide" or shape.shows(value)):
                return _HIDDEN
            return self.within(value, self.fields_of(value, standing))
        if isinstance(value, tuple):
            items = cast(tuple[object, ...], value)
            seen = [self._value(item, standing) for item in items]
            return tuple(item for item in seen if item is not _HIDDEN)
        return _HIDDEN


def _record(kept: Kept, read: dict[str, object]) -> Kept:
    """`kept` holding `read`, and every other field at its default."""
    for each in fields(kept):
        if each.name not in read:
            if each.default is MISSING:
                raise TypeError(f"{each.name!r} needs a default, or a rule to read it")
            read[each.name] = each.default
    return replace(kept, **read)


class _SeenToken:
    """Private token ensuring `SeenCharacter` is built only by `as_seen`."""


_SEEN_TOKEN = _SeenToken()


@dataclass(frozen=True, slots=True)
class SeenCharacter:
    """A `Character` projected through `as_seen` for one viewer: every field
    they may not read is at its default, and every hidden link is None.

    Pattern: Branded Value Object, minted by one factory (`as_seen`). Only
    `as_seen` holds the private token needed to construct one, so strict
    pyright refuses a raw `Character` at any seam that asks for
    `SeenCharacter`, and `InitVar` prevents `dataclasses.replace` from forging
    one with a stored token.
    """

    character: Character
    standing: Standing
    _token: InitVar[_SeenToken]

    def __post_init__(self, _token: _SeenToken) -> None:
        if _token is not _SEEN_TOKEN:
            raise TypeError("SeenCharacter can only be built by seats.as_seen.")


@overload
def as_seen(
    kept: Character, standing: Standing, knows: Callable[[str], bool]
) -> SeenCharacter: ...


@overload
def as_seen(
    kept: Covenant, standing: Standing, knows: Callable[[str], bool]
) -> Covenant: ...


def as_seen(
    kept: Character | Covenant, standing: Standing, knows: Callable[[str], bool]
) -> SeenCharacter | Covenant:
    """`kept` holding only what a viewer of that `standing` to it may read,
    by the seat view's rules: a field they may not read is at its default, and
    a link to a record they don't `knows` of is None. A `Character` is wrapped
    in `SeenCharacter` so callers cannot substitute an unredacted record."""
    projection = _Projection(FIELDS, knows, _record)
    redacted = _record(kept, projection.fields_of(kept, standing))
    if isinstance(redacted, Character):
        return SeenCharacter(redacted, standing, _SEEN_TOKEN)
    assert isinstance(redacted, Covenant)
    return redacted


def _reads_entry(
    entry: DiaryEntry, viewer: Viewer, run: frozenset[str], played: frozenset[str]
) -> bool:
    """Whether `viewer` may read `entry`: a storyguide, if they run every
    record it is about, or the player who asked for the change as a player,
    if they play every one. Being able to read a record isn't enough, since its entries
    are in its storyguide's words."""
    if entry.about is None:
        return False
    if viewer.role == "storyguide":
        return entry.about <= run
    asked = entry.as_player and entry.actor == viewer.id
    return asked and entry.about <= played


def runs_all(viewer: Viewer, saga: SagaReads, record_ids: Iterable[str]) -> bool:
    """Whether `viewer` is a storyguide who may be told, outside the Diary, what
    an entry of it about these records says."""
    if viewer.role != "storyguide":
        return False
    with saga.snapshot():
        stored = [saga.look_up(record_id) for record_id in record_ids]
    return all(each is not None and viewer.runs(each.record) for each in stored)


def readable[R: Record](saga: SagaReads, kind: type[R], viewer: Viewer) -> list[R]:
    """The saga's records of `kind` that `viewer` may know exist, by id. Each
    is whole: which of its fields they may read is for `seat_view`."""
    found = (stored.record for stored in saga.find(kind))
    return [record for record in found if can_read(viewer, record)]


def _pictures(record: Record, viewer: Viewer, table: Table) -> set[str]:
    """The Pictures `viewer`, who may read `record`, is shown in it."""
    standing = viewer.standing(record)
    shown = (
        getattr(record, name)
        for name, field in table[type(record)].fields.items()
        if field.picture and reaches(standing, field.read)
    )
    return {picture for picture in shown if picture is not None}


def shows_picture(saga: SagaReads, viewer: Viewer, name: str) -> bool:
    """Whether the seat view shows `viewer` the Picture called `name`."""
    return any(
        name in _pictures(record, viewer, FIELDS)
        for kind in KINDS
        if any(field.picture for field in FIELDS[kind.record].fields.values())
        for record in readable(saga, kind.record, viewer)
    )


def seat_view(saga: SagaReads, viewer: Viewer, table: Table = FIELDS) -> SeatView:
    """The saga as `viewer` may have it, as one commit left it."""
    with saga.snapshot():
        counter, info, diary = saga.change_counter, saga.info(), saga.diary()
        kept: list[tuple[str, Stored[Record]]] = [
            (kind.name, stored) for kind in KINDS for stored in saga.find(kind.record)
        ]
    mine = [(k, stored) for k, stored in kept if can_read(viewer, stored.record, table)]
    ids = frozenset(stored.record.id for _, stored in mine)
    run = frozenset(s.record.id for _, s in mine if viewer.runs(s.record))
    played = frozenset(s.record.id for _, s in mine if viewer.plays(s.record))
    project = _Projection(table, ids.__contains__, lambda _, read: read)
    records: list[SeenRecord] = []
    pictures: set[str] = set()
    for kind, stored in mine:
        record = stored.record
        fields = project.fields_of(record, viewer.standing(record))
        records.append(SeenRecord(kind, stored.version, fields))
        pictures |= _pictures(record, viewer, table)
    return SeatView(
        change_counter=counter,
        info=project.fields_of(info, "anyone"),
        records=tuple(records),
        pictures=frozenset(pictures),
        diary=tuple(
            SeenEntry(entry.date, entry.actor, entry.words)
            for entry in diary
            if _reads_entry(entry, viewer, run, played)
        ),
    )
