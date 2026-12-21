"""The saga store: one `.armarius` SQLite file per saga, behind a Repository.

Only this package imports sqlite3, and only `writer` opens a writable
connection (tests/test_import_contracts.py).
"""

from .errors import (
    InvalidRecord,
    LinkError,
    MissingRecord,
    NewerSaga,
    NotASaga,
    StoreError,
)
from .repository import Overflow, SagaReader, SagaStore, Stored, Transaction
from .transfer import export_saga, import_saga

__all__ = [
    "InvalidRecord",
    "LinkError",
    "MissingRecord",
    "NewerSaga",
    "NotASaga",
    "Overflow",
    "SagaReader",
    "SagaStore",
    "StoreError",
    "Stored",
    "Transaction",
    "export_saga",
    "import_saga",
]
