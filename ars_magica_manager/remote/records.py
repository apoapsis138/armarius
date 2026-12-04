"""Read-only records: what a signed-in Remote seat may ask for, and how
it travels.

A seat asks for the saga with `snapshot`, giving the revision it already
holds. The host answers `unchanged`, or `snapshot` (the revision, the size
and a SHA-256 of what follows) and then the snapshot itself in `part`
replies, unasked. The snapshot is the seat's view of the saga (seat_view:
nothing the pages hide from that player), as the JSON a saga file holds,
compressed. A revision is a hash of that view, so a player learns that
something changed only when it is something they can see.

Pictures (portraits, maps) are asked for by name with `picture`, and only
a picture the seat's snapshot names is sent; never by a path. A
Handout's pictures are named only in the snapshot of a seat that may read
it (seat_view), so a Show's picture is sent only to those it reached. Past
PICTURES_PER_MINUTE the host answers `picture_refused`, saying to wait,
and the seat asks again later.

Pattern: the host's half of a Remote Proxy. The player's app (client.py)
reads the saga through these messages as if it were a file.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import time
import zlib
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass

from .. import picture_files, presence, shapes, storage, viewing
from ..models import Saga
from ..picture_files import safe_name
from ..seat_view import seat_view
from ..transfer import pictures_named
from . import audit
from .changes import MEMBER_MESSAGE, SeatChanges, change_specs
from .protocol import (
    Body,
    Field,
    Limit,
    MessageSpec,
    Refused,
    Registry,
    Reply,
    Session,
    Unlimited,
    member_registry,
)

#: Raw bytes in one `part`: base64 makes it about 53 KB, inside the secure
#: channel's 64 KB a message.
PART_BYTES = 40_000
#: The most a snapshot may be, compressed or not. A picture's most is its
#: kind's (picture_files.KINDS).
MAX_SNAPSHOT = 50 * 1024 * 1024
REVISION_LENGTH = 64
PICTURE_NAME_MAX = 200
#: Pictures one seat may ask for in a minute: a full sheet of portraits and
#: a map, with room to spare, kept under its connection's pace
#: (Limits.messages_per_window) so a page of pictures never closes it. A
#: seat keeps each picture it is sent, so it asks for each once.
PICTURES_PER_MINUTE = 40


@dataclass(frozen=True)
class Snapshot:
    """One seat's view of the saga, ready to send."""

    revision: str
    packed: bytes  # the view's JSON, compressed
    pictures: frozenset[tuple[str, str]]  # (folder, file name) it names
    #: The records the view holds, as "characters:mag1" (presence.py).
    records: frozenset[str] = frozenset()
    #: The seat's player's name.
    player: str = ""


#: The lists whose records presence names.
_PRESENT_KINDS = (
    "characters",
    "covenants",
    "laboratories",
    "familiars",
    "tribunals",
    "neighbours",
    "creatures",
)


def _records_in(data: dict[str, object]) -> frozenset[str]:
    found: set[str] = set()
    for kind in _PRESENT_KINDS:
        records = data.get(kind)
        if isinstance(records, list):
            for record in records:
                if isinstance(record, dict) and isinstance(record.get("id"), str):
                    found.add(f"{kind}:{record['id']}")
    return frozenset(found)


def _record_name(text: str) -> bool:
    """Whether `text` names a record as presence does ("characters:mag1")."""
    kind, _, record_id = text.partition(":")
    return kind in _PRESENT_KINDS and shapes.is_plain_id(record_id)


def pack(data: dict[str, object]) -> tuple[str, bytes]:
    """A view's revision (the SHA-256 of its JSON) and its compressed JSON."""
    text = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(text).hexdigest(), zlib.compress(text, 6)


