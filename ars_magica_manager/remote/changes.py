"""Per-record changes: what a signed-in Remote seat sends to change the
saga, and how the host takes it.

A change is one record, as the seat's Seat view had it and as the Player
left it (seat_changes.py, ADR 0010), sent as compressed JSON. It goes in
one `change` message, or, when it is larger than one message holds, in
`change` and then `change_part` messages, each carrying the next piece,
with the whole one's size and SHA-256 announced first. Once the last piece
is in, the host checks it, merges it onto its saga, saves, and answers
`saved` with the places where the Player's edit overlapped one made
meanwhile. A change the Player may not make gets the one uniform refusal,
which counts as a strike on the connection, and is logged.

Pattern: Command, one record at a time, through the Protection Proxy
(players.guard_changes, inside apply_change).
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import logging
import zlib
from dataclasses import dataclass, field
from typing import Any, cast

from .. import handout_sharing, players, storage
from ..models import Saga
from ..saga_delta import DeltaRefused, fold
from ..seat_changes import CHANGEABLE, ChangeRefused, apply_change
from . import audit
from .protocol import IN_PARTS, Body, Field, MessageSpec, Refused, Reply, Session

#: A signed-in seat's messages may be this large: room for a part of a
#: change, inside the secure channel's 64 KB a message.
MEMBER_MESSAGE = 60 * 1024
#: Raw bytes of a change in one message (base64 makes it about 4/3 more).
CHANGE_PART = 40_000
#: The most a change may be, packed and unpacked.
MAX_CHANGE = 2 * 1024 * 1024
MAX_PARTS = -(-MAX_CHANGE // CHANGE_PART)
KEY_MAX = 200
#: The kind of a storyguide's change to the whole saga (saga_delta.py).
SAGA = "saga"
_log = logging.getLogger(__name__)


@dataclass
class Arriving:
    """Something arriving in parts (a change, or a picture: picture_up.py):
    what its head announced, and what has come so far."""

    size: int
    sha256: str
    parts: int
    received: bytearray = field(default_factory=bytearray, kw_only=True)
    next_index: int = field(default=1, kw_only=True)

    def take_part(self, index: int, chunk: bytes) -> bool:
        """Add the next piece; whether it was the last. Refused for a piece
        out of order, or one past the size announced."""
        if index != self.next_index:
            raise Refused
        self.received += chunk
        if len(self.received) > self.size:
            raise Refused
        self.next_index += 1
        return self.next_index == self.parts

    def whole(self) -> bytes:
        """Every piece together, or Refused unless it is what was announced."""
        blob = bytes(self.received)
        if len(blob) != self.size or hashlib.sha256(blob).hexdigest() != self.sha256:
            raise Refused
        return blob


@dataclass
class Upload(Arriving):
    """A change arriving in parts."""

    kind: str
    key: str


def piece(data: object) -> bytes:
    """A part's bytes, from its base64; Refused for anything else."""
    try:
        return base64.b64decode(str(data), validate=True)
    except binascii.Error:
        raise Refused from None


def pack_change(before: dict[str, Any] | None, after: dict[str, Any] | None) -> bytes:
    text = json.dumps({"before": before, "after": after}, separators=(",", ":"))
    return zlib.compress(text.encode(), 6)


def unpack_change(packed: bytes) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """The two versions a change carries, or Refused for anything else:
    over MAX_CHANGE unpacked, not JSON, or not two records (or none)."""
    unpacker = zlib.decompressobj()
    try:
        text = unpacker.decompress(packed, MAX_CHANGE)
    except zlib.error:
        raise Refused from None
    if unpacker.unconsumed_tail or not unpacker.eof:
        raise Refused
    try:
        data = json.loads(text)
    except UnicodeDecodeError, ValueError, RecursionError:
        raise Refused from None
    if not isinstance(data, dict) or set(data) != {"before", "after"}:
        raise Refused
    found = cast(dict[str, object], data)
    before, after = found["before"], found["after"]
    for version in (before, after):
        if version is not None and not isinstance(version, dict):
            raise Refused
    return cast(dict[str, Any] | None, before), cast(dict[str, Any] | None, after)


