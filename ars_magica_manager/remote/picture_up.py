"""A new picture sent up from a Remote seat, for the host to keep (ADR 0029).

In a Joined game every picture is the host's: a storyguide's seat that
gives the Atlas a new map sends the picture's bytes, and the host checks
them, names them by their hash and keeps them in its own folder for the
kind. The seat then saves the saga naming that picture, as it would any
other change.

The bytes come as the parts of a change do (changes.py): a `picture_up`
head with the folder, what the picture is for, its size and SHA-256 and
the first piece, then a `picture_part` for each further piece. Once the
last is in, the host checks the whole against what the head announced and
that it is a PNG, JPEG or WebP, keeps it, and answers `picture_kept` with
its name.

What a seat may send up, and who (SENDABLE): a map for the saga's Atlas,
from a storyguide's seat; a portrait for a character, from a seat that
may change that character. Anything else is the one uniform refusal (a strike)
and is logged. A picture too large for its kind, or past what one sign-in
may send, or that isn't a picture at all, gets `picture_up_refused` with
words for the person who chose it.

A picture's parts are taken outside the connection's pace (host.py, its
`unpaced`), so a map of many parts isn't cut off by a pace set for a
table's talk: the head says how many, and every byte announced counts
against SIGN_IN_CAP.

Pattern: one more Command in the member registry's table (protocol.py).
"""

from __future__ import annotations

import base64
import hashlib
import time
from collections.abc import Callable
from dataclasses import dataclass

from .. import picture_files, players, storage, viewing
from ..models import Player, Saga
from ..picture_files import MB
from . import audit
from .changes import CHANGE_PART, MEMBER_MESSAGE, Arriving, piece
from .protocol import (
    Body,
    Field,
    Limit,
    MessageSpec,
    Refused,
    Reply,
    Session,
    Unlimited,
)

HEAD, PART = "picture_up", "picture_part"
KEPT, NOT_KEPT = "picture_kept", "picture_up_refused"

