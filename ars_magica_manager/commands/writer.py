"""The single writer (ADR 0048): the one owner of a saga's write connection.

Pattern: Active Object. Commands from the desktop and from Remote seats are
queued to one thread, which runs each in one transaction: it checks that
the actor may still ask (a revoked seat may not), that nothing the Command
read has changed since (Optimistic Offline Lock, per record, or the change
counter for a Command based on the whole saga), applies it, writes its Diary
entry, and commits; then it tells every listener what changed.

Admitting and revoking a seat take the same lock as a transaction, so a
revocation waits for the open transaction and every later one sees it. The
TLA+ model in the vault (Build/Architecture/single-writer-model) shows why:
a revocation between the check and the commit would let a revoked seat's
Command apply.
"""

from __future__ import annotations

import logging
import queue
import threading
from collections.abc import Callable
from concurrent.futures import Future
from pathlib import Path

from ..rules.dice import DieSource
from ..store import SagaStore, StoreError
from .command import (
    Actor,
    Applied,
    Change,
    ChangeEvent,
    Command,
    RecordsRead,
    Refusal,
    Refused,
    Result,
    Role,
    Seat,
    WholeSaga,
    actor_name,
)

Listener = Callable[[ChangeEvent], None]
_Job = tuple[Command, Future[Result]]

log = logging.getLogger(__name__)


class _Refuse(Exception):
    def __init__(self, refused: Refused) -> None:
        super().__init__(refused.words)
        self.refused = refused


class SingleWriter:
    """Applies Commands to one saga, one at a time, on a thread of its own."""

    def __init__(self, dice: DieSource) -> None:
        self._dice = dice
        self._jobs: queue.SimpleQueue[_Job | None] = queue.SimpleQueue()
        self._lock = threading.Lock()
        self._seats: dict[str, Role] = {}
        self._listeners: list[Listener] = []
        self._thread: threading.Thread | None = None
        self._closed = False

    @classmethod
    def open(cls, path: Path, *, dice: DieSource) -> SingleWriter:
        """The single writer of the saga at `path`, throwing its dice from
        `dice`. Raises as `SagaStore.open` does if the saga can't be opened."""
        writer = cls(dice)
        ready: Future[None] = Future()
        writer._thread = threading.Thread(
            target=writer._run, args=(path, ready), name="single writer", daemon=True
        )
        writer._thread.start()
        ready.result()
        return writer

    def admit(self, seat: str, role: Role) -> None:
        """Let `seat` ask for changes as `role` from now on."""
        with self._lock:
            self._seats[seat] = role

    def revoke(self, seat: str) -> None:
        """Refuse every Command from `seat` not yet applied, queued ones
        included. Waits for the transaction open now, if any."""
        with self._lock:
            self._seats.pop(seat, None)

    def on_change(self, listener: Listener) -> None:
        """Call `listener`, on the writer's thread, after each change."""
        self._listeners.append(listener)

    def submit(self, command: Command) -> Future[Result]:
        """Queue `command`; its future answers `Applied` or `Refused`."""
        if self._closed:
            raise RuntimeError("The single writer is closed.")
        future: Future[Result] = Future()
        self._jobs.put((command, future))
        return future

    def close(self) -> None:
        """Finish the Commands already queued, then close the saga."""
        if self._closed:
            return
        self._closed = True
        self._jobs.put(None)
        if self._thread is not None:
            self._thread.join()

    def _run(self, path: Path, ready: Future[None]) -> None:
        try:
            store = SagaStore.open(path)
        except BaseException as error:  # noqa: BLE001 - raised by open()
            ready.set_exception(error)
            return
        ready.set_result(None)
        try:
            while (job := self._jobs.get()) is not None:
                self._answer(store, *job)
        finally:
            store.close()

    def _answer(
        self, store: SagaStore, command: Command, future: Future[Result]
    ) -> None:
        if not future.set_running_or_notify_cancel():
            return
        try:
            with self._lock:
                result = self._execute(store, command)
        except BaseException as error:  # noqa: BLE001 - raised by its result()
            future.set_exception(error)
            return
        if isinstance(result, Applied) and result.event is not None:
            for listener in self._listeners:
                try:
                    listener(result.event)
                except Exception:
                    log.exception("A change listener failed.")
        future.set_result(result)

    def _role(self, actor: Actor) -> Role | None:
        return self._seats.get(actor.id) if isinstance(actor, Seat) else "storyguide"

    def _execute(self, store: SagaStore, command: Command) -> Result:
        role = self._role(command.actor)
        if role is None:
            return Refused("revoked", "That seat has been closed.")
        if not command.permits(role):
            return Refused("not permitted", f"A {role} may not make that change.")
        try:
            with store.write() as tx:
                _check_read(store, command)
                try:
                    words = command.apply(Change(store, tx, self._dice))
                except (Refusal, StoreError) as error:
                    raise _Refuse(Refused("invalid", str(error))) from error
                if tx.change_counter is None:
                    return Applied(None)
                tx.write_diary(actor_name(command.actor), words)
                event = ChangeEvent(
                    tx.change_counter, frozenset(tx.records), tx.saga_changed
                )
        except _Refuse as refusal:
            return refusal.refused
        return Applied(event)


def _check_read(store: SagaStore, command: Command) -> None:
    """Refuse `command` if anything it read has changed since."""
    read = command.read
    match read:
        case WholeSaga(change_counter=counter):
            if store.change_counter != counter:
                raise _Refuse(
                    Refused("stale", "The saga has changed since it was read.")
                )
        case RecordsRead(versions=versions):
            now = store.versions(versions)
            changed = sorted(i for i, v in versions.items() if now.get(i, 0) != v)
            if changed:
                raise _Refuse(
                    Refused(
                        "stale", f"Changed since it was read: {', '.join(changed)}."
                    )
                )
