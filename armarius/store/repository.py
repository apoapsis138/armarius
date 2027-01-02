"""The saga store: the core asks it for records and never sees a table.

Pattern: Repository, with `SagaStore.write()` as the Unit of Work. Each
`write()` is one transaction: everything in it lands or nothing does. It
bumps the saga's change counter once, and each record it writes takes that
counter as its `version`, however many times it was put, so one record
never has the same version twice, even if it was removed and made again. Only
`forget_author`, `forget_book` and `forget_teacher` leave a version as it was. Whoever holds a
`SagaStore` is the single writer, one at a time; anyone else reads through
a `SagaReader`.
"""

from __future__ import annotations

import json
import secrets
import sqlite3
import uuid
from collections.abc import Callable, Collection, Generator, Iterable, Mapping, Sequence
from contextlib import contextmanager, suppress
from dataclasses import dataclass, replace
from functools import cache, partial
from pathlib import Path
from sqlite3 import Connection
from typing import Any, Final, Self, cast, get_args

from ..diary_lines import (
    MOST_REMOVED,
    Activity,
    Brief,
    DiaryKind,
    DiarySource,
    Removal,
    TypedMarks,
    TypedText,
    row_of,
)
from ..records import (
    SEASONS,
    TROUPE,
    Book,
    Disclosure,
    Place,
    Record,
    Role,
    SagaDate,
    SagaInfo,
    SagaSource,
    Season,
    SeasonPlan,
    SeasonYear,
    TeachingRequest,
)
from . import boundary, pictures, seats, sources, writer
from .errors import (
    DamagedSaga,
    InvalidRecord,
    LinkError,
    MissingRecord,
    StoreError,
    UnreadableSaga,
)
from .kinds import BY_NAME, SAGA, Kind, id_taken, kind_of
from .reader import open_reader, read_snapshot, readable, saga_version
from .schema import MIGRATIONS


@dataclass(frozen=True, slots=True)
class Stored[R: Record]:
    """A record as the saga holds it, with the version it was read at."""

    record: R
    version: int


@dataclass(frozen=True, slots=True)
class Overflow:
    """A value a v5 save held that no record has a place for yet: where it
    sat, and the book whose rules would place it."""

    #: The record it belongs to; None for the saga itself.
    record_id: str | None
    book: str
    path: str
    value: object


@dataclass(frozen=True, slots=True)
class DiaryEntry:
    """What one change did, in plain words, and when in the saga."""

    #: The change counter the change was written at, or a typed entry last changed.
    change_counter: int
    date: SagaDate
    #: The Remote seat that asked for the change; empty for the host.
    actor: str
    words: str
    #: The ids of the records it is about, some perhaps since removed; None
    #: for an entry from before this was kept, or about a removed record
    #: whose id another has taken.
    about: frozenset[str] | None = None
    #: Whether the actor asked in the player role, not the storyguide's.
    as_player: bool = False
    #: Whether every seat may read it, whatever it is about.
    read_by_all: bool = False
    #: One of `DIARY_KINDS`, or a name this Armarius doesn't know; None for an
    #: entry from before they had one.
    kind: str | None = None
    #: The ids of those its words name beyond those it is about, with "" for one
    #: whose id another has taken.
    named: frozenset[str] = frozenset()
    #: Once one of those is gone, the storyguides who knew it as it went; None if
    #: any would.
    named_known_to: frozenset[str] | None = None
    source: DiarySource | None = None
    activity: Activity | None = None
    brief: Brief | None = None
    #: Whether Undo Advance took back the change it tells of.
    undone: bool = False
    longer_text: str = ""
    #: None unless somebody typed it.
    typed: TypedMarks | None = None


@dataclass(frozen=True, slots=True)
class SagaPlayer:
    """A Player's non-credential roster entry: id, display name and role."""

    id: str
    name: str
    role: Role


def _ids(about: Iterable[str] | None) -> str | None:
    return None if about is None else json.dumps(sorted(about), ensure_ascii=False)


def _parse_ids(raw: str | None, path: Path) -> frozenset[str] | None:
    if raw is None:
        return None
    parsed = boundary.kept_json(raw, "A Diary entry")
    if not isinstance(parsed, list) or not all(
        isinstance(item, str) for item in cast(list[object], parsed)
    ):
        raise UnreadableSaga(f"Diary entry in {path.name} is damaged.")
    return frozenset(cast(list[str], parsed))


def _parse_activity(raw: str | None, path: Path) -> Activity | None:
    if raw is not None and raw not in get_args(Activity):
        raise UnreadableSaga(f"Diary entry in {path.name} is damaged.")
    return cast("Activity | None", raw)


def _parse_source(
    columns: tuple[str | None, str | None, int, str | None], path: Path
) -> DiarySource | None:
    """What `_SOURCE_COLUMNS` hold. One without its other words is damage, as the
    line would name it to everyone."""
    record_ids, unnamed, player_knew, known_to = columns
    if unnamed is None:
        if record_ids is not None or player_knew or known_to is not None:
            raise UnreadableSaga(f"Diary entry in {path.name} is damaged.")
        return None
    ids = _parse_ids(record_ids, path)
    if not ids:
        raise UnreadableSaga(f"Diary entry in {path.name} is damaged.")
    return DiarySource(
        record_ids=ids,
        unnamed=unnamed,
        player_knew=bool(player_knew),
        known_to=_parse_ids(known_to, path),
    )


def _parse_brief(raw: str | None, path: Path) -> Brief | None:
    if raw is None:
        return None
    parsed = boundary.kept_json(raw, "A Diary entry")
    try:
        if not isinstance(parsed, list):
            raise ValueError("It is no list.")
        kept = cast(list[object], parsed)
        if not all(isinstance(each, str) for each in kept):
            raise ValueError("It lists what isn't words.")
        did, unnamed, gained, *titles = cast(list[str], kept)
        return Brief(did=did, unnamed=unnamed, gained=gained, titles=tuple(titles))
    except ValueError as error:
        raise UnreadableSaga(f"Diary entry in {path.name} is damaged.") from error


def _brief_column(brief: Brief | None) -> str | None:
    return brief and json.dumps(
        [brief.did, brief.unnamed, brief.gained, *brief.titles], ensure_ascii=False
    )


def _new_typed_columns(kind: str | None) -> tuple[str | None, int]:
    """Only an entry somebody typed is known by an id, and has versions."""
    return (secrets.token_hex(16), 1) if kind == "typed" else (None, 0)


def _source_columns(source: DiarySource | None) -> tuple[object, ...]:
    """Of `_SOURCE_COLUMNS`, in their order."""
    if source is None:
        return None, None, False, None
    if not source.unnamed.strip():
        raise InvalidRecord("A Diary entry needs words.")
    return (
        _ids(source.record_ids),
        source.unnamed,
        source.player_knew,
        _ids(source.known_to),
    )


