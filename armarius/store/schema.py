"""The `.armarius` file's tables, as a chain of migrations.

`MIGRATIONS[n]` takes a saga from `PRAGMA user_version` n to n + 1, so the
first builds the tables and every later change to them is one more entry,
never an edit to an earlier one.

The schema is hybrid. Every record has a row in `record` (its kind, its
`version` for the optimistic lock, and the change counter it was last
written at) and a row in its kind's own table, which holds as columns the
fields the database must enforce or the app searches by (links, held by
foreign keys), and the rest as one JSON `body`. Each kind's table holds
its kind by the foreign key to `record (id, kind)`, so `record` lists no
kinds and a new kind is one migration that adds its table (SQLite can't
change a CHECK without rebuilding the table). `overflow` keeps what a v5
save held that no table places yet, by book, until that book is added.
`saga` and `diary` hold a Saga date as `year`, `month`, `day` and `night`.
`diary` keeps each change's entry in plain words, in the order written,
with the change counter it was written at (an imported saga restarts its
counter, so the order is the entry's own). `as_player` says whether its actor
asked in the player role, and `read_by_all` that every seat may read it,
whatever it is about. `kind` is one of `diary_lines.DIARY_KINDS`, NULL for an
entry from before entries had one, and `for_players` is what that table said of
it. It keeps three lists of record ids, for three questions, and none is a link:
an entry outlives the records it names.

- `about`: who may read an entry that isn't `read_by_all`. The records the
  change wrote and those it read and found, as JSON. NULL if unknown (an entry
  from before it was kept) or forgotten (a removed record's id has since been
  reused), and then nobody reads such an entry.
- `named`: the other records its words name, which a player who reads it must
  also know of. An id that is reused is empty here from then on, which is
  nobody's, so no player reads it. Once one is gone, `named_known_to` lists the
  storyguides who knew it as it went, who alone still read the entry; NULL if any
  storyguide would have.
- `records`, with `saga_changed`: what Undo Advance would discard. Only what
  the change wrote, never forgotten. An entry kept from an export holds `[]`
  and 0, since the change it describes was made elsewhere.

An entry of a season, a plan for one or a book's deletion keeps the teacher or
books it names in `source_ids`, apart from `about`, so that it outlives them.
`unnamed_words` are its words for somebody who doesn't know of them all, NULL if it
names none. Once one is gone, `player_knew` says whether the character's player
knew it as it went, and `source_known_to` which storyguides did, as
`named_known_to` does. `brief` is a season in short, as a JSON list: what they did, the same for
somebody who doesn't know of its source, what they gained, and then the titles of
the books that its words name. `longer_text` is what more is told of it, empty for
most. `undone` marks an entry whose change Undo Advance took back.

An entry somebody typed has a random `typed_id`, NULL for every other, and is
about one character. `version`, `edited` and the `removed_` columns are for these
alone: `removed_at` is NULL while it is in use, and is otherwise its
place in the order that its character's were Removed. Its `change_counter` is that
of the last change to it.

`diary_about` and `diary_record_id` hold the ids in those lists again, for a
write to look one up by. Triggers fill them from `diary`, so nothing else
writes to them: a row of `diary_about` for each id an entry's `about` has now,
and each id any entry ever changed, named or had for a source, once. A row's
`reader` says which players may read that record's entry: empty for every one,
and NULL for none. Of an entry marked `for_players` it is a sorted JSON list of
everyone else it is about or names, each of whom a player has to know. Of one
with no kind it is the player who asked for the change as a player. With it in
an index, a player's read touches no entry kept from them.

`saga_source` keeps the saga's own sources and `source_entry` their House
rules, each as the JSON a pack's file has. They are no records: nothing links
to them, and a character's catalog ids outlive them. `delivered` is the entry
as its Content pack had it, whatever is done to `entry` later, or NULL for
one that is the saga's alone. `deleted_ids` names, as JSON, the entries that
the saga deleted or moved to another source.

`storyguide_change` keeps the change counter and actor of storyguide changes
that write no Diary entry (creation-ledger spends and Ability renames), so
Undo Advance's `LEFT_TO_HOST` check holds across restarts.

`saga.undoable_at` is the change counter of the one move of the date that Undo
Advance can take back, 0 once it has, and NULL until a move is kept.
"""

from __future__ import annotations

import json
import secrets
import uuid
from collections.abc import Callable, Sequence
from dataclasses import asdict, replace
from sqlite3 import Connection
from typing import Any, cast

from pydantic import TypeAdapter, ValidationError

