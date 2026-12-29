"""Read-only connections to a saga, which never change the file."""

from __future__ import annotations

import sqlite3
from collections.abc import Generator
from contextlib import closing, contextmanager
from pathlib import Path
from sqlite3 import Connection
from urllib.parse import quote

from .errors import NewerSaga, NotASaga, ReadOnlySaga, StoreError, UnreadableSaga
from .schema import APPLICATION_ID


@contextmanager
def readable(path: Path, *, done: str = "read") -> Generator[None]:
    """UnreadableSaga for whatever SQLite can't do to the saga at `path`
    inside, `done` being what that is: a damaged file, or one that can't be
    opened. ReadOnlySaga for a change to a file that is read-only."""
    try:
        yield
    except sqlite3.DatabaseError as error:
        # The low byte is the error, and the rest its cause. Errors of
        # Python's own carry no code.
        code: int = getattr(error, "sqlite_errorcode", 0)
        if code & 0xFF == sqlite3.SQLITE_READONLY:
            raise ReadOnlySaga(
                f"{path.name} is read-only, so it can't be changed."
            ) from error
        raise UnreadableSaga(f"{path.name} can't be {done}: {error}.") from error


def sqlite_code(error: StoreError) -> int:
    """SQLite's code, with its cause, for what `readable` raised `error` from;
    0 if there is none."""
    return getattr(error.__cause__, "sqlite_errorcode", 0)


def connect_reader(path: Path) -> Connection:
    """A connection that can only read the saga at `path`: any number may
    be open while the single writer commits (the file is in WAL mode)."""
    if not path.is_file():
        raise NotASaga(f"There is no saga at {path}.")
    with readable(path):
        return sqlite3.connect(f"file:{quote(path.as_posix())}?mode=ro", uri=True)


def saga_version(path: Path, known: int) -> int:
    """The `user_version` of the saga at `path`, read without writing
    anything. NotASaga if it isn't an Armarius saga; NewerSaga if it is past
    the `known` number of migrations, so a newer Armarius saved it;
    UnreadableSaga if it can't be read to tell."""
    try:
        with closing(connect_reader(path)) as connection, readable(path):
            (application_id,) = connection.execute("PRAGMA application_id").fetchone()
            (user_version,) = connection.execute("PRAGMA user_version").fetchone()
    except UnreadableSaga as error:
        if sqlite_code(error) & 0xFF not in (
            sqlite3.SQLITE_CORRUPT,
            sqlite3.SQLITE_NOTADB,
        ):
            raise
        raise NotASaga(f"{path.name} isn't an Armarius saga.") from None
    if application_id != APPLICATION_ID or user_version < 0:
        raise NotASaga(f"{path.name} isn't an Armarius saga.")
    if user_version > known:
        raise NewerSaga(
            f"{path.name} was saved by a newer Armarius than this one. "
            "Update Armarius to open it; the file has been left as it is."
        )
    return user_version


def open_reader(path: Path, known: int) -> Connection:
    """Open `path` read-only after confirming its schema version matches
    `known`, the number of migrations this Armarius has. NotASaga or
    NewerSaga as for `saga_version`; StoreError if the saga is older than
    `known`, since only its writer may bring it up to date."""
    if saga_version(path, known) < known:
        raise StoreError(
            f"{path.name} must be opened for writing first, so it is "
            "brought up to date."
        )
    return connect_reader(path)


@contextmanager
def read_snapshot(connection: Connection, path: Path) -> Generator[None]:
    """Every read inside sees one consistent SQLite commit, whatever the
    writer commits meanwhile; no-op if already in a transaction."""
    if connection.in_transaction:
        yield
        return
    with readable(path):
        connection.execute("BEGIN")
    try:
        yield
    finally:
        # SQLite may have ended it itself, on an error.
        if connection.in_transaction:
            with readable(path):
                connection.execute("COMMIT")
