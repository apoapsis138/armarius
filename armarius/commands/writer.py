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

A season advance stages its sibling game-state snapshot before committing
(so a failed SQLite commit never overwrites the previous season's snapshot)
and publishes it after commit; a post-commit publish or cleanup failure is
logged and never turns a committed change into a failure.

The latest roll each viewer asked for, of each character, is held here in
memory alone (a small Memento), so that Confidence can still be spent on it
and a seat whose answer was lost can read it again.
It is replaced only after a commit. One viewer's roll never replaces another's,
who would learn from it that a roll was made (ADR 0018).
"""

from __future__ import annotations

import itertools
import logging
import queue
import threading
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from concurrent.futures import Future
from dataclasses import dataclass
from pathlib import Path

from ..catalog import Catalog, load_definitive_edition, saga_catalog
from ..records import NOT_PLAYER_IDS, Record
from ..rules import Check
from ..rules.dice import DieSource
from ..seats import DESKTOP, Role, Viewer, seen
from ..store import (
    MissingRecord,
    SagaReads,
    SagaStore,
    SavedDevice,
    SavedInvite,
    SavedJoinRequest,
    SavedPasscodeRequest,
    SavedPlayer,
    SavedSeatsState,
    SeatRepository,
    StoreError,
    player_reference_problem,
)
from ..store import snapshot as season_snapshot
from .checks import refusal, store_error_refusal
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
    RollEvent,
    SagaCommand,
    Seat,
    actor_name,
)
from .creation import FinishCreation
from .permissions import PERMISSIONS, Rule
from .questions import BotchDice, ask, botch_dice_for
from .rolling import RollCommand
from .season import UndoSeason

Request = Command | UndoSeason

Listener = Callable[[ChangeEvent], None]
RollListener = Callable[[RollEvent], None]

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class DeviceRevocation:
    """Result of revoking one computer through the single writer."""

    player_id: str
    admission: int
    cleared_reset: bool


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
    expected_admission: int | None
    expected_role: Role | None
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
        permissions: Mapping[type[SagaCommand], Rule] = PERMISSIONS,
        catalog: Catalog | None = None,
    ) -> None:
        """The single writer of the saga at `path`, throwing its dice from
        `dice` and reading the rules' entries from `catalog`, the Definitive
        Edition's alone if none is given, and the saga's own sources. Raises as
        `SagaStore.open` does if the saga can't be opened."""
        self._dice = dice
        self._books = load_definitive_edition() if catalog is None else catalog
        #: Each with the change counter the saga is played by it from, the
        #: latest last. Replaced whole, under `_lock`.
        self._catalogs: tuple[tuple[int, Catalog], ...] = ()
        self._permissions = permissions
        self._jobs: queue.SimpleQueue[_Job | None] = queue.SimpleQueue()
        self._lock = threading.Lock()
        #: Changed under both locks; read under either.
        self._seats: dict[str, _Admission] = {}
        self._seats_lock = threading.Lock()
        self._admissions = itertools.count(1)
        self._listeners: list[Listener] = []
        self._roll_listeners: list[RollListener] = []
        self._listeners_lock = threading.Lock()
        self._queueing = threading.Lock()
        self._closed = False
        #: Opened on `_thread`, used only while `_lock` is held.
        self._store: SagaStore | None = None
        #: By the character's id and who asked; read and changed under `_lock`.
        self._latest_rolls: dict[tuple[str, Viewer], RollEvent] = {}
        ready: Future[None] = Future()
        self._thread = threading.Thread(
            target=self._run, args=(path, ready), name="single writer", daemon=True
        )
        self._thread.start()
        ready.result()

    def catalog_for(self, saga: SagaReads) -> Catalog:
        """The entries `saga` is played by as it reads: the books' and those of
        its own sources in play. Read in the snapshot the saga is, the two always
        agree, whatever is committed meanwhile."""
        counter = saga.change_counter
        catalogs = self._catalogs
        return next(
            (c for since, c in reversed(catalogs) if since <= counter), catalogs[0][1]
        )

    def _play_by(self, catalog: Catalog, since: int) -> None:
        """Have the saga played by `catalog` from that change on. Called before
        the change is committed, so nobody reads the one without the other. If it
        never is, the next change to get its number takes its place."""
        # Whoever read the saga just before may still ask for the one it had.
        were = tuple(each for each in self._catalogs if each[0] < since)[-2:]
        same = were[-1][1] is catalog
        self._catalogs = were if same else (*were, (since, catalog))

    def admit(self, seat: str, role: Role) -> int:
        """Let `seat` ask for changes as `role` from now on; returns its
        monotonic admission number. ValueError for a seat named as the host
        or the troupe is, or left empty."""
        if seat in NOT_PLAYER_IDS or not seat.strip():
            raise ValueError(f"A seat can't be called {seat!r}.")
        with self._lock, self._seats_lock:
            now = self._seats.get(seat)
            number = next(self._admissions) if now is None else now.number
            self._seats[seat] = _Admission(role, number)
            return number

    def revoke(self, seat: str) -> None:
        """Refuse every Command from `seat` not yet applied, queued ones
        included, persist the revocation if `seat` has saved rows, and drop
        its rolls. Always revokes in memory even if persisting fails."""
        with self._lock, self._seats_lock:
            try:
                if self._store is None:
                    raise RuntimeError("The single writer is closed.")
                self._store.seats().revoke_seat(seat)
            finally:
                self._seats.pop(seat, None)
                self._drop_rolls(lambda _, asked_by: asked_by.id == seat)

    def sync_admissions(self, live_seats: Iterable[tuple[str, Role]]) -> dict[str, int]:
        """Replace active admissions with `live_seats`, revoking any seat not
        listed and returning the fresh admission number for each listed seat."""
        with self._lock, self._seats_lock:
            self._seats.clear()
            self._latest_rolls.clear()
            admitted: dict[str, int] = {}
            for seat, role in live_seats:
                if seat in NOT_PLAYER_IDS or not seat.strip():
                    raise ValueError(f"A seat can't be called {seat!r}.")
                number = next(self._admissions)
                self._seats[seat] = _Admission(role, number)
                admitted[seat] = number
            return admitted

    def _with_seats[T](self, operation: Callable[[SeatRepository], T]) -> T:
        with self._lock:
            if self._store is None:
                raise RuntimeError("The single writer is closed.")
            return operation(self._store.seats())

    def load_seats(self) -> SavedSeatsState:
        """Read all saved Remote-seat tables from the saga file."""
        return self._with_seats(lambda repo: repo.load())

    def create_player(
        self,
        name: str,
        role: Role,
        passcode_salt: str | None = None,
        passcode_digest: str | None = None,
    ) -> SavedPlayer:
        """Create and persist a Player with a fresh writer-minted id."""
        return self._with_seats(
            lambda repo: repo.create_player(name, role, passcode_salt, passcode_digest)
        )

    def add_player(self, player: SavedPlayer) -> SavedPlayer:
        """Persist a Player with an explicit id, refusing live or retired ids."""
        return self._with_seats(lambda repo: repo.add_player(player))

    def rename_player(self, player_id: str, name: str) -> None:
        """Update a saved Player's display name."""
        self._with_seats(lambda repo: repo.rename_player(player_id, name))

    def set_player_role(self, player_id: str, role: Role) -> int | None:
        """Persist a Player's role (refusing storyguide demotion while records
        name them as storyguide) and update their writer admission if active."""
        with self._lock, self._seats_lock:
            if self._store is None:
                raise RuntimeError("The single writer is closed.")
            self._store.seats().set_role(player_id, role)
            now = self._seats.get(player_id)
            if now is None:
                return None
            self._seats[player_id] = _Admission(role, now.number)
            return now.number

    def remove_player(self, player_id: str) -> None:
        """Remove a Player, retire their id so it is never reused, and revoke
        any active admission. Refused while records reference them."""
        with self._lock, self._seats_lock:
            if self._store is None:
                raise RuntimeError("The single writer is closed.")
            self._store.seats().remove_player(player_id)
            self._seats.pop(player_id, None)
            self._drop_rolls(lambda _, asked_by: asked_by.id == player_id)

    def set_player_passcode(self, player_id: str, salt: str, digest: str) -> None:
        """Persist a Player's new passcode hash and clear any reset request."""
        self._with_seats(lambda repo: repo.set_passcode(player_id, salt, digest))

    def change_player_passcode(
        self,
        player_id: str,
        *,
        computer_id: str,
        host_pin: str,
        expected_digest: str,
        salt: str,
        digest: str,
    ) -> None:
        """Persist a Player's self-changed passcode only if `computer_id` is
        still a live device under `host_pin` and their stored digest still
        matches `expected_digest`."""
        self._with_seats(
            lambda repo: repo.change_passcode(
                player_id,
                computer_id=computer_id,
                host_pin=host_pin,
                expected_digest=expected_digest,
                salt=salt,
                digest=digest,
            )
        )

    def save_invite(self, invite: SavedInvite, *, now: float) -> None:
        """Persist an unused Invite by its code hash."""
        self._with_seats(lambda repo: repo.save_invite(invite, now=now))

    def redeem_invite(
        self, code_hash: str, request: SavedJoinRequest, *, now: float
    ) -> None:
        """Consume an unused Invite and store its waiting join request."""
        self._with_seats(lambda repo: repo.redeem_invite(code_hash, request, now=now))

    def approve_device(
        self, computer_id: str, *, host_pin: str, now: float
    ) -> SavedDevice:
        """Promote a waiting join request to an approved saved device."""
        return self._with_seats(
            lambda repo: repo.approve_device(computer_id, host_pin=host_pin, now=now)
        )

    def reject_device(self, computer_id: str, *, host_pin: str, now: float) -> str:
        """Mark a waiting join request rejected and return its Player id."""
        return self._with_seats(
            lambda repo: repo.reject_device(computer_id, host_pin=host_pin, now=now)
        )

    def record_sign_in(
        self, computer_id: str, player_id: str, *, host_pin: str, seen_at: float
    ) -> None:
        """Update `last_seen` on an approved device and clear any reset request
        for `host_pin` created at or before `seen_at`."""
        self._with_seats(
            lambda repo: repo.record_sign_in(
                computer_id, player_id, host_pin=host_pin, seen_at=seen_at
            )
        )

    def save_passcode_request(self, request: SavedPasscodeRequest) -> None:
        """Persist a forgotten-passcode request."""
        self._with_seats(lambda repo: repo.save_passcode_request(request))

    def clear_passcode_request(self, player_id: str, *, host_pin: str) -> None:
        """Clear a pending forgotten-passcode request for `host_pin`."""
        self._with_seats(
            lambda repo: repo.clear_passcode_request(player_id, host_pin=host_pin)
        )

    def revoke_device(
        self, computer_id: str, *, player_id: str, host_pin: str
    ) -> DeviceRevocation:
        """Mark one device revoked, revoke the seat at the writer (dropping
        held rolls and refusing commands queued under the old admission), and
        re-admit the seat with a fresh admission if another live device for
        the same Player remains. Fails closed in memory if disk persistence
        fails (except when `computer_id` was not an active seat)."""
        with self._lock, self._seats_lock:
            if self._store is None:
                raise RuntimeError("The single writer is closed.")
            try:
                revoked = self._store.seats().revoke_device(
                    computer_id, host_pin=host_pin
                )
            except MissingRecord:
                raise
            except StoreError:
                self._seats.pop(player_id, None)
                self._drop_rolls(lambda _, asked_by: asked_by.id == player_id)
                raise
            self._seats.pop(revoked.player_id, None)
            self._drop_rolls(lambda _, asked_by: asked_by.id == revoked.player_id)
            if not revoked.has_remaining:
                return DeviceRevocation(revoked.player_id, 0, revoked.cleared_reset)
            number = next(self._admissions)
            self._seats[revoked.player_id] = _Admission(revoked.role, number)
            return DeviceRevocation(revoked.player_id, number, revoked.cleared_reset)

    def rotate_host_pin(self, old_pin: str) -> None:
        """Revoke every saved device bound to `old_pin`, clear its Invites and
        requests, and revoke every active admission at the writer in one step."""
        with self._lock, self._seats_lock:
            if self._store is None:
                raise RuntimeError("The single writer is closed.")
            try:
                self._store.seats().rotate_host_pin(old_pin)
            finally:
                self._seats.clear()
                self._latest_rolls.clear()

    def on_change(self, listener: Listener) -> None:
        """Call `listener`, on the writer's thread, after each later change."""
        with self._listeners_lock:
            self._listeners.append(listener)

    def off_change(self, listener: Listener) -> None:
        """Stop calling `listener` on later changes."""
        with self._listeners_lock:
            if listener in self._listeners:
                self._listeners.remove(listener)

    def on_roll(self, listener: RollListener) -> None:
        """Call `listener`, on the writer's thread, with each later roll once
        its Command has been applied. A listener that shows one in the host's
        window or sends it to a seat has to settle who may see it (ADR 0018):
        the event holds the character whole, another storyguide's included."""
        with self._listeners_lock:
            self._roll_listeners.append(listener)

    def submit(
        self,
        command: Request,
        *,
        expected_admission: int | None = None,
        expected_role: Role | None = None,
    ) -> Future[Result]:
        """Queue `command`; its future answers `Applied`, `NeedsConfirmation`
        or `Refused`. RuntimeError once the writer is closing."""
        future: Future[Result] = Future()
        with self._queueing:
            if self._closed:
                raise RuntimeError("The single writer is closed.")
            self._jobs.put(
                _Job(
                    command,
                    self._admission(command),
                    expected_admission,
                    expected_role,
                    future,
                )
            )
        return future

    def base_botch_dice(
        self,
        asked: RollCommand,
        saga: SagaReads,
        *,
        expected_role: Role | None = None,
    ) -> BotchDice | Refused:
        """The botch dice `asked` would have before its adjustment, read from
        `saga` on the caller's own thread, with the entries, rules and seats
        the roll would be judged by."""
        return self._ask(
            asked,
            saga,
            expected_role,
            lambda: botch_dice_for(asked, saga, self.catalog_for(saga)),
        )

    def creation_checklist(
        self,
        asked: FinishCreation,
        saga: SagaReads,
        *,
        expected_role: Role | None = None,
    ) -> tuple[Check, ...] | Refused:
        """How each step of creation `asked` would finish stands, read as
        `base_botch_dice` is. It says so whether or not finishing would be
        held back by it."""
        return self._ask(
            asked,
            saga,
            expected_role,
            lambda: asked.checklist(saga, self.catalog_for(saga)),
        )

    def _ask[A](
        self,
        asked: Command,
        saga: SagaReads,
        expected_role: Role | None,
        answer: Callable[[], A],
    ) -> A | Refused:
        now = self._admission(asked)
        viewer = _viewer(asked, now, now, None, expected_role)
        if isinstance(viewer, Refused):
            return viewer
        return ask(asked, viewer, saga, self._permissions, answer)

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
            # All uses of this connection are serialized under `self._lock`,
            # including seat-table writes invoked from outside `_thread`.
            store = SagaStore.open(path, check_same_thread=False)
        except BaseException as error:  # noqa: BLE001 - the constructor waits on `ready` and raises it there
            ready.set_exception(error)
            return
        try:
            catalog = saga_catalog(self._books, store.saga_sources())
            self._catalogs = ((store.change_counter, catalog),)
        except BaseException as error:  # noqa: BLE001 - as above
            store.close()
            ready.set_exception(error)
            return
        self._store = store
        ready.set_result(None)
        try:
            while (job := self._jobs.get()) is not None:
                self._answer(store, job)
        finally:
            with self._lock:
                self._store = None
                store.close()

    def _answer(self, store: SagaStore, job: _Job) -> None:
        if not job.future.set_running_or_notify_cancel():
            return
        rolls: list[RollEvent] = []
        try:
            with self._lock:
                result = self._execute(store, job, rolls)
                if isinstance(result, Applied):
                    # Listeners hear of a roll made or amended, not one read again.
                    held = self._latest_rolls.values()
                    rolls = [made for made in rolls if made not in held]
                    for made in rolls:
                        self._latest_rolls[made.character.id, made.asked_by] = made
        except BaseException as error:  # noqa: BLE001 - the submitter's result() raises it, and the writer goes on to the next Command
            job.future.set_exception(error)
            return
        if isinstance(result, Applied):
            if result.event is not None:
                with self._listeners_lock:
                    change_listeners = tuple(self._listeners)
                _tell(change_listeners, result.event)
            if rolls:
                with self._listeners_lock:
                    roll_listeners = tuple(self._roll_listeners)
                for made in rolls:
                    _tell(roll_listeners, made)
        job.future.set_result(result)

    def _execute(self, store: SagaStore, job: _Job, rolls: list[RollEvent]) -> Result:
        """The answer to `job`, with what it rolled added to `rolls`."""
        command = job.command
        viewer = _viewer(
            command,
            job.admission,
            self._admission(command),
            job.expected_admission,
            job.expected_role,
        )
        if isinstance(viewer, Refused):
            return viewer
        rule = self._permissions.get(type(command))
        if isinstance(command, UndoSeason):
            return self._execute_undo(store, command, viewer, rule)
        staged_snapshot: Path | None = None
        checks: list[Check] = []
        try:
            with store.write() as tx:
                refused = refusal(rule, viewer, command, store)
                if refused is not None:
                    raise _Refuse(refused)
                before_counter = store.change_counter
                catalog = self.catalog_for(store)
                captured = (
                    season_snapshot.capture_state(store)
                    if command.takes_snapshot
                    else None
                )
                change = Change(
                    store,
                    tx,
                    self._dice,
                    viewer,
                    catalog,
                    rolls,
                    checks,
                    {
                        character_id: made
                        for (character_id, asked_by), made in self._latest_rolls.items()
                        if asked_by == viewer
                    },
                )
                try:
                    words = command.apply(change)
                    if tx.change_counter is None:
                        return _applied(None, rolls, checks)
                    if tx.sources:
                        catalog = self._catalog_with(tx.sources, store, catalog)
                    about = tx.records | _found(command)
                    tx.write_diary(
                        actor_name(command.actor),
                        words,
                        about,
                        as_player=viewer.role == "player",
                    )
                except Refusal as error:
                    raise _Refuse(
                        Refused("invalid", str(error), tuple(checks))
                    ) from error
                except StoreError as error:
                    raise _Refuse(store_error_refusal(error)) from error
                if captured is not None:
                    staged_snapshot = _stage_snapshot(
                        store, captured, before_counter, tx.change_counter
                    )
                event = ChangeEvent(
                    tx.change_counter, frozenset(tx.records), tx.saga_changed
                )
                created_id = tx.created_id
                removed = frozenset(tx.removed)
                self._play_by(catalog, tx.change_counter)
        except _Refuse as error:
            if staged_snapshot is not None:
                _unlink_best_effort(staged_snapshot)
            return error.refused
        except StoreError as error:
            if staged_snapshot is not None:
                _unlink_best_effort(staged_snapshot)
            return store_error_refusal(error)
        except BaseException:
            if staged_snapshot is not None:
                _unlink_best_effort(staged_snapshot)
            raise
        if staged_snapshot is not None:
            _publish_or_clear_snapshot(staged_snapshot, store.path)
        # An id could be put back for another character.
        self._drop_rolls(lambda character_id, _: character_id in removed)
        return _applied(event, rolls, checks, created_id)

    def _catalog_with(
        self, changed: Collection[str], store: SagaStore, before: Catalog
    ) -> Catalog:
        """The catalog the open change leaves, having `changed` those sources.
        Refusal if one of them, or one that passed the checks `before`, is meant
        to be in play and doesn't pass. One that already didn't is no reason to
        refuse another."""
        sources = store.saga_sources()
        now = saga_catalog(self._books, sources)
        unfit = {out.source_id for out in before.out_of_play if out.problem}
        meant = {source.id for source in sources if source.in_play}
        for out in now.out_of_play:
            if out.problem and out.source_id in (meant - unfit) | (meant & {*changed}):
                raise Refusal(out.problem)
        return now

    def _drop_rolls(self, dropped: Callable[[str, Viewer], bool]) -> None:
        self._latest_rolls = {
            held: made
            for held, made in self._latest_rolls.items()
            if not dropped(*held)
        }

    def _execute_undo(
        self,
        store: SagaStore,
        command: UndoSeason,
        viewer: Viewer,
        rule: Rule | None,
    ) -> Result:
        """Restore the pre-advance game-state snapshot in one transaction.
        Returns `NeedsConfirmation` if changes landed after the advance and
        `confirm_at` does not match the current counter, or `LEFT_TO_HOST`
        for a Remote seat when another storyguide made post-advance changes
        or one of the changed records is one the seat can't read."""
        if rule is None or not rule(viewer, command, store):
            return Refused(
                "not permitted",
                f"A {viewer.role} may not make that change.",
            )
        try:
            loaded = season_snapshot.load_snapshot(store.path)
            now = store.info()
            current_counter = store.change_counter
            saga_id = store.saga_id
            has_diary = store.has_diary_at(
                loaded.advance_change_counter,
                loaded.advanced_to_year,
                loaded.advanced_to_season,
            )
        except StoreError as error:
            return store_error_refusal(error)
        if (now.year, now.season) != (
            loaded.advanced_to_year,
            loaded.advanced_to_season,
        ):
            return Refused(
                "invalid",
                f"The saga has moved on from {loaded.advanced_to_season} "
                f"{loaded.advanced_to_year}; that season can no longer be undone.",
            )
        if (
            loaded.saga_id != saga_id
            or current_counter < loaded.advance_change_counter
            or not has_diary
        ):
            return Refused(
                "invalid",
                "The season snapshot does not match this saga and cannot be restored.",
            )
        if _snapshot_names_removed_or_demoted_player(loaded.records, store):
            return Refused(
                "invalid",
                "A Player named in the season snapshot has since been removed "
                "or changed role.",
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
            try:
                changed, saga_changed = store.changes_since(
                    loaded.advance_change_counter
                )
                blocked_for_seat = isinstance(command.actor, Seat) and (
                    store.other_storyguide_changed_since(
                        loaded.advance_change_counter, command.actor.id
                    )
                    # A removed record counts as unreadable: who could read it is gone.
                    or any(seen(viewer, store, i) is None for i in changed)
                )
            except StoreError as error:
                return store_error_refusal(error)
            if blocked_for_seat:
                return Refused(
                    LEFT_TO_HOST,
                    "Changes made after the season advance leave this undo to the host.",
                )
            if command.confirm_at != current_counter:
                return NeedsConfirmation(
                    change_counter=current_counter,
                    changed_records=changed,
                    saga_changed=saga_changed,
                    words="Changes were made after the season advance; confirm to discard them.",
                )
        try:
            with store.write() as tx:
                affected = tx.restore_game_state(
                    loaded.info,
                    loaded.records,
                    loaded.overflow,
                    loaded.pictures,
                    loaded.sources,
                )
                catalog = saga_catalog(self._books, store.saga_sources())
                assert tx.change_counter is not None
                tx.write_diary(
                    actor_name(command.actor),
                    f"Undid the season advance to {loaded.advanced_to_season} "
                    f"{loaded.advanced_to_year}, returning to {loaded.info.season} "
                    f"{loaded.info.year}.",
                    affected,
                    as_player=viewer.role == "player",
                )
                event = ChangeEvent(tx.change_counter, frozenset(affected), saga=True)
                self._play_by(catalog, tx.change_counter)
        except StoreError as error:
            return store_error_refusal(error)
        _remove_snapshot_best_effort(store.path)
        # The points spent on them may have come back with the older saga.
        self._latest_rolls.clear()
        return Applied(event)


def _stage_snapshot(
    store: SagaStore,
    captured: season_snapshot.CapturedState,
    captured_at: int,
    advanced_at: int,
) -> Path:
    after = store.info()
    try:
        return season_snapshot.stage_snapshot(
            store.path,
            captured,
            saga_id=store.saga_id,
            captured_at_change_counter=captured_at,
            advance_change_counter=advanced_at,
            advanced_to_year=after.year,
            advanced_to_season=after.season,
        )
    except OSError as error:
        log.exception("Failed to save the season-undo snapshot.")
        raise _Refuse(
            Refused("invalid", "Could not save the season snapshot.")
        ) from error


def _applied(
    event: ChangeEvent | None,
    rolls: Sequence[RollEvent],
    checks: Sequence[Check],
    created_id: str | None = None,
) -> Applied:
    return Applied(
        event,
        tuple(made.roll for made in rolls),
        tuple(made.id for made in rolls),
        created_id=created_id,
        checks=tuple(checks),
    )


def _viewer(
    command: Request,
    then: _Admission | None,
    now: _Admission | None,
    expected_admission: int | None,
    expected_role: Role | None,
) -> Viewer | Refused:
    """Who asked, in their role; refused for a seat revoked since, or given
    another role, since each role's view leaves out things the other could
    clear without knowing. `then` is the seat's admission when it asked."""
    actor = command.actor
    if not isinstance(actor, Seat):
        return DESKTOP
    if (
        now is None
        or then is None
        or now.number != then.number
        or (expected_admission is not None and now.number != expected_admission)
    ):
        return Refused("revoked", "That seat has been closed.")
    if now.role != then.role or (
        expected_role is not None and now.role != expected_role
    ):
        return Refused("stale", "That seat's role has changed since it asked.")
    return Viewer(actor.id, now.role)


def _tell[E](listeners: Iterable[Callable[[E], None]], event: E) -> None:
    for listener in tuple(listeners):
        try:
            listener(event)
        except Exception:
            log.exception("A listener failed.")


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


def _snapshot_names_removed_or_demoted_player(
    records: Sequence[Record], store: SagaReads
) -> bool:
    """Whether restoring `records` would assign any record to a removed Player
    or a storyguide who has since been demoted to a player."""
    retired = store.retired_players()
    roles = {player.id: player.role for player in store.saved_players()}
    return any(
        player_reference_problem(record, retired, roles) is not None
        for record in records
    )


def _found(command: Command) -> set[str]:
    """The ids of the records `command` read and found in the saga."""
    if not isinstance(command.read, RecordsRead):
        return set()
    return {i for i, version in command.read.versions.items() if version}