from ..records import (
    FIRST_YEAR,
    LAST_YEAR,
    AbilityXp,
    PersonalityTrait,
    Reputation,
    fold_text,
)
from .covenant_places import place_for
from .errors import InvalidRecord
from .recurring_events import event_text, name_rated_events, name_recurrence
from .season_stamps import FIRST_MONTHS, date_secrets, refuse_dated
from .settled_days import settle_days
from .typed_gear import drop_typed_gear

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
        id TEXT PRIMARY KEY CHECK (id <> ''),
        kind TEXT NOT NULL CHECK (kind <> ''),
        version INTEGER NOT NULL CHECK (version >= 1),
        changed_at INTEGER NOT NULL,
        UNIQUE (id, kind)
    ) STRICT
    """,
    "CREATE INDEX record_changed_at ON record (changed_at)",
    """
    CREATE TABLE picture (
        kind TEXT NOT NULL CHECK (kind IN ('portraits', 'maps', 'handouts')),
        name TEXT NOT NULL CHECK (
            length(name) IN (68, 69)
            AND substr(name, 1, 64) NOT GLOB '*[^0-9a-f]*'
            AND substr(name, 65) IN ('.png', '.jpg', '.webp')
        ),
        PRIMARY KEY (kind, name)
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
        portrait TEXT,
        portrait_kind TEXT NOT NULL DEFAULT 'portraits'
            CHECK (portrait_kind = 'portraits'),
        body TEXT NOT NULL CHECK (json_valid(body)),
        FOREIGN KEY (id, kind) REFERENCES record (id, kind) ON DELETE CASCADE,
        FOREIGN KEY (portrait_kind, portrait) REFERENCES picture (kind, name)
    ) STRICT
    """,
    "CREATE INDEX character_covenant ON character (covenant_id)",
    "CREATE INDEX character_owner ON character (owner)",
    "CREATE INDEX character_portrait ON character (portrait_kind, portrait)",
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


_V2 = (
    """
    CREATE TABLE diary (
        id INTEGER PRIMARY KEY,
        change_counter INTEGER NOT NULL CHECK (change_counter >= 1),
        year INTEGER NOT NULL,
        season TEXT NOT NULL
            CHECK (season IN ('Spring', 'Summer', 'Autumn', 'Winter')),
        actor TEXT NOT NULL,
        words TEXT NOT NULL CHECK (words <> '')
    ) STRICT
    """,
)

_V3 = (
    "ALTER TABLE diary ADD COLUMN about TEXT CHECK (about IS NULL OR json_valid(about))",
    "ALTER TABLE diary ADD COLUMN as_player INTEGER NOT NULL DEFAULT 0 "
    "CHECK (as_player IN (0, 1))",
)

_V4 = (
    """
    ALTER TABLE saga
    ADD COLUMN saga_id TEXT NOT NULL DEFAULT ''
    """,
    """
    ALTER TABLE diary
    ADD COLUMN records TEXT NOT NULL DEFAULT '[]'
        CHECK (json_valid(records))
    """,
    """
    ALTER TABLE diary
    ADD COLUMN saga_changed INTEGER NOT NULL DEFAULT 0
        CHECK (saga_changed IN (0, 1))
    """,
)


def _migrate_v4(connection: Connection) -> None:
    for statement in _V4:
        connection.execute(statement)
    connection.execute(
        "UPDATE saga SET saga_id = ? WHERE saga_id = ''", (uuid.uuid4().hex,)
    )


_V5 = (
    "ALTER TABLE character ADD COLUMN sigil_holder_id TEXT REFERENCES character (id)",
    "CREATE INDEX character_sigil_holder ON character (sigil_holder_id)",
)


def _object_in(body: str) -> dict[str, object] | None:
    """The JSON object in a row's body, or None if it holds something else,
    which is left for the store's door to refuse. InvalidRecord if Python
    can't read it: SQLite takes a whole number of any length, and a damaged
    file may nest too deep."""
    try:
        fields = json.loads(body)
    except (ValueError, RecursionError) as error:
        raise InvalidRecord(f"The saga is damaged: {error}") from None
    return cast("dict[str, object]", fields) if isinstance(fields, dict) else None


def give_copy_ids(character: dict[str, Any]) -> bool:
    """Give each Virtue or Flaw in a character's JSON fields a copy id if it
    has none, and say whether any needed one. What isn't shaped as they are is
    left for the store's door to refuse."""
    held = character.get("virtues_and_flaws")
    if not isinstance(held, list):
        return False
    lacking = [
        cast("dict[str, Any]", taken)
        for taken in cast("list[object]", held)
        if isinstance(taken, dict)
        and cast("dict[str, Any]", taken).get("copy_id", "") == ""
    ]
    for taken in lacking:
        taken["copy_id"] = secrets.token_hex(16)
    return bool(lacking)


def _migrate_v6(connection: Connection) -> None:
    rows = connection.execute("SELECT id, body FROM character").fetchall()
    for record_id, body in rows:
        if (fields := _object_in(body)) is None:
            continue
        # No older Armarius wrote one, so this damage is refused before anything
        # is changed.
        held = fields.get("virtues_and_flaws")
        for taken in cast("list[object]", held) if isinstance(held, list) else ():
            if (
                isinstance(taken, dict)
                and cast("dict[str, Any]", taken).get("copy_id", "") != ""
            ):
                raise InvalidRecord(
                    "The saga is damaged: an older one holds a copy id already."
                )
        if give_copy_ids(fields):
            connection.execute(
                "UPDATE character SET body = ? WHERE id = ?",
                (json.dumps(fields, ensure_ascii=False, sort_keys=True), record_id),
            )


