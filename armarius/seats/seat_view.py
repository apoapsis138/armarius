"""The seat view: the saga as one viewer may have it, and the only thing a
Remote seat is sent of it.

Pattern: Read Model. It is projected afresh from the store through the table
in `fields.py`, so what a viewer may not read is absent from the data rather
than hidden when it is drawn, and nothing says that something was left out.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import MISSING, InitVar, dataclass, field, fields, replace
from functools import cached_property
from typing import Literal, NamedTuple, cast, final

from ..diary_lines import Activity, Brief, DiarySource, TypedMarks, row_of
from ..records import (
    MAX_CHOICE_LENGTH,
    UNNAMED,
    Book,
    Character,
    Kept,
    Medic,
    Record,
    SagaDate,
    SeasonPlan,
    TeachingRequest,
    one_line,
)
from ..rules import has_days
from ..store import KINDS, DiaryEntry, MissingRecord, SagaReads, Stored
from .fields import FIELDS, Field, Table, can_read, reaches
from .viewer import TABLE, Standing, Viewer, typed_acts


@dataclass(frozen=True, slots=True)
class SeenRecord:
    kind: str
    version: int
    #: The fields the viewer may read, by name. Something kept within a
    #: record, such as a Secret, is a mapping of its own.
    fields: Mapping[str, object]


#: Whoever typed or Removed an entry, as its reader is told: never by name or id.
Somebody = Literal[
    "you", "the storyguide", "another storyguide", "a player", "another player"
]


@dataclass(frozen=True, slots=True, kw_only=True)
class SeenTyped:
    """What the viewer is told of an entry somebody typed."""

    id: str
    by: Somebody
    edited: bool = False
    #: None for one in use.
    removed_by: Somebody | None = None
    may_edit: bool = False
    may_remove: bool = False
    may_put_back: bool = False


@dataclass(frozen=True, slots=True)
class SeenEntry:
    """A Diary entry the viewer may read."""

    date: SagaDate
    #: The Remote seat that asked for the change; empty for the host. None for
    #: a player reading of someone else's change: they aren't told who runs what.
    actor: str | None
    words: str
    activity: Activity | None = None
    #: Whether it tells of an edit or a plan, rather than of something that
    #: happened.
    bookkeeping: bool = False
    #: Whether Undo Advance took back what it tells of.
    undone: bool = False
    #: The season in short, in words the viewer may read: its `did` is `unnamed`
    #: to who doesn't know everyone it names.
    brief: Brief | None = None
    longer_text: str = ""
    typed: SeenTyped | None = None

    @property
    def removed(self) -> bool:
        return self.typed is not None and self.typed.removed_by is not None


@dataclass(frozen=True, slots=True)
class SeatView:
    change_counter: int
    info: Mapping[str, object]
    records: tuple[SeenRecord, ...]
    #: The Pictures the records show: the only ones the viewer may ask for.
    pictures: frozenset[str]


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
            if isinstance(named, tuple):
                ids = cast(tuple[str, ...], named)
                return tuple(each for each in ids if self.knows(each))
        return self._value(value, standing)

    def _value(self, value: object, standing: Standing) -> object:
        if value is None or isinstance(value, bool | str | int | float):
            return value
        if isinstance(value, Kept):
            shape = self.table.get(type(value))
            if shape is None or not (
                reaches(standing, shape.told_to) or shape.shows(value)
            ):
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


class _Held(NamedTuple):
    known: bool
    #: Whether the viewer runs or plays it.
    theirs: bool


@dataclass(frozen=True)
class _DiaryReader:
    """What `viewer` may read of the Diary as `saga` stands."""

    saga: SagaReads
    viewer: Viewer
    #: The records asked about, by id, as `_of` finds them.
    _found: dict[str, _Held | None] = field(default_factory=dict[str, "_Held | None"])

    @cached_property
    def _reader(self) -> _Reader:
        return _Reader.of(self.saga, self.viewer)

    def _of(self, record_id: str) -> _Held | None:
        """What they are to it; None if it is gone."""
        if record_id not in self._found:
            stored = self.saga.look_up(record_id)
            self._found[record_id] = stored and _Held(
                known=self._reader.reads(stored.record),
                theirs=self.viewer.runs(stored.record)
                or self.viewer.plays(stored.record),
            )
        return self._found[record_id]

    def knows(self, record_id: str) -> bool:
        held = self._of(record_id)
        return held is not None and held.known

    def has(self, record_id: str) -> bool:
        """Whether they know of it, and run or play it."""
        held = self._of(record_id)
        return held is not None and held.known and held.theirs

    def reads(self, entry: DiaryEntry) -> bool:
        """Anyone does, if it is marked for every seat; a storyguide, if they run
        every record it is about and know of everyone it names, or knew of whoever
        has gone as they went; and a player, if its kind is for players, it is
        about a character they play, and they know of everyone else it is about or
        names. One from before entries had kinds is read by the player who asked
        for the change as a player, if they play all it is about."""
        if entry.read_by_all:
            return True
        if entry.about is None:
            return False
        if self.viewer.role == "storyguide":
            left = self._left(entry.named)
            return (
                all(map(self.has, entry.about))
                and all(map(self.knows, left))
                and (left == entry.named or self.viewer.is_among(entry.named_known_to))
            )
        if entry.kind is None and self._asked(entry):
            return all(map(self.has, entry.about))
        return (
            row_of(entry.kind).for_players
            and any(map(self.has, entry.about))
            and all(map(self.knows, entry.about | entry.named))
        )

    def _asked(self, entry: DiaryEntry) -> bool:
        """Whether the viewer asked for the change as a player. The id alone
        doesn't say: the table's is the host's, and a storyguide may since play."""
        return entry.as_player and self.viewer.is_player(entry.actor)

    def _left(self, named: frozenset[str]) -> frozenset[str]:
        """Those of `named` that the saga still has."""
        return frozenset(each for each in named if self._of(each))

    def knows_source(self, source: DiarySource) -> bool:
        left = self._left(source.record_ids)
        knew = (
            left == source.record_ids
            or self.viewer.is_among(source.known_to)
            or (self.viewer.role == "player" and source.player_knew)
        )
        return knew and all(map(self.can_name, left))

    def can_name(self, record_id: str) -> bool:
        return self.knows(record_id) or bool(
            known_by_name(self.viewer, self.saga, record_id)
        )

    def seen(self, entry: DiaryEntry) -> SeenEntry:
        told_who = self.viewer.role == "storyguide" or self._asked(entry)
        named = entry.source is None or self.knows_source(entry.source)
        return SeenEntry(
            entry.date,
            entry.actor if told_who else None,
            entry.words if named or entry.source is None else entry.source.unnamed,
            entry.activity,
            row_of(entry.kind).bookkeeping,
            entry.undone,
            brief=entry.brief
            if named or entry.brief is None
            else replace(entry.brief, did=entry.brief.unnamed, titles=()),
            longer_text=entry.longer_text,
            typed=entry.typed and self._typed(entry, entry.typed),
        )

    def _typed(self, entry: DiaryEntry, marks: TypedMarks) -> SeenTyped:
        gone, by_player = marks.removed, entry.as_player
        acts = typed_acts(self.viewer, entry.actor, gone, by_player=by_player)
        return SeenTyped(
            id=marks.id,
            by=self._somebody(entry.actor, as_player=by_player),
            edited=marks.edited,
            removed_by=gone and self._somebody(gone.by, as_player=gone.as_player),
            may_edit=acts.edit and not gone,
            may_remove=acts.remove and not gone,
            may_put_back=acts.put_back and gone is not None,
        )

    def _somebody(self, actor: str, *, as_player: bool) -> Somebody:
        if self.viewer.is_actor(actor, as_player=as_player):
            return "you"
        if self.viewer.role == "player":
            return "another player" if as_player else "the storyguide"
        return "a player" if as_player else "another storyguide"


