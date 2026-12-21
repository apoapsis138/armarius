"""The one place a saga is opened for writing.

Only this module opens a writable connection (tests/test_import_contracts.py
holds that), so whoever owns what it returns is the saga's single writer.
Opening also brings an older file up to date: every migration still to run
runs in one transaction, so a failure leaves the file as it was.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Sequence
from pathlib import Path

from .errors import NewerSaga, NotASaga
from .reader import header
from .schema import APPLICATION_ID, MIGRATIONS, Migration

Seed = Callable[[sqlite3.Connection], None]


def _connect(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(path, autocommit=True)
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute("PRAGMA synchronous = FULL")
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
        connection.execute("ROLLBACK")
        raise


def create(
    path: Path, seed: Seed, migrations: Sequence[Migration] = MIGRATIONS
) -> sqlite3.Connection:
    """A new saga at `path`, its tables built and `seed` run in the same
    transaction. FileExistsError if something is already there."""
    if path.exists():
        raise FileExistsError(f"{path.name} already exists.")
    connection = _connect(path)
    try:
        _migrate(connection, migrations, 0, seed)
    except BaseException:
        connection.close()
        remove_files(path)
        raise
    return connection


def remove_files(path: Path) -> None:
    """Delete the saga file at `path` and SQLite's files beside it."""
    for end in ("", "-wal", "-shm"):
        path.with_name(path.name + end).unlink(missing_ok=True)


def open_existing(
    path: Path, migrations: Sequence[Migration] = MIGRATIONS
) -> sqlite3.Connection:
    """The saga at `path`, migrated to this version's tables. NewerSaga,
    leaving the file untouched, if a newer Armarius saved it."""
    application_id, user_version = header(path)
    if application_id != APPLICATION_ID:
        raise NotASaga(f"{path.name} isn't an Armarius saga.")
    if user_version > len(migrations):
        raise NewerSaga(
            f"{path.name} was saved by a newer Armarius than this one. "
            "Update Armarius to open it; the file has been left as it is."
        )
    connection = _connect(path)
    if user_version < len(migrations):
        try:
            _migrate(connection, migrations, user_version)
        except BaseException:
            connection.close()
            raise
    return connection