_V7 = (
    """
    CREATE TABLE retired_player (
        id TEXT PRIMARY KEY CHECK (id <> '')
    ) STRICT
    """,
    """
    CREATE TABLE player (
        id TEXT PRIMARY KEY CHECK (id <> ''),
        name TEXT NOT NULL CHECK (name <> ''),
        role TEXT NOT NULL CHECK (role IN ('player', 'storyguide')),
        passcode_salt TEXT,
        passcode_digest TEXT,
        CHECK ((passcode_salt IS NULL) = (passcode_digest IS NULL)),
        CHECK (passcode_salt IS NULL OR length(passcode_salt) = 32),
        CHECK (passcode_digest IS NULL OR length(passcode_digest) = 64)
    ) STRICT
    """,
    """
    CREATE TABLE device (
        id TEXT PRIMARY KEY CHECK (id <> ''),
        player_id TEXT NOT NULL REFERENCES player (id) ON DELETE CASCADE,
        credential_hash TEXT NOT NULL CHECK (length(credential_hash) = 64),
        name TEXT NOT NULL CHECK (name <> ''),
        words TEXT NOT NULL CHECK (json_valid(words)),
        host_pin TEXT NOT NULL CHECK (length(host_pin) = 64),
        last_seen REAL,
        revoked INTEGER NOT NULL DEFAULT 0 CHECK (revoked IN (0, 1)),
        UNIQUE (host_pin, credential_hash)
    ) STRICT
    """,
    "CREATE INDEX device_player ON device (player_id)",
    """
    CREATE TABLE invite (
        code_hash TEXT PRIMARY KEY CHECK (length(code_hash) = 64),
        player_id TEXT NOT NULL REFERENCES player (id) ON DELETE CASCADE,
        host_pin TEXT NOT NULL CHECK (length(host_pin) = 64),
        expires_at REAL NOT NULL
    ) STRICT
    """,
    "CREATE INDEX invite_player ON invite (player_id)",
    """
    CREATE TABLE join_request (
        id TEXT PRIMARY KEY CHECK (id <> ''),
        player_id TEXT NOT NULL REFERENCES player (id) ON DELETE CASCADE,
        credential_hash TEXT NOT NULL CHECK (length(credential_hash) = 64),
        name TEXT NOT NULL CHECK (name <> ''),
        words TEXT NOT NULL CHECK (json_valid(words)),
        host_pin TEXT NOT NULL CHECK (length(host_pin) = 64),
        state TEXT NOT NULL CHECK (state IN ('waiting', 'rejected')),
        expires_at REAL NOT NULL,
        UNIQUE (host_pin, credential_hash)
    ) STRICT
    """,
    "CREATE INDEX join_request_player ON join_request (player_id)",
    """
    CREATE TABLE passcode_request (
        player_id TEXT NOT NULL REFERENCES player (id) ON DELETE CASCADE,
        computer_id TEXT NOT NULL REFERENCES device (id) ON DELETE CASCADE,
        host_pin TEXT NOT NULL CHECK (length(host_pin) = 64),
        requested_at REAL NOT NULL,
        PRIMARY KEY (player_id, host_pin)
    ) STRICT
    """,
)


_V8 = (
    """
    CREATE TABLE saga_source (
        id TEXT PRIMARY KEY CHECK (id <> ''),
        prefix TEXT NOT NULL UNIQUE CHECK (prefix <> ''),
        title TEXT NOT NULL CHECK (title <> ''),
        abbreviation TEXT NOT NULL UNIQUE COLLATE NOCASE CHECK (abbreviation <> ''),
        in_play INTEGER NOT NULL CHECK (in_play IN (0, 1))
    ) STRICT
    """,
    """
    CREATE TABLE source_entry (
        id INTEGER PRIMARY KEY,
        source_id TEXT NOT NULL REFERENCES saga_source (id) ON DELETE CASCADE,
        entry_id TEXT NOT NULL UNIQUE CHECK (entry_id <> ''),
        entry TEXT NOT NULL CHECK (json_valid(entry)),
        delivered TEXT NOT NULL CHECK (json_valid(delivered))
    ) STRICT
    """,
    "CREATE INDEX source_entry_source ON source_entry (source_id)",
)

#: SQLite can't take NOT NULL off a column, so `source_entry` is made again.
_V9 = (
    "ALTER TABLE saga_source ADD COLUMN deleted_ids TEXT NOT NULL DEFAULT '[]' "
    "CHECK (json_valid(deleted_ids))",
    """
    CREATE TABLE source_entry_now (
        id INTEGER PRIMARY KEY,
        source_id TEXT NOT NULL REFERENCES saga_source (id) ON DELETE CASCADE,
        entry_id TEXT NOT NULL UNIQUE CHECK (entry_id <> ''),
        entry TEXT NOT NULL CHECK (json_valid(entry)),
        delivered TEXT CHECK (delivered IS NULL OR json_valid(delivered))
    ) STRICT
    """,
    "INSERT INTO source_entry_now (id, source_id, entry_id, entry, delivered) "
    "SELECT id, source_id, entry_id, entry, delivered FROM source_entry",
    "DROP TABLE source_entry",
    "ALTER TABLE source_entry_now RENAME TO source_entry",
    "CREATE INDEX source_entry_source ON source_entry (source_id)",
)


_V10 = (
    """
    CREATE TABLE storyguide_change (
        change_counter INTEGER PRIMARY KEY CHECK (change_counter >= 1),
        actor TEXT NOT NULL
    ) STRICT
    """,
)


def _backfill_saga_field(connection: Connection, field: str, default: object) -> None:
    for (body,) in connection.execute("SELECT body FROM saga").fetchall():
        fields = _object_in(body)
        if fields is not None and field not in fields:
            fields[field] = default
            connection.execute(
                "UPDATE saga SET body = ?",
                (json.dumps(fields, ensure_ascii=False, sort_keys=True),),
            )


def _migrate_v11(connection: Connection) -> None:
    _backfill_saga_field(connection, "medallions", "stained_glass")


def _migrate_v12(connection: Connection) -> None:
    _backfill_saga_field(connection, "who_rolls", "app")


#: A learned spell may be within its magus's Magical Focus. One kept without
#: saying so reads as outside it, so nothing is rewritten: the version alone
#: keeps an older Armarius from a field it can't read.
_V13: tuple[str, ...] = ()

