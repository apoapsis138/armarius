"""Sagas as an older Armarius left them, made from one of this version's."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from conftest import (
    drop_books,
    drop_requests,
    without_diary_kinds,
    without_making,
    without_parens,
    without_typed_ids,
)

from armarius.store.schema import MIGRATIONS

_NO_DIARY_TRIGGERS = (
    "DROP TRIGGER IF EXISTS diary_entry_kept; "
    "DROP TRIGGER IF EXISTS diary_about_changed; "
)


def set_user_version(path: Path, version: int) -> None:
    raw = sqlite3.connect(path)
    if 0 < version < 42:
        without_diary_kinds(raw)
    elif version < 45:
        without_typed_ids(raw)
    if 40 <= version < 42:
        MIGRATIONS[39](raw)
        raw.commit()
    if 0 < version < 35:
        drop_books(raw)
    elif 0 < version < 44:
        drop_requests(raw)
        if version < 41:
            without_making(raw)
    raw.execute("DROP TABLE IF EXISTS disclosure")
    if 0 < version < 30:
        raw.execute("DROP TABLE season_plan")
    if 0 < version < 36:
        without_parens(raw)
    if 0 < version < 26:
        raw.executescript(
            "DROP INDEX covenant_place; ALTER TABLE covenant DROP COLUMN place_id; "
            "DROP TABLE place; DELETE FROM record WHERE kind = 'place';"
        )
    # A trigger that reads a column keeps it from being dropped.
    if 0 < version < 23:
        raw.executescript(_NO_DIARY_TRIGGERS)
        raw.execute("ALTER TABLE diary DROP COLUMN read_by_all")
    if 0 < version < 22:
        raw.execute("DROP TABLE calendar_entry")
    if 0 < version < 17:
        raw.execute("ALTER TABLE saga DROP COLUMN undoable_at")
    # A saga before version 16 has a season column and no Saga date.
    for table in ("saga", "diary") if 0 < version < 16 else ():
        for column in ("month", "day", "night"):
            raw.execute(f"ALTER TABLE {table} DROP COLUMN {column}")
        raw.execute(
            f"ALTER TABLE {table} ADD COLUMN season TEXT NOT NULL DEFAULT 'Spring'"
        )
    if 0 < version < 14:
        without_diary_lookups(raw)
    elif 0 < version < 23:
        without_diary_lookups(raw)
        MIGRATIONS[13](raw)
        raw.commit()
    raw.execute(f"PRAGMA user_version = {version}")
    raw.close()


def without_diary_lookups(raw: sqlite3.Connection) -> None:
    """Take away what version 14 adds, as an older saga lacks it."""
    raw.executescript(
        f"{_NO_DIARY_TRIGGERS}DROP TABLE IF EXISTS diary_about; "
        "DROP TABLE IF EXISTS diary_record_id; "
        "DROP INDEX IF EXISTS diary_change_counter;"
    )