class SeatChanges:
    """Takes changes into one hosted saga."""

    def __init__(self, saga_id: str, log: audit.AuditLog | None = None) -> None:
        self._saga_id = saga_id
        self._log = log

    def _note(self, event: str, session: Session, record: str) -> None:
        """The audit line. A log that can't be written (a full disk) is a
        warning in the host's log: the change is answered all the same,
        saved or refused, rather than the connection dropped."""
        if self._log is None:
            return
        try:
            self._log.record(
                event,
                player_id=session.player_id,
                device_id=session.device_id,
                record=record,
            )
        except OSError:
            _log.warning("Couldn't write %s for %s to the audit log", event, record)

    def take(self, session: Session, kind: str, key: str, packed: bytes) -> list[str]:
        """Merge the change onto the saga and save it; the overlaps. Refused
        (and logged) when it can't be read or isn't the Player's to make."""
        record = f"{kind}:{key}"
        try:
            before, after = unpack_change(packed)
            saga: Saga = storage.load_saga(self._saga_id)
            player = players.player_by_id(saga, session.player_id)
            if player is None:
                raise ChangeRefused("The Player is gone.")
            applied = apply_change(saga, player, kind, key, before, after)
            # A change that would leave a saga that couldn't be opened again
            # is refused before anything is written (storage.checked).
            storage.checked(applied.saga)
            # Saved in the Player's name, with no further guard: the change
            # was checked above (apply_change). Named here rather than taken
            # from this process's own reader, which isn't the listener's to
            # use. A save that fails (the saga busy in another copy, the disk
            # refusing, too big to open again) is refused like any other.
            storage.save_saga(applied.saga, storage.Saver(player.name))
        except ChangeRefused as refused:
            # Which field, for a change of the wrong shape: the record's
            # structure, never what it held.
            shape = f" {refused.field}" if refused.field else ""
            self._note(audit.CHANGE_REFUSED, session, record + shape)
            raise Refused from None
        except Refused, OSError, ValueError:
            self._note(audit.CHANGE_REFUSED, session, record)
            raise Refused from None
        self._note(audit.RECORD_CHANGED, session, record)
        if kind == "handouts":
            _tell_chronicle(saga, applied.saga, by=player.id)
        return applied.overlaps

    def take_saga(self, session: Session, packed: bytes) -> list[str]:
        """A storyguide's change to the whole saga (saga_delta.py), folded
        in and saved, the saga backed up first when it advances the season;
        the overlaps. DeltaRefused (with `advanced`) when another advanced
        first; Refused (and logged) for anything else it can't take."""
        try:
            before, after = unpack_change(packed)
            if before is None or after is None:
                raise Refused
            saga: Saga = storage.load_saga(self._saga_id)
            player = players.player_by_id(saga, session.player_id)
            if player is None or player.role != players.STORYGUIDE:
                raise Refused
            # Never another storyguide's records (ADR 0015).
            folded = fold(saga, before, after, by=player.id)
            # Checked before the backup, so a refused change leaves none.
            storage.checked(folded.saga)
            if folded.advanced:
                storage.backup_saga(saga)
            storage.save_saga(folded.saga, storage.Saver(player.name))
        except DeltaRefused as refused:
            if refused.advanced:
                raise
            self._note(audit.CHANGE_REFUSED, session, SAGA)
            raise Refused from None
        except Refused, OSError, ValueError:
            self._note(audit.CHANGE_REFUSED, session, SAGA)
            raise Refused from None
        if folded.advanced:
            _keep_after(folded.saga)
        self._note(
            audit.SEASON_ADVANCED if folded.advanced else audit.RECORD_CHANGED,
            session,
            SAGA,
        )
        _tell_chronicle(saga, folded.saga, by=player.id)
        return folded.overlaps