_KEEP_ABOUT = (
    "INSERT INTO diary_about (record_id, entry_id) "
    "SELECT DISTINCT value, NEW.id FROM json_each(NEW.about) WHERE type = 'text';"
)

_V14 = (
    "CREATE INDEX diary_change_counter ON diary (change_counter)",
    """
    CREATE TABLE diary_about (
        record_id TEXT NOT NULL,
        entry_id INTEGER NOT NULL REFERENCES diary (id) ON DELETE CASCADE,
        PRIMARY KEY (record_id, entry_id)
    ) STRICT, WITHOUT ROWID
    """,
    "CREATE INDEX diary_about_entry ON diary_about (entry_id)",
    "CREATE TABLE diary_record_id (id TEXT PRIMARY KEY) STRICT, WITHOUT ROWID",
    "INSERT INTO diary_about (record_id, entry_id) "
    "SELECT DISTINCT held.value, diary.id FROM diary, json_each(diary.about) AS held "
    "WHERE held.type = 'text'",
    "INSERT INTO diary_record_id (id) "
    "SELECT DISTINCT held.value FROM diary, json_each(diary.records) AS held "
    "WHERE held.type = 'text'",
    f"""
    CREATE TRIGGER diary_entry_kept AFTER INSERT ON diary BEGIN
        {_KEEP_ABOUT}
        INSERT OR IGNORE INTO diary_record_id (id)
        SELECT value FROM json_each(NEW.records) WHERE type = 'text';
    END
    """,
    f"""
    CREATE TRIGGER diary_about_changed AFTER UPDATE OF about ON diary BEGIN
        DELETE FROM diary_about WHERE entry_id = OLD.id;
        {_KEEP_ABOUT}
    END
    """,
)


def _one_ability(rows: Sequence[AbilityXp]) -> AbilityXp:
    """All the experience of `rows`, with what was given for free counted once,
    however many gave it."""
    given = max(row.granted_xp for row in rows)
    return replace(
        rows[0],
        xp=given + sum(row.xp - row.granted_xp for row in rows),
        granted_xp=given,
        grants=tuple(dict.fromkeys(grant for row in rows for grant in row.grants)),
        specialty=next((row.specialty for row in rows if row.specialty), ""),
    )


def _one_trait(rows: Sequence[PersonalityTrait]) -> PersonalityTrait:
    """The score furthest from 0, and the higher of two as far."""
    furthest = max(rows, key=lambda row: (abs(row.score), row.score))
    return replace(rows[0], score=furthest.score)


def _one_reputation(rows: Sequence[Reputation]) -> Reputation:
    """The one with the most experience, good or bad as it is, and what the
    others say that it leaves out."""
    best = sorted(rows, key=lambda row: -row.xp)
    link = next((row for row in best if row.replaces), best[0])
    return replace(
        best[0],
        content=rows[0].content,
        reach=next((row.reach for row in best if row.reach), ""),
        replaces=link.replaces,
        replaces_type=link.replaces_type,
    )


def _replacing_none_of_its_name(held: object) -> object:
    """A character's Reputations as JSON, with none meant to replace itself in
    another case."""
    if not isinstance(held, list):
        return held
    rows: list[object] = []
    for each in cast("list[object]", held):
        if isinstance(each, dict):
            row = cast("dict[str, object]", each)
            content, replaces = row.get("content"), row.get("replaces")
            if (
                isinstance(content, str)
                and isinstance(replaces, str)
                and replaces == replaces.strip() != content
                and fold_text(replaces) == fold_text(content)
                and row.get("replaces_type") == row.get("type")
            ):
                row = {**row, "replaces": "", "replaces_type": ""}
            rows.append(row)
        else:
            rows.append(each)
    return rows


def _once[K: (AbilityXp, PersonalityTrait, Reputation)](
    kind: TypeAdapter[list[K]],
    held: object,
    spelled: Callable[[K], object],
    merge: Callable[[Sequence[K]], K],
    *,
    changed: bool = False,
) -> list[dict[str, object]] | None:
    """A list's rows as JSON, with those of one key made one. None if none are
    the same and `held` hasn't `changed`. None too if any isn't valid or two are
    `spelled` alike, for the store's door to refuse."""
    try:
        rows = kind.validate_json(json.dumps(held))
    except ValidationError:
        return None
    if len({spelled(row) for row in rows}) < len(rows):
        return None
    alike: dict[object, list[K]] = {}
    for row in rows:
        alike.setdefault(row.key, []).append(row)
    if len(alike) == len(rows) and not changed:
        return None
    return [asdict(merge(each)) for each in alike.values()]


def _merge_alike(character: dict[str, object]) -> bool:
    """Make one of each Ability, Personality Trait and Reputation that a
    character's JSON fields hold more than once, and say whether any changed."""
    known = character.get("reputations")
    alone = _replacing_none_of_its_name(known)
    merged = {
        "abilities": _once(
            TypeAdapter(list[AbilityXp]),
            character.get("abilities"),
            lambda row: (row.id, row.detail),
            _one_ability,
        ),
        "personality_traits": _once(
            TypeAdapter(list[PersonalityTrait]),
            character.get("personality_traits"),
            lambda row: row.name,
            _one_trait,
        ),
        "reputations": _once(
            TypeAdapter(list[Reputation]),
            alone,
            lambda row: (row.content, row.type),
            _one_reputation,
            changed=alone != known,
        ),
    }
    changed = {name: rows for name, rows in merged.items() if rows is not None}
    character.update(changed)
    return bool(changed)


