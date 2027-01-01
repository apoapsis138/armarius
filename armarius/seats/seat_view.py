"""The seat view: the saga as one viewer may have it, and the only thing a
Remote seat is sent of it.

Pattern: Read Model. It is projected afresh from the store through the table
in `fields.py`, so what a viewer may not read is absent from the data rather
than hidden when it is drawn, and nothing says that something was left out.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import MISSING, InitVar, dataclass, fields, replace
from typing import cast, final

from ..records import (
    MAX_CHOICE_LENGTH,
    UNNAMED,
    Character,
    Kept,
    Medic,
    Record,
    SagaDate,
    SeasonPlan,
    one_line,
)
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
    #: The Remote seat that asked for the change; empty for the host. None for
    #: a player reading of someone else's change: they aren't told who runs what.
    actor: str | None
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
        shown = {name: value for name, value in read.items() if value is not _HIDDEN}
        return {
            name: value
            for name, value in shown.items()
            if standing == "storyguide"
            or not (needed := shape.fields[name].told_with)
            or shown.get(needed)
        }

    def _field(self, field: Field, value: object, standing: Standing) -> object:
        if field.link:
            named = value.character_id if isinstance(value, Medic) else value
            if isinstance(named, str) and not self.knows(named):
                return None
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


def _record[K: Kept](kept: K, read: dict[str, object]) -> K:
    """`kept` holding `read`, and every other field at its default."""
    for each in fields(kept):
        if each.name not in read:
            if each.default is MISSING:
                raise TypeError(f"{each.name!r} needs a default, or a rule to read it")
            read[each.name] = each.default
    return replace(kept, **read)


class _SeenToken:
    """Private token ensuring a `Seen` is built only by `as_seen`."""


_SEEN_TOKEN = _SeenToken()


@final
@dataclass(frozen=True, slots=True)
class Seen[R: Record]:
    """A record projected through `as_seen` for one viewer: every field they
    may not read is at its default, and every hidden link is None.

    Pattern: Branded Value Object, minted by one factory (`as_seen`). Only
    `as_seen` holds the private token needed to construct one, so strict
    pyright refuses a raw record at any seam that asks for a `Seen` one, and
    `InitVar` prevents `dataclasses.replace` from forging one with a stored
    token.
    """

    record: R
    standing: Standing
    _token: InitVar[_SeenToken]

    def __post_init__(self, _token: _SeenToken) -> None:
        if _token is not _SEEN_TOKEN:
            raise TypeError("Seen can only be built by seats.as_seen.")

    def __init_subclass__(cls) -> None:
        raise TypeError("Seen has no subclass: only seats.as_seen builds one.")

    @property
    def character(self: Seen[Character]) -> Character:
        """`record`, for a `SeenCharacter` alone."""
        return self.record


type SeenCharacter = Seen[Character]


def as_seen[R: Record](
    kept: R, standing: Standing, knows: Callable[[str], bool]
) -> Seen[R]:
    """`kept` holding only what a viewer of that `standing` to it may read,
    by the seat view's rules: a field they may not read is at its default, and
    a link to a record they don't `knows` of is None. It comes wrapped in
    `Seen`, so callers cannot substitute an unredacted record."""
    projection = _Projection(FIELDS, knows, _record)
    redacted = _record(kept, projection.fields_of(kept, standing))
    return Seen(redacted, standing, _SEEN_TOKEN)


def with_parens_told[R: Record](kept: R, parens: Record | None, viewer: Viewer) -> R:
    """`kept` with its `parens`, if `viewer` can't read them, by name and House
    in place of the link, as one who isn't in the saga is kept. So whoever may
    read those of `kept` is told no more than who trained them. For `as_seen` or
    the seat view to project."""
    if (
        not isinstance(kept, Character)
        or not isinstance(parens, Character)
        or can_read(viewer, parens)
    ):
        return kept
    return replace(kept, **named_parens(parens))


def named_parens(parens: Character) -> dict[str, str | None]:
    """What an apprentice's record says of `parens` without a link to them,
    their name cut to the most a typed one may have."""
    return {
        "parens_id": None,
        "parens_name": one_line(parens.name)[:MAX_CHOICE_LENGTH].strip() or UNNAMED,
        "parens_house": parens.house,
    }


def as_read_by[R: Record](viewer: Viewer, kept: R) -> R | None:
    """`kept` holding only what `viewer` may read of it, every link in it read as
    None, or None if they may not know it exists. For asking whether they may be
    told something of it."""
    if not can_read(viewer, kept):
        return None
    return as_seen(kept, viewer.standing(kept), lambda _: False).record


def _reads_entry(
    entry: DiaryEntry, viewer: Viewer, run: frozenset[str], played: frozenset[str]
) -> bool:
    """Whether `viewer` may read `entry`: anyone, if it is marked for every
    seat; a storyguide, if they run every record it is about; or the player
    who asked for the change as a player, if they play every one. Being able to
    read a record isn't enough, since its entries are in its storyguide's words."""
    if entry.read_by_all:
        return True
    if entry.about is None:
        return False
    if viewer.role == "storyguide":
        return entry.about <= run
    return _asked_as_player(entry, viewer) and entry.about <= played


def _asked_as_player(entry: DiaryEntry, viewer: Viewer) -> bool:
    """Whether `viewer` asked for the change as a player. The id alone doesn't
    say: the table's is the host's, and a storyguide may since play."""
    return entry.as_player and viewer.is_player(entry.actor)


def _seen_entry(entry: DiaryEntry, viewer: Viewer) -> SeenEntry:
    told_who = viewer.role == "storyguide" or _asked_as_player(entry, viewer)
    return SeenEntry(entry.date, entry.actor if told_who else None, entry.words)


def subject_of(saga: SagaReads, record: Record) -> Record:
    """Whose reading settles who may read `record`: a Season plan's character, or
    the record itself."""
    if isinstance(record, SeasonPlan):
        return saga.get(Character, record.character_id).record
    return record


def runs_all(viewer: Viewer, saga: SagaReads, record_ids: Iterable[str]) -> bool:
    """Whether `viewer` is a storyguide who may be told, outside the Diary, what
    an entry of it about these records says."""
    if viewer.role != "storyguide":
        return False
    with saga.snapshot():
        stored = [saga.look_up(record_id) for record_id in record_ids]
        return all(
            each is not None and viewer.runs(subject_of(saga, each.record))
            for each in stored
        )


def readable[R: Record](saga: SagaReads, kind: type[R], viewer: Viewer) -> list[R]:
    """The saga's records of `kind` that `viewer` may know exist, by id. Each
    is whole: which of its fields they may read is for `seat_view`."""
    with saga.snapshot():
        found = [stored.record for stored in saga.find(kind)]
        return [each for each in found if can_read(viewer, subject_of(saga, each))]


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
    people = {s.record.id: s.record for _, s in kept if isinstance(s.record, Character)}

    def subject(record: Record) -> Record:
        """A Season plan is read by whoever reads its character (`subject_of`)."""
        if isinstance(record, SeasonPlan):
            return people[record.character_id]
        return record

    mine = [
        (k, s)
        for k, s in kept
        if type(s.record) in table and can_read(viewer, subject(s.record), table)
    ]
    ids = frozenset(stored.record.id for _, stored in mine)
    run = frozenset(s.record.id for _, s in mine if viewer.runs(s.record))
    played = frozenset(s.record.id for _, s in mine if viewer.plays(s.record))
    project = _Projection(table, ids.__contains__, lambda _, read: read)
    records: list[SeenRecord] = []
    pictures: set[str] = set()
    for kind, stored in mine:
        record = stored.record
        if isinstance(record, Character) and record.parens_id:
            record = with_parens_told(record, people[record.parens_id], viewer)
        fields = project.fields_of(record, viewer.standing(subject(record)))
        records.append(SeenRecord(kind, stored.version, fields))
        pictures |= _pictures(record, viewer, table)
    return SeatView(
        change_counter=counter,
        info=project.fields_of(
            info, "storyguide" if viewer.role == "storyguide" else "anyone"
        ),
        records=tuple(records),
        pictures=frozenset(pictures),
        diary=tuple(
            _seen_entry(entry, viewer)
            for entry in diary
            if _reads_entry(entry, viewer, run, played)
        ),
    )
