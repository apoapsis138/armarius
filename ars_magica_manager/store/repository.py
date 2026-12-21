"""The saga store: the core asks it for records and never sees a table.

Pattern: Repository, with `SagaStore.write()` as the Unit of Work. Each
`write()` is one transaction: everything in it lands or nothing does. It
bumps the saga's change counter once, and each record it writes gets one
more `version` and is stamped with that counter, however many times it was
put. Whoever holds a `SagaStore` is the single writer; anyone else reads
through a `SagaReader`.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Generator, Iterable, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from sqlite3 import Connection
from typing import Any, Self

from ..records import Record, SagaInfo
from . import boundary, pictures, writer
from .errors import InvalidRecord, LinkError, MissingRecord
from .kinds import SAGA, Kind, kind_of
from .reader import connect_reader
from .schema import MIGRATIONS, Migration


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


def _select(kind: Kind) -> str:
    columns = ", ".join(f"k.{name}" for name in ("id", *kind.columns))
    return (
        f"SELECT r.version, {columns}, k.body FROM record AS r "
        f"JOIN {kind.name} AS k ON k.id = r.id"
    )


class SagaReads:
    """What every connection to a saga can read."""

    def __init__(self, connection: Connection, path: Path) -> None:
        self._connection = connection
        self.path = path

    def close(self) -> None:
        self._connection.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    @property
    def change_counter(self) -> int:
        (counter,) = self._connection.execute(
            "SELECT change_counter FROM saga"
        ).fetchone()
        return counter

    def info(self) -> SagaInfo:
        year, season, body = self._connection.execute(
            "SELECT year, season, body FROM saga"
        ).fetchone()
        info = boundary.decode(SAGA, {"year": year, "season": season}, body)
        assert isinstance(info, SagaInfo)
        return info

    def _stored[R: Record](
        self, record_type: type[R], row: tuple[Any, ...]
    ) -> Stored[R]:
        kind = kind_of(record_type)
        version, *values, body = row
        record = boundary.decode(kind, dict(zip(("id", *kind.columns), values)), body)
        assert isinstance(record, record_type)
        return Stored(record, version)

    def get[R: Record](self, record_type: type[R], record_id: str) -> Stored[R]:
        """The record of that kind with that id. MissingRecord if none."""
        kind = kind_of(record_type)
        row = self._connection.execute(
            f"{_select(kind)} WHERE r.id = ?", (record_id,)
        ).fetchone()
        if row is None:
            raise MissingRecord(f"There is no {kind.name} {record_id!r} in the saga.")
        return self._stored(record_type, row)

    def find[R: Record](self, record_type: type[R]) -> list[Stored[R]]:
        """Every record of that kind, by id."""
        rows = self._connection.execute(
            f"{_select(kind_of(record_type))} ORDER BY r.id"
        ).fetchall()
        return [self._stored(record_type, row) for row in rows]

    def overflow(self, record_id: str | None) -> list[Overflow]:
        """What is kept unplaced for one record (None: for the saga itself)."""
        rows = self._connection.execute(
            "SELECT book, path, value FROM overflow WHERE record_id IS ? "
            "ORDER BY book, path",
            (record_id,),
        )
        return [
            Overflow(record_id, book, path, json.loads(value))
            for book, path, value in rows.fetchall()
        ]

    def kept_overflow(self) -> list[Overflow]:
        """Everything kept unplaced, for every record and the saga."""
        rows = self._connection.execute(
            "SELECT record_id, book, path, value FROM overflow "
            "ORDER BY ifnull(record_id, ''), book, path"
        )
        return [
            Overflow(record_id, book, path, json.loads(value))
            for record_id, book, path, value in rows.fetchall()
        ]

    def kept_pictures(self) -> list[tuple[str, str]]:
        """Every picture the saga lists, as (name, kind), by name."""
        return self._connection.execute(
            "SELECT name, kind FROM picture ORDER BY name"
        ).fetchall()

    def picture(self, name: str) -> bytes | None:
        """A kept picture's bytes; None for a name the saga doesn't keep or
        whose file has gone."""
        row = self._connection.execute(
            "SELECT kind FROM picture WHERE name = ?", (name,)
        ).fetchone()
        return None if row is None else pictures.read(self.path, row[0], name)

    def missing_pictures(self) -> list[str]:
        """The kept pictures whose files are no longer beside the saga."""
        folder = pictures.folder_of(self.path)
        return [
            name
            for name, kind in self.kept_pictures()
            if not (folder / kind / name).is_file()
        ]

    def versions(self, record_ids: Iterable[str]) -> dict[str, int]:
        """The current version of each of these records still in the saga."""
        ids = list(record_ids)
        marks = ", ".join("?" * len(ids))
        rows = self._connection.execute(
            f"SELECT id, version FROM record WHERE id IN ({marks})", ids
        )
        return dict(rows.fetchall())


class SagaReader(SagaReads):
    """A read-only view of a saga, safe beside the single writer."""

    @classmethod
    def open(cls, path: Path) -> SagaReader:
        return cls(connect_reader(path), path)


class Transaction:
    """One `SagaStore.write()`: the changes it makes land together."""

    def __init__(self, connection: Connection, path: Path) -> None:
        self._connection = connection
        self._path = path
        self._stamp: int | None = None

    def _change(self) -> int:
        if self._stamp is None:
            (self._stamp,) = self._connection.execute(
                "UPDATE saga SET change_counter = change_counter + 1 "
                "RETURNING change_counter"
            ).fetchone()
        assert self._stamp is not None
        return self._stamp

    def set_info(self, info: SagaInfo) -> None:
        columns, body = boundary.encode(SAGA, info)
        self._change()
        self._connection.execute(
            "UPDATE saga SET year = :year, season = :season, body = :body",
            {**columns, "body": body},
        )

    def put(self, record: Record) -> int:
        """Keep `record`, new or changed; its version afterwards."""
        kind = kind_of(type(record))
        columns, body = boundary.encode(kind, record)
        found = self._connection.execute(
            "INSERT INTO record (id, kind, version, changed_at) VALUES (?, ?, 1, ?) "
            "ON CONFLICT (id) DO UPDATE SET "
            "version = version + (changed_at <> excluded.changed_at), "
            "changed_at = excluded.changed_at "
            "WHERE kind = excluded.kind RETURNING version",
            (columns["id"], kind.name, self._change()),
        ).fetchone()
        if found is None:
            raise InvalidRecord(
                f"{kind.name} not saved: {columns['id']!r} already names another record."
            )
        names = list(columns)
        updates = ", ".join(
            f"{name} = excluded.{name}" for name in [*names[1:], "body"]
        )
        try:
            self._connection.execute(
                f"INSERT INTO {kind.name} ({', '.join(names)}, body) "
                f"VALUES ({', '.join('?' * (len(names) + 1))}) "
                f"ON CONFLICT (id) DO UPDATE SET {updates}",
                [*columns.values(), body],
            )
        except sqlite3.IntegrityError:
            raise LinkError(
                f"{kind.name} {columns['id']!r} not saved: it links to something "
                "that isn't in the saga."
            ) from None
        return found[0]

    def keep_picture(self, kind: str, data: bytes) -> str:
        """Keep `data` as a picture of `kind` (a folder in pictures.KINDS);
        the name a record links to it by. The file is written at once; if
        the write is rolled back, the saga doesn't list it."""
        name = pictures.write(self._path, kind, data)
        self._list_picture(kind, name)
        return name

    def keep_missing_picture(self, kind: str, name: str) -> None:
        """List a picture whose file has gone (from an export or an old
        save), so records linking to it keep the link and it reads as
        missing."""
        if kind not in pictures.KINDS or not pictures.is_kept_name(name):
            raise InvalidRecord(f"{name!r} isn't the name of a kept {kind} picture.")
        self._list_picture(kind, name)

    def _list_picture(self, kind: str, name: str) -> None:
        self._change()
        self._connection.execute(
            "INSERT INTO picture (name, kind) VALUES (?, ?) ON CONFLICT (name) DO NOTHING",
            (name, kind),
        )

    def keep_overflow(
        self, record_id: str | None, book: str, path: str, value: object
    ) -> None:
        """Keep `value`, unplaced, for `record_id` (None: the saga itself),
        replacing what was kept at the same book and path."""
        try:
            text = json.dumps(value, ensure_ascii=False, sort_keys=True)
        except TypeError, ValueError:
            raise InvalidRecord(
                f"{book} {path}: not a value a saga can keep."
            ) from None
        self._change()
        try:
            self._connection.execute(
                "INSERT INTO overflow (record_id, book, path, value) VALUES (?, ?, ?, ?) "
                "ON CONFLICT (ifnull(record_id, ''), book, path) "
                "DO UPDATE SET value = excluded.value",
                (record_id, book, path, text),
            )
        except sqlite3.IntegrityError:
            raise LinkError(
                f"{book} {path} not kept: {record_id!r} isn't in the saga, "
                "or the book or path is empty."
            ) from None

    def delete(self, record_type: type[Record], record_id: str) -> None:
        """Remove a record. LinkError if another record still links to it."""
        kind = kind_of(record_type)
        self._change()
        try:
            gone = self._connection.execute(
                "DELETE FROM record WHERE id = ? AND kind = ?", (record_id, kind.name)
            ).rowcount
        except sqlite3.IntegrityError:
            raise LinkError(
                f"{kind.name} {record_id!r} not removed: another record links to it."
            ) from None
        if not gone:
            raise MissingRecord(f"There is no {kind.name} {record_id!r} in the saga.")


class SagaStore(SagaReads):
    """A saga open for writing, by its single writer."""

    @classmethod
    def create(cls, path: Path, info: SagaInfo) -> SagaStore:
        """A new, empty saga at `path`."""
        columns, body = boundary.encode(SAGA, info)

        def seed(connection: Connection) -> None:
            connection.execute(
                "INSERT INTO saga (id, year, season, change_counter, body) "
                "VALUES (1, :year, :season, 0, :body)",
                {**columns, "body": body},
            )

        return cls(writer.create(path, seed), path)

    @classmethod
    def open(
        cls, path: Path, migrations: Sequence[Migration] = MIGRATIONS
    ) -> SagaStore:
        """The saga at `path`, brought up to the tables `migrations` build."""
        return cls(writer.open_existing(path, migrations), path)

    @contextmanager
    def write(self) -> Generator[Transaction]:
        """One transaction: all of its changes land, or none if it raises."""
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            yield Transaction(self._connection, self.path)
        except BaseException:
            self._connection.execute("ROLLBACK")
            raise
        self._connection.execute("COMMIT")
