"""The single writer (ADR 0048): the one owner of a saga's write connection.

Pattern: Active Object. Commands from the desktop and from Remote seats are
queued to one thread, which runs each in one transaction: it checks that
the actor may still ask (a revoked seat may not), that the Command's rule in
`permissions.py` lets them, and that nothing it read has changed since
(Optimistic Offline Lock, per record, or the change counter for a Command
based on the whole saga); then it applies the Command, writes its Diary
entry, commits, and tells every listener what changed.

Admitting and revoking a seat take the same lock as a transaction, so a
revocation waits for the open transaction and every later one sees it: a
revocation between a Command's check and its commit would otherwise let a
revoked seat's Command apply. A seat admitted after a revocation is a new
admission, so a Command queued before the revocation is refused; admitting
a seat already admitted only changes its role, and a Command that would run
in another role than it was queued in is refused as stale.
"""

from __future__ import annotations

import itertools
import logging
import queue
import threading
from collections.abc import Callable, Mapping
from concurrent.futures import Future
from dataclasses import dataclass
from pathlib import Path

from ..rules.dice import DieSource
from ..seats import HOST, Role, Viewer, seen
from ..store import SagaStore, StoreError
from .command import (
    Applied,
    Change,
    ChangeEvent,
    Command,
    RecordsRead,
    Refusal,
    Refused,
    Result,
    Seat,
    WholeSaga,
    actor_name,
)
from .permissions import PERMISSIONS, Rule

Listener = Callable[[ChangeEvent], None]

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class _Admission:
    role: Role
    number: int


@dataclass(frozen=True, slots=True)
class _Job:
    command: Command
    #: The seat's admission when the Command was queued; None for the desk
    #: or a seat not admitted.
    admission: _Admission | None
    future: Future[Result]


class _Refuse(Exception):
    def __init__(self, refused: Refused) -> None:
        super().__init__(refused.words)
        self.refused = refused


