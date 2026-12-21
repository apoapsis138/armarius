"""Read-only connections to a saga, which never change the file."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from sqlite3 import Connection
from urllib.parse import quote

from .errors import NotASaga


def connect_reader(path: Path) -> Connection:
    """A connection that can only read the saga at `path`: any number may
    be open while the single writer commits (the file is in WAL mode)."""
    if not path.is_file():
        raise NotASaga(f"There is no saga at {path}.")
    return sqlite3.connect(f"file:{quote(path.as_posix())}?mode=ro", uri=True)


def header(path: Path) -> tuple[int, int]:
    """The file's `application_id` and `user_version`, read without writing
    anything. NotASaga if it isn't an SQLite file."""
    connection = connect_reader(path)
    try:
        (application_id,) = connection.execute("PRAGMA application_id").fetchone()
        (user_version,) = connection.execute("PRAGMA user_version").fetchone()
    except sqlite3.DatabaseError:
        raise NotASaga(f"{path.name} isn't an Armarius saga.") from None
    finally:
        connection.close()
    return application_id, user_version
