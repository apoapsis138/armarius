"""The Command contract (ADR 0048): every change, from the desktop or a
Remote seat, is one frozen `SagaCommand`, and the single writer answers each
with `Applied`, `NeedsConfirmation` or `Refused`.

Pattern: Command plus Unit of Work. A `Command` names who asks and what it
read; the writer checks both, then runs its `apply` in one transaction.
"""

from __future__ import annotations

import secrets
from abc import ABC, abstractmethod
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import ClassVar, Final, Literal, Protocol

from ..catalog import SHIPPED_CODES, BookCodes, Catalog
from ..diary_lines import DiaryKind, DiaryLine, TypedText
from ..records import Character, Disclosure, Record, SagaDate, SagaInfo, SagaSource
from ..rules import Check, DieSource, Roll
from ..seats import Viewer
from ..store import SagaReads
from ..store.pictures import PictureKindName


@dataclass(frozen=True, slots=True)
class Desk:
    """The storyguide at the host's own desktop."""


@dataclass(frozen=True, slots=True)
class Seat:
    """A Remote seat, by its id."""

    id: str


Actor = Desk | Seat


def actor_name(actor: Actor) -> str:
    """Who asked, as the Diary keeps it: the seat's id, empty for the host."""
    return actor.id if isinstance(actor, Seat) else ""


@dataclass(frozen=True, slots=True)
class RecordsRead:
    """The version of each record a Command was based on; 0 for a record
    that wasn't in the saga when it was read."""

    versions: Mapping[str, int]

    def __post_init__(self) -> None:
        object.__setattr__(self, "versions", MappingProxyType(dict(self.versions)))


def refuse_unread(record_id: str, read: RecordsRead) -> None:
    if record_id not in read.versions:
        raise Refusal(f"{record_id!r} wasn't read before it was changed.")


def refuse_others_read(record_id: str, read: RecordsRead, what: str) -> None:
    """Refuse `what`, a change to one record, unless that record alone was read.
    Whoever runs every record that was read may read its Diary line, so naming
    another would keep it from the record's own storyguide."""
    refuse_unread(record_id, read)
    if len(read.versions) > 1:
        raise Refusal(f"{what} reads its own character and nobody else.")


@dataclass(frozen=True, slots=True)
class WholeSaga:
    """A Command based on the whole saga, as its change counter stood."""

    change_counter: int


Read = RecordsRead | WholeSaga


def _new_roll_id() -> str:
    return secrets.token_hex(16)


@dataclass(frozen=True, slots=True)
class RollEvent:
    """A roll made on the host, for `SingleWriter.on_roll` listeners alone.
    Whoever asked is answered with `shown`, since the character is whole here,
    and so is what `roll` says of whom it was made with. No other seat may have
    the roll before its audience is settled (ADR 0018): reading the character
    isn't enough to see their every roll."""

    #: Who asked, in the role they asked in.
    asked_by: Viewer
    #: The character as they were when it was rolled, so that a later change
    #: to who may read them, or their id used again, changes nothing here.
    character: Character
    #: Whole, for the host's own listeners and nobody to read as it is: it may
    #: name an aura or a Calendar entry that the host's storyguide can't read.
    roll: Roll
    #: `roll` without what its asker may not read of whom it was made with: the
    #: same throw, with those lines left out of the total too. A hidden aura of
    #: the Place it was made at counts, and isn't named.
    shown: Roll
    #: Names the roll until its asker rolls for the character again. Random, so it never
    #: names another, even once the app has restarted. A roll heard again
    #: under the same id has been amended.
    id: str = field(default_factory=_new_roll_id)
    #: The request that made it, as its asker's app named that. Kept however
    #: the roll is amended, and empty for one made at the host's desktop.
    request_id: str = ""
    #: What rolled it, to judge again what the roll did once it is amended.
    command: Command | None = None


#: Why a move of the date came to rest where it did.
Stopped = Literal[
    "target", "season's end", "something due", "dice due", "confidence", "plans"
]