@dataclass(frozen=True)
class _Reader:
    """What `viewer` may read, each record judged by whose it is."""

    viewer: Viewer
    #: The record with this id, which another one links to.
    find: Callable[[str], Record]
    characters: Callable[[], Iterable[Character]]
    table: Table

    @classmethod
    def of(cls, saga: SagaReads, viewer: Viewer) -> _Reader:
        return cls(
            viewer,
            lambda record_id: _linked(saga, record_id),
            lambda: [stored.record for stored in saga.find(Character)],
            FIELDS,
        )

    def subject(self, record: Record) -> Record:
        """Whose standing settles the viewer's to `record`: a Season plan's
        character, a book's holder, the student who asks to be taught, or the
        record itself."""
        if isinstance(record, SeasonPlan):
            return self.find(record.character_id)
        if isinstance(record, Book):
            return self.find(record.holder_id)
        if isinstance(record, TeachingRequest):
            return self.find(record.student_id)
        return record

    def reads(self, record: Record) -> bool:
        subject = self.subject(record)
        if type(record) not in self.table or not can_read(
            self.viewer, subject, self.table
        ):
            return False
        if isinstance(record, TeachingRequest):
            # Only those who ask, and those who are to answer.
            return self._has(subject) or (
                record.teacher_id is not None
                and self._has(self.find(record.teacher_id))
            )
        if not isinstance(record, Book) or self.viewer.runs(subject):
            return True
        if record.points is not None:
            # Unfinished, it is its writer's or copier's and its holder's storyguide's.
            return record.maker_id is not None and self.viewer.plays(
                self.find(record.maker_id)
            )
        return record.covenant_id is None or record.covenant_id in self._lives_at

    def _has(self, character: Record) -> bool:
        return self.viewer.standing(character) != "anyone"

    @cached_property
    def _lives_at(self) -> frozenset[str]:
        """The covenants of the characters the viewer plays or runs."""
        return frozenset(
            each.covenant_id
            for each in self.characters()
            if each.covenant_id and (self.viewer.plays(each) or self.viewer.runs(each))
        )


