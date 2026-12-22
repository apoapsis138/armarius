"""The single writer (ADR 0048): the one owner of a saga's write connection.

Pattern: Active Object. Commands from the desktop and from Remote seats are
queued to one thread, which runs each in one transaction: it checks that
the actor may still ask (a revoked seat may not), that nothing the Command
read has changed since (Optimistic Offline Lock, per record, or the change
counter for a Command based on the whole saga), applies it, writes its Diary
entry, and commits; then it tells every listener what changed.

Admitting and revoking a seat take the same lock as a transaction, so a
revocation waits for the open transaction and every later one sees it: a
revocation between a Command's check and its commit would otherwise let a
revoked seat's Command apply. A seat admitted after a revocation is a new
admission, so a Command queued before the revocation is refused; admitting
a seat already admitted only changes its role.

A season advance stages its sibling game-state snapshot before committing
(so a failed SQLite commit never overwrites the previous season's snapshot)
and publishes it after commit; a post-commit publish or cleanup failure is
logged and never turns a committed change into a failure.
"""

from __future__ import annotations

import itertools
import logging
import queue
import threading
from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import dataclass
from pathlib import Path

from ..rules.dice import DieSource
from ..store import SagaStore, StoreError
from ..store import snapshot as season_snapshot
from .command import (
    LEFT_TO_HOST,
    Applied,
    Change,
    ChangeEvent,
    Command,
    NeedsConfirmation,
    RecordsRead,
    Refusal,
    Refused,
    Result,
    Role,
    Seat,
    WholeSaga,
    actor_name,
)
from .season import UndoSeason

Request = Command | UndoSeason

Listener = Callable[[ChangeEvent], None]

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class _Admission:
    role: Role
    number: int