def _migrate_v15(connection: Connection) -> None:
    rows = connection.execute("SELECT id, body FROM character").fetchall()
    for record_id, body in rows:
        fields = _object_in(body)
        if fields is not None and _merge_alike(fields):
            connection.execute(
                "UPDATE character SET body = ? WHERE id = ?",
                (json.dumps(fields, ensure_ascii=False, sort_keys=True), record_id),
            )


def _date_table(table: str) -> tuple[str, ...]:
    """Statements that give `table` a Saga date in place of its season. They
    change it where it stands, since a table made afresh would lose the
    triggers and links the old one has."""
    months = " ".join(
        f"WHEN '{season}' THEN {month}" for season, month in FIRST_MONTHS.items()
    )
    return (
        f"ALTER TABLE {table} ADD COLUMN month INTEGER NOT NULL DEFAULT 1 "
        "CHECK (month BETWEEN 1 AND 12)",
        f"ALTER TABLE {table} ADD COLUMN day INTEGER NOT NULL DEFAULT 1 "
        "CHECK (day BETWEEN 1 AND 31)",
        f"ALTER TABLE {table} ADD COLUMN night INTEGER NOT NULL DEFAULT 0 "
        "CHECK (night IN (0, 1))",
        f"UPDATE {table} SET month = CASE season {months} END, "
        f"year = min(max(year, {FIRST_YEAR}), {LAST_YEAR})",
        f"ALTER TABLE {table} DROP COLUMN season",
    )


_V16 = (*_date_table("saga"), *_date_table("diary"))


def _migrate_v16(connection: Connection) -> None:
    for table in ("covenant", "character"):
        rows = connection.execute(f"SELECT id, body FROM {table}").fetchall()
        for record_id, body in rows:
            fields = _object_in(body)
            if fields is not None and date_secrets(fields, found_in="saga"):
                connection.execute(
                    f"UPDATE {table} SET body = ? WHERE id = ?",
                    (json.dumps(fields, ensure_ascii=False, sort_keys=True), record_id),
                )
    for (body,) in connection.execute("SELECT body FROM saga").fetchall():
        if (fields := _object_in(body)) is not None:
            refuse_dated(fields, "date", found_in="saga")
    _statements(_V16)(connection)


_V17 = ("ALTER TABLE saga ADD COLUMN undoable_at INTEGER CHECK (undoable_at >= 0)",)


def _migrate_v18(connection: Connection) -> None:
    for record_id, body in connection.execute(
        "SELECT id, body FROM character"
    ).fetchall():
        fields = _object_in(body)
        if fields is not None and drop_typed_gear(fields):
            connection.execute(
                "UPDATE character SET body = ? WHERE id = ?",
                (json.dumps(fields, ensure_ascii=False, sort_keys=True), record_id),
            )


#: A character may be tired. One kept without saying so reads as fresh, so
#: nothing is rewritten: the version alone keeps an older Armarius from fields
#: it can't read.
_V19: tuple[str, ...] = ()

#: A character may have Conditions. One kept without any reads as having none,
#: so nothing is rewritten: the version alone keeps an older Armarius from a
#: field it can't read.
_V20: tuple[str, ...] = ()

#: A character may be wounded, or dead. One kept without saying so reads as
#: unhurt, so nothing is rewritten: the version alone keeps an older Armarius
#: from fields it can't read.
_V21: tuple[str, ...] = ()

_V22 = (
    """CREATE TABLE calendar_entry (
        id TEXT PRIMARY KEY,
        kind TEXT NOT NULL DEFAULT 'calendar_entry' CHECK (kind = 'calendar_entry'),
        body TEXT NOT NULL CHECK (json_valid(body)),
        FOREIGN KEY (id, kind) REFERENCES record (id, kind) ON DELETE CASCADE
    ) STRICT""",
)

#: An entry from before this was kept has the readers it had: its words alone
#: can't say that everyone may read it.
_V23 = (
    "ALTER TABLE diary ADD COLUMN read_by_all INTEGER NOT NULL DEFAULT 0 "
    "CHECK (read_by_all IN (0, 1))",
)

#: A character's wounds may have a medic or magical aid. One kept without any
#: reads as having none, so nothing is rewritten: the version alone keeps an
#: older Armarius from fields it can't read.
_V24: tuple[str, ...] = ()

#: A character may keep how they sleep tonight, their Reserves of Strength and an
#: aggravated Lingering Injury. As with `_V24`, nothing is rewritten.
_V25: tuple[str, ...] = ()

_V26 = (
    """CREATE TABLE place (
        id TEXT PRIMARY KEY,
        kind TEXT NOT NULL DEFAULT 'place' CHECK (kind = 'place'),
        parent_id TEXT REFERENCES place (id),
        body TEXT NOT NULL CHECK (json_valid(body)),
        FOREIGN KEY (id, kind) REFERENCES record (id, kind) ON DELETE CASCADE
    ) STRICT""",
    "CREATE INDEX place_parent ON place (parent_id)",
    "ALTER TABLE covenant ADD COLUMN place_id TEXT REFERENCES place (id)",
    "CREATE INDEX covenant_place ON covenant (place_id)",
)


