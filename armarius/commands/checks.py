"""What the writer asks of a Command before it applies, and a question about
a Command asks too, so that both refuse alike and in the same order."""

from __future__ import annotations

import logging

from ..seats import DESKTOP, Viewer, seen
from ..store import (
    DamagedSaga,
    MissingRecord,
    ReadOnlySaga,
    SagaReads,
    StoreError,
    UnreadableSaga,
)
from .command import LEFT_TO_HOST, Command, RecordsRead, Refused, WholeSaga
from .permissions import Rule, permits

log = logging.getLogger(__name__)

_DAMAGED_SAGA = (
    "Nothing was changed or lost. Something in the saga is damaged, and only the "
    "host can see what."
)
_DAMAGED_SNAPSHOT = (
    "The season snapshot can't be restored, so this undo is left to the host. "
    "Nothing was changed, and the saga itself is unaffected."
)


def refusal(
    rule: Rule | None, viewer: Viewer, command: Command, saga: SagaReads
) -> Refused | None:
    """Why `viewer` may not have `command`: its `rule` in `permissions.py`
    doesn't let them, or something it read has changed since."""
    if rule is None or not permits(rule, viewer, command, saga):
        return Refused("not permitted", f"A {viewer.role} may not make that change.")
    match command.read:
        case WholeSaga(change_counter=counter):
            if saga.change_counter != counter:
                return Refused("stale", "The saga has changed since it was read.")
        case RecordsRead(versions=versions):
            changed = sorted(
                i for i, v in versions.items() if _seen_version(saga, i, viewer) != v
            )
            if changed:
                return Refused(
                    "stale", f"Changed since it was read: {', '.join(changed)}."
                )
    return None


def _seen_version(saga: SagaReads, record_id: str, viewer: Viewer) -> int:
    """The record's version, or 0 if there is none `viewer` can read."""
    stored = seen(viewer, saga, record_id)
    return stored.version if stored else 0


def store_error_refusal(error: StoreError, asker: Viewer) -> Refused:
    """The refusal for `error`, naming no file. What is damaged in the saga is
    said to the host's own app alone: the record may be one `asker` can't read.
    So is a record missing where another links to it.

    Pattern: Protection Proxy, which here is a plain function."""
    if isinstance(error, ReadOnlySaga):
        return Refused("invalid", "Not saved: the saga's file is read-only.")
    if isinstance(error, UnreadableSaga):
        log.exception("Failed to access saga.")
        return Refused("invalid", "The saga could not be accessed.")
    if isinstance(error, DamagedSaga | MissingRecord) and asker != DESKTOP:
        log.warning("A seat met damage in the saga: %s", error)
        return Refused("invalid", _DAMAGED_SAGA)
    return Refused("invalid", str(error))


def snapshot_refusal(error: StoreError, asker: Viewer) -> Refused:
    """As `store_error_refusal`, for a season snapshot that can't be read or put
    back. A seat hears the same whatever is wrong with it, even that it's gone."""
    of_saga = isinstance(error, DamagedSaga | UnreadableSaga)
    if asker == DESKTOP or of_saga:
        return store_error_refusal(error, asker)
    log.warning("A seat's undo is left to the host: %s", error)
    return Refused(LEFT_TO_HOST, _DAMAGED_SNAPSHOT)
