"""Read-only connections to a saga, which never change the file."""

from __future__ import annotations

import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from sqlite3 import Connection
from urllib.parse import quote

from .errors import NewerSaga, NotASaga, UnreadableSaga
from .schema import APPLICATION_ID


@contextmanager
def readable(path: Path) -> Generator[None]:
    """UnreadableSaga for whatever SQLite can't do to the saga at `path`
    inside: a damaged file, or one that can't be opened."""
    try:
        yield
    except sqlite3.DatabaseError as error:
        raise UnreadableSaga(f"{path.name} can't be read: {error}.") from error


def check_there(path: Path) -> None:
    """NotASaga if there is no file at `path`."""
    if not path.is_file():
        raise NotASaga(f"There is no saga at {path}.")


def connect_reader(path: Path) -> Connection:
    """A connection that can only read the saga at `path`: any number may
    be open while the single writer commits (the file is in WAL mode)."""
    check_there(path)
    with readable(path):
        return sqlite3.connect(f"file:{quote(path.as_posix())}?mode=ro", uri=True)


def saga_version(path: Path, known: int) -> int:
    """The `user_version` of the saga at `path`, read without writing
    anything. NotASaga if it isn't an Armarius saga; NewerSaga if it is past
    the `known` number of migrations, so a newer Armarius saved it."""
    connection = connect_reader(path)
    try:
        (application_id,) = connection.execute("PRAGMA application_id").fetchone()
        (user_version,) = connection.execute("PRAGMA user_version").fetchone()
    except sqlite3.DatabaseError:
        raise NotASaga(f"{path.name} isn't an Armarius saga.") from None
    finally:
        connection.close()
    if application_id != APPLICATION_ID or user_version < 0:
        raise NotASaga(f"{path.name} isn't an Armarius saga.")
    if user_version > known:
        raise NewerSaga(
            f"{path.name} was saved by a newer Armarius than this one. "
            "Update Armarius to open it; the file has been left as it is."
        )
    return user_version