def _parse_typed(
    columns: tuple[str | None, int, int, int | None, str | None, int],
    kind: str | None,
    path: Path,
) -> TypedMarks | None:
    """What `_TYPED_COLUMNS` hold. Only an entry of that kind has any."""
    typed_id, version, edited, removed_at, removed_by, as_player = columns
    if kind != "typed" and columns == (None, 0, 0, None, None, 0):
        return None
    try:
        removed = None
        if removed_at is not None and removed_by is not None:
            removed = Removal(by=removed_by, as_player=bool(as_player), at=removed_at)
        elif (removed_at, removed_by, as_player) != (None, None, 0):
            raise ValueError("It is half Removed.")
        if kind != "typed" or not typed_id or version < 1:
            raise ValueError("It isn't marked as typed entries are.")
    except ValueError as error:
        raise UnreadableSaga(f"Diary entry in {path.name} is damaged.") from error
    return TypedMarks(
        id=typed_id, version=version, edited=bool(edited), removed=removed
    )


_TYPED_COLUMNS: Final = (
    "typed_id, version, edited, removed_at, removed_by, removed_as_player"
)
_SOURCE_COLUMNS: Final = "source_ids, unnamed_words, player_knew, source_known_to"
#: The lists of names a player may have to know to read of that record, each
#: found by one look at the index however many entries share it.
_NAMED_BESIDE: Final = """
    WITH RECURSIVE beside (reader) AS (
        SELECT min(reader) FROM diary_about INDEXED BY diary_about_reader
        WHERE record_id = ?1 AND reader >= '[' AND reader < '\\'
        UNION ALL
        SELECT (
            SELECT min(reader) FROM diary_about INDEXED BY diary_about_reader
            WHERE record_id = ?1 AND reader > beside.reader AND reader < '\\'
        ) FROM beside WHERE beside.reader IS NOT NULL
    ) SELECT reader FROM beside WHERE reader IS NOT NULL
"""


_SET_SAGA = (
    "UPDATE saga SET year = :year, month = :month, day = :day, night = :night, "
    "body = :body"
)


def _saga_columns(info: SagaInfo) -> boundary.Columns:
    """What the saga's own row holds of `info`. InvalidRecord if it isn't valid."""
    columns, body = boundary.encode(SAGA, info)
    return {**columns["date"], "body": body}


def _select(kind: Kind[Record]) -> str:
    columns = ", ".join(f"k.{name}" for name in ("id", *kind.columns))
    return (
        f"SELECT r.version, {columns}, k.body FROM record AS r "
        f"JOIN {kind.name} AS k ON k.id = r.id"
    )


def _overflow_text(book: str, path: str, value: object) -> str:
    try:
        text = json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)
    except TypeError, ValueError:
        text = None
    if text is None or not book or not path:
        raise InvalidRecord(f"{book!r} {path!r}: not something a saga can keep.")
    return text


