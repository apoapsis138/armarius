"""Saved Remote seats Repository in the `.armarius` SQLite saga file.

Pattern: Repository. Reads and writes Players, Device credential hashes,
unused Invite code hashes, join requests and passcode requests through the
single writer's connection without bumping `saga.change_counter` or writing
Diary entries, so Undo Advance never rolls them back or warns over them.
"""

from __future__ import annotations

import json
import math
import re
import secrets
from collections.abc import Generator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from sqlite3 import Connection
from typing import Literal, Self, cast, get_args

from ..records import (
    MAX_SEAT_NAME_LENGTH,
    NOT_PLAYER_IDS,
    Record,
    Role,
    check_plain_id,
    choices_text,
    owner_of,
)
from . import boundary
from . import kinds as store_kinds
from .errors import InvalidRecord, LinkError, MissingRecord, UnreadableSaga
from .kinds import Kind
from .reader import open_reader, read_snapshot, readable
from .schema import MIGRATIONS

JoinRequestState = Literal["waiting", "rejected"]

_HEX32 = re.compile(r"^[0-9a-f]{32}$")
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_NO_PLAYER = "That player is no longer in the saga."


def _check_plain(value: str, what: str) -> str:
    try:
        return check_plain_id(value, what)
    except ValueError as error:
        raise InvalidRecord(str(error)) from None


def _check_player_id(value: str) -> str:
    if value in NOT_PLAYER_IDS:
        raise InvalidRecord(f"A Player id can't be {value!r}.")
    return _check_plain(value, "player id")


def _check_name(value: str, what: str) -> str:
    if (
        not value
        or value != value.strip()
        or len(value) > MAX_SEAT_NAME_LENGTH
        or any(ord(ch) < 32 or ord(ch) == 127 for ch in value)
    ):
        raise InvalidRecord(f"{what} must be one short line of plain text.")
    return value


def _drop_request(conn: Connection, request: SavedPasscodeRequest) -> None:
    """Drop that very request, so one made since in its place is left."""
    dropped = conn.execute(
        "DELETE FROM passcode_request WHERE player_id = ? AND host_pin = ? "
        "AND computer_id = ? AND requested_at = ?",
        (
            request.player_id,
            request.host_pin,
            request.computer_id,
            request.requested_at,
        ),
    ).rowcount
    if not dropped:
        raise MissingRecord("That ask for a new passcode is no longer waiting.")


def _check_hex(value: str, pattern: re.Pattern[str], what: str) -> str:
    if not pattern.fullmatch(value):
        raise InvalidRecord(f"{what} has an invalid format.")
    return value


def _check_words(words: tuple[str, ...]) -> tuple[str, ...]:
    if len(words) != 3 or not all(w and w == w.strip() for w in words):
        raise InvalidRecord("Verification words must be three non-empty words.")
    return words


def _check_timestamp(value: float, what: str) -> float:
    if isinstance(value, bool) or not math.isfinite(value):
        raise InvalidRecord(f"{what} must be a finite timestamp.")
    return float(value)


def _parse_words(raw: str, path: Path) -> tuple[str, ...]:
    try:
        parsed: object = json.loads(raw)
    except ValueError:
        raise UnreadableSaga(f"Saved seat words in {path.name} are damaged.") from None
    if not isinstance(parsed, list):
        raise UnreadableSaga(f"Saved seat words in {path.name} are damaged.")
    items = cast(list[object], parsed)
    if len(items) != 3 or not all(isinstance(item, str) and item for item in items):
        raise UnreadableSaga(f"Saved seat words in {path.name} are damaged.")
    return tuple(cast(list[str], items))


@dataclass(frozen=True, slots=True)
class SavedPlayer:
    """A saved Player row in the saga file."""

    id: str
    name: str
    role: Role
    passcode_salt: str | None = None
    passcode_digest: str | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        _check_player_id(self.id)
        _check_name(self.name, "Player name")
        boundary.check_role(self.role)
        if (self.passcode_salt is None) != (self.passcode_digest is None):
            raise InvalidRecord("Passcode salt and digest must both be set or absent.")
        if self.passcode_salt is not None:
            _check_hex(self.passcode_salt, _HEX32, "Passcode salt")
        if self.passcode_digest is not None:
            _check_hex(self.passcode_digest, _HEX64, "Passcode digest")