def _migrate_v26(connection: Connection) -> None:
    """Every covenant stands on a Place, so each is given one."""
    _statements(_V26)(connection)
    rows = connection.execute(
        "SELECT id, body, changed_at FROM covenant JOIN record USING (id)"
    ).fetchall()
    for covenant_id, body, changed_at in rows:
        fields = _object_in(body)
        if fields is None:
            continue
        place = place_for(fields)
        place_id = place.pop("id")
        connection.execute(
            "INSERT INTO record (id, kind, version, changed_at) "
            "VALUES (?, 'place', 1, ?)",
            (place_id, changed_at),
        )
        connection.execute(
            "INSERT INTO place (id, body) VALUES (?, ?)",
            (place_id, json.dumps(place, ensure_ascii=False, sort_keys=True)),
        )
        connection.execute(
            "UPDATE covenant SET place_id = ? WHERE id = ?", (place_id, covenant_id)
        )


#: A saga may keep how much each kind of day changes its auras. The version
#: keeps an Armarius that can't read them from opening it. A saga that holds
#: none has no changes, so nothing is rewritten.
_V27: tuple[str, ...] = ()


def _migrate_v28(connection: Connection) -> None:
    """Say how each event recurs, and call the `named_day` an aura is rated for
    an `event`. What `recurring_events.py` can't convert stays as it is."""
    for table, change in (
        ("calendar_entry", name_recurrence),
        ("place", name_rated_events),
    ):
        rows = connection.execute(f"SELECT id, body FROM {table}").fetchall()
        for record_id, body in rows:
            fields = _object_in(body)
            if fields is not None and change(fields):
                connection.execute(
                    f"UPDATE {table} SET body = ? WHERE id = ?",
                    (json.dumps(fields, ensure_ascii=False, sort_keys=True), record_id),
                )
    for row_id, *copies in connection.execute(
        "SELECT id, entry, delivered FROM source_entry"
    ).fetchall():
        now = [None if copy is None else event_text(copy) for copy in copies]
        if now != copies:
            connection.execute(
                "UPDATE source_entry SET entry = ?, delivered = ? WHERE id = ?",
                (*now, row_id),
            )


#: A character may have raw vis. One kept without any reads as having none, so
#: nothing is rewritten: the version alone keeps an older Armarius from a field
#: it can't read.
_V29: tuple[str, ...] = ()

#: One plan for each season of a character's. `book_id` links to nothing until
#: the saga keeps books.
_V30 = (
    """CREATE TABLE season_plan (
        id TEXT PRIMARY KEY,
        kind TEXT NOT NULL DEFAULT 'season_plan' CHECK (kind = 'season_plan'),
        character_id TEXT NOT NULL REFERENCES character (id),
        year INTEGER NOT NULL,
        season TEXT NOT NULL,
        place_id TEXT REFERENCES place (id),
        teacher_id TEXT REFERENCES character (id),
        book_id TEXT,
        body TEXT NOT NULL CHECK (json_valid(body)),
        UNIQUE (character_id, year, season),
        FOREIGN KEY (id, kind) REFERENCES record (id, kind) ON DELETE CASCADE
    ) STRICT""",
    "CREATE INDEX season_plan_season ON season_plan (year, season)",
    "CREATE INDEX season_plan_place ON season_plan (place_id)",
    "CREATE INDEX season_plan_teacher ON season_plan (teacher_id)",
)

#: A character may have a count of tainted vis used, and keep what a Hunger for
#: vis did to them. As with `_V29`, nothing is rewritten.
_V31: tuple[str, ...] = ()

#: A character may have days spent hurt. One kept without any reads as having
#: none, as with `_V29`.
_V32: tuple[str, ...] = ()

#: A character may keep the last season they rolled for living outside the aura
#: they are bound to. One saved before this has none, and is read so.
_V33: tuple[str, ...] = ()

#: A Season plan may be of a lesson, and says whether its teacher's Parma Magica
#: covers the students. One saved before this has no teacher, and reads as covering.
_V34: tuple[str, ...] = ()

#: The saga keeps books, so a Season plan's book is now a link to one. No plan
#: from before this can have named any.
_V35 = (
    """CREATE TABLE book (
        id TEXT PRIMARY KEY,
        kind TEXT NOT NULL DEFAULT 'book' CHECK (kind = 'book'),
        character_id TEXT REFERENCES character (id),
        covenant_id TEXT REFERENCES covenant (id),
        author_id TEXT REFERENCES character (id),
        body TEXT NOT NULL CHECK (json_valid(body)),
        CHECK ((character_id IS NULL) <> (covenant_id IS NULL)),
        FOREIGN KEY (id, kind) REFERENCES record (id, kind) ON DELETE CASCADE
    ) STRICT""",
    "CREATE INDEX book_character ON book (character_id)",
    "CREATE INDEX book_covenant ON book (covenant_id)",
    "CREATE INDEX book_author ON book (author_id)",
    "ALTER TABLE season_plan DROP COLUMN book_id",
    "ALTER TABLE season_plan ADD COLUMN book_id TEXT REFERENCES book (id)",
    "CREATE INDEX season_plan_book ON season_plan (book_id)",
)

#: A magus may have a parens. One saved before this has none.
_V36 = (
    "ALTER TABLE character ADD COLUMN parens_id TEXT REFERENCES character (id)",
    "CREATE INDEX character_parens ON character (parens_id)",
)


def _migrate_v37(connection: Connection) -> None:
    """A Season plan keeps how many of its days away were settled with it. A saga
    may also have defaults of its own, and one without is read as having none."""
    for plan_id, body in connection.execute(
        "SELECT id, body FROM season_plan"
    ).fetchall():
        fields = _object_in(body)
        if fields is not None and settle_days(fields):
            connection.execute(
                "UPDATE season_plan SET body = ? WHERE id = ?",
                (json.dumps(fields, ensure_ascii=False, sort_keys=True), plan_id),
            )