class SingleWriter:
    """Applies Commands to one saga, one at a time, on a thread of its own."""

    def __init__(
        self,
        path: Path,
        *,
        dice: DieSource,
        permissions: Mapping[type[Command], Rule] = PERMISSIONS,
    ) -> None:
        """The single writer of the saga at `path`, throwing its dice from
        `dice`. Raises as `SagaStore.open` does if the saga can't be opened."""
        self._dice = dice
        self._permissions = permissions
        self._jobs: queue.SimpleQueue[_Job | None] = queue.SimpleQueue()
        self._lock = threading.Lock()
        #: Changed under both locks; read under either.
        self._seats: dict[str, _Admission] = {}
        self._seats_lock = threading.Lock()
        self._admissions = itertools.count(1)
        self._listeners: list[Listener] = []
        self._queueing = threading.Lock()
        self._closed = False
        ready: Future[None] = Future()
        self._thread = threading.Thread(
            target=self._run, args=(path, ready), name="single writer", daemon=True
        )
        self._thread.start()
        ready.result()

    def admit(self, seat: str, role: Role) -> None:
        """Let `seat` ask for changes as `role` from now on. ValueError for
        a seat named as the host is."""
        if seat in (HOST, ""):
            raise ValueError(f"A seat can't be called {seat!r}.")
        with self._lock, self._seats_lock:
            now = self._seats.get(seat)
            number = next(self._admissions) if now is None else now.number
            self._seats[seat] = _Admission(role, number)

    def revoke(self, seat: str) -> None:
        """Refuse every Command from `seat` not yet applied, queued ones
        included. Waits for the transaction open now, if any."""
        with self._lock, self._seats_lock:
            self._seats.pop(seat, None)

    def on_change(self, listener: Listener) -> None:
        """Call `listener`, on the writer's thread, after each later change."""
        self._listeners.append(listener)

    def submit(self, command: Command) -> Future[Result]:
        """Queue `command`; its future answers `Applied` or `Refused`.
        RuntimeError once the writer is closing."""
        future: Future[Result] = Future()
        with self._queueing:
            if self._closed:
                raise RuntimeError("The single writer is closed.")
            self._jobs.put(_Job(command, self._admission(command), future))
        return future

    def close(self) -> None:
        """Finish the Commands already queued, then close the saga."""
        with self._queueing:
            if not self._closed:
                self._closed = True
                self._jobs.put(None)
        if threading.current_thread() is not self._thread:
            self._thread.join()

    def _admission(self, command: Command) -> _Admission | None:
        if not isinstance(command.actor, Seat):
            return None
        with self._seats_lock:
            return self._seats.get(command.actor.id)

    def _run(self, path: Path, ready: Future[None]) -> None:
        try:
            store = SagaStore.open(path)
        except BaseException as error:  # noqa: BLE001 - the constructor waits on `ready` and raises it there
            ready.set_exception(error)
            return
        ready.set_result(None)
        try:
            while (job := self._jobs.get()) is not None:
                self._answer(store, job)
        finally:
            store.close()

    def _answer(self, store: SagaStore, job: _Job) -> None:
        if not job.future.set_running_or_notify_cancel():
            return
        try:
            with self._lock:
                result = self._execute(store, job)
        except BaseException as error:  # noqa: BLE001 - the submitter's result() raises it, and the writer goes on to the next Command
            job.future.set_exception(error)
            return
        if isinstance(result, Applied) and result.event is not None:
            for listener in tuple(self._listeners):
                try:
                    listener(result.event)
                except Exception:
                    log.exception("A change listener failed.")
        job.future.set_result(result)

    def _viewer(self, job: _Job) -> Viewer | Refused:
        """Who asked, in their role; refused for a seat revoked since, or
        given another role, since each role's view leaves out things the
        other could clear without knowing."""
        actor = job.command.actor
        if not isinstance(actor, Seat):
            return Viewer(HOST, "storyguide")
        now, then = self._seats.get(actor.id), job.admission
        if now is None or then is None or now.number != then.number:
            return Refused("revoked", "That seat has been closed.")
        if now.role != then.role:
            return Refused("stale", "That seat's role has changed since it asked.")
        return Viewer(actor.id, now.role)

    def _execute(self, store: SagaStore, job: _Job) -> Result:
        command = job.command
        viewer = self._viewer(job)
        if isinstance(viewer, Refused):
            return viewer
        rule = self._permissions.get(type(command))
        try:
            with store.write() as tx:
                if rule is None or not rule(viewer, command, store):
                    raise _Refuse(
                        Refused(
                            "not permitted",
                            f"A {viewer.role} may not make that change.",
                        )
                    )
                _check_read(store, command, viewer)
                try:
                    words = command.apply(Change(store, tx, self._dice, viewer))
                    if tx.change_counter is None:
                        return Applied(None)
                    about = tx.records | _found(command)
                    tx.write_diary(
                        actor_name(command.actor),
                        words,
                        about,
                        as_player=viewer.role == "player",
                    )
                except (Refusal, StoreError) as error:
                    raise _Refuse(Refused("invalid", str(error))) from error
                event = ChangeEvent(
                    tx.change_counter, frozenset(tx.records), tx.saga_changed
                )
        except _Refuse as refusal:
            return refusal.refused
        return Applied(event)


def _found(command: Command) -> set[str]:
    """The ids of the records `command` read and found in the saga."""
    if not isinstance(command.read, RecordsRead):
        return set()
    return {i for i, version in command.read.versions.items() if version}


def _seen_version(store: SagaStore, record_id: str, viewer: Viewer) -> int:
    """The record's version, or 0 if there is none `viewer` can read."""
    stored = seen(viewer, store, record_id)
    return stored.version if stored else 0


def _check_read(store: SagaStore, command: Command, viewer: Viewer) -> None:
    """Refuse `command` if anything it read has changed since."""
    read = command.read
    match read:
        case WholeSaga(change_counter=counter):
            if store.change_counter != counter:
                raise _Refuse(
                    Refused("stale", "The saga has changed since it was read.")
                )
        case RecordsRead(versions=versions):
            changed = sorted(
                i for i, v in versions.items() if _seen_version(store, i, viewer) != v
            )
            if changed:
                raise _Refuse(
                    Refused(
                        "stale", f"Changed since it was read: {', '.join(changed)}."
                    )
                )