@dataclass(frozen=True, slots=True)
class SavedDevice:
    """An approved (or revoked) computer's Device credential hash in the saga."""

    id: str
    player_id: str
    credential_hash: str = field(repr=False)
    name: str
    words: tuple[str, ...]
    host_pin: str
    last_seen: float | None = None
    revoked: bool = False

    def __post_init__(self) -> None:
        _check_plain(self.id, "device id")
        _check_player_id(self.player_id)
        _check_hex(self.credential_hash, _HEX64, "Device credential hash")
        _check_name(self.name, "Computer name")
        _check_words(self.words)
        _check_hex(self.host_pin, _HEX64, "Host pin")
        if self.last_seen is not None:
            _check_timestamp(self.last_seen, "last_seen")


@dataclass(frozen=True, slots=True)
class SavedInvite:
    """An unused Invite stored by the SHA-256 of its code."""

    code_hash: str = field(repr=False)
    player_id: str
    host_pin: str
    expires_at: float

    def __post_init__(self) -> None:
        _check_hex(self.code_hash, _HEX64, "Invite code hash")
        _check_player_id(self.player_id)
        _check_hex(self.host_pin, _HEX64, "Host pin")
        _check_timestamp(self.expires_at, "expires_at")


@dataclass(frozen=True, slots=True)
class SavedJoinRequest:
    """A waiting or rejected computer asking to join under an Invite."""

    id: str
    player_id: str
    credential_hash: str = field(repr=False)
    name: str
    words: tuple[str, ...]
    host_pin: str
    state: JoinRequestState
    expires_at: float

    def __post_init__(self) -> None:
        _check_plain(self.id, "join request id")
        _check_player_id(self.player_id)
        _check_hex(self.credential_hash, _HEX64, "Device credential hash")
        _check_name(self.name, "Computer name")
        _check_words(self.words)
        _check_hex(self.host_pin, _HEX64, "Host pin")
        if self.state not in get_args(JoinRequestState):
            raise InvalidRecord(
                f"Join request state must be {choices_text(JoinRequestState)}."
            )
        _check_timestamp(self.expires_at, "expires_at")


@dataclass(frozen=True, slots=True)
class SavedPasscodeRequest:
    """A forgotten-passcode request awaiting the storyguide."""

    player_id: str
    computer_id: str
    host_pin: str
    requested_at: float

    def __post_init__(self) -> None:
        _check_player_id(self.player_id)
        _check_plain(self.computer_id, "device id")
        _check_hex(self.host_pin, _HEX64, "Host pin")
        _check_timestamp(self.requested_at, "requested_at")


@dataclass(frozen=True, slots=True)
class RevokedDevice:
    """Result of marking one saved device revoked in the saga file."""

    player_id: str
    role: Role
    has_remaining: bool
    cleared_reset: bool


@dataclass(frozen=True, slots=True)
class SavedSeatsState:
    """Snapshot of the active saved-seat tables (retired Player ids are read
    separately via `retired_players()`)."""

    players: tuple[SavedPlayer, ...]
    devices: tuple[SavedDevice, ...]
    invites: tuple[SavedInvite, ...]
    join_requests: tuple[SavedJoinRequest, ...]
    passcode_requests: tuple[SavedPasscodeRequest, ...]


def player_reference_problem(
    record: Record,
    retired: frozenset[str],
    roles: Mapping[str, str],
    *,
    check_storyguide: bool = True,
    check_owner: bool = True,
) -> str | None:
    """Plain-English refusal if `record` names a removed Player or a demoted
    storyguide, or None when its Player references are valid."""
    if check_storyguide and record.storyguide_id:
        if record.storyguide_id in retired:
            return "That storyguide has been removed."
        if roles.get(record.storyguide_id) == "player":
            return "That Player is no longer a storyguide."
    if check_owner and (owner := owner_of(record)) and owner in retired:
        return "That Player has been removed."
    return None


def _field_expr(kind: Kind[Record], field_name: str) -> str | None:
    """SQL predicate matching `field_name` on `kind`'s table, or None if
    `kind` does not carry that field."""
    if field_name not in kind.record.__dataclass_fields__:
        return None
    if field_name in kind.columns:
        return f"{field_name} = ?"
    return f"json_extract(body, '$.{field_name}') = ?"


