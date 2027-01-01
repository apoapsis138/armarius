"""The saga store: one `.armarius` SQLite file per saga, behind a Repository.

Only this package imports sqlite3, and only `writer` opens a writable
connection (tests/test_import_contracts.py).
"""

from .errors import (
    DamagedSaga,
    InvalidRecord,
    LinkError,
    MissingRecord,
    MissingSnapshot,
    NewerSaga,
    NotASaga,
    ReadOnlySaga,
    StoreError,
    UnreadableSaga,
)
from .kinds import KINDS, id_taken
from .removal import FileId, Trash, file_id, put_back_unfinished, trash_saga
from .repository import (
    DiaryEntry,
    Overflow,
    SagaPlayer,
    SagaReader,
    SagaReads,
    SagaStore,
    Stored,
    Transaction,
)
from .seats import (
    RevokedDevice,
    SavedDevice,
    SavedInvite,
    SavedJoinRequest,
    SavedPasscodeRequest,
    SavedPlayer,
    SavedSeatsState,
    SeatAuthReader,
    SeatAuthReads,
    SeatRepository,
    player_reference_problem,
)
from .workshop import create_saga

__all__ = [
    "KINDS",
    "DamagedSaga",
    "DiaryEntry",
    "FileId",
    "InvalidRecord",
    "LinkError",
    "MissingRecord",
    "MissingSnapshot",
    "NewerSaga",
    "NotASaga",
    "Overflow",
    "ReadOnlySaga",
    "RevokedDevice",
    "SagaPlayer",
    "SagaReader",
    "SagaReads",
    "SagaStore",
    "SavedDevice",
    "SavedInvite",
    "SavedJoinRequest",
    "SavedPasscodeRequest",
    "SavedPlayer",
    "SavedSeatsState",
    "SeatAuthReader",
    "SeatAuthReads",
    "SeatRepository",
    "StoreError",
    "Stored",
    "Transaction",
    "Trash",
    "UnreadableSaga",
    "create_saga",
    "file_id",
    "id_taken",
    "player_reference_problem",
    "put_back_unfinished",
    "trash_saga",
]