#: Who was told of what, apart from the records themselves: putting a season
#: back replaces every record, and nobody forgets a name by it. So `record_id` is
#: no foreign key, and a row outlives its record in case that is put back.
_V38 = (
    """CREATE TABLE disclosure (
        record_id TEXT NOT NULL CHECK (record_id <> ''),
        player_id TEXT NOT NULL CHECK (player_id <> ''),
        degree TEXT NOT NULL CHECK (degree <> ''),
        PRIMARY KEY (record_id, player_id)
    ) STRICT""",
)

#: A character may have Goals. One kept without any reads as having none, as with
#: `_V29`.
_V39: tuple[str, ...] = ()

_READER_OF = (
    "CASE WHEN {row}.read_by_all THEN '' "
    "WHEN {row}.as_player THEN nullif({row}.actor, '') END"
)
_KEEP_ABOUT_AND_READER = (
    "INSERT INTO diary_about (record_id, entry_id, reader) "
    f"SELECT DISTINCT value, NEW.id, {_READER_OF.format(row='NEW')} "
    "FROM json_each(NEW.about) WHERE type = 'text';"
)

_V40 = (
    "DROP TRIGGER diary_entry_kept",
    "DROP TRIGGER diary_about_changed",
    """
    CREATE TABLE diary_about_read (
        record_id TEXT NOT NULL,
        entry_id INTEGER NOT NULL REFERENCES diary (id) ON DELETE CASCADE,
        reader TEXT,
        PRIMARY KEY (record_id, entry_id)
    ) STRICT, WITHOUT ROWID
    """,
    "INSERT INTO diary_about_read (record_id, entry_id, reader) "
    f"SELECT record_id, entry_id, {_READER_OF.format(row='diary')} "
    "FROM diary_about JOIN diary ON id = entry_id",
    "DROP TABLE diary_about",
    "ALTER TABLE diary_about_read RENAME TO diary_about",
    "CREATE INDEX diary_about_entry ON diary_about (entry_id)",
    "CREATE INDEX diary_about_reader ON diary_about (record_id, reader, entry_id)",
    f"""
    CREATE TRIGGER diary_entry_kept AFTER INSERT ON diary BEGIN
        {_KEEP_ABOUT_AND_READER}
        INSERT OR IGNORE INTO diary_record_id (id)
        SELECT value FROM json_each(NEW.records) WHERE type = 'text';
    END
    """,
    f"""
    CREATE TRIGGER diary_about_changed
    AFTER UPDATE OF about, actor, as_player, read_by_all ON diary BEGIN
        DELETE FROM diary_about WHERE entry_id = OLD.id;
        {_KEEP_ABOUT_AND_READER}
    END
    """,
)

#: A book still being written or copied keeps who is at it, and a Season plan the
#: book it makes. Neither has any in a saga that is brought up to this.
_V41 = (
    "ALTER TABLE book ADD COLUMN maker_id TEXT REFERENCES character (id)",
    "CREATE INDEX book_maker ON book (maker_id)",
    "ALTER TABLE season_plan ADD COLUMN making_id TEXT REFERENCES book (id)",
    "CREATE INDEX season_plan_making ON season_plan (making_id)",
)

_KEEP_ABOUT_AND_READERS = """
    INSERT INTO diary_about (record_id, entry_id, reader)
    SELECT DISTINCT each.value, NEW.id, CASE
        WHEN NEW.read_by_all THEN ''
        WHEN NEW.for_players THEN (
            SELECT json_group_array(value ORDER BY value) FROM (
                SELECT value FROM json_each(NEW.about) WHERE type = 'text'
                UNION SELECT value FROM json_each(NEW.named) WHERE type = 'text'
            ) WHERE value <> each.value
        )
        -- An id that could pass for such a list is nobody's.
        WHEN NEW.kind IS NULL AND NEW.as_player AND NEW.actor NOT LIKE '[%'
        THEN nullif(NEW.actor, '')
    END FROM json_each(NEW.about) AS each WHERE each.type = 'text';
"""