class SagaReads:
    """What every connection to a saga can read."""

    def __init__(self, connection: Connection, path: Path) -> None:
        self._connection = connection
        self.path = path
        #: Each record already read, with the row it was read from, while
        #: `rereading` lasts.
        self._read: dict[str, tuple[tuple[object, ...], Record]] | None = None

    def close(self) -> None:
        self._connection.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _rows(self, sql: str, values: Sequence[object] = ()) -> list[Any]:
        """What `sql` finds: every read goes through here, so SQLite's own
        errors never get out. UnreadableSaga if it can't be read."""
        with readable(self.path):
            return self._connection.execute(sql, values).fetchall()

    def _saga_row(self, columns: str) -> tuple[Any, ...]:
        for row in self._rows(f"SELECT {columns} FROM saga"):
            return row
        raise UnreadableSaga(
            f"{self.path.name} can't be read: its name and date are missing."
        )

    @property
    def change_counter(self) -> int:
        return self._saga_row("change_counter")[0]

    @property
    def undoable_at(self) -> int | None:
        """The change counter of the one move of the date that can be undone, 0
        once it is undone. None until a move is kept, and then the snapshot
        beside the saga is judged by its date and Diary entry alone."""
        return self._saga_row("undoable_at")[0]

    @property
    def saga_id(self) -> str:
        """The saga's own persistent identity, binding its season snapshots to it."""
        return self._saga_row("saga_id")[0]

    def info(self) -> SagaInfo:
        *parts, body = self._saga_row("year, month, day, night, body")
        date = boundary.date_columns(boundary.date_of(*parts))
        return boundary.decode(SAGA, {"date": date}, body)

    def _stored[R: Record](
        self, record_type: type[R], row: tuple[Any, ...]
    ) -> Stored[R]:
        kind = kind_of(record_type)
        version, *values, body = row
        if self._read is not None and values[0] in self._read:
            held, record = self._read[values[0]]
            if held == row and isinstance(record, record_type):
                return Stored(record, version)
        record = boundary.decode(kind, dict(zip(("id", *kind.columns), values)), body)
        assert isinstance(record, record_type)
        if self._read is not None:
            self._read[values[0]] = row, record
        return Stored(record, version)

    def get[R: Record](self, record_type: type[R], record_id: str) -> Stored[R]:
        """The record of that kind with that id. MissingRecord if none."""
        kind = kind_of(record_type)
        for row in self._rows(f"{_select(kind)} WHERE r.id = ?", (record_id,)):
            return self._stored(record_type, row)
        raise MissingRecord(f"There is no {kind.name} {record_id!r} in the saga.")

    def look_up(self, record_id: str) -> Stored[Record] | None:
        """The record with that id, of whatever kind; None if there is none."""
        with self.snapshot():
            for (kind,) in self._rows(
                "SELECT kind FROM record WHERE id = ?", (record_id,)
            ):
                spec = BY_NAME.get(kind)
                if spec is None:
                    raise UnreadableSaga(
                        f"{self.path.name} can't be read: unknown record kind {kind!r}."
                    )
                return self.get(spec.record, record_id)
        return None

    def find[R: Record](self, record_type: type[R]) -> list[Stored[R]]:
        """Every record of that kind, by id."""
        rows = self._rows(f"{_select(kind_of(record_type))} ORDER BY r.id")
        return [self._stored(record_type, row) for row in rows]

    def played_seasons(self, character_ids: Collection[str]) -> list[SeasonYear]:
        """Each season that ended with a plan of one of those characters worked
        out."""
        rows = self._rows(
            "SELECT DISTINCT year, season FROM season_plan "
            "WHERE json_extract(body, '$.applied') "
            "AND character_id IN (SELECT value FROM json_each(?))",
            (json.dumps(sorted(character_ids)),),
        )
        return [SeasonYear(season, year) for year, season in rows]

    def season_plans(
        self,
        *,
        character_id: str | None = None,
        teacher_id: str | None = None,
        place_id: str | None = None,
        book_id: str | None = None,
        in_season: tuple[int, Season] | None = None,
    ) -> list[Stored[SeasonPlan]]:
        """The Season plans that fit all that is asked, first season first."""
        year, season = in_season or (None, None)
        asked = {
            "character_id": character_id,
            "teacher_id": teacher_id,
            "place_id": place_id,
            "book_id": book_id,
            "year": year,
            "season": season,
        }
        return sorted(
            self._that_fit(SeasonPlan, asked),
            key=lambda each: (each.record.year, SEASONS.index(each.record.season)),
        )

    def books(
        self,
        *,
        character_id: str | None = None,
        covenant_id: str | None = None,
        author_id: str | None = None,
    ) -> list[Stored[Book]]:
        """The books held by, or written by, all that is asked, by id."""
        asked = {
            "character_id": character_id,
            "covenant_id": covenant_id,
            "author_id": author_id,
        }
        return self._that_fit(Book, asked)

    def teaching_requests(
        self, *, student_id: str | None = None, teacher_id: str | None = None
    ) -> list[Stored[TeachingRequest]]:
        """The requests to be taught that fit all that is asked, first season
        first."""
        asked = {"student_id": student_id, "teacher_id": teacher_id}
        return sorted(
            self._that_fit(TeachingRequest, asked),
            key=lambda each: (each.record.year, SEASONS.index(each.record.season)),
        )

    def _that_fit[R: Record](
        self, record_type: type[R], asked: Mapping[str, object]
    ) -> list[Stored[R]]:
        """The records whose columns hold all that is `asked`, by id. None asks
        nothing of a column."""
        wanted = {name: value for name, value in asked.items() if value is not None}
        where = " AND ".join(f"k.{name} = ?" for name in wanted) or "1"
        rows = self._rows(
            f"{_select(kind_of(record_type))} WHERE {where} ORDER BY r.id",
            tuple(wanted.values()),
        )
        return [self._stored(record_type, row) for row in rows]

    def overflow(self, record_id: str | None) -> list[Overflow]:
        """What is kept unplaced for one record (None: for the saga itself)."""
        rows = self._rows(
            "SELECT book, path, value FROM overflow WHERE record_id IS ? "
            "ORDER BY book, path",
            (record_id,),
        )
        return [
            Overflow(record_id, book, path, boundary.kept_json(value, repr(path)))
            for book, path, value in rows
        ]

    def kept_overflow(self) -> list[Overflow]:
        """Everything kept unplaced, for every record and the saga."""
        rows = self._rows(
            "SELECT record_id, book, path, value FROM overflow "
            "ORDER BY ifnull(record_id, ''), book, path"
        )
        return [
            Overflow(record_id, book, path, boundary.kept_json(value, repr(path)))
            for record_id, book, path, value in rows
        ]

    def diary(self) -> list[DiaryEntry]:
        """Every Diary entry, oldest first."""
        return self._entries("FROM diary ORDER BY id")

    def diary_of(
        self,
        record_id: str,
        player: str | None = None,
        knows: Callable[[str], bool] = lambda _: False,
    ) -> list[DiaryEntry]:
        """The Diary entries about that record, newest first by Saga date, and
        the last written first of one day's: all of them, or only those that
        `player`, who `knows` some of the records, may read if they play it. No
        other is then touched, so neither damage in one nor how many there are
        shows."""
        index, readers, values = "", "", (record_id,)
        with self.snapshot():
            if player is not None:
                may = ["", player]
                for (beside,) in self._rows(_NAMED_BESIDE, (record_id,)):
                    named = _parse_ids(beside, self.path)
                    if named is not None and all(map(knows, named)):
                        may.append(beside)
                index = "INDEXED BY diary_about_reader"
                readers = "AND reader IN (SELECT value FROM json_each(?))"
                values = (record_id, json.dumps(may, ensure_ascii=False))
            return self._entries(
                f"FROM diary_about {index} JOIN diary ON id = entry_id "
                f"WHERE record_id = ? {readers} "
                "ORDER BY year DESC, month DESC, day DESC, night DESC, id DESC",
                *values,
            )

    def diary_since(
        self, change_counter: int, player: str | None = None
    ) -> list[DiaryEntry]:
        """The Diary entries written after `change_counter`, oldest first: all of
        them, or only those that some player may read and `player` may be."""
        return self._entries(
            "FROM diary WHERE change_counter > ?1 AND (?2 IS NULL OR read_by_all "
            "OR for_players OR "
            "(kind IS NULL AND as_player AND actor = nullif(?2, ''))) ORDER BY id",
            change_counter,
            player,
        )

    def typed_entry(self, character_id: str, typed_id: str) -> DiaryEntry | None:
        """That entry, if somebody typed it in that character's Diary. Once another
        character has their id, it is in nobody's."""
        found = self._entries(
            "FROM diary WHERE typed_id = ? AND about = ?",
            typed_id,
            _ids({character_id}),
        )
        return found[0] if found else None

    def typed_in_use(self, character_id: str) -> int:
        """How many entries typed in that character's Diary aren't Removed."""
        ((count,),) = self._rows(
            "SELECT count(*) FROM diary WHERE typed_id IS NOT NULL AND about = ? "
            "AND removed_at IS NULL",
            (_ids({character_id}),),
        )
        return count

    def diary_naming(self, record_ids: Collection[str]) -> dict[int, DiaryEntry]:
        """The Diary entries that name one of those records beside whom they are
        about, or have one for a source, by their own ids."""
        one_of = "value IN (SELECT value FROM json_each(?1))"
        return self._entries_by_id(
            "FROM diary WHERE (named <> '[]' AND EXISTS "
            f"(SELECT 1 FROM json_each(named) WHERE {one_of})) "
            "OR (source_ids IS NOT NULL AND EXISTS "
            f"(SELECT 1 FROM json_each(source_ids) WHERE {one_of}))",
            _ids(record_ids),
        )

    def _entries(self, found: str, *values: object) -> list[DiaryEntry]:
        return [*self._entries_by_id(found, *values).values()]

    def _entries_by_id(self, found: str, *values: object) -> dict[int, DiaryEntry]:
        rows = self._rows(
            "SELECT year, month, day, night, change_counter, actor, words, about, "
            "as_player, read_by_all, kind, named, activity, undone, named_known_to, "
            f"id, longer_text, brief, {_SOURCE_COLUMNS}, {_TYPED_COLUMNS} {found}",
            values,
        )
        # Most share a date and what they are about with others.
        date_of = cache(boundary.date_of)
        ids_of = cache(partial(_parse_ids, path=self.path))
        return {
            row[15]: DiaryEntry(
                change_counter=row[4],
                date=date_of(*row[:4]),
                actor=row[5],
                words=row[6],
                about=ids_of(row[7]),
                as_player=bool(row[8]),
                read_by_all=bool(row[9]),
                kind=row[10],
                named=ids_of(row[11]) or frozenset(),
                activity=_parse_activity(row[12], self.path),
                undone=bool(row[13]),
                named_known_to=ids_of(row[14]),
                longer_text=row[16],
                brief=_parse_brief(row[17], self.path),
                source=_parse_source(row[18:22], self.path),
                typed=_parse_typed(row[22:], row[10], self.path),
            )
            for row in rows
        }

    def kept_pictures(self) -> list[tuple[str, str]]:
        """Every picture the saga lists, as (name, kind), by name then kind.
        The same bytes kept as two kinds are listed once for each."""
        return self._rows("SELECT name, kind FROM picture ORDER BY name, kind")

    def picture(
        self, name: str, kind: pictures.PictureKindName | None = None
    ) -> bytes | None:
        """A kept picture's bytes, as `kind` or as any kind the saga keeps it
        as; None for a name the saga doesn't keep or whose files have gone."""
        rows = self._rows(
            "SELECT kind FROM picture WHERE name = ? AND kind = ifnull(?, kind) "
            "ORDER BY kind",
            (name, kind),
        )
        for (listed,) in rows:
            data = pictures.read(self.path, listed, name)
            if data is not None:
                return data
        return None

    def missing_pictures(self) -> list[tuple[str, str]]:
        """The kept pictures, as (name, kind), whose files are no longer
        beside the saga."""
        return [
            (name, kind)
            for name, kind in self.kept_pictures()
            if not pictures.file_of(self.path, kind, name).is_file()
        ]

    def versions(self, record_ids: Iterable[str]) -> dict[str, int]:
        """The current version of each of these records still in the saga."""
        # One value, as SQLite takes only so many and a saga may hold more records.
        found = "SELECT id, version FROM record WHERE id IN (SELECT value FROM json_each(?))"
        return dict(self._rows(found, (_ids(record_ids),)))

    def changes_since(self, change_counter: int) -> tuple[tuple[str, ...], bool]:
        """Sorted ids of records created, changed or removed after `change_counter`,
        and whether saga-level state (info, overflow or pictures) also changed."""
        with self.snapshot():
            stamped = self._rows(
                "SELECT id FROM record WHERE changed_at > ?", (change_counter,)
            )
            entries = self._rows(
                "SELECT records, saga_changed FROM diary WHERE change_counter > ?",
                (change_counter,),
            )
        changed: set[str] = {row[0] for row in stamped}
        saga_changed = False
        for raw, flag in entries:
            if flag:
                saga_changed = True
            parsed = boundary.kept_json(raw, "A Diary entry")
            if isinstance(parsed, list):
                for item in cast(list[object], parsed):
                    if isinstance(item, str):
                        changed.add(item)
        return tuple(sorted(changed)), saga_changed

    def has_diary_at(self, change_counter: int, date: SagaDate) -> bool:
        rows = self._rows(
            "SELECT 1 FROM diary WHERE change_counter = ? "
            "AND (year, month, day, night) = (?, ?, ?, ?) LIMIT 1",
            (change_counter, *boundary.date_columns(date).values()),
        )
        return bool(rows)

    def saga_sources(self) -> tuple[SagaSource, ...]:
        """The saga's own sources, in the order they were added."""
        with self.snapshot():
            return sources.load(self._rows)

    def players(self) -> tuple[SagaPlayer, ...]:
        """Every Player in the saga (id, name and role only, never credentials),
        ordered by id."""
        rows = self._rows("SELECT id, name, role FROM player ORDER BY id")
        try:
            return tuple(
                SagaPlayer(id=row[0], name=row[1], role=boundary.check_role(row[2]))
                for row in rows
            )
        except InvalidRecord as error:
            raise DamagedSaga(f"A Player in the saga is damaged: {error}") from None

    def disclosures(self, record_id: str | None = None) -> tuple[Disclosure, ...]:
        """Who was told of a record still in the saga, or of every one."""
        rows = self._rows(
            "SELECT d.record_id, d.player_id, d.degree FROM disclosure AS d "
            "JOIN record AS r ON r.id = d.record_id "
            "WHERE ?1 IS NULL OR d.record_id = ?1 ORDER BY d.record_id, d.player_id",
            (record_id,),
        )
        try:
            return tuple(
                Disclosure(record_id=of, player_id=to, degree=degree)
                for of, to, degree in rows
            )
        except ValueError as error:
            raise DamagedSaga(f"Who was told of a record is damaged: {error}") from None

    def retired_players(self) -> frozenset[str]:
        """Every removed Player id that may never be reused."""
        rows = self._rows("SELECT id FROM retired_player")
        return frozenset(cast(str, row[0]) for row in rows)

    def other_storyguide_changed_since(self, change_counter: int, seat_id: str) -> bool:
        """Whether another storyguide (the host or another storyguide seat)
        made a change (Diary-recorded or creation-ledger) after `change_counter`.
        An entry that changed nothing only tells more of one that did."""
        rows = self._rows(
            "SELECT 1 FROM diary WHERE change_counter > ? "
            "AND as_player = 0 AND actor <> ? "
            "AND (records <> '[]' OR saga_changed = 1) "
            "UNION ALL "
            "SELECT 1 FROM storyguide_change WHERE change_counter > ? "
            "AND actor <> ? LIMIT 1",
            (change_counter, seat_id, change_counter, seat_id),
        )
        return bool(rows)

    @contextmanager
    def rereading(self) -> Generator[None]:
        """For work that reads the same records many times: inside, a record is
        built once and given again for as long as its row is the same."""
        before = self._read
        self._read = {} if before is None else before
        try:
            yield
        finally:
            self._read = before

    @contextmanager
    def snapshot(self) -> Generator[None]:
        """Every read inside sees the saga as one commit left it, whatever
        the writer commits meanwhile."""
        with read_snapshot(self._connection, self.path):
            yield


