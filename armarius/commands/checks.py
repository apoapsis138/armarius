"""What the writer asks of a Command before it applies, and a question about
a Command asks too, so that both refuse alike and in the same order."""

from __future__ import annotations

import logging

from ..seats import Viewer, seen
from ..store import ReadOnlySaga, SagaReads, StoreError, UnreadableSaga
from .command import Command, RecordsRead, Refused, WholeSaga
from .permissions import Rule, permits

log = logging.getLogger(__name__)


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


def store_error_refusal(error: StoreError) -> Refused:
    """The refusal for `error`, naming no file: a Remote seat may read it."""
    if isinstance(error, ReadOnlySaga):
        return Refused("invalid", "Not saved: the saga's file is read-only.")
    if isinstance(error, UnreadableSaga):
        log.exception("Failed to access saga.")
        return Refused("invalid", "The saga could not be accessed.")
    return Refused("invalid", str(error))