def _record_reference_selects(
    kinds: Sequence[Kind[Record]], field_names: tuple[str, ...]
) -> tuple[list[str], int]:
    """`SELECT 1` branches across every registered record table carrying any
    of `field_names`, plus the total placeholder count."""
    selects: list[str] = []
    params = 0
    for kind in kinds:
        exprs = [
            expr
            for name in field_names
            if (expr := _field_expr(kind, name)) is not None
        ]
        if exprs:
            selects.append(f"SELECT 1 FROM {kind.name} WHERE {' OR '.join(exprs)}")
            params += len(exprs)
    return selects, params


def _load_players(connection: Connection, path: Path) -> tuple[SavedPlayer, ...]:
    """Saved Players ordered by id."""
    with readable(path):
        rows = connection.execute(
            "SELECT id, name, role, passcode_salt, passcode_digest "
            "FROM player ORDER BY id"
        ).fetchall()
    return tuple(
        SavedPlayer(
            id=row[0],
            name=row[1],
            role=boundary.check_role(row[2]),
            passcode_salt=row[3],
            passcode_digest=row[4],
        )
        for row in rows
    )


def _load_seats(connection: Connection, path: Path) -> SavedSeatsState:
    """Active saved-seat tables, with devices, Invites and join requests in
    insertion order and Players and passcode requests ordered by id."""
    players = _load_players(connection, path)
    with readable(path):
        device_rows = connection.execute(
            "SELECT id, player_id, credential_hash, name, words, host_pin, "
            "last_seen, revoked FROM device ORDER BY rowid"
        ).fetchall()
        invite_rows = connection.execute(
            "SELECT code_hash, player_id, host_pin, expires_at "
            "FROM invite ORDER BY rowid"
        ).fetchall()
        request_rows = connection.execute(
            "SELECT id, player_id, credential_hash, name, words, host_pin, "
            "state, expires_at FROM join_request ORDER BY rowid"
        ).fetchall()
        reset_rows = connection.execute(
            "SELECT player_id, computer_id, host_pin, requested_at "
            "FROM passcode_request ORDER BY player_id, host_pin"
        ).fetchall()
    return SavedSeatsState(
        players=players,
        devices=tuple(
            SavedDevice(
                id=row[0],
                player_id=row[1],
                credential_hash=row[2],
                name=row[3],
                words=_parse_words(row[4], path),
                host_pin=row[5],
                last_seen=row[6],
                revoked=bool(row[7]),
            )
            for row in device_rows
        ),
        invites=tuple(
            SavedInvite(
                code_hash=row[0],
                player_id=row[1],
                host_pin=row[2],
                expires_at=row[3],
            )
            for row in invite_rows
        ),
        join_requests=tuple(
            SavedJoinRequest(
                id=row[0],
                player_id=row[1],
                credential_hash=row[2],
                name=row[3],
                words=_parse_words(row[4], path),
                host_pin=row[5],
                state=cast(JoinRequestState, row[6]),
                expires_at=row[7],
            )
            for row in request_rows
        ),
        passcode_requests=tuple(
            SavedPasscodeRequest(
                player_id=row[0],
                computer_id=row[1],
                host_pin=row[2],
                requested_at=row[3],
            )
            for row in reset_rows
        ),
    )


class SeatAuthReads:
    """Read-only access to saved Remote-seat authentication tables (Players
    with passcode hashes, Device credential hashes, Invites, join requests
    and passcode requests), segregated from `SagaReads`."""

    def __init__(self, connection: Connection, path: Path) -> None:
        self._connection = connection
        self._path = path

    @contextmanager
    def snapshot(self) -> Generator[None]:
        """Every read inside sees one consistent SQLite commit."""
        with read_snapshot(self._connection, self._path):
            yield

    def saved_players(self) -> tuple[SavedPlayer, ...]:
        """Every Player saved in the saga file, including passcode hashes,
        ordered by id."""
        return _load_players(self._connection, self._path)

    def saved_seats(self) -> SavedSeatsState:
        """Active saved Remote-seat tables in the saga file, read from one
        consistent snapshot (retired Player ids live on `SagaReads`)."""
        with self.snapshot():
            return _load_seats(self._connection, self._path)


class SeatAuthReader(SeatAuthReads):
    """A read-only connection for seat authentication tables, safe beside
    the single writer."""

    @classmethod
    def open(cls, path: Path) -> SeatAuthReader:
        """Open `path` read-only for seat authentication reads. NotASaga,
        NewerSaga or StoreError as for `SagaReader.open`."""
        return cls(open_reader(path, len(MIGRATIONS)), path)

    def close(self) -> None:
        self._connection.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


