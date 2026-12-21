"""The `.armarius` file's tables, as a chain of migrations.

`MIGRATIONS[n]` takes a saga from `PRAGMA user_version` n to n + 1, so the
first builds the tables and every later change to them is one more entry,
never an edit to an earlier one.

The schema is hybrid. Every record has a row in `record` (its kind, its
`version` for the optimistic lock, and the change counter it was last
written at) and a row in its kind's own table, which holds as columns the
fields the database must enforce or the app searches by (links, held by
foreign keys), and the rest as one JSON `body`. `overflow` keeps what a v5
save held that no table places yet, by book, until that book is added.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from sqlite3 import Connection

Migration = Callable[[Connection], None]

#: The file's `PRAGMA application_id`: "ARMS".
APPLICATION_ID = 0x41524D53

_V1 = (
    """
    CREATE TABLE saga (
        id INTEGER PRIMARY KEY CHECK (id = 1),
        year INTEGER NOT NULL,
        season TEXT NOT NULL
            CHECK (season IN ('Spring', 'Summer', 'Autumn', 'Winter')),
        change_counter INTEGER NOT NULL CHECK (change_counter >= 0),
        body TEXT NOT NULL CHECK (json_valid(body))
    ) STRICT
    """,
    """
    CREATE TABLE record (
        id TEXT PRIMARY KEY,
        kind TEXT NOT NULL CHECK (kind IN ('covenant', 'character')),
        version INTEGER NOT NULL CHECK (version >= 1),
        changed_at INTEGER NOT NULL,
        UNIQUE (id, kind)
    ) STRICT
    """,
    "CREATE INDEX record_changed_at ON record (changed_at)",
    """
    CREATE TABLE picture (
        name TEXT PRIMARY KEY,
        kind TEXT NOT NULL CHECK (kind IN ('portraits', 'maps', 'handouts'))
    ) STRICT
    """,
    """
    CREATE TABLE covenant (
        id TEXT PRIMARY KEY,
        kind TEXT NOT NULL DEFAULT 'covenant' CHECK (kind = 'covenant'),
        body TEXT NOT NULL CHECK (json_valid(body)),
        FOREIGN KEY (id, kind) REFERENCES record (id, kind) ON DELETE CASCADE
    ) STRICT
    """,
    """
    CREATE TABLE character (
        id TEXT PRIMARY KEY,
        kind TEXT NOT NULL DEFAULT 'character' CHECK (kind = 'character'),
        covenant_id TEXT REFERENCES covenant (id),
        owner TEXT NOT NULL,
        portrait TEXT REFERENCES picture (name),
        body TEXT NOT NULL CHECK (json_valid(body)),
        FOREIGN KEY (id, kind) REFERENCES record (id, kind) ON DELETE CASCADE
    ) STRICT
    """,
    "CREATE INDEX character_covenant ON character (covenant_id)",
    "CREATE INDEX character_owner ON character (owner)",
    "CREATE INDEX character_portrait ON character (portrait)",
    """
    CREATE TABLE overflow (
        id INTEGER PRIMARY KEY,
        record_id TEXT REFERENCES record (id) ON DELETE CASCADE,
        book TEXT NOT NULL CHECK (book <> ''),
        path TEXT NOT NULL CHECK (path <> ''),
        value TEXT NOT NULL CHECK (json_valid(value))
    ) STRICT
    """,
    "CREATE UNIQUE INDEX overflow_place ON overflow (ifnull(record_id, ''), book, path)",
)


def _statements(statements: Sequence[str]) -> Migration:
    def run(connection: Connection) -> None:
        for statement in statements:
            connection.execute(statement)

    return run


MIGRATIONS: tuple[Migration, ...] = (_statements(_V1),)
