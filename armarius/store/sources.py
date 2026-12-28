"""The two tables a saga's own sources are kept in, `saga_source` and
`source_entry`, read and written whole, a source at a time."""

from __future__ import annotations

import json
import sqlite3
import uuid
from collections.abc import Callable, Iterable
from dataclasses import replace
from itertools import groupby
from sqlite3 import Connection
from typing import Any

from pydantic import JsonValue

from ..records import SagaSource
from . import boundary
from .errors import InvalidRecord, MissingRecord
from .kinds import Kind

SOURCE = Kind("saga source", SagaSource)

Rows = Callable[[str], list[Any]]


def load(rows: Rows) -> tuple[SagaSource, ...]:
    """Every source, in the order they were added, each with its entries in the
    order its pack has them."""
    kept = {
        source_id: [
            {"id": entry_id, "entry": entry, "delivered": delivered}
            for _, entry_id, entry, delivered in group
        ]
        for source_id, group in groupby(
            rows(
                "SELECT source_id, entry_id, entry, delivered FROM source_entry "
                "ORDER BY source_id, id"
            ),
            key=lambda row: row[0],
        )
    }
    return tuple(
        boundary.validate(
            SOURCE,
            {
                "id": source_id,
                "prefix": prefix,
                "title": title,
                "abbreviation": abbreviation,
                "in_play": bool(in_play),
                "entries": kept.get(source_id, []),
                "deleted_ids": _ids_in(deleted_ids),
            },
            found_in="saga",
        )
        for source_id, prefix, title, abbreviation, in_play, deleted_ids in rows(
            "SELECT id, prefix, title, abbreviation, in_play, deleted_ids "
            "FROM saga_source ORDER BY rowid"
        )
    )


def _ids_in(text: str) -> object:
    try:
        return json.loads(text)
    except ValueError:
        raise InvalidRecord(
            f"A {SOURCE.name} in the saga is damaged, its deleted ids can't be read."
        ) from None


def keep(connection: Connection, source: SagaSource) -> str:
    """Keep `source` with exactly these entries, new (under a fresh id if it has
    none) or in place of itself as it was; its id."""
    source = replace(source, id=source.id or f"source-{uuid.uuid4().hex}")
    try:
        connection.execute(
            "INSERT INTO saga_source "
            "(id, prefix, title, abbreviation, in_play, deleted_ids) "
            "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (id) DO UPDATE SET "
            "prefix = excluded.prefix, title = excluded.title, "
            "abbreviation = excluded.abbreviation, in_play = excluded.in_play, "
            "deleted_ids = excluded.deleted_ids",
            (
                source.id,
                source.prefix,
                source.title,
                source.abbreviation,
                source.in_play,
                json.dumps(source.deleted_ids),
            ),
        )
        connection.execute("DELETE FROM source_entry WHERE source_id = ?", (source.id,))
        connection.executemany(
            "INSERT INTO source_entry (source_id, entry_id, entry, delivered) "
            "VALUES (?, ?, ?, ?)",
            [(source.id, e.id, e.entry, e.delivered) for e in source.entries],
        )
    except sqlite3.IntegrityError:
        raise InvalidRecord(
            f"The source {source.abbreviation} not saved: another has its name, "
            "or an entry of it isn't JSON."
        ) from None
    return source.id


def remove(connection: Connection, source_id: str) -> None:
    gone = connection.execute("DELETE FROM saga_source WHERE id = ?", (source_id,))
    if not gone.rowcount:
        raise MissingRecord("The saga has no such source.")


def dump(sources: Iterable[SagaSource]) -> list[dict[str, JsonValue]]:
    """`sources` as a file beside the saga or an export of it holds them."""
    checker = boundary.adapter(SagaSource)
    return [checker.dump_python(source, mode="json") for source in sources]


def parse(
    written: Iterable[dict[str, JsonValue]], *, found_in: str
) -> tuple[SagaSource, ...]:
    """What `dump` wrote, checked as a stored one is. InvalidRecord if one is
    damaged, or two have an id, a prefix or an abbreviation alike."""
    sources = tuple(
        boundary.validate(SOURCE, dict(fields), found_in=found_in) for fields in written
    )
    for what in (
        [source.id for source in sources],
        [source.prefix for source in sources],
        [source.abbreviation.casefold() for source in sources],
    ):
        if (named := boundary.first_duplicate((each,) for each in what)) is not None:
            raise InvalidRecord(f"The {found_in} holds two sources called {named}.")
    if not all(source.id for source in sources):
        raise InvalidRecord(f"A source in the {found_in} has no id.")
    return sources