def in_parts(kind: str, blob: bytes, body: Body) -> Reply:
    """`blob` as a reply of `kind` (its size, SHA-256 and part count, with
    `body`) followed by its parts."""
    count = max(1, -(-len(blob) // PART_BYTES))
    parts = tuple(
        Reply(
            "part",
            {
                "index": i,
                "data": base64.b64encode(
                    blob[i * PART_BYTES : (i + 1) * PART_BYTES]
                ).decode(),
            },
        )
        for i in range(count)
    )
    head = {
        **body,
        "size": len(blob),
        "sha256": hashlib.sha256(blob).hexdigest(),
        "parts": count,
    }
    return Reply(kind, head, parts)


class SeatSnapshots:
    """The seats' views of one saga, each built once and kept until the
    saga file changes."""

    def __init__(
        self,
        saga_id: str,
        log: audit.AuditLog | None = None,
        load: Callable[[str], Saga] = storage.load_saga,
    ) -> None:
        self._saga_id = saga_id
        #: The hosted saga's id (presence notes are by saga).
        self.saga_id = saga_id
        self._log = log
        self._load = load
        self._stamp = -1
        self._saga: Saga | None = None
        self._views: dict[str, Snapshot] = {}

    def _current(self) -> Saga:
        try:
            stamp = os.stat(storage.saga_path(self._saga_id)).st_mtime_ns
        except OSError as gone:
            raise LookupError("The saga is not there.") from gone
        if stamp != self._stamp or self._saga is None:
            self._saga = self._load(self._saga_id)
            self._stamp = stamp
            self._views.clear()
        return self._saga

    def saga(self) -> Saga:
        """The hosted saga as its file is now (LookupError: it isn't there)."""
        return self._current()

    def for_player(self, player_id: str) -> Snapshot:
        """The seat's view, or LookupError once the player is gone."""
        saga = self._current()
        found = self._views.get(player_id)
        if found is not None:
            return found
        player = next((p for p in saga.players if p.id == player_id), None)
        if player is None:
            raise LookupError("No such player.")
        # A storyguide's seat reads the whole saga (less the passcode
        # hashes, which seat_view always drops); a player's, their view.
        view = seat_view(saga, viewing.viewer_for(player))
        data = asdict(view)
        revision, packed = pack(data)
        if len(packed) > MAX_SNAPSHOT:
            raise ValueError("The saga is too large to send to a Remote seat.")
        snapshot = Snapshot(
            revision,
            packed,
            frozenset(pictures_named({"saga": data})),
            _records_in(data),
            presence.label(player),
        )
        self._views[player_id] = snapshot
        return snapshot

    def noted(self, session: Session) -> None:
        """Log one read per sign-in."""
        if self._log is not None and not session.read_logged:
            self._log.record(
                audit.RECORDS_READ,
                player_id=session.player_id,
                device_id=session.device_id,
            )
            session.read_logged = True


def records_specs(
    snapshots: SeatSnapshots,
    picture_file: Callable[[str, str], bytes | None],
    clock: Callable[[], float] = time.monotonic,
) -> list[MessageSpec]:
    """The read-only messages of a signed-in seat. `picture_file` reads a
    picture by folder and name from the host's own folders (None if it
    isn't there)."""

    def snapshot(session: Session, body: Body) -> Reply:
        try:
            found = snapshots.for_player(session.player_id)
        except LookupError, ValueError:
            raise Refused from None
        snapshots.noted(session)
        if body.get("since") == found.revision:
            return Reply("unchanged", {"revision": found.revision})
        return in_parts("snapshot", found.packed, {"revision": found.revision})

    def picture(session: Session, body: Body) -> Reply:
        folder, name = str(body["folder"]), str(body["name"])
        try:
            found = snapshots.for_player(session.player_id)
        except LookupError, ValueError:
            raise Refused from None
        if (folder, name) not in found.pictures:
            raise Refused  # one the seat's saga doesn't name: as if none
        found_kind = picture_files.kind(folder)
        blob = picture_file(folder, name)
        if found_kind is None or blob is None or len(blob) > found_kind.cap:
            raise Refused
        return in_parts("picture", blob, {"folder": folder, "name": name})

    def here(session: Session, body: Body) -> Reply:
        """The seat has `record` open ("" for none): noted with every
        copy's presence, and who else has it open answered. Only a record
        the seat may read is noted; for any other, no one is named."""
        try:
            found = snapshots.for_player(session.player_id)
        except LookupError, ValueError:
            raise Refused from None
        record = str(body.get("record") or "")
        if record and not _record_name(record):
            raise Refused  # not "kind:plain-id": no record is named so
        record = record if record in found.records else ""
        me = f"seat-{session.label}"
        presence.note(
            me, snapshots.saga_id, found.player, record or None, session.player_id
        )
        others = presence.others_on(me, snapshots.saga_id, record or None)
        return Reply("here", {"others": "\n".join(others)[:2000]})

    return [
        MessageSpec(
            "snapshot",
            {"since": Field(str, max_length=REVISION_LENGTH, required=False)},
            snapshot,
            Unlimited(
                "Built once for each change to the saga and kept, so asking "
                "again costs only the sending: the connection's pace bounds it."
            ),
        ),
        MessageSpec(
            "picture",
            {
                "folder": Field(str, max_length=16),
                "name": Field(str, max_length=PICTURE_NAME_MAX),
            },
            picture,
            # The seat waits and asks again (saga_store.RemoteStore.picture).
            Limit.per_minute(
                PICTURES_PER_MINUTE,
                "picture_refused",
                "Too many pictures: wait a minute.",
                clock,
            ),
        ),
        MessageSpec(
            "here",
            {"record": Field(str, max_length=PICTURE_NAME_MAX, required=False)},
            here,
            Unlimited(
                "Rewrites the one small presence note this connection keeps: "
                "the connection's pace bounds it."
            ),
        ),
    ]


def seat_registry(
    snapshots: SeatSnapshots,
    picture_file: Callable[[str, str], bytes | None],
    changes: SeatChanges,
    max_bytes: int = MEMBER_MESSAGE,
    more: Sequence[MessageSpec] = (),
) -> Registry:
    """What a signed-in seat may send: hello, ping, the read-only messages,
    per-record changes, and `more` (changing the passcode)."""
    registry = member_registry(max_bytes)
    for spec in [
        *records_specs(snapshots, picture_file),
        *change_specs(changes),
        *more,
    ]:
        registry.register(spec)
    return registry


def picture_from_disk(folder: str, name: str) -> bytes | None:
    """A picture from the host's own folder for its kind, by its file name
    only: a name with any path in it, or a folder that isn't a kind of
    Picture, is never looked up, and one over its kind's limit isn't read."""
    found_kind = picture_files.kind(folder)
    if found_kind is None or not safe_name(name):
        return None
    path = found_kind.directory() / name
    try:
        if path.stat().st_size > found_kind.cap:
            return None
        return path.read_bytes()
    except OSError:
        return None