#: The most one sign-in may send up, all its pictures together: a few
#: large maps, and no more, however the seat splits them.
SIGN_IN_CAP = 100 * MB
#: Pictures one seat may begin sending in a minute.
PICTURES_PER_MINUTE = 10
#: The largest picture of any kind, and the most parts it can take.
LARGEST = max(found.cap for found in picture_files.KINDS.values())
MAX_PARTS = -(-LARGEST // CHANGE_PART)
#: The longest name of what a picture is for.
RECORD_MAX = 200

#: Whether a seat's Player may send a picture of a kind for a record.
MaySend = Callable[[Saga, Player, str], bool]


def _may_send_map(_saga: Saga, player: Player, record: str) -> bool:
    """A map is the saga's own (its Atlas): only a storyguide's seat
    changes it."""
    return record == picture_files.SAGA_RECORD and player.role == players.STORYGUIDE


def _may_send_portrait(saga: Saga, player: Player, record: str) -> bool:
    """A portrait is its character's: sent by a seat that may change the
    character (players.may_change_as, as for the character's own change)."""
    key = picture_files.character_of(record)
    character = saga.character(key) if key is not None else None
    return character is not None and players.may_change_as(
        saga, viewing.viewer_for(player), character
    )


@dataclass(frozen=True)
class Sendable:
    """Who may send a kind of picture for which record, and what a seat
    tells its person when they may not (asked before sending, so nothing
    the host would refuse goes up)."""

    may: MaySend
    refused: str


#: Which kinds a seat may send a picture of, and who may send one for
#: which record. Pattern: a Registry of Strategies, one check per kind.
SENDABLE: dict[str, Sendable] = {
    picture_files.MAPS: Sendable(
        _may_send_map, "Only a storyguide may give the Atlas a map."
    ),
    picture_files.PORTRAITS: Sendable(
        _may_send_portrait, "You may change only your own characters' portraits."
    ),
}
#: What a seat is told of a kind no seat sends.
NOT_SENDABLE = "That picture can't be sent to the host."

#: What a seat is told when the host can't write the picture.
HOST_CANT_KEEP = "The host couldn't keep the picture: its disk may be full."
#: ... and when one sign-in has sent all it may.
PAST_SIGN_IN_CAP = (
    "That's more pictures than one sign-in may send: leave the game and "
    "join it again to send more."
)

#: Why a picture's parts need no limit of their own.
PICTURE_PARTS = Unlimited(
    "A picture carried in parts, which must come in order, each within the "
    "size its head announced; the head is limited, and every byte announced "
    "counts against the sign-in's cap."
)


@dataclass
class PictureUpload(Arriving):
    """A picture arriving in parts."""

    folder: str
    record: str

    @property
    def logged(self) -> str:
        return f"{self.folder}:{self.record}"


def _drop(session: Session) -> None:
    """Forget the picture arriving, and the parts it was owed."""
    if isinstance(session.upload, PictureUpload):
        session.upload = None
    session.unpaced = 0


class HostPictures:
    """Takes pictures sent up into one hosted saga's folders."""

    def __init__(self, saga_id: str, log: audit.AuditLog | None = None) -> None:
        self._saga_id = saga_id
        self._log = log

    def _note(self, event: str, session: Session, record: str) -> None:
        if self._log is not None:
            self._log.record(
                event,
                player_id=session.player_id,
                device_id=session.device_id,
                record=record,
            )

    def _refuse(self, session: Session, record: str) -> Refused:
        """The uniform refusal (a strike), logged; the upload dropped."""
        _drop(session)
        self._note(audit.PICTURE_REFUSED, session, record)
        return Refused()

    def _not_kept(self, session: Session, record: str, why: str) -> Reply:
        """A refusal the seat tells its person, logged; the upload dropped."""
        _drop(session)
        self._note(audit.PICTURE_REFUSED, session, record)
        return Reply(NOT_KEPT, {"why": why})

    def _may_send(self, session: Session, folder: str, record: str) -> bool:
        sendable = SENDABLE.get(folder)
        if sendable is None:
            return False
        try:
            saga = storage.load_saga(self._saga_id)
        except OSError, ValueError:
            return False
        player = players.player_by_id(saga, session.player_id)
        return player is not None and sendable.may(saga, player, record)

    def head(self, session: Session, body: Body) -> Reply:
        """`picture_up`: what is coming, and its first piece."""
        upload = PictureUpload(
            int(body["size"]),
            str(body["sha256"]),
            int(body["parts"]),
            folder=str(body["folder"]),
            record=str(body["record"]),
        )
        # Whatever was arriving before is dropped: one at a time.
        _drop(session)
        if not self._may_send(session, upload.folder, upload.record):
            raise self._refuse(session, upload.logged)
        if upload.parts != -(-upload.size // CHANGE_PART):
            raise self._refuse(session, upload.logged)
        kind = picture_files.kind(upload.folder)
        assert kind is not None  # SENDABLE names kinds only
        if upload.size > kind.cap:
            return self._not_kept(session, upload.logged, kind.too_large())
        if session.pictures_sent + upload.size > SIGN_IN_CAP:
            return self._not_kept(session, upload.logged, PAST_SIGN_IN_CAP)
        first = piece(body["data"])
        if len(first) > min(upload.size, CHANGE_PART):
            raise self._refuse(session, upload.logged)
        if picture_files.sniffed_suffix(first) is None:
            return self._not_kept(session, upload.logged, picture_files.NOT_A_PICTURE)
        session.pictures_sent += upload.size
        upload.received += first
        if upload.parts == 1:
            return self._finish(session, upload)
        session.upload, session.unpaced = upload, upload.parts - 1
        return Reply("more", {"next": 1})

    def part(self, session: Session, body: Body) -> Reply:
        """`picture_part`: the next piece."""
        upload = session.upload
        if not isinstance(upload, PictureUpload):
            raise self._refuse(session, PART)
        try:
            last = upload.take_part(int(body["index"]), piece(body["data"]))
        except Refused:
            raise self._refuse(session, upload.logged) from None
        if last:
            return self._finish(session, upload)
        return Reply("more", {"next": upload.next_index})

    def _finish(self, session: Session, upload: PictureUpload) -> Reply:
        """The whole picture is in: checked against its head, and kept."""
        _drop(session)
        try:
            blob = upload.whole()
        except Refused:
            raise self._refuse(session, upload.logged) from None
        try:
            name = picture_files.store_local(upload.folder, blob)
        except ValueError as problem:
            return self._not_kept(session, upload.logged, str(problem))
        except OSError:
            return self._not_kept(session, upload.logged, HOST_CANT_KEEP)
        # Its size too, so the host can see what a sign-in sent.
        kept = f"{upload.logged}:{name}:{upload.size}"
        self._note(audit.PICTURE_KEPT, session, kept)
        return Reply(KEPT, {"name": name})


def picture_specs(
    saga_id: str,
    log: audit.AuditLog | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> list[MessageSpec]:
    """`picture_up` and `picture_part`, for a signed-in seat. A picture
    still arriving is held on the connection's own session, so it ends
    with the connection."""
    pictures = HostPictures(saga_id, log)
    data = Field(str, max_length=MEMBER_MESSAGE - 1024)
    return [
        MessageSpec(
            HEAD,
            {
                "folder": Field(str, max_length=32),
                "record": Field(str, max_length=RECORD_MAX),
                "size": Field(int, low=1, high=LARGEST),
                "sha256": Field(str, max_length=64),
                "parts": Field(int, low=1, high=MAX_PARTS),
                "data": data,
            },
            pictures.head,
            Limit.per_minute(
                PICTURES_PER_MINUTE,
                NOT_KEPT,
                "Too many pictures sent: wait a minute.",
                clock,
            ),
        ),
        MessageSpec(
            PART,
            {"index": Field(int, low=1, high=MAX_PARTS), "data": data},
            pictures.part,
            PICTURE_PARTS,
        ),
    ]


def picture_messages(folder: str, record: str, data: bytes) -> list[tuple[str, Body]]:
    """The messages a seat sends for one picture, in order (the seat's
    side, client.py). ValueError for one larger than any kind may be, or
    with nothing in it."""
    if not data:
        raise ValueError(picture_files.NOT_A_PICTURE)
    if len(data) > LARGEST:
        raise ValueError(f"That picture is larger than {LARGEST // MB} MB.")
    pieces = [data[i : i + CHANGE_PART] for i in range(0, len(data), CHANGE_PART)]

    def text(chunk: bytes) -> str:
        return base64.b64encode(chunk).decode()

    first: Body = {
        "folder": folder,
        "record": record,
        "size": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "parts": len(pieces),
        "data": text(pieces[0]),
    }
    rest: list[tuple[str, Body]] = [
        (PART, {"index": i, "data": text(chunk)})
        for i, chunk in enumerate(pieces[1:], start=1)
    ]
    return [(HEAD, first), *rest]