class SagaReader(SagaReads):
    """A read-only view of a saga, safe beside the single writer."""

    @classmethod
    def open(cls, path: Path) -> SagaReader:
        """A reader of the saga at `path`. NotASaga or NewerSaga as for
        `SagaStore.open`; StoreError if the saga is older than this
        Armarius, since only its writer may bring it up to date."""
        return cls(open_reader(path, len(MIGRATIONS)), path)


#: The kinds that are read as another record is, and the SQL for its id.
_WHOSE: Final[Mapping[type[Record], str]] = {
    SeasonPlan: "character_id",
    Book: "ifnull(character_id, covenant_id)",
    TeachingRequest: "student_id",
}


class Transaction:
    """One `SagaStore.write()`: the changes it makes land together. It
    takes no changes once its write has ended."""

    def __init__(self, connection: Connection, path: Path) -> None:
        self._connection = connection
        self._path = path
        self._stamp: int | None = None
        self._ended = False
        #: The ids of the records this write put or removed since its last
        #: Diary entry.
        self.fresh: set[str] = set()
        self._told: set[str] = set()
        #: The ids of those `delete` removed, put back since or not.
        self.removed: set[str] = set()
        #: The id assigned by `create`, if this write created one.
        self.created_id: str | None = None
        #: Whose each plan or book that was changed is, and was, by its id: who a
        #: Diary entry for it is about.
        self.stands_for: dict[str, set[str]] = {}
        #: Whether this write changed the saga's own info.
        self.saga_changed = False
        self._non_record_changed = False
        #: The ids of the sources this write put or removed.
        self.sources: set[str] = set()
        #: The kind and name of each picture this write made the file of.
        self._made_pictures: set[tuple[str, str]] = set()

    def end(self) -> None:
        self._ended = True

    @property
    def records(self) -> set[str]:
        """The ids of the records this write put or removed."""
        return self._told | self.fresh

    @property
    def change_counter(self) -> int | None:
        """The change counter this write is stamped with; None while it
        has changed nothing."""
        return self._stamp

    def _check_open(self) -> None:
        if self._ended:
            raise StoreError("That write has ended; start another to change the saga.")

    def _change(self) -> int:
        """The change counter this write stamps its changes with, moved on
        the first time something changes."""
        self._check_open()
        if self._stamp is None:
            (self._stamp,) = self._connection.execute(
                "UPDATE saga SET change_counter = change_counter + 1 "
                "RETURNING change_counter"
            ).fetchone()
        assert self._stamp is not None
        return self._stamp

    def set_info(self, info: SagaInfo) -> None:
        row = _saga_columns(info)
        self._change()
        self._connection.execute(_SET_SAGA, row)
        self.saga_changed = True

    def write_diary(
        self,
        actor: str,
        words: str,
        about: Iterable[str] | None = None,
        *,
        as_player: bool = False,
        read_by_all: bool = False,
        kind: DiaryKind = "unlisted",
        named: Iterable[str] = (),
        source: DiarySource | None = None,
        activity: Activity | None = None,
        brief: Brief | None = None,
        longer_text: str = "",
    ) -> None:
        """A Diary entry for what this write has changed since its last one,
        dated by the saga as it stands, about the records whose ids are in
        `about`, keeping apart what this write itself changed, for Undo Advance
        (the lists are set out in `schema.py`). A player may read it only if its
        `kind` allows. InvalidRecord if it has no words; StoreError if the write
        has changed nothing to write an entry for."""
        if not words.strip():
            raise InvalidRecord("A Diary entry needs words.")
        if self._stamp is None:
            raise StoreError("Nothing has changed to write a Diary entry for.")
        self._check_open()
        touched = json.dumps(sorted(self.fresh), ensure_ascii=False)
        saga_flag = int(self.saga_changed or self._non_record_changed)
        self._connection.execute(
            "INSERT INTO diary "
            "(change_counter, year, month, day, night, "
            "actor, words, about, as_player, read_by_all, records, saga_changed, "
            f"kind, for_players, named, activity, brief, {_SOURCE_COLUMNS}, "
            "longer_text, typed_id, version) "
            "SELECT change_counter, year, month, day, night, "
            f"{', '.join('?' * 19)} FROM saga",
            (
                actor,
                words,
                _ids(about),
                as_player,
                read_by_all,
                touched,
                saga_flag,
                kind,
                row_of(kind).for_players,
                _ids(named),
                activity,
                _brief_column(brief),
                *_source_columns(source),
                longer_text,
                *_new_typed_columns(kind),
            ),
        )
        self._told |= self.fresh
        self.fresh = set()

    def type_entry(
        self, actor: str, character_id: str, typed: TypedText, *, as_player: bool
    ) -> None:
        """Keep an entry that `actor` typed in that character's Diary. Undo Advance
        has nothing to take back of it."""
        date = boundary.date_columns(typed.date).values()
        with self._all_or_nothing():
            self._connection.execute(
                "INSERT INTO diary (change_counter, year, month, day, night, actor, "
                "as_player, about, kind, for_players, words, activity, longer_text, "
                f"typed_id, version) VALUES ({', '.join('?' * 15)})",
                (
                    *(self._change(), *date, actor, as_player, _ids({character_id})),
                    *("typed", row_of("typed").for_players),
                    *(typed.words, typed.activity, typed.longer_text),
                    *_new_typed_columns("typed"),
                ),
            )

    def edit_entry(self, character_id: str, typed_id: str, typed: TypedText) -> None:
        self._set_typed(
            character_id,
            typed_id,
            "(year, month, day, night, words, activity, longer_text, edited) = "
            "(?, ?, ?, ?, ?, ?, ?, 1)",
            *boundary.date_columns(typed.date).values(),
            typed.words,
            typed.activity,
            typed.longer_text,
        )

    def remove_entry(
        self, character_id: str, typed_id: str, by: str, *, as_player: bool
    ) -> None:
        """Mark that typed entry Removed, and erase the longest Removed of the
        character's past the most that are kept."""
        about = _ids({character_id})
        with self._all_or_nothing():
            self._set_typed(
                character_id,
                typed_id,
                "(removed_at, removed_by, removed_as_player) = ((SELECT "
                "ifnull(max(removed_at), 0) + 1 FROM diary "
                "WHERE typed_id IS NOT NULL AND about = ?), ?, ?)",
                about,
                by,
                as_player,
            )
            self._connection.execute(
                "DELETE FROM diary WHERE typed_id IN (SELECT typed_id FROM diary "
                "WHERE typed_id IS NOT NULL AND about = ? AND removed_at IS NOT NULL "
                "ORDER BY removed_at DESC LIMIT -1 OFFSET ?)",
                (about, MOST_REMOVED),
            )

    def put_back_entry(self, character_id: str, typed_id: str) -> None:
        self._set_typed(
            character_id,
            typed_id,
            "(removed_at, removed_by, removed_as_player) = (NULL, NULL, 0)",
        )

    def _set_typed(
        self, character_id: str, typed_id: str, columns: str, *values: object
    ) -> None:
        with self._all_or_nothing():
            stamp = self._change()
            done = self._connection.execute(
                f"UPDATE diary SET {columns}, version = version + 1, "
                "change_counter = ? WHERE typed_id = ? AND about = ?",
                (*values, stamp, typed_id, _ids({character_id})),
            )
            if done.rowcount != 1:
                raise MissingRecord(f"There is no typed entry {typed_id!r}.")

    def mark_undoable(self, undoable: bool) -> None:
        """Say whether this write is the move of the date that can be undone,
        or leaves none that can. A snapshot file that couldn't be replaced or
        removed isn't taken for the last move's."""
        stamp = self._change()
        self._connection.execute(
            "UPDATE saga SET undoable_at = ?", (stamp if undoable else 0,)
        )

    def record_storyguide_change(self, actor: str) -> None:
        """Record the storyguide `actor` (empty for the host) of a change
        that writes no Diary entry, so Undo Advance's `LEFT_TO_HOST` check
        holds across restarts."""
        if self._stamp is None:
            raise StoreError("Nothing has changed to record.")
        self._check_open()
        self._connection.execute(
            "INSERT INTO storyguide_change (change_counter, actor) "
            "SELECT change_counter, ? FROM saga",
            (actor,),
        )

    def mark_undone(self, since: int) -> None:
        """Mark every Diary entry written at the change counter `since` or after,
        and before this write, as undone, but for those somebody typed."""
        stamp = self._change()
        self._connection.execute(
            "UPDATE diary SET undone = 1 WHERE change_counter >= ? "
            "AND change_counter < ? AND kind IS NOT 'typed'",
            (since, stamp),
        )

    def keep_who_knew(self, entries: Mapping[int, DiaryEntry]) -> None:
        """Keep, of each of these entries by its own id, who knew what it names
        that is gone, and nothing else of it."""
        self._check_open()
        for entry_id, entry in entries.items():
            source = entry.source
            self._connection.execute(
                "UPDATE diary SET named_known_to = ?, player_knew = ?, "
                "source_known_to = ? WHERE id = ?",
                (
                    _ids(entry.named_known_to),
                    source is not None and source.player_knew,
                    _ids(source.known_to) if source else None,
                    entry_id,
                ),
            )

    def keep_entry(self, entry: DiaryEntry) -> None:
        """Keep a Diary entry as an export held it, after those already
        kept, at this write's change counter. Its change was made elsewhere,
        so it gives Undo Advance nothing: `records` and `saga_changed` stay at
        their defaults. Only this Armarius's own table says whether its `kind` is
        for players, and one somebody typed gets an id of its own here.
        InvalidRecord, keeping nothing, if it has no words."""
        if not entry.words.strip():
            raise InvalidRecord("A Diary entry needs words.")
        typed = entry.typed
        removed = typed and typed.removed
        with self._all_or_nothing():
            stamp = self._change()
            try:
                self._connection.execute(
                    "INSERT INTO diary "
                    "(year, month, day, night, "
                    "change_counter, actor, words, about, as_player, read_by_all, "
                    "kind, for_players, named, named_known_to, activity, undone, "
                    f"brief, {_SOURCE_COLUMNS}, typed_id, version, "
                    "longer_text, edited, removed_at, removed_by, removed_as_player) "
                    f"VALUES ({', '.join('?' * 28)})",
                    (
                        *boundary.date_columns(entry.date).values(),
                        stamp,
                        entry.actor,
                        entry.words,
                        _ids(entry.about),
                        entry.as_player,
                        entry.read_by_all,
                        entry.kind,
                        row_of(entry.kind).for_players,
                        _ids(entry.named),
                        _ids(entry.named_known_to),
                        entry.activity,
                        entry.undone,
                        _brief_column(entry.brief),
                        *_source_columns(entry.source),
                        *_new_typed_columns(entry.kind),
                        entry.longer_text,
                        typed is not None and typed.edited,
                        removed and removed.at,
                        removed and removed.by,
                        removed is not None and removed.as_player,
                    ),
                )
            except sqlite3.IntegrityError:
                raise InvalidRecord(
                    f"Diary entry {entry.words!r} isn't one a saga can keep."
                ) from None

    @contextmanager
    def _all_or_nothing(self) -> Generator[None]:
        """The statements inside land together or, if one fails, none do
        (the change counter too), while the rest of the write goes on."""
        self._check_open()
        first_change = self._stamp is None
        self._connection.execute("SAVEPOINT step")
        try:
            yield
        except BaseException:
            self._connection.execute("ROLLBACK TO step")
            if first_change:
                self._stamp = None
            raise
        finally:
            self._connection.execute("RELEASE step")

    @contextmanager
    def _linked_in_any_order(self, *, found_in: str) -> Generator[None]:
        """Records kept inside may link to ones kept after them, as those
        read back from a file do. LinkError, naming the record, if one still
        links to nothing at the end."""
        self._connection.execute("PRAGMA defer_foreign_keys = ON")
        try:
            yield
            for name in BY_NAME:
                self._check_links(name, found_in)
            self._refuse_looped_places()
        finally:
            self._connection.execute("PRAGMA defer_foreign_keys = OFF")

    def _check_links(self, kind_name: str, found_in: str) -> None:
        for _, row, *_ in self._connection.execute(
            f"PRAGMA foreign_key_check ({kind_name})"
        ):
            (record_id,) = self._connection.execute(
                f"SELECT id FROM {kind_name} WHERE rowid = ?", (row,)
            ).fetchone()
            raise LinkError(
                f"{kind_name} {record_id!r} not saved: it links to something that "
                f"isn't in the {found_in}."
            )

    def _refuse_looped_places(self) -> None:
        """InvalidRecord if a Place is inside itself, however roundabout. It
        names none, since whoever asked may not know of all it goes through."""
        parents: dict[str, str] = dict(
            self._connection.execute(
                "SELECT id, parent_id FROM place WHERE parent_id IS NOT NULL"
            )
        )
        settled: set[str] = set()
        for start in parents:
            path: set[str] = set()
            at: str | None = start
            while at is not None and at not in settled:
                if at in path:
                    raise InvalidRecord("A Place can't be inside itself.")
                path.add(at)
                at = parents.get(at)
            settled |= path

    def _insert_kind_row(
        self,
        kind: Kind[Record],
        columns: boundary.Columns,
        body: str,
        *,
        conflict: str,
    ) -> None:
        names = list(columns)
        try:
            self._connection.execute(
                f"INSERT INTO {kind.name} ({', '.join(names)}, body) "
                f"VALUES ({', '.join('?' * (len(names) + 1))}){conflict}",
                [*columns.values(), body],
            )
        except sqlite3.IntegrityError as refused:
            if refused.sqlite_errorname == "SQLITE_CONSTRAINT_UNIQUE":
                raise InvalidRecord(
                    f"{kind.name} not saved: the saga has another for the same."
                ) from None
            raise LinkError(
                f"{kind.name} not saved: it links to something that isn't in the saga."
            ) from None

    def _upsert_record(
        self,
        kind: Kind[Record],
        columns: boundary.Columns,
        body: str,
        stamp: int,
    ) -> int:
        self._forget_an_older(columns["id"])
        found = self._connection.execute(
            "INSERT INTO record (id, kind, version, changed_at) "
            "VALUES (?, ?, ?, ?) ON CONFLICT (id) DO UPDATE SET "
            "version = excluded.version, changed_at = excluded.changed_at "
            "WHERE kind = excluded.kind RETURNING version",
            (columns["id"], kind.name, stamp, stamp),
        ).fetchone()
        if found is None:
            raise id_taken(kind.record, columns["id"])
        names = list(columns)
        conflict = " ON CONFLICT (id) DO UPDATE SET " + ", ".join(
            f"{name} = excluded.{name}" for name in [*names[1:], "body"]
        )
        self._insert_kind_row(kind, columns, body, conflict=conflict)
        version: int = found[0]
        return version

    def _insert_new_record(
        self,
        kind: Kind[Record],
        columns: boundary.Columns,
        body: str,
        stamp: int,
    ) -> None:
        self._connection.execute(
            "INSERT INTO record (id, kind, version, changed_at) VALUES (?, ?, ?, ?)",
            (columns["id"], kind.name, stamp, stamp),
        )
        self._insert_kind_row(kind, columns, body, conflict="")

    def _fresh_id(self, kind: Kind[Record]) -> str:
        while True:
            candidate = f"{kind.name}-{secrets.token_hex(12)}"
            used = (
                self._connection.execute(
                    "SELECT 1 FROM record WHERE id = ? "
                    "UNION ALL "
                    "SELECT 1 FROM diary_record_id WHERE id = ? "
                    "UNION ALL "
                    "SELECT 1 FROM diary_about WHERE record_id = ? "
                    "UNION ALL "
                    "SELECT 1 FROM disclosure WHERE record_id = ? LIMIT 1",
                    (candidate,) * 4,
                ).fetchone()
                is not None
            )
            if not used:
                return candidate

    def create(self, record: Record) -> str:
        """Assign a fresh random plain id to `record` (which must have an
        empty id) and keep it; returns the new id. A refused create changes
        nothing."""
        if record.id != "":
            raise InvalidRecord("A new record must not carry an id.")
        kind = kind_of(type(record))
        with self._all_or_nothing():
            record_id = self._fresh_id(kind)
            columns, body = boundary.encode(kind, replace(record, id=record_id))
            stamp = self._change()
            self._insert_new_record(kind, columns, body, stamp)
        self.fresh.add(record_id)
        self._note_whose(kind, record_id)
        if not isinstance(record, SeasonPlan):
            self.created_id = record_id
        return record_id

    def put(self, record: Record) -> int:
        """Keep `record`, new or changed; its version afterwards. A refused
        put changes nothing."""
        kind = kind_of(type(record))
        columns, body = boundary.encode(kind, record)
        with self._all_or_nothing():
            self._note_whose(kind, record.id)
            stamp = self._change()
            version = self._upsert_record(kind, columns, body, stamp)
            self._note_whose(kind, record.id)
            if isinstance(record, Place):
                self._refuse_looped_places()
        self.fresh.add(columns["id"])
        return version

    def forget_author(self, character_id: str) -> None:
        """Link every book that character wrote, or is at work on, to nobody. No
        reader is ever told of the link, so each book keeps its version: a new one
        with nothing else new would tell them that somebody hidden wrote it."""
        with self._all_or_nothing():
            self._change()
            self._connection.execute(
                "UPDATE book SET author_id = nullif(author_id, ?1), "
                "maker_id = nullif(maker_id, ?1) WHERE ?1 IN (author_id, maker_id)",
                (character_id,),
            )

    def forget_book(self, book_id: str) -> None:
        """Leave every plan to read that book, or to go on making it, with none.
        Who reads a plan may be shown no book in it, so each keeps its version: a
        new one with nothing else new would tell them that there was one. A change
        to a plan that still names the book is refused, as it links to nothing."""
        with self._all_or_nothing():
            self._change()
            self._connection.execute(
                "UPDATE season_plan SET book_id = nullif(book_id, ?1), "
                "making_id = nullif(making_id, ?1) WHERE ?1 IN (book_id, making_id)",
                (book_id,),
            )

    def forget_teacher(self, character_id: str) -> None:
        """Leave every request made of that character with nobody asked. Who reads
        one may be shown no teacher in it, so each keeps its version, as in
        `forget_book`."""
        with self._all_or_nothing():
            self._change()
            self._connection.execute(
                "UPDATE teaching_request SET teacher_id = NULL WHERE teacher_id = ?",
                (character_id,),
            )

    def disclose(self, told: Disclosure) -> None:
        """Keep that they were told. What every Player was told stands for what
        any one was, so that forgetting it leaves nobody who knows. The record
        keeps its version, which whoever reads it would otherwise see change for
        nothing they can see."""
        with self._all_or_nothing():
            self._change()
            if told.player_id == TROUPE:
                self._connection.execute(
                    "DELETE FROM disclosure WHERE record_id = ?", (told.record_id,)
                )
            self._connection.execute(
                "INSERT INTO disclosure (record_id, player_id, degree) "
                "SELECT ?1, ?2, ?3 WHERE NOT EXISTS (SELECT 1 FROM disclosure "
                "WHERE record_id = ?1 AND player_id IN (?2, ?4))",
                (told.record_id, told.player_id, told.degree, TROUPE),
            )

    def forget_disclosure(self, record_id: str, player_id: str) -> None:
        with self._all_or_nothing():
            self._change()
            self._connection.execute(
                "DELETE FROM disclosure WHERE record_id = ? AND player_id = ?",
                (record_id, player_id),
            )
        self._non_record_changed = True

    def _note_whose(self, kind: Kind[Record], record_id: str | None = None) -> None:
        """Add whose that plan or book is, as the saga now has it, to those it
        was before; every one of the kind for None."""
        if (whose := _WHOSE.get(kind.record)) is None:
            return
        for each, owner in self._connection.execute(
            f"SELECT id, {whose} FROM {kind.name} WHERE ?1 IS NULL OR id = ?1",
            (record_id,),
        ):
            self.stands_for.setdefault(each, set()).add(owner)

    def _note_whose_each_is(self) -> None:
        for record_type in _WHOSE:
            self._note_whose(kind_of(record_type))

    def put_all(self, records: Iterable[Record], *, found_in: str) -> None:
        """Keep `records`, which may link to one another in any order, as
        those read back from a file do. LinkError, changing nothing, if one
        links to something that isn't there."""
        self._check_open()
        kept: set[str] = set()
        with self._all_or_nothing(), self._linked_in_any_order(found_in=found_in):
            for record in records:
                kind = kind_of(type(record))
                columns, body = boundary.encode(kind, record)
                self._upsert_record(kind, columns, body, self._change())
                kept.add(columns["id"])
        self.fresh.update(kept)

    def _forget_an_older(self, record_id: str) -> None:
        """If no record has that id now, let no Diary entry about an earlier
        one that did be taken for an entry about the next, or for one that names
        it. Undo Advance still needs `records`, so those stay."""
        used_before = self._connection.execute(
            "SELECT 1 FROM diary_record_id WHERE id = :id "
            "UNION ALL SELECT 1 FROM diary_about WHERE record_id = :id",
            {"id": record_id},
        ).fetchone()
        held = self._connection.execute(
            "SELECT 1 FROM record WHERE id = ?", (record_id,)
        ).fetchone()
        if not used_before or held:
            return
        for statement in (
            "UPDATE diary SET about = NULL "
            "WHERE id IN (SELECT entry_id FROM diary_about WHERE record_id = :id)",
            # An empty id is nobody's, and the others still count.
            *(
                f"UPDATE diary SET {ids} = (SELECT "
                "json_group_array(CASE value WHEN :id THEN '' ELSE value END) "
                f"FROM json_each({ids})) "
                f"WHERE :id IN (SELECT value FROM json_each({ids}))"
                for ids in ("named", "source_ids")
            ),
        ):
            self._connection.execute(statement, {"id": record_id})

    def keep_picture(self, kind: pictures.PictureKindName, data: bytes) -> str:
        """Keep `data` as a picture of `kind`; the name a record links to it
        by. The file is written at once; if the write is rolled back, the
        saga doesn't list it, and a file this made is removed."""
        name = pictures.kept_name(kind, data)
        with self._all_or_nothing():
            self._list_picture(kind, name)
            if pictures.write(self._path, kind, name, data):
                self._made_pictures.add((kind, name))
        self._non_record_changed = True
        return name

    def remove_made_pictures(self) -> None:
        """Once this write is rolled back, remove each picture file it made
        that the saga doesn't list. One that can't be removed stays: a file
        the saga doesn't list is never read."""
        for kind, name in self._made_pictures:
            with suppress(OSError, sqlite3.Error):
                listed = self._connection.execute(
                    "SELECT 1 FROM picture WHERE kind = ? AND name = ?", (kind, name)
                ).fetchone()
                if listed is None:
                    pictures.file_of(self._path, kind, name).unlink()

    def keep_missing_picture(self, kind: pictures.PictureKindName, name: str) -> None:
        """List a picture whose file has gone (from an export or an old
        save), so records linking to it keep the link and it reads as
        missing."""
        if not pictures.is_kept_name(name):
            raise InvalidRecord(f"{name!r} isn't the name of a kept {kind} picture.")
        self._list_picture(kind, name)
        self._non_record_changed = True

    def _list_picture(self, kind: pictures.PictureKindName, name: str) -> None:
        self._change()
        self._connection.execute(
            "INSERT INTO picture (kind, name) VALUES (?, ?) "
            "ON CONFLICT (kind, name) DO NOTHING",
            (kind, name),
        )

    def keep_overflow(
        self, record_id: str | None, book: str, path: str, value: object
    ) -> None:
        """Keep `value`, unplaced, for `record_id` (None: the saga itself),
        replacing what was kept at the same book and path. InvalidRecord if
        the book or path is empty or the value isn't plain JSON."""
        text = _overflow_text(book, path, value)
        with self._all_or_nothing():
            self._change()
            try:
                self._connection.execute(
                    "INSERT INTO overflow (record_id, book, path, value) "
                    "VALUES (?, ?, ?, ?) "
                    "ON CONFLICT (ifnull(record_id, ''), book, path) "
                    "DO UPDATE SET value = excluded.value",
                    (record_id, book, path, text),
                )
            except sqlite3.IntegrityError:
                raise LinkError(
                    f"{book} {path} not kept: {record_id!r} isn't in the saga."
                ) from None
        self._non_record_changed = True

    def keep_source(self, source: SagaSource) -> str:
        """Keep a source of the saga's own, with exactly the entries it has, new
        (it has no id yet) or changed; its id. A refused one changes nothing."""
        with self._all_or_nothing():
            self._change()
            source_id = sources.keep(self._connection, source)
        self.sources.add(source_id)
        self.saga_changed = True
        return source_id

    def remove_source(self, source_id: str) -> None:
        """Remove a source and its entries. MissingRecord if there is none."""
        with self._all_or_nothing():
            self._change()
            sources.remove(self._connection, source_id)
        self.sources.add(source_id)
        self.saga_changed = True

    def delete(self, record_type: type[Record], record_id: str) -> None:
        """Remove a record. LinkError if another record still links to it."""
        kind = kind_of(record_type)
        with self._all_or_nothing():
            self._change()
            self._note_whose(kind, record_id)
            try:
                gone = self._connection.execute(
                    "DELETE FROM record WHERE id = ? AND kind = ?",
                    (record_id, kind.name),
                ).rowcount
            except sqlite3.IntegrityError:
                raise LinkError(
                    f"{kind.name} {record_id!r} not removed: another record "
                    "links to it."
                ) from None
            if not gone:
                raise MissingRecord(
                    f"There is no {kind.name} {record_id!r} in the saga."
                )
        self.fresh.add(record_id)
        self.removed.add(record_id)

    def restore_game_state(
        self,
        info: SagaInfo,
        records: Sequence[Record],
        overflow: Sequence[Overflow],
        kept_pictures: Sequence[tuple[pictures.PictureKindName, str]],
        saga_sources: Sequence[SagaSource],
    ) -> set[str]:
        """Replace only the game-state tables from a Memento snapshot in this
        transaction, stamping every restored record's `version` with the new
        monotonic `change_counter` and leaving `diary` and `disclosure`
        untouched."""
        with self._all_or_nothing():
            stamp = self._change()
            before_ids = {
                row[0]
                for row in self._connection.execute("SELECT id FROM record").fetchall()
            }
            self._note_whose_each_is()
            self._connection.execute(_SET_SAGA, _saga_columns(info))
            after_ids: set[str] = set()
            with self._linked_in_any_order(found_in="season snapshot"):
                self._connection.execute("DELETE FROM overflow")
                self._connection.execute("DELETE FROM record")
                self._connection.execute("DELETE FROM picture")
                self._connection.execute("DELETE FROM saga_source")
                self._connection.execute("DELETE FROM storyguide_change")
                for source in saga_sources:
                    sources.keep(self._connection, source)
                for kind, name in kept_pictures:
                    self._connection.execute(
                        "INSERT INTO picture (kind, name) VALUES (?, ?)", (kind, name)
                    )
                for record in records:
                    kind = kind_of(type(record))
                    columns, body = boundary.encode(kind, record)
                    self._insert_new_record(kind, columns, body, stamp)
                    after_ids.add(columns["id"])
            self._note_whose_each_is()
            for entry in overflow:
                text = _overflow_text(entry.book, entry.path, entry.value)
                try:
                    self._connection.execute(
                        "INSERT INTO overflow (record_id, book, path, value) "
                        "VALUES (?, ?, ?, ?)",
                        (entry.record_id, entry.book, entry.path, text),
                    )
                except sqlite3.IntegrityError:
                    raise LinkError(
                        f"{entry.book} {entry.path} in the season snapshot: "
                        f"{entry.record_id!r} isn't in the snapshot."
                    ) from None
        affected = before_ids | after_ids
        self.fresh.update(affected)
        self.saga_changed = True
        return affected