_V42 = (
    "DROP TRIGGER diary_entry_kept",
    "DROP TRIGGER diary_about_changed",
    "UPDATE diary_about SET reader = NULL WHERE reader LIKE '[%'",
    "ALTER TABLE diary ADD COLUMN kind TEXT CHECK (kind <> '')",
    "ALTER TABLE diary ADD COLUMN named TEXT NOT NULL DEFAULT '[]' "
    "CHECK (json_valid(named))",
    "ALTER TABLE diary ADD COLUMN for_players INTEGER NOT NULL DEFAULT 0 "
    "CHECK (for_players IN (0, 1))",
    "ALTER TABLE diary ADD COLUMN named_known_to TEXT "
    "CHECK (json_valid(named_known_to))",
    "ALTER TABLE diary ADD COLUMN source_ids TEXT "
    "CHECK (json_valid(source_ids) AND json_array_length(source_ids) > 0)",
    "ALTER TABLE diary ADD COLUMN unnamed_words TEXT CHECK (trim(unnamed_words) <> '')",
    "ALTER TABLE diary ADD COLUMN player_knew INTEGER NOT NULL DEFAULT 0 "
    "CHECK (player_knew IN (0, 1))",
    "ALTER TABLE diary ADD COLUMN source_known_to TEXT "
    "CHECK (json_valid(source_known_to))",
    "ALTER TABLE diary ADD COLUMN activity TEXT",
    "ALTER TABLE diary ADD COLUMN undone INTEGER NOT NULL DEFAULT 0 "
    "CHECK (undone IN (0, 1))",
    "ALTER TABLE diary ADD COLUMN longer_text TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE diary ADD COLUMN version INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE diary ADD COLUMN edited INTEGER NOT NULL DEFAULT 0 "
    "CHECK (edited IN (0, 1))",
    "ALTER TABLE diary ADD COLUMN removed_at INTEGER",
    "ALTER TABLE diary ADD COLUMN removed_by TEXT",
    "ALTER TABLE diary ADD COLUMN removed_as_player INTEGER NOT NULL DEFAULT 0 "
    "CHECK (removed_as_player IN (0, 1))",
    f"""
    CREATE TRIGGER diary_entry_kept AFTER INSERT ON diary BEGIN
        {_KEEP_ABOUT_AND_READERS}
        INSERT OR IGNORE INTO diary_record_id (id)
        SELECT value FROM json_each(NEW.records) WHERE type = 'text'
        UNION SELECT value FROM json_each(NEW.named) WHERE type = 'text'
        UNION SELECT value FROM json_each(NEW.source_ids) WHERE type = 'text';
    END
    """,
    f"""
    CREATE TRIGGER diary_about_changed
    AFTER UPDATE OF about, named, actor, as_player, read_by_all, kind, for_players
    ON diary BEGIN
        DELETE FROM diary_about WHERE entry_id = OLD.id;
        {_KEEP_ABOUT_AND_READERS}
    END
    """,
)

#: What a season goes to may say which Arts Secondary Insight adds to and whether
#: the Art read of is present, and its plan whether it may pass a score they would
#: stop at. One saved before this says none of them, and is read so, as with `_V29`.
_V43: tuple[str, ...] = ()

#: The saga keeps requests to be taught. None from before this has any.
_V44 = (
    """CREATE TABLE teaching_request (
        id TEXT PRIMARY KEY,
        kind TEXT NOT NULL DEFAULT 'teaching_request'
            CHECK (kind = 'teaching_request'),
        student_id TEXT NOT NULL REFERENCES character (id),
        teacher_id TEXT REFERENCES character (id),
        year INTEGER NOT NULL,
        season TEXT NOT NULL,
        body TEXT NOT NULL CHECK (json_valid(body)),
        FOREIGN KEY (id, kind) REFERENCES record (id, kind) ON DELETE CASCADE
    ) STRICT""",
    "CREATE INDEX teaching_request_student ON teaching_request (student_id)",
    "CREATE INDEX teaching_request_teacher ON teaching_request (teacher_id)",
)

#: A Season plan may have a Source Quality its storyguide gave. One kept without it
#: reads as having none, as with `_V29`.
_V45: tuple[str, ...] = ()

#: An entry somebody typed has an id of its own, which says nothing of the others.
_V46 = (
    "ALTER TABLE diary ADD COLUMN typed_id TEXT",
    "ALTER TABLE diary ADD COLUMN brief TEXT CHECK (json_valid(brief))",
    "UPDATE diary SET typed_id = lower(hex(randomblob(16))), version = 1 "
    "WHERE kind = 'typed'",
    "CREATE UNIQUE INDEX diary_typed_id ON diary (typed_id) WHERE typed_id IS NOT NULL",
    "CREATE INDEX diary_typed ON diary (about, removed_at) WHERE typed_id IS NOT NULL",
)

#: A season's plan may be to study vis, from lots it names. An older plan says none.
_V47: tuple[str, ...] = ()

#: A character may have an age from which the seasons before play are planned, and
#: a Season plan a typed teacher or book. One kept without them reads as having
#: none, as with `_V29`.
_V48: tuple[str, ...] = ()

#: A season before play may open a character's Arts, teach them spells or go to help
#: in a laboratory, have a stress die typed for the raw vis they study, or keep what
#: a parens since deleted gave. A character may have lower scores for a year they
#: taught in. An older saga says none of it.
_V49: tuple[str, ...] = ()

#: A tractatus may be unfinished, with what has been put toward it so far. One kept
#: before this is finished.
_V50: tuple[str, ...] = ()

MIGRATIONS: tuple[Migration, ...] = (
    _statements(_V1),
    _statements(_V2),
    _statements(_V3),
    _migrate_v4,
    _statements(_V5),
    _migrate_v6,
    _statements(_V7),
    _statements(_V8),
    _statements(_V9),
    _statements(_V10),
    _migrate_v11,
    _migrate_v12,
    _statements(_V13),
    _statements(_V14),
    _migrate_v15,
    _migrate_v16,
    _statements(_V17),
    _migrate_v18,
    _statements(_V19),
    _statements(_V20),
    _statements(_V21),
    _statements(_V22),
    _statements(_V23),
    _statements(_V24),
    _statements(_V25),
    _migrate_v26,
    _statements(_V27),
    _migrate_v28,
    _statements(_V29),
    _statements(_V30),
    _statements(_V31),
    _statements(_V32),
    _statements(_V33),
    _statements(_V34),
    _statements(_V35),
    _statements(_V36),
    _migrate_v37,
    _statements(_V38),
    _statements(_V39),
    _statements(_V40),
    _statements(_V41),
    _statements(_V42),
    _statements(_V43),
    _statements(_V44),
    _statements(_V45),
    _statements(_V46),
    _statements(_V47),
    _statements(_V48),
    _statements(_V49),
    _statements(_V50),
)