class SeatRepository(SeatAuthReads):
    """Reads and writes saved-seat tables inside one writer's connection without
    moving `saga.change_counter` or touching game-state tables."""

    def load(self) -> SavedSeatsState:
        return self.saved_seats()

    @contextmanager
    def _write(self) -> Generator[Connection]:
        with readable(self._path, done="written"):
            self._connection.execute("BEGIN IMMEDIATE")
            try:
                yield self._connection
                self._connection.execute("COMMIT")
            except BaseException:
                if self._connection.in_transaction:
                    self._connection.execute("ROLLBACK")
                raise

    def _player_id_used(self, conn: Connection, candidate: str) -> bool:
        base = [
            "SELECT 1 FROM player WHERE id = ?",
            "SELECT 1 FROM retired_player WHERE id = ?",
            "SELECT 1 FROM diary WHERE actor = ?",
            "SELECT 1 FROM diary WHERE removed_by = ?",
            "SELECT 1 FROM disclosure WHERE player_id = ?",
            *(
                f"SELECT 1 FROM diary, json_each({who_knew}) WHERE value = ?"
                for who_knew in ("named_known_to", "source_known_to")
            ),
        ]
        record_selects, record_params = _record_reference_selects(
            store_kinds.KINDS, ("owner", "storyguide_id")
        )
        sql = " UNION ALL ".join([*base, *record_selects]) + " LIMIT 1"
        row = conn.execute(sql, (candidate,) * (len(base) + record_params)).fetchone()
        return row is not None

    def _mint_player_id(self, conn: Connection) -> str:
        while True:
            candidate = f"player-{secrets.token_hex(12)}"
            if not self._player_id_used(conn, candidate):
                return candidate

    def _is_referenced(
        self, conn: Connection, player_id: str, field_names: tuple[str, ...]
    ) -> bool:
        selects, count = _record_reference_selects(store_kinds.KINDS, field_names)
        if not selects:
            return False
        sql = " UNION ALL ".join(selects) + " LIMIT 1"
        return conn.execute(sql, (player_id,) * count).fetchone() is not None

    def _is_referenced_as_storyguide(self, conn: Connection, player_id: str) -> bool:
        return self._is_referenced(conn, player_id, ("storyguide_id",))

    def _is_referenced_by_record(self, conn: Connection, player_id: str) -> bool:
        return self._is_referenced(conn, player_id, ("storyguide_id", "owner"))

    def _sweep_expired(self, conn: Connection, host_pin: str, now: float) -> None:
        conn.execute(
            "DELETE FROM invite WHERE host_pin = ? AND expires_at <= ?",
            (host_pin, now),
        )
        conn.execute(
            "DELETE FROM join_request WHERE host_pin = ? AND expires_at <= ?",
            (host_pin, now),
        )

    def _insert_player(self, conn: Connection, player: SavedPlayer) -> SavedPlayer:
        conn.execute(
            "INSERT INTO player (id, name, role, passcode_salt, passcode_digest) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                player.id,
                player.name,
                player.role,
                player.passcode_salt,
                player.passcode_digest,
            ),
        )
        return player

    def create_player(
        self,
        name: str,
        role: Role,
        passcode_salt: str | None = None,
        passcode_digest: str | None = None,
    ) -> SavedPlayer:
        """Create a Player with a fresh writer-minted never-reused id."""
        _check_name(name, "Player name")
        boundary.check_role(role)
        with self._write() as conn:
            player_id = self._mint_player_id(conn)
            player = SavedPlayer(
                id=player_id,
                name=name,
                role=role,
                passcode_salt=passcode_salt,
                passcode_digest=passcode_digest,
            )
            return self._insert_player(conn, player)

    def add_player(self, player: SavedPlayer) -> SavedPlayer:
        """Store a Player with a known id (for imports or seeded sagas),
        refusing any live or previously deleted id."""
        with self._write() as conn:
            retired = conn.execute(
                "SELECT 1 FROM retired_player WHERE id = ?", (player.id,)
            ).fetchone()
            if retired is not None:
                raise InvalidRecord("That Player id was removed and cannot be reused.")
            existing = conn.execute(
                "SELECT 1 FROM player WHERE id = ?", (player.id,)
            ).fetchone()
            if existing is not None:
                raise InvalidRecord(f"There is already a seat {player.id!r}.")
            return self._insert_player(conn, player)

    def rename_player(self, player_id: str, name: str) -> None:
        _check_name(name, "Player name")
        with self._write() as conn:
            changed = conn.execute(
                "UPDATE player SET name = ? WHERE id = ?", (name, player_id)
            ).rowcount
            if not changed:
                raise MissingRecord(_NO_PLAYER)

    def set_role(self, player_id: str, role: Role) -> None:
        """Update a Player's role, refusing storyguide demotion while any
        record names them as `storyguide_id`."""
        boundary.check_role(role)
        with self._write() as conn:
            row = conn.execute(
                "SELECT role FROM player WHERE id = ?", (player_id,)
            ).fetchone()
            if row is None:
                raise MissingRecord(_NO_PLAYER)
            if (
                row[0] == "storyguide"
                and role == "player"
                and self._is_referenced_as_storyguide(conn, player_id)
            ):
                raise LinkError(
                    "Cannot change that storyguide to a player while "
                    "records in the saga are assigned to them."
                )
            conn.execute("UPDATE player SET role = ? WHERE id = ?", (role, player_id))

    def remove_player(self, player_id: str) -> None:
        """Remove a Player and retire their id so it is never reused. Refused
        while any record names them as `owner` or `storyguide_id`."""
        with self._write() as conn:
            row = conn.execute(
                "SELECT 1 FROM player WHERE id = ?", (player_id,)
            ).fetchone()
            if row is None:
                raise MissingRecord(_NO_PLAYER)
            if self._is_referenced_by_record(conn, player_id):
                raise LinkError(
                    "Cannot remove that Player while records in the saga name them."
                )
            conn.execute("INSERT INTO retired_player (id) VALUES (?)", (player_id,))
            conn.execute("DELETE FROM player WHERE id = ?", (player_id,))
            conn.execute("DELETE FROM disclosure WHERE player_id = ?", (player_id,))

    def set_passcode(
        self,
        player_id: str,
        salt: str,
        digest: str,
        *,
        answers: SavedPasscodeRequest | None = None,
    ) -> None:
        """Replace a Player's passcode hash and drop any forgotten-passcode
        request in one transaction, refused if the one it `answers` is gone."""
        _check_hex(salt, _HEX32, "Passcode salt")
        _check_hex(digest, _HEX64, "Passcode digest")
        with self._write() as conn:
            if answers is not None:
                _drop_request(conn, answers)
            changed = conn.execute(
                "UPDATE player SET passcode_salt = ?, passcode_digest = ? WHERE id = ?",
                (salt, digest, player_id),
            ).rowcount
            if not changed:
                raise MissingRecord(_NO_PLAYER)
            conn.execute(
                "DELETE FROM passcode_request WHERE player_id = ?", (player_id,)
            )

    def change_passcode(
        self,
        player_id: str,
        *,
        computer_id: str,
        host_pin: str,
        expected_digest: str,
        salt: str,
        digest: str,
    ) -> None:
        """Replace a Player's passcode only if `computer_id` is still a live
        device for `player_id` under `host_pin` and the stored digest still
        matches `expected_digest`, dropping any forgotten-passcode requests."""
        _check_plain(computer_id, "device id")
        _check_hex(host_pin, _HEX64, "Host pin")
        _check_hex(expected_digest, _HEX64, "Passcode digest")
        _check_hex(salt, _HEX32, "Passcode salt")
        _check_hex(digest, _HEX64, "Passcode digest")
        with self._write() as conn:
            live = conn.execute(
                "SELECT 1 FROM device "
                "WHERE id = ? AND player_id = ? AND host_pin = ? AND revoked = 0",
                (computer_id, player_id, host_pin),
            ).fetchone()
            if live is None:
                raise InvalidRecord("Passcode change refused.")
            changed = conn.execute(
                "UPDATE player SET passcode_salt = ?, passcode_digest = ? "
                "WHERE id = ? AND passcode_digest = ?",
                (salt, digest, player_id, expected_digest),
            ).rowcount
            if not changed:
                raise InvalidRecord("Passcode change refused.")
            conn.execute(
                "DELETE FROM passcode_request WHERE player_id = ?", (player_id,)
            )

    def save_invite(self, invite: SavedInvite, *, now: float) -> None:
        """Persist an unused Invite by its code hash, sweeping expired Invites
        for this host key."""
        with self._write() as conn:
            self._sweep_expired(conn, invite.host_pin, now)
            row = conn.execute(
                "SELECT passcode_salt FROM player WHERE id = ?", (invite.player_id,)
            ).fetchone()
            if row is None:
                raise MissingRecord(_NO_PLAYER)
            if row[0] is None:
                raise InvalidRecord(
                    "Set a passcode for this Player before issuing an Invite."
                )
            conn.execute(
                "INSERT INTO invite (code_hash, player_id, host_pin, expires_at) "
                "VALUES (?, ?, ?, ?)",
                (
                    invite.code_hash,
                    invite.player_id,
                    invite.host_pin,
                    invite.expires_at,
                ),
            )

    def redeem_invite(
        self, code_hash: str, request: SavedJoinRequest, *, now: float
    ) -> None:
        """Consume an unused Invite and store the waiting join request in one
        transaction, refusing reused credentials or expired Invites."""
        _check_hex(code_hash, _HEX64, "Invite code hash")
        with self._write() as conn:
            self._sweep_expired(conn, request.host_pin, now)
            found = conn.execute(
                "SELECT player_id, host_pin FROM invite WHERE code_hash = ?",
                (code_hash,),
            ).fetchone()
            if (
                found is None
                or found[0] != request.player_id
                or found[1] != request.host_pin
            ):
                raise InvalidRecord("That Invite is unknown or has already been used.")
            taken_device = conn.execute(
                "SELECT 1 FROM device WHERE host_pin = ? AND credential_hash = ?",
                (request.host_pin, request.credential_hash),
            ).fetchone()
            if taken_device is not None:
                raise InvalidRecord(
                    "Each computer needs a Device credential of its own."
                )
            taken_request = conn.execute(
                "SELECT id, state FROM join_request "
                "WHERE host_pin = ? AND credential_hash = ?",
                (request.host_pin, request.credential_hash),
            ).fetchone()
            if taken_request is not None:
                if taken_request[1] != "rejected":
                    raise InvalidRecord(
                        "Each computer needs a Device credential of its own."
                    )
                conn.execute(
                    "DELETE FROM join_request WHERE id = ?", (taken_request[0],)
                )
            conn.execute("DELETE FROM invite WHERE code_hash = ?", (code_hash,))
            conn.execute(
                "INSERT INTO join_request "
                "(id, player_id, credential_hash, name, words, host_pin, state, expires_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    request.id,
                    request.player_id,
                    request.credential_hash,
                    request.name,
                    json.dumps(list(request.words), ensure_ascii=False),
                    request.host_pin,
                    request.state,
                    request.expires_at,
                ),
            )

    def approve_device(
        self, computer_id: str, *, host_pin: str, now: float
    ) -> SavedDevice:
        """Promote a waiting join request to an approved device in one
        transaction."""
        with self._write() as conn:
            self._sweep_expired(conn, host_pin, now)
            row = conn.execute(
                "SELECT id, player_id, credential_hash, name, words, host_pin, state "
                "FROM join_request WHERE id = ? AND host_pin = ?",
                (computer_id, host_pin),
            ).fetchone()
            if row is None or row[6] != "waiting":
                raise InvalidRecord("That computer is no longer waiting.")
            device = SavedDevice(
                id=row[0],
                player_id=row[1],
                credential_hash=row[2],
                name=row[3],
                words=_parse_words(row[4], self._path),
                host_pin=row[5],
                last_seen=None,
                revoked=False,
            )
            conn.execute("DELETE FROM join_request WHERE id = ?", (computer_id,))
            conn.execute(
                "INSERT INTO device "
                "(id, player_id, credential_hash, name, words, host_pin, last_seen, revoked) "
                "VALUES (?, ?, ?, ?, ?, ?, NULL, 0)",
                (
                    device.id,
                    device.player_id,
                    device.credential_hash,
                    device.name,
                    row[4],
                    device.host_pin,
                ),
            )
            return device

    def reject_device(self, computer_id: str, *, host_pin: str, now: float) -> str:
        """Mark a waiting join request rejected and return its Player id."""
        with self._write() as conn:
            self._sweep_expired(conn, host_pin, now)
            row = conn.execute(
                "SELECT player_id, state FROM join_request "
                "WHERE id = ? AND host_pin = ?",
                (computer_id, host_pin),
            ).fetchone()
            if row is None or row[1] != "waiting":
                raise InvalidRecord("That computer is no longer waiting.")
            conn.execute(
                "UPDATE join_request SET state = 'rejected' WHERE id = ?",
                (computer_id,),
            )
            return cast(str, row[0])

    def record_sign_in(
        self, computer_id: str, player_id: str, *, host_pin: str, seen_at: float
    ) -> None:
        """Update `last_seen` for a live device and drop any forgotten-passcode
        request for `host_pin` created at or before `seen_at` in one
        transaction."""
        _check_hex(host_pin, _HEX64, "Host pin")
        _check_timestamp(seen_at, "seen_at")
        with self._write() as conn:
            conn.execute(
                "UPDATE device SET last_seen = ? "
                "WHERE id = ? AND host_pin = ? AND revoked = 0",
                (seen_at, computer_id, host_pin),
            )
            conn.execute(
                "DELETE FROM passcode_request "
                "WHERE player_id = ? AND host_pin = ? AND requested_at <= ?",
                (player_id, host_pin, seen_at),
            )

    def save_passcode_request(self, request: SavedPasscodeRequest) -> None:
        with self._write() as conn:
            conn.execute(
                "INSERT INTO passcode_request "
                "(player_id, computer_id, host_pin, requested_at) "
                "VALUES (?, ?, ?, ?) "
                "ON CONFLICT (player_id, host_pin) DO UPDATE SET "
                "computer_id = excluded.computer_id, "
                "requested_at = excluded.requested_at",
                (
                    request.player_id,
                    request.computer_id,
                    request.host_pin,
                    request.requested_at,
                ),
            )

    def clear_passcode_request(self, request: SavedPasscodeRequest) -> None:
        with self._write() as conn:
            _drop_request(conn, request)

    def revoke_device(self, computer_id: str, *, host_pin: str) -> RevokedDevice:
        """Mark one live computer revoked, drop any passcode request sent by
        that computer, and report whether another live computer remains under
        `host_pin`."""
        with self._write() as conn:
            row = conn.execute(
                "SELECT d.player_id, p.role FROM device AS d "
                "JOIN player AS p ON p.id = d.player_id "
                "WHERE d.id = ? AND d.host_pin = ? AND d.revoked = 0",
                (computer_id, host_pin),
            ).fetchone()
            if row is None:
                raise MissingRecord("That computer is not an active seat.")
            player_id = cast(str, row[0])
            role = boundary.check_role(row[1])
            conn.execute("UPDATE device SET revoked = 1 WHERE id = ?", (computer_id,))
            cleared_reset = (
                conn.execute(
                    "DELETE FROM passcode_request WHERE computer_id = ?",
                    (computer_id,),
                ).rowcount
                > 0
            )
            remaining = conn.execute(
                "SELECT 1 FROM device "
                "WHERE player_id = ? AND host_pin = ? AND revoked = 0 LIMIT 1",
                (player_id, host_pin),
            ).fetchone()
            return RevokedDevice(
                player_id=player_id,
                role=role,
                has_remaining=remaining is not None,
                cleared_reset=cleared_reset,
            )

    def revoke_seat(self, player_id: str) -> None:
        """Mark all devices of `player_id` revoked and clear their Invites,
        join requests and passcode requests in one transaction."""
        with self._write() as conn:
            conn.execute(
                "UPDATE device SET revoked = 1 WHERE player_id = ?", (player_id,)
            )
            conn.execute("DELETE FROM invite WHERE player_id = ?", (player_id,))
            conn.execute("DELETE FROM join_request WHERE player_id = ?", (player_id,))
            conn.execute(
                "DELETE FROM passcode_request WHERE player_id = ?", (player_id,)
            )

    def rotate_host_pin(self, old_pin: str) -> None:
        """Mark every saved device bound to `old_pin` revoked and clear every
        unused Invite, join request and passcode request bound to `old_pin`,
        leaving rows for any other host key untouched."""
        _check_hex(old_pin, _HEX64, "Host pin")
        with self._write() as conn:
            conn.execute("UPDATE device SET revoked = 1 WHERE host_pin = ?", (old_pin,))
            conn.execute("DELETE FROM invite WHERE host_pin = ?", (old_pin,))
            conn.execute("DELETE FROM join_request WHERE host_pin = ?", (old_pin,))
            conn.execute("DELETE FROM passcode_request WHERE host_pin = ?", (old_pin,))