def _linked(saga: SagaReads, record_id: str) -> Record:
    stored = saga.look_up(record_id)
    if stored is None:
        raise MissingRecord(f"There is no record {record_id!r}.")
    return stored.record


def reads(viewer: Viewer, saga: SagaReads, record: Record) -> bool:
    """Whether `viewer` may know that `record`, as `saga` holds it, exists."""
    with saga.snapshot():
        return _Reader.of(saga, viewer).reads(record)


def known_by_name(viewer: Viewer, saga: SagaReads, character_id: str | None) -> str:
    """What a character `viewer` can't read is called now, if their player was
    told of them; empty for anyone else, one they can read included. It is all
    that they may have: no id, link, score or version goes with it, and every
    question of what they may read is answered as if it weren't so."""
    if character_id is None or not viewer.is_named_player:
        return ""
    with saga.snapshot():
        told = saga.disclosures(character_id)
        if not any(viewer.was_told(each) for each in told):
            return ""
        found = _linked(saga, character_id)
        if not isinstance(found, Character) or can_read(viewer, found):
            return ""
        return found.name or UNNAMED


def names_told(viewer: Viewer, saga: SagaReads) -> frozenset[tuple[str, str]]:
    """What pages show `viewer` of who knows whom by name, which their seat view
    says nothing of: for a player, the names of those who teach or tend somebody
    they read or are students of somebody they play, and for a storyguide, each
    Player told of a hidden character they run. For telling when it changes, never
    to send: it holds ids."""
    with saga.snapshot():
        told = saga.disclosures()
        if viewer.role == "storyguide":
            hidden = {
                each: who
                for each in {each.record_id for each in told}
                if not can_read(TABLE, who := _linked(saga, each))
            }
            return frozenset(
                (each.record_id, each.player_id)
                for each in told
                if each.record_id in hidden and viewer.runs(hidden[each.record_id])
            )
        mine = {each.record_id for each in told if viewer.was_told(each)}
        if not mine:
            return frozenset()
        people = readable(saga, Character, viewer)
        played = {each.id for each in people if each.play_state == "In Play"}
        plans = [
            each
            for each in readable(saga, SeasonPlan, viewer)
            if each.character_id in played
        ]
        linked = {each.teacher_id for each in plans}
        own = {each.id for each in people if viewer.plays(each)}
        given = [each for each in plans if each.character_id in own]
        for who_id in mine:
            learns = [each.record for each in saga.season_plans(character_id=who_id)]
            if any(each.is_joined_by(plan) for each in given for plan in learns):
                linked.add(who_id)
        for who in filter(has_days, people):
            linked |= {x.character_id for x in (who.chirurgeon, who.physician) if x}
        named = ((each, known_by_name(viewer, saga, each)) for each in mine & linked)
        return frozenset(each for each in named if each[1])