@dataclass(frozen=True, slots=True)
class WorkedOut:
    """One thing a move of the date worked out, in its Diary entry's words."""

    date: SagaDate
    words: str


@dataclass(frozen=True, slots=True)
class Move:
    """What a move of the date came to, as whoever asked may read it."""

    #: In the order worked out. Leaves out whatever is about a record they
    #: don't run, as the Diary does.
    worked: tuple[WorkedOut, ...]
    reached: SagaDate
    stopped: Stopped
    #: Why it came to rest there.
    why: str
    #: The id of whoever it stopped to let spend Confidence on a roll.
    rolled_for: str | None = None


class Writes(Protocol):
    """The changes a Command may make. The writer keeps the Diary entry and
    ends the transaction itself."""

    def put(self, record: Record) -> int: ...

    def create(self, record: Record) -> str: ...

    def delete(self, record_type: type[Record], record_id: str) -> None: ...

    def forget_author(self, character_id: str) -> None: ...

    def forget_book(self, book_id: str) -> None: ...

    def forget_teacher(self, character_id: str) -> None: ...

    def disclose(self, told: Disclosure) -> None: ...

    def forget_disclosure(self, record_id: str, player_id: str) -> None: ...

    def set_info(self, info: SagaInfo) -> None: ...

    def keep_source(self, source: SagaSource) -> str: ...

    def remove_source(self, source_id: str) -> None: ...

    def keep_picture(self, kind: PictureKindName, data: bytes) -> str: ...

    def type_entry(
        self, actor: str, character_id: str, typed: TypedText, *, as_player: bool
    ) -> None: ...

    def edit_entry(
        self, character_id: str, typed_id: str, typed: TypedText
    ) -> None: ...

    def remove_entry(
        self, character_id: str, typed_id: str, by: str, *, as_player: bool
    ) -> None: ...

    def put_back_entry(self, character_id: str, typed_id: str) -> None: ...


@dataclass(frozen=True, slots=True)
class Change:
    """What a Command's `apply` works with, inside its transaction, or on one
    commit of the saga for a Command that `writes` nothing."""

    #: The saga as the transaction sees it, this Command's changes included.
    saga: SagaReads
    write: Writes
    dice: DieSource
    #: Who asked, in the role they asked in and still hold.
    viewer: Viewer
    #: The saga's catalog as it was before this Command.
    catalog: Catalog
    #: The catalog the saga's sources make as they now stand, this Command's
    #: changes to them included.
    catalog_now: Callable[[], Catalog]
    #: What `apply` rolled, for it to add to. The writer sends these on once
    #: the Command has been applied, and drops them if it is refused.
    rolls: list[RollEvent]
    #: How the creation steps `apply` looked at stand, for it to add to. Sent
    #: with the answer, a refusal's included.
    checks: list[Check]
    #: Every throw of the latest roll `viewer` asked for of each character, by
    #: the character's id, as the last Command left it.
    latest_rolls: Mapping[str, tuple[RollEvent, ...]]
    #: The throw of that id in any asker's own latest roll of that character, which
    #: a roll somebody else asks for since leaves there; None if there is none.
    #: Whoever asks may not be told of it.
    roll_of: Callable[[str, str], RollEvent | None]
    #: The ids of rolls `apply` has settled for good, for it to add to. Nobody
    #: can spend Confidence on one or settle it again.
    settled_rolls: list[str]
    #: Writes a Diary entry, dated by the saga as it stands, for what `apply`
    #: has changed since its last one. It is about those records and any whose
    #: ids are given with it; gives the ids of them all. The entry for
    #: the rest is written once `apply` ends.
    enter: Callable[[DiaryLine, Collection[str]], frozenset[str]]
    #: The move `apply` made of the date, for it to add.
    moves: list[Move]
    #: What only the storyguide of those it changed may read of it, for it to add
    #: to: each a Diary entry of its own, after the one for the rest.
    for_storyguide: list[str]


class Refusal(Exception):
    """Raised by a Command's `apply` to refuse itself, in plain words; the
    transaction is rolled back and nothing is written."""

    def __init__(self, words: str, *, reason: RefusedFor = "invalid") -> None:
        super().__init__(words)
        self.reason: RefusedFor = reason


