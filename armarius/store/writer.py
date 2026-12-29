"""The one place a saga is opened for writing.

Only this module opens a writable connection (tests/test_import_contracts.py
holds that), so whoever owns what it returns is the saga's single writer;
`claim` lets each saga have one such owner at a time, in this process or any
other on the computer.
Opening also brings an older file up to date: every migration still to run
runs in one transaction, so a failure leaves the file as it was.
"""

from __future__ import annotations

import sqlite3
import sys
import threading
from collections.abc import Callable, Sequence
from contextlib import closing
from pathlib import Path
from typing import IO

from .errors import NewerSaga, NotASaga, ReadOnlySaga, StoreError, UnreadableSaga
from .reader import readable, saga_version, sqlite_code
from .schema import APPLICATION_ID, MIGRATIONS, Migration

Seed = Callable[[sqlite3.Connection], None]

#: Each saga this process is the writer of, with its lock file, held locked.
_writing: dict[Path, IO[bytes]] = {}
_writing_lock = threading.Lock()

if sys.platform == "win32":
    import msvcrt

    def _lock(file: IO[bytes]) -> bool:
        file.seek(0)
        try:
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        except PermissionError:
            return False
        return True

    def _unlock(file: IO[bytes]) -> None:
        file.seek(0)
        msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)

else:
    import fcntl

    def _lock(file: IO[bytes]) -> bool:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        return True

    def _unlock(file: IO[bytes]) -> None:
        fcntl.flock(file, fcntl.LOCK_UN)


def claim(path: Path) -> Path:
    """Make the caller the saga at `path`'s one writer until it passes what
    this returns to `release`. StoreError if it already has one, here or in
    another process; UnreadableSaga if it can't be locked.

    The lock is the system's, on `<saga>.lock` beside the saga, so it ends
    with the process that holds it, however that ends. The file itself says
    nothing and is never deleted: a process that made it again could lock the
    new file while another still held the old one."""
    held = path.resolve()
    with _writing_lock:
        if held in _writing:
            raise StoreError(f"{path.name} is already open for writing.")
        try:
            file = held.with_name(held.name + ".lock").open("ab", buffering=0)
            try:
                locked = _lock(file)
            except BaseException:
                file.close()
                raise
        except OSError as error:
            raise UnreadableSaga(
                f"{path.name} can't be locked: {error.strerror}."
            ) from error
        if not locked:
            file.close()
            raise StoreError(f"{path.name} is already open for writing.")
        _writing[held] = file
    return held


def release(held: Path) -> None:
    """Let the saga `claim` returned `held` for be opened for writing again."""
    with _writing_lock, _writing.pop(held) as file:
        # Windows may take its time to free the lock of a file just closed.
        _unlock(file)


def settle(path: Path) -> bool:
    """Have the file at `path`, which the caller holds by `claim`, be the whole
    saga, with none of it in SQLite's files beside it. One that is damaged, or
    that a newer Armarius saved, is left as it is, with those. False if
    something else has the saga open to read; StoreError if what is beside it
    can't be put in the file."""
    try:
        _take_back(path)
        saga_version(path, len(MIGRATIONS))
        with (
            readable(path, done="deleted"),
            closing(sqlite3.connect(path, timeout=0.2, autocommit=True)) as saga,
        ):
            # SQLite leaves WAL only for whoever has the file to themself. One
            # already out of it needs the lock asked for.
            saga.execute("PRAGMA journal_mode = DELETE").fetchone()
            saga.execute("BEGIN EXCLUSIVE")
    except NotASaga, NewerSaga:
        pass  # Left as it is, with SQLite's files.
    except StoreError as error:
        match sqlite_code(error) & 0xFF:
            case sqlite3.SQLITE_BUSY | sqlite3.SQLITE_LOCKED:
                return False
            case sqlite3.SQLITE_CORRUPT | sqlite3.SQLITE_NOTADB:
                pass  # Damaged, so left as it is too.
            case _:
                raise
    return nobody_has(path)


def _take_back(path: Path) -> None:
    """Undo what an app killed while it saved left half done, which SQLite does
    for the first to read the saga, if it may write."""
    try:
        saga_version(path, len(MIGRATIONS))
    except ReadOnlySaga as error:
        if sqlite_code(error) != sqlite3.SQLITE_READONLY_ROLLBACK:
            raise
        with (
            readable(path, done="deleted"),
            closing(sqlite3.connect(path, timeout=0.2, autocommit=True)) as saga,
        ):
            saga.execute("PRAGMA user_version").fetchone()


def nobody_has(path: Path) -> bool:
    """Whether nothing has the saga at `path` open, where the system can tell."""
    try:
        # Windows renames no file that anything has open, even to its own name.
        path.rename(path)
    except OSError:
        return False
    return True


def _connect(path: Path, *, check_same_thread: bool = True) -> sqlite3.Connection:
    connection = sqlite3.connect(
        path, autocommit=True, check_same_thread=check_same_thread
    )
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA synchronous = FULL")
    except BaseException:
        connection.close()  # Windows deletes no file still open
        raise
    return connection


def _migrate(
    connection: sqlite3.Connection,
    migrations: Sequence[Migration],
    current: int,
    seed: Seed | None = None,
) -> None:
    connection.execute("BEGIN IMMEDIATE")
    try:
        for step in migrations[current:]:
            step(connection)
        connection.execute(f"PRAGMA user_version = {len(migrations)}")
        connection.execute(f"PRAGMA application_id = {APPLICATION_ID}")
        if seed is not None:
            seed(connection)
        connection.execute("COMMIT")
    except BaseException:
        if connection.in_transaction:
            connection.execute("ROLLBACK")
        raise


def check_free(path: Path) -> None:
    """FileExistsError if something is already at `path`."""
    if path.exists():
        raise FileExistsError(f"{path.name} already exists.")


def create(
    path: Path, seed: Seed, migrations: Sequence[Migration] = MIGRATIONS
) -> sqlite3.Connection:
    """A new saga at `path`, its tables built and `seed` run in the same
    transaction. FileExistsError if something is already there, however
    lately it was put there; a failure removes only the file made here."""
    path.open("xb").close()  # SQLite takes an empty file for a new database
    try:
        connection = _connect(path)
        try:
            _migrate(connection, migrations, 0, seed)
        except BaseException:
            connection.close()
            raise
    except BaseException:
        remove_files(path)
        raise
    return connection


def remove_files(path: Path) -> None:
    """Delete the saga file at `path` and SQLite's files beside it."""
    for end in ("", "-wal", "-shm"):
        path.with_name(path.name + end).unlink(missing_ok=True)


def open_existing(
    path: Path,
    migrations: Sequence[Migration] = MIGRATIONS,
    *,
    check_same_thread: bool = True,
) -> sqlite3.Connection:
    """The saga at `path`, migrated to the tables `migrations` build.
    NotASaga or NewerSaga, leaving the file untouched, if it isn't a saga or
    a newer Armarius saved it."""
    user_version = saga_version(path, len(migrations))
    connection = _connect(path, check_same_thread=check_same_thread)
    if user_version < len(migrations):
        try:
            _migrate(connection, migrations, user_version)
        except BaseException:
            connection.close()
            raise
    return connection