def _keep_after(saga: Saga) -> None:
    """The copy beside the backup, so the advance can be undone
    (undo_season.py). The advance stands whatever happens here: a copy that
    can't be written means Undo Last Season can't offer this advance, and
    the host's log says so."""
    try:
        storage.remember_after(saga)
    except OSError, ValueError:
        _log.warning(
            "Saved the advance, but couldn't keep the copy Undo Last Season "
            "needs: this advance can't be undone",
            exc_info=True,
        )


def _tell_chronicle(was: Saga, now: Saga, *, by: str) -> None:
    """The Chronicle's lines for Handouts a saved change Shared. The save
    stands whatever happens here: a Chronicle that can't be written (a
    full disk) or has just closed loses only its line."""
    try:
        handout_sharing.told_of_changes(was, now, by=by)
    except OSError, ValueError:
        pass


def _saved(overlaps: list[str]) -> Reply:
    return Reply("saved", {"overlaps": "; ".join(overlaps)[:2000]})


def change_specs(changes: SeatChanges) -> list[MessageSpec]:
    """`change` and `change_part`. A change still arriving is held on the
    connection's own session, so it ends with the connection."""

    def finish(session: Session, upload: Upload) -> Reply:
        session.upload = None
        blob = upload.whole()
        if upload.kind == SAGA:
            try:
                return _saved(changes.take_saga(session, blob))
            except DeltaRefused as refused:
                # Not a strike: another storyguide advanced first.
                return Reply("advanced", {"now": refused.advanced})
        return _saved(changes.take(session, upload.kind, upload.key, blob))

    def change(session: Session, body: Body) -> Reply:
        kind, key = str(body["kind"]), str(body["key"])
        size, parts = int(body["size"]), int(body["parts"])
        known = kind in CHANGEABLE or kind == SAGA
        if not known or parts != max(1, -(-size // CHANGE_PART)):
            raise Refused
        upload = Upload(size, str(body["sha256"]), parts, kind=kind, key=key)
        upload.received += piece(body["data"])
        if len(upload.received) > size:
            raise Refused
        if parts == 1:
            return finish(session, upload)
        session.upload = upload
        return Reply("more", {"next": 1})

    def change_part(session: Session, body: Body) -> Reply:
        upload = session.upload
        if not isinstance(upload, Upload):
            session.upload = None
            raise Refused
        try:
            last = upload.take_part(int(body["index"]), piece(body["data"]))
        except Refused:
            session.upload = None
            raise
        if last:
            return finish(session, upload)
        return Reply("more", {"next": upload.next_index})

    data = Field(str, max_length=MEMBER_MESSAGE - 1024)
    return [
        MessageSpec(
            "change",
            {
                "kind": Field(str, max_length=32),
                "key": Field(str, max_length=KEY_MAX),
                "size": Field(int, low=0, high=MAX_CHANGE),
                "sha256": Field(str, max_length=64),
                "parts": Field(int, low=1, high=MAX_PARTS),
                "data": data,
            },
            change,
            IN_PARTS,
        ),
        MessageSpec(
            "change_part",
            {"index": Field(int, low=1, high=MAX_PARTS), "data": data},
            change_part,
            IN_PARTS,
        ),
    ]


def change_messages(
    kind: str,
    key: str,
    before: dict[str, Any] | None,
    after: dict[str, Any] | None,
) -> list[tuple[str, Body]]:
    """The messages a seat sends for one change, in order (the player's
    side, client.py)."""
    packed = pack_change(before, after)
    if len(packed) > MAX_CHANGE:
        raise ValueError("That change is too large to send.")
    pieces = [packed[i : i + CHANGE_PART] for i in range(0, len(packed), CHANGE_PART)]
    pieces = pieces or [b""]

    def text(chunk: bytes) -> str:
        return base64.b64encode(chunk).decode()

    first: Body = {
        "kind": kind,
        "key": key,
        "size": len(packed),
        "sha256": hashlib.sha256(packed).hexdigest(),
        "parts": len(pieces),
        "data": text(pieces[0]),
    }
    rest: list[tuple[str, Body]] = [
        ("change_part", {"index": i, "data": text(chunk)})
        for i, chunk in enumerate(pieces[1:], start=1)
    ]
    return [("change", first), *rest]