@dataclass(frozen=True, slots=True, kw_only=True)
class SagaCommand(ABC):
    """Any frozen change submitted to the single writer. Each kind has its
    rule in `permissions.py`."""

    #: Whether its answer, a refusal included, may say what is on a record.
    #: True by default so a seat isn't told an answer asked for in a role it
    #: no longer has unless a Command explicitly opts out.
    discloses: ClassVar[bool] = True
    actor: Actor


@dataclass(frozen=True, slots=True, kw_only=True)
class Command(SagaCommand):
    takes_snapshot: ClassVar[bool] = False
    #: Whether applying this Command may change the saga. One that says it
    #: doesn't is judged as any other is, on one commit of the saga, without
    #: waiting for the file, and is refused if it tries to change something.
    writes: ClassVar[bool] = True
    #: Whether applying this Command writes a Diary entry. Command-declared,
    #: never sender-chosen; defaults to True so no Command skips the Diary
    #: without opting out explicitly.
    writes_diary: ClassVar[bool] = True
    #: Whether every seat may read the entry of the words `apply` gives, which
    #: then tell of no record. Command-declared, never sender-chosen; the
    #: entries `apply` makes with `Change.enter` keep their own readers.
    read_by_all: ClassVar[bool] = False
    #: The kind of the entry of the words `apply` gives, which settles whether a
    #: player may read it (`DIARY_KINDS`). Every Command that `writes_diary` says
    #: its own; "change" is kept as "change by storyguide" when one asked.
    line_kind: ClassVar[DiaryKind] = "unlisted"
    read: Read

    @property
    def may_write(self) -> bool:
        """Whether this one, of a kind that `writes` or not, may change the
        saga."""
        return self.writes

    @abstractmethod
    def apply(self, change: Change) -> str | DiaryLine:
        """Make the change; the Diary's words for it (unused when `writes_diary` is
        False), or its line where `line_kind` won't do."""


@dataclass(frozen=True, slots=True)
class ChangeEvent:
    """What a change wrote, sent once it is committed."""

    change_counter: int
    #: The ids of the records put or removed.
    records: frozenset[str]
    #: Whether the saga's own info (its name or date) changed.
    saga: bool


@dataclass(frozen=True, slots=True)
class Applied:
    #: None for a Command that changed nothing.
    event: ChangeEvent | None
    #: What was rolled, as whoever asked may read it.
    rolls: tuple[Roll, ...] = ()
    #: The id of each of `rolls`, in the same order.
    roll_ids: tuple[str, ...] = ()
    #: The fresh id assigned by `Create`; None for other Commands.
    created_id: str | None = None
    checks: tuple[Check, ...] = ()
    #: What a Command that moves the date came to; None for any other.
    move: Move | None = None
    #: Citation codes active when the Command ran, carried for wire formatting.
    book_codes: BookCodes = field(default=SHIPPED_CODES, compare=False, repr=False)

    def __post_init__(self) -> None:
        if len(self.rolls) != len(self.roll_ids):
            raise ValueError("Each roll has one id.")


@dataclass(frozen=True, slots=True)
class NeedsConfirmation:
    """Undo found changes made after the last move of the date; confirm with this
    `change_counter` to discard them."""

    change_counter: int
    #: Sorted ids of records created, changed or removed after the move.
    changed_records: tuple[str, ...]
    words: str
    #: Whether saga-level state (info, overflow or pictures) also changed.
    saga_changed: bool = False


RefusedFor = Literal["revoked", "not permitted", "stale", "invalid", "left to host"]

LEFT_TO_HOST: Final[RefusedFor] = "left to host"


@dataclass(frozen=True, slots=True)
class Refused:
    reason: RefusedFor
    words: str
    checks: tuple[Check, ...] = ()
    #: Citation codes active when the Command ran, carried for wire formatting.
    book_codes: BookCodes = field(default=SHIPPED_CODES, compare=False, repr=False)


Result = Applied | NeedsConfirmation | Refused
