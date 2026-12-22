"""The Command contract (ADR 0048): every change, from the desktop or a
Remote seat, is one frozen `SagaCommand`, and the single writer answers each
with `Applied`, `NeedsConfirmation` or `Refused`.

Pattern: Command plus Unit of Work. A `Command` names who asks and what it
read; the writer checks both, then runs its `apply` in one transaction.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import ClassVar, Final, Literal, Protocol

from ..records import Record, SagaInfo
from ..rules.dice import DieSource
from ..store import SagaReads

Role = Literal["player", "storyguide"]


@dataclass(frozen=True, slots=True)
class Desk:
    """The storyguide at the host's own desktop."""


@dataclass(frozen=True, slots=True)
class Seat:
    """A Remote seat, by its id."""

    id: str

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise ValueError("A seat id cannot be empty.")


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


@dataclass(frozen=True, slots=True)
class WholeSaga:
    """A Command based on the whole saga, as its change counter stood."""

    change_counter: int


Read = RecordsRead | WholeSaga


class Writes(Protocol):
    """The changes a Command may make. The writer keeps the Diary entry and
    ends the transaction itself."""

    def put(self, record: Record) -> int: ...

    def delete(self, record_type: type[Record], record_id: str) -> None: ...

    def set_info(self, info: SagaInfo) -> None: ...


@dataclass(frozen=True, slots=True)
class Change:
    """What a Command's `apply` works with, inside its transaction."""

    #: The saga as the transaction sees it, this Command's changes included.
    saga: SagaReads
    write: Writes
    dice: DieSource


class Refusal(Exception):
    """Raised by a Command's `apply` to refuse itself, in plain words; the
    transaction is rolled back and nothing is written."""


@dataclass(frozen=True, slots=True, kw_only=True)
class SagaCommand(ABC):
    """Any frozen change submitted to the single writer."""

    actor: Actor

    def permits(self, role: Role) -> bool:
        """Whether an actor in `role` may ask for this change."""
        return role == "storyguide"


@dataclass(frozen=True, slots=True, kw_only=True)
class Command(SagaCommand):
    takes_snapshot: ClassVar[bool] = False
    read: Read

    @abstractmethod
    def apply(self, change: Change) -> str:
        """Make the change; the Diary's words for it."""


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


@dataclass(frozen=True, slots=True)
class NeedsConfirmation:
    """Undo found changes made after the season advance; confirm with this
    `change_counter` to discard them."""

    change_counter: int
    #: Sorted ids of records created, changed or removed after the advance.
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


Result = Applied | NeedsConfirmation | Refused