@dataclass(frozen=True, slots=True)
class _Job:
    command: Request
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

    def __init__(self, path: Path, *, dice: DieSource) -> None:
        """The single writer of the saga at `path`, throwing its dice from
        `dice`. Raises as `SagaStore.open` does if the saga can't be opened."""
        self._dice = dice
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
        """Let `seat` ask for changes as `role` from now on."""
        if not seat.strip():
            raise ValueError("A seat id cannot be empty.")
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

    def submit(self, command: Request) -> Future[Result]:
        """Queue `command`; its future answers `Applied`, `NeedsConfirmation`
        or `Refused`. RuntimeError once the writer is closing."""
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

    def _admission(self, command: Request) -> _Admission | None:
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

    def _role(self, job: _Job) -> Role | None:
        actor = job.command.actor
        if not isinstance(actor, Seat):
            return "storyguide"
        now, then = self._seats.get(actor.id), job.admission
        if now is None or then is None or now.number != then.number:
            return None
        return now.role

    def _execute(self, store: SagaStore, job: _Job) -> Result:
        command = job.command
        role = self._role(job)
        if role is None:
            return Refused("revoked", "That seat has been closed.")
        if not command.permits(role):
            return Refused("not permitted", f"A {role} may not make that change.")
        if isinstance(command, UndoSeason):
            return self._execute_undo(store, command, role)
        staged_snapshot: Path | None = None
        try:
            with store.write() as tx:
                _check_read(store, command)
                before_counter = store.change_counter
                captured = (
                    season_snapshot.capture_state(store)
                    if command.takes_snapshot
                    else None
                )
                try:
                    words = command.apply(Change(store, tx, self._dice))
                    if tx.change_counter is None:
                        return Applied(None)
                    tx.write_diary(actor_name(command.actor), words, actor_role=role)
                except (Refusal, StoreError) as error:
                    raise _Refuse(Refused("invalid", str(error))) from error
                if captured is not None:
                    after = store.info()
                    try:
                        staged_snapshot = season_snapshot.stage_snapshot(
                            store.path,
                            captured,
                            saga_id=store.saga_id,
                            captured_at_change_counter=before_counter,
                            advance_change_counter=tx.change_counter,
                            advanced_to_year=after.year,
                            advanced_to_season=after.season,
                        )
                    except OSError as error:
                        log.exception("Failed to save the season-undo snapshot.")
                        raise _Refuse(
                            Refused(
                                "invalid",
                                f"Could not save the season snapshot: {error}",
                            )
                        ) from error
                event = ChangeEvent(
                    tx.change_counter, frozenset(tx.records), tx.saga_changed
                )
        except _Refuse as refusal:
            if staged_snapshot is not None:
                _unlink_best_effort(staged_snapshot)
            return refusal.refused
        except BaseException:
            if staged_snapshot is not None:
                _unlink_best_effort(staged_snapshot)
            raise
        if staged_snapshot is not None:
            _publish_or_clear_snapshot(staged_snapshot, store.path)
        return Applied(event)

    def _execute_undo(
        self, store: SagaStore, command: UndoSeason, role: Role
    ) -> Result:
        """Restore the pre-advance game-state snapshot in one transaction.
        Returns `NeedsConfirmation` if changes landed after the advance and
        `confirm_at` does not match the current counter, or `LEFT_TO_HOST`
        for a Remote seat when another storyguide made post-advance changes."""
        try:
            loaded = season_snapshot.load_snapshot(store.path)
        except StoreError as error:
            return Refused("invalid", str(error))
        now = store.info()
        if (now.year, now.season) != (
            loaded.advanced_to_year,
            loaded.advanced_to_season,
        ):
            return Refused(
                "invalid",
                f"The saga has moved on from {loaded.advanced_to_season} "
                f"{loaded.advanced_to_year}; that season can no longer be undone.",
            )
        current_counter = store.change_counter
        if (
            loaded.saga_id != store.saga_id
            or current_counter < loaded.advance_change_counter
            or not store.has_diary_at(
                loaded.advance_change_counter,
                loaded.advanced_to_year,
                loaded.advanced_to_season,
            )
        ):
            return Refused(
                "invalid",
                "The season snapshot does not match this saga and cannot be restored.",
            )
        if command.confirm_at is not None and (
            command.confirm_at < loaded.advance_change_counter
            or (
                current_counter == loaded.advance_change_counter
                and command.confirm_at != current_counter
            )
        ):
            return Refused(
                "stale",
                "That confirmation no longer matches the current season advance.",
            )
        if current_counter > loaded.advance_change_counter:
            if isinstance(command.actor, Seat) and store.other_storyguide_changed_since(
                loaded.advance_change_counter, command.actor.id
            ):
                return Refused(
                    LEFT_TO_HOST,
                    "Another storyguide changed the saga after the season advance; "
                    "only the host may undo it.",
                )
            if command.confirm_at != current_counter:
                changed, saga_changed = store.changes_since(
                    loaded.advance_change_counter
                )
                return NeedsConfirmation(
                    change_counter=current_counter,
                    changed_records=changed,
                    saga_changed=saga_changed,
                    words="Changes were made after the season advance; confirm to discard them.",
                )
        try:
            with store.write() as tx:
                affected = tx.restore_game_state(
                    loaded.info, loaded.records, loaded.overflow, loaded.pictures
                )
                assert tx.change_counter is not None
                tx.write_diary(
                    actor_name(command.actor),
                    f"Undid the season advance to {loaded.advanced_to_season} "
                    f"{loaded.advanced_to_year}, returning to {loaded.info.season} "
                    f"{loaded.info.year}.",
                    actor_role=role,
                )
                event = ChangeEvent(tx.change_counter, frozenset(affected), saga=True)
        except StoreError as error:
            return Refused("invalid", str(error))
        _remove_snapshot_best_effort(store.path)
        return Applied(event)


def _publish_or_clear_snapshot(staged: Path, saga_path: Path) -> None:
    try:
        season_snapshot.publish_snapshot(staged, saga_path)
    except OSError:
        log.exception("Failed to publish the season-undo snapshot.")
        _unlink_best_effort(staged)
        _remove_snapshot_best_effort(saga_path)


def _unlink_best_effort(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        log.exception("Failed to remove temporary snapshot file %s.", path)


def _remove_snapshot_best_effort(saga_path: Path) -> None:
    try:
        season_snapshot.remove_snapshot(saga_path)
    except OSError:
        log.exception("Failed to remove the season-undo snapshot.")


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