class SagaStore(SagaReads):
    """A saga open for writing, by its single writer."""

    @classmethod
    def create(cls, path: Path, info: SagaInfo) -> SagaStore:
        """A new, empty saga at `path`, at change counter 0. FileExistsError
        if something is already there; InvalidRecord if `info` isn't valid;
        UnreadableSaga if SQLite can't use it. No saga is left behind if it
        fails."""
        row = _saga_columns(info)

        def seed(connection: Connection) -> None:
            connection.execute(
                "INSERT INTO saga "
                "(id, year, month, day, night, change_counter, body, saga_id) "
                "VALUES (1, :year, :month, :day, :night, 0, :body, :saga_id)",
                {**row, "saga_id": uuid.uuid4().hex},
            )

        writer.check_free(path)
        with readable(path):
            return cls._claimed(path, lambda: writer.create(path, seed))

    @classmethod
    def open(cls, path: Path, *, check_same_thread: bool = True) -> SagaStore:
        """The saga at `path`, brought up to this Armarius's tables.
        NotASaga or NewerSaga, leaving the file untouched, if it isn't a
        saga or a newer Armarius saved it; UnreadableSaga if SQLite can't
        use it; StoreError if it is already open for writing, in this
        process or another."""
        with readable(path):
            saga_version(path, len(MIGRATIONS))  # before a lock is made beside it
            return cls._claimed(
                path,
                lambda: writer.open_existing(path, check_same_thread=check_same_thread),
            )

    _closed = False
    _held: Path

    @classmethod
    def _claimed(cls, path: Path, connect: Callable[[], Connection]) -> SagaStore:
        held = writer.claim(path)
        try:
            store = cls(connect(), path)
        except BaseException:
            writer.release(held)
            raise
        store._held = held
        return store

    def close(self) -> None:
        """Close the saga, so it can be opened for writing again."""
        if self._closed:
            return
        super().close()
        self._closed = True
        writer.release(self._held)

    def seats(self) -> seats.SeatRepository:
        """The Repository for the saga's saved Remote-seat tables."""
        return seats.SeatRepository(self._connection, self.path)

    @contextmanager
    def look(self) -> Generator[Transaction]:
        """One commit of the saga to read, with a `Transaction` that has ended,
        so any change is a StoreError. It never waits for the file to be free
        to write."""
        with self.snapshot():
            transaction = Transaction(self._connection, self.path)
            transaction.end()
            yield transaction

    @contextmanager
    def write(self) -> Generator[Transaction]:
        """One transaction: all of its changes land, or none if it raises."""
        with readable(self.path, done="written"):
            self._connection.execute("BEGIN IMMEDIATE")
            transaction = Transaction(self._connection, self.path)
            try:
                yield transaction
                self._connection.execute("COMMIT")
            except BaseException:
                if self._connection.in_transaction:
                    self._connection.execute("ROLLBACK")
                transaction.remove_made_pictures()
                raise
            finally:
                transaction.end()