def seen_entries(
    saga: SagaReads, viewer: Viewer, entries: Iterable[DiaryEntry]
) -> Iterator[SeenEntry]:
    """Those of the saga's Diary `entries` that `viewer` may read, in the order
    given. Nothing says that one was left out. For use within a snapshot."""
    reader = _DiaryReader(saga, viewer)
    return (reader.seen(entry) for entry in entries if reader.reads(entry))


def seen_diary_of(
    saga: SagaReads, viewer: Viewer, character_id: str
) -> Iterator[SeenEntry]:
    """The entries about that character, who `viewer` runs or plays, that
    `viewer` may read, newest first. For use within a snapshot."""
    reader = _DiaryReader(saga, viewer)
    kept = saga.diary_of(character_id, viewer.player, reader.knows)
    return (reader.seen(entry) for entry in kept if reader.reads(entry))


def can_name(viewer: Viewer, saga: SagaReads, record_id: str | None) -> bool:
    """Whether `viewer` may be told what the book or teacher with this id is
    called now: they may read it, or were told its name. Not if it is gone."""
    with saga.snapshot():
        return record_id is not None and names_known(viewer, saga)(record_id)


def names_known(viewer: Viewer, saga: SagaReads) -> Callable[[str], bool]:
    """`can_name` for one record after another. For use within a snapshot."""
    return _DiaryReader(saga, viewer).can_name


def diary_grew(saga: SagaReads, viewer: Viewer, since: int) -> bool:
    """Whether a Diary entry `viewer` may read was written after the change
    counter `since`. StoreError if one is damaged."""
    with saga.snapshot():
        return any(seen_entries(saga, viewer, saga.diary_since(since, viewer.player)))


def runs_all(
    viewer: Viewer,
    saga: SagaReads,
    record_ids: Iterable[str],
    named: Iterable[str] = (),
) -> bool:
    """Whether `viewer` is a storyguide who may be told, outside the Diary, what
    an entry of it about these records says, which also names those in `named`."""
    if viewer.role != "storyguide":
        return False
    with saga.snapshot():
        reader = _Reader.of(saga, viewer)
        beside = [saga.look_up(record_id) for record_id in named]
        if any(each and not reader.reads(each.record) for each in beside):
            return False
        stored = [saga.look_up(record_id) for record_id in record_ids]
        return all(
            each is not None and viewer.runs(reader.subject(each.record))
            for each in stored
        )


def readable[R: Record](saga: SagaReads, kind: type[R], viewer: Viewer) -> list[R]:
    """The saga's records of `kind` that `viewer` may know exist, by id. Each
    is whole: which of its fields they may read is for `seat_view`."""
    with saga.snapshot():
        reader = _Reader.of(saga, viewer)
        return [
            stored.record for stored in saga.find(kind) if reader.reads(stored.record)
        ]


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
        counter, info = saga.change_counter, saga.info()
        kept: list[tuple[str, Stored[Record]]] = [
            (kind.name, stored) for kind in KINDS for stored in saga.find(kind.record)
        ]
    every = {stored.record.id: stored.record for _, stored in kept}
    people = [each for each in every.values() if isinstance(each, Character)]
    reader = _Reader(viewer, every.__getitem__, lambda: people, table)
    mine = [(k, s) for k, s in kept if reader.reads(s.record)]
    ids = frozenset(stored.record.id for _, stored in mine)
    project = _Projection(table, ids.__contains__, lambda _, read: read)
    records: list[SeenRecord] = []
    pictures: set[str] = set()
    for kind, stored in mine:
        record = stored.record
        if isinstance(record, Character) and record.parens_id:
            record = with_parens_told(record, every[record.parens_id], viewer)
        fields = project.fields_of(record, viewer.standing(reader.subject(record)))
        records.append(SeenRecord(kind, stored.version, fields))
        pictures |= _pictures(record, viewer, table)
    return SeatView(
        change_counter=counter,
        info=project.fields_of(
            info, "storyguide" if viewer.role == "storyguide" else "anyone"
        ),
        records=tuple(records),
        pictures=frozenset(pictures),
    )
