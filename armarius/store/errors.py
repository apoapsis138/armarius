"""What the saga store refuses, each a `StoreError` with a message in words."""

from __future__ import annotations


class StoreError(Exception):
    """The saga store refused or couldn't do what it was asked."""


class NotASaga(StoreError):
    """The file isn't an Armarius saga."""


class NewerSaga(StoreError):
    """The saga was saved by a newer Armarius; it is left as it is."""


class InvalidRecord(StoreError, ValueError):
    """A record, or an imported saga, failed the store's checks."""


class DamagedSaga(StoreError):
    """What the saga's own file holds doesn't make a record, which the message
    names. Its asker may not be one who can read that record.

    It is no ValueError, so code that words a wrong answer never words this."""


class UnreadableSaga(StoreError):
    """SQLite couldn't read the saga: its file is damaged, or can't be used."""


class ReadOnlySaga(UnreadableSaga):
    """The saga can be read, but its file is read-only."""


class LinkError(StoreError):
    """A write would leave a link pointing at nothing."""


class MissingRecord(StoreError, LookupError):
    """No record of that kind has that id."""


class MissingSnapshot(StoreError, FileNotFoundError):
    """There is no snapshot to undo a move of the date from."""
